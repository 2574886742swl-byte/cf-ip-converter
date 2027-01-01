#!/usr/bin/env python3
"""Collect public Cloudflare IPv4 candidates and retain source provenance."""
from __future__ import annotations

import ipaddress
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
CONFIG = ROOT / "sources.json"
OUT_DIR = ROOT / "data"
TEXT_OUT = OUT_DIR / "collected-ips.txt"
JSON_OUT = OUT_DIR / "collected-ips.json"

TIMEOUT_SECONDS = 12
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
WORKERS = 16

LINE_RE = re.compile(
    r"^\s*(?P<ip>(?:\d{1,3}\.){3}\d{1,3})"
    r"(?::(?P<port>\d{1,5}))?"
    r"(?:\s*(?:#.*)?|[\s,;].*)?$"
)

META_FIELDS = ("group", "region", "isp", "refresh", "note")


def source_metadata(source: dict) -> dict:
    return {key: source.get(key) for key in META_FIELDS if source.get(key) is not None}


import os,hashlib
from urllib.request import build_opener, ProxyHandler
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
    }
    try:
        request = Request(
            source["url"],
            headers={"User-Agent": "cf-ip-converter/2.0 (+public-list-collector)"},
        )
        client=build_opener(ProxyHandler({'http':PROXY,'https':PROXY} if PROXY else {}))
        with client.open(request, timeout=TIMEOUT_SECONDS) as response:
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
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError, ValueError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def fetch(source):
    item=parse_source(source)
    if not item['ok']:
        item=parse_source(source)
    cache=ROOT.parent.parent/'source-cache'
    if ROOT.parent.name!='runs': return item
    cache.mkdir(exist_ok=True)
    path=cache/(hashlib.sha256((item['id']+item['url']).encode()).hexdigest()+'.json')
    if item['count']:
        tmp=path.with_suffix('.tmp')
        tmp.write_text(json.dumps(item['records']),encoding='utf8')
        tmp.replace(path)
    elif path.is_file() and 0<=time.time()-path.stat().st_mtime<=86400:
        try:
            item['records']=json.loads(path.read_text(encoding='utf8'))
            item['cached_at']=datetime.fromtimestamp(path.stat().st_mtime,timezone.utc).isoformat()
        except (OSError,ValueError): pass
    return item

def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    registered_sources = config.get("sources", [])
    ids = [source.get("id") for source in registered_sources]
    if len(ids) != len(set(ids)):
        raise ValueError("sources.json contains duplicate source ids")

    sources = [source for source in registered_sources if source.get("enabled", True)]
    disabled_sources = [source for source in registered_sources if not source.get("enabled", True)]
    if not sources:
        raise RuntimeError("sources.json contains no enabled sources")

    started = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(fetch, source): source for source in sources}
        for future in as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda item: item["id"])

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
        "disabled_source_count": len(disabled_sources),
        "successful_sources": successful_sources,
        "cached_count": sum('cached_at' in x for x in results),
        "cache_dates": {x['id']:x['cached_at'] for x in results if 'cached_at' in x},
        "failed_or_empty_sources": [
            {
                "id": item["id"],
                "name": item["name"],
                "url": item["url"],
                "error": item["error"],
                "count": item["count"],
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
            }
            for item in results
        ],
        "records": records,
    }
    JSON_OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f'Collected {len(records)} unique IPv4:port entries from '
        f'{successful_sources}/{len(sources)} enabled sources '
        f'({len(registered_sources)} registered; {len(disabled_sources)} disabled).'
    )
    print(f"Collection completed in {payload['elapsed_seconds']} seconds.")
    failed_or_empty = [item for item in results if not item["ok"] or not item["count"]]
    if failed_or_empty:
        print("Sources with errors or no usable IPv4:port entries:")
        for item in failed_or_empty:
            detail = item["error"] or "no valid IPv4:port records parsed"
            print(f'  {item["id"]}: {detail}')
    if not records:
        print("No records collected; refusing to publish an empty list.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

