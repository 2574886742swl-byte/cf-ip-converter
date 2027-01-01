#!/usr/bin/env python3
"""Collect public Cloudflare IPv4 candidates and retain source provenance."""
from __future__ import annotations

import hashlib
import http.client
import ipaddress
import json
import os
import re
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, build_opener, ProxyHandler

ROOT = Path(__file__).resolve().parent
# Installed sources live under app/; standalone run copies remain flat.
if ROOT.name == 'app' and (ROOT.parent/'RouteRank.pyw').is_file():
    ROOT = ROOT.parent
CONFIG = ROOT / "sources.json"
OUT_DIR = ROOT / "data"
TEXT_OUT = OUT_DIR / "collected-ips.txt"
JSON_OUT = OUT_DIR / "collected-ips.json"

TIMEOUT_SECONDS = 12
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
WORKERS = 16
CACHE_AGE_SECONDS = 24 * 60 * 60
TIER_CONFIRM_SECONDS = 30 * 60
MAX_CACHE_BYTES = 64 * 1024 * 1024
TIER_PREFIX = 'https://raw.githubusercontent.com/LancelotRar/best-cf-ips/refs/heads/main/best-cf-ip-scanned-top'
TIER_URLS = {f'{TIER_PREFIX}{n}.txt': n for n in (20, 50, 100, 200, 400)}

LINE_RE = re.compile(
    r"^\s*(?P<ip>(?:\d{1,3}\.){3}\d{1,3})"
    r"(?::(?P<port>\d{1,5}))?"
    r"(?:\s*(?:#.*)?|[\s,;].*)?$"
)

META_FIELDS = ("group", "region", "isp", "refresh", "note", "category", "classification_reason")


def source_metadata(source: dict) -> dict:
    return {key: source.get(key) for key in META_FIELDS if source.get(key) is not None}


PROXY=os.environ.get('RR_LOOPBACK','')
def parse_source(source: dict) -> dict:
    result = {
        "id": source["id"],
        "name": source.get("name", source["id"]),
        "url": source["url"],
        "enabled": bool(source.get("enabled", True)),
        "metadata": source_metadata(source),
        "ok": False,
        "count": 0,
        "error": None,
        "records": [],
        "http_status": None,
        "retryable": False,
    }
    try:
        request = Request(
            source["url"],
            headers={"User-Agent": "RouteRank (reviewed IPv4 source collector)"},
        )
        client=build_opener(ProxyHandler({'http':PROXY,'https':PROXY} if PROXY else {}))
        with client.open(request, timeout=TIMEOUT_SECONDS) as response:
            result["http_status"] = getattr(response, "status", None)
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise ValueError(f"response exceeds {MAX_RESPONSE_BYTES} bytes")

        content = body.decode("utf-8-sig", errors="replace")
        seen = set()
        default_port = int(source.get("default_port", 443))
        for line in content.splitlines():
            # BestCF's generated lists use these two annotated endpoint lines
            # as page/header/footer markers, not as actual scan candidates.
            lower_line = line.casefold()
            if "bestcf.pages.dev" in lower_line or "分享免费优选网" in line:
                continue
            match = LINE_RE.match(line)
            if not match:
                continue
            try:
                ip = ipaddress.IPv4Address(match.group("ip"))
                port = int(match.group("port") or default_port)
            except ValueError:
                continue
            if not ip.is_global or ip.is_multicast or not 1 <= port <= 65535:
                continue

            key = f"{ip}:{port}"
            if key in seen:
                continue
            seen.add(key)
            result["records"].append({
                "ip": str(ip),
                "port": port,
                "source_id": source["id"],
                "source_name": source.get("name", source["id"]),
                "source_metadata": result["metadata"],
            })

        result["count"] = len(result["records"])
        result["ok"] = True
        if not result["records"]:
            result["error"] = "no valid IPv4:port records parsed"
    except HTTPError as exc:
        result["http_status"] = exc.code
        result["retryable"] = exc.code in (408, 500, 502, 503, 504) and not (exc.headers and exc.headers.get("Retry-After"))
        result["error"] = f"HTTP {exc.code}: {exc.reason}"
        exc.close()
    except (URLError, TimeoutError, OSError, http.client.HTTPException, UnicodeError, ValueError) as exc:
        result["retryable"] = isinstance(exc, (URLError, TimeoutError, OSError, http.client.HTTPException))
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def cache_path(source):
    if ROOT.parent.name != 'runs':
        return None
    key = (source['id'] + source['url']).encode()
    return ROOT.parent.parent / 'source-cache' / (hashlib.sha256(key).hexdigest() + '.json')


def read_cache(source, max_age=CACHE_AGE_SECONDS):
    """Load only fresh, valid public IPv4:port rows, rebinding current metadata."""
    path = cache_path(source)
    if path is None: return [], None
    try:
        with path.open('rb') as f:
            stat = os.fstat(f.fileno())
            if stat.st_size > MAX_CACHE_BYTES or not 0 <= time.time() - stat.st_mtime <= max_age:
                return [], None
            raw = f.read(MAX_CACHE_BYTES + 1)
        if len(raw) > MAX_CACHE_BYTES: return [], None
        items = json.loads(raw)
        if not isinstance(items, list): return [], None
        records = []
        seen = set()
        meta = source_metadata(source)
        for row in items:
            if not isinstance(row, dict) or not isinstance(row.get('ip'), str): continue
            try:
                ip = ipaddress.IPv4Address(row['ip'])
                port = row.get('port', source.get('default_port', 443))
                if type(port) is int: pass
                elif isinstance(port, str) and re.fullmatch('[0-9]{1,5}', port): port=int(port)
                else: continue
            except ValueError:
                continue
            if not ip.is_global or ip.is_multicast or not 1 <= port <= 65535 or (ip,port) in seen: continue
            seen.add((ip,port))
            records.append(dict(ip=str(ip),port=port,source_id=source['id'],
                                source_name=source.get('name',source['id']),source_metadata=meta))
        at = datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat()
        return records, at if records else None
    except (OSError, ValueError, OverflowError, RecursionError):
        return [], None


def save_cache(source, records):
    path = cache_path(source)
    if path is None: return
    # The directory survives runs, the temporary filename is unique per writer.
    tmp = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=path.parent,
                                         prefix='.pending-', suffix='.tmp', delete=False) as f:
            tmp = Path(f.name)
            json.dump([{'ip': x['ip'], 'port': x.get('port',source.get('default_port',443))}
                       for x in records], f, separators=(',', ':'))
        tmp.replace(path)
    finally:
        if tmp is not None: tmp.unlink(missing_ok=True)


def fetch(source):
    item = dict(parse_source(source))
    attempts = 1
    if not item['ok'] and item.get('retryable', True):
        attempts = 2
        item = dict(parse_source(source))
    item['attempts'] = attempts
    identity = dict(source, id=item['id'], url=item['url'])
    if item['ok'] and item['count']:
        item['status'] = 'live'
        try:
            save_cache(identity, item['records'])
        except OSError as exc:
            # A full/read-only cache should never disqualify a valid live feed.
            item['cache_write_error'] = type(exc).__name__
    else:
        records, at = read_cache(identity)
        item['status'] = 'empty' if item['ok'] else 'error'
        if records:
            item.update(status='cached', records=records, cached_at=at)
    return item


def endpoint_set(records):
    return {(x['ip'], x['port']) for x in records}


def fetch_sources(sources):
    """Only known, recently proven subsets of an unchanged live TOP400 may stand by."""
    tiers = {TIER_URLS[s['url']]: s for s in sources
             if s['url'] in TIER_URLS and s.get('category')=='ipv4'}
    parent = tiers.get(400)
    targets = {s['id']: (n,s) for n,s in tiers.items()
               if parent and n != 400 and s.get('always_fetch') is not True}
    previous_parent = set()
    if targets:
        previous, _ = read_cache(parent, TIER_CONFIRM_SECONDS)
        previous_parent = endpoint_set(previous)
    # Cold/stale primary: there is nothing to prove against; do not wait on it.
    if len(previous_parent) != 400:
        targets.clear()

    skipped = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {s['id']: pool.submit(fetch, s) for s in sources if s['id'] not in targets}
        if targets:
            primary = futures[parent['id']].result()
            live = endpoint_set(primary['records']) if primary['ok'] and primary['count']==400 else set()
            stable = len(live)==400 and live==previous_parent
            for ident,(n,source) in targets.items():
                rows, at = read_cache(source, TIER_CONFIRM_SECONDS) if stable else ([], None)
                child = endpoint_set(rows)
                if len(child)==n and child <= live:
                    skipped.append(dict(id=ident,name=source.get('name',ident),url=source['url'],
                                        status='standby',covered_by=parent['id'],covered_count=n,
                                        cache_checked_at=at,reason='近期实测子集完全包含于本批实时且未变的 TOP400'))
                else:
                    futures[ident] = pool.submit(fetch, source)
        results = [future.result() for future in as_completed(futures.values())]
    return sorted(results,key=lambda x:x['id']), sorted(skipped,key=lambda x:x['id'])


def collectable(source):
    return source.get('enabled') is True and (
        source.get('category') == 'ipv4' or
        (source.get('category') == 'review' and source.get('approved_ipv4') is True))


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    registered_sources = config.get("sources", [])
    ids = [source.get("id") for source in registered_sources]
    if len(ids) != len(set(ids)):
        raise ValueError("sources.json contains duplicate source ids")

    sources = [source for source in registered_sources if collectable(source)]
    disabled_sources = [source for source in registered_sources if not collectable(source)]
    if not sources:
        raise RuntimeError("sources.json contains no enabled sources")

    started = time.time()
    results, standby = fetch_sources(sources)

    # Merge identical IP:port pairs while preserving all contributing feeds.
    merged = {}
    for source_result in results:
        for record in source_result["records"]:
            key = f'{record["ip"]}:{record["port"]}'
            if key not in merged:
                merged[key] = {
                    "ip": record["ip"],
                    "port": record["port"],
                    "sources": [],
                    "source_details": [],
                    "regions": [],
                    "isps": [],
                    "source_groups": [],
                }
            item = merged[key]
            source_id = record["source_id"]
            if source_id not in item["sources"]:
                item["sources"].append(source_id)

            detail = {
                "id": source_id,
                "name": record["source_name"],
                **record["source_metadata"],
            }
            if detail not in item["source_details"]:
                item["source_details"].append(detail)

            meta = record["source_metadata"]
            region = meta.get("region")
            if region and region not in ("ALL", "MIXED", "UNKNOWN") and region not in item["regions"]:
                item["regions"].append(region)
            isp = meta.get("isp")
            if isp and isp not in ("ALL", "MIXED", "UNKNOWN") and isp not in item["isps"]:
                item["isps"].append(isp)
            group = meta.get("group")
            if group and group not in item["source_groups"]:
                item["source_groups"].append(group)

    records = sorted(
        merged.values(),
        key=lambda item: (ipaddress.IPv4Address(item["ip"]), item["port"]),
    )
    for item in records:
        item["sources"].sort()
        item["regions"].sort()
        item["isps"].sort()
        item["source_groups"].sort()
        item["source_details"].sort(key=lambda detail: detail["id"])

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_OUT.write_text(
        "".join(
            f'{item["ip"]}:{item["port"]}#sources-{len(item["sources"])}'
            f'{"-regions-" + ",".join(item["regions"]) if item["regions"] else ""}\n'
            for item in records
        ),
        encoding="utf-8",
    )

    successful_sources = sum(1 for item in results if item["ok"] and item["count"] > 0)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stage": "collection_only_not_speed_ranked",
        "registered_source_count": len(registered_sources),
        "enabled_source_count": len(sources),
        "attempted_source_count": len(results),
        "standby_count": len(standby),
        "standby_sources": standby,
        "disabled_source_count": len(disabled_sources),
        "successful_sources": successful_sources,
        "cached_count": sum(bool(x.get('cached_at')) for x in results),
        "cache_dates": {x['id']:x['cached_at'] for x in results if x.get('cached_at')},
        "failed_or_empty_sources": [
            {
                "id": item["id"],
                "name": item["name"],
                "url": item["url"],
                "error": item["error"],
                "count": item["count"],
                "status": item["status"],
                "cached_at": item.get("cached_at"),
            }
            for item in results if not item["ok"] or not item["count"]
        ],
        "disabled_sources": [
            {
                "id": item["id"],
                "name": item.get("name", item["id"]),
                "url": item.get("url"),
                "group": item.get("group"),
                "note": item.get("note"),
            }
            for item in disabled_sources
        ],
        "unique_ip_port_count": len(records),
        "elapsed_seconds": round(time.time() - started, 2),
        "sources": [
            {
                "id": item["id"],
                "name": item["name"],
                "url": item["url"],
                "enabled": item["enabled"],
                **item["metadata"],
                "ok": item["ok"],
                "count": item["count"],
                "error": item["error"],
                "status": item["status"],
                "attempts": item["attempts"],
                "http_status": item.get("http_status"),
                "cached_at": item.get("cached_at"),
                "effective_count": len(item["records"]),
                **({"cache_write_error":item["cache_write_error"]} if "cache_write_error" in item else {}),
            }
            for item in results
        ],
        "records": records,
    }
    JSON_OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    attempt_summary = {k: payload[k] for k in ("generated_at", "enabled_source_count", "attempted_source_count",
                                                   "successful_sources", "cached_count", "standby_count", "standby_sources")}
    (OUT_DIR/"source-attempts.json").write_text(json.dumps(attempt_summary, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")

    print(
        f'Collected {len(records)} unique IPv4:port entries from '
        f'{successful_sources}/{len(results)} attempted sources live '
        f'({len(sources)} enabled; {len(standby)} standby; {payload["cached_count"]} cache; '
        f'{len(registered_sources)} registered; {len(disabled_sources)} disabled).'
    )
    print(f"Collection completed in {payload['elapsed_seconds']} seconds.")
    failed_or_empty = [item for item in results if not item["ok"] or not item["count"]]
    if failed_or_empty:
        print("Sources without fresh IPv4:port entries (cached fallback noted separately):")
        for item in failed_or_empty:
            detail = item["error"] or "no valid IPv4:port records parsed"
            if item.get("cached_at"):
                detail += f'; cache: {len(item["records"])} records at {item["cached_at"]}'
            print(f'  {item["id"]}: {detail}')
    if not records:
        print("No records collected; refusing to publish an empty list.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


