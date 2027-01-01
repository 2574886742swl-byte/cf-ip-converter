#!/usr/bin/env python3
"""Collect public Cloudflare IPv4 candidate lists from sources.json.

This is an aggregation stage, not a speed test. GitHub-hosted runs must not
be treated as representative of mainland-China latency or throughput.
"""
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
TIMEOUT_SECONDS = 20
MAX_RESPONSE_BYTES = 8 * 1024 * 1024
WORKERS = 8

# A line must begin with an IPv4 address. Optional :port and trailing
# provider annotations such as #US or #JP are accepted.
LINE_RE = re.compile(
    r"^\s*(?P<ip>(?:\d{1,3}\.){3}\d{1,3})"
    r"(?::(?P<port>\d{1,5}))?"
    r"(?:\s*(?:#.*)?|[\s,;].*)?$"
)

def parse_source(source: dict) -> dict:
    result = {
        "id": source["id"],
        "name": source.get("name", source["id"]),
        "ok": False,
        "count": 0,
        "error": None,
        "records": [],
    }
    try:
        request = Request(
            source["url"],
            headers={"User-Agent": "cf-ip-converter/1.0 (+public-list-collector)"},
        )
        with urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
        if len(body) > MAX_RESPONSE_BYTES:
            raise ValueError(f"response exceeds {MAX_RESPONSE_BYTES} bytes")
        content = body.decode("utf-8-sig", errors="replace")
        seen = set()
        default_port = int(source.get("default_port", 443))
        for line in content.splitlines():
            match = LINE_RE.match(line)
            if not match:
                continue
            ip_text = match.group("ip")
            try:
                ip = ipaddress.IPv4Address(ip_text)
                port = int(match.group("port") or default_port)
            except ValueError:
                continue
            if not 1 <= port <= 65535:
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
            })
        result["count"] = len(result["records"])
        result["ok"] = True
        if not result["records"]:
            result["error"] = "no valid IPv4:port records parsed"
    except (HTTPError, URLError, TimeoutError, OSError, UnicodeError, ValueError) as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result

def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    sources = [s for s in config.get("sources", []) if s.get("enabled", True)]
    if not sources:
        raise RuntimeError("sources.json contains no enabled sources")

    started = time.time()
    results = []
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        futures = {pool.submit(parse_source, s): s for s in sources}
        for future in as_completed(futures):
            results.append(future.result())
    results.sort(key=lambda x: x["id"])

    # Merge identical IP:port pairs while retaining every contributing source.
    merged = {}
    for source_result in results:
        for record in source_result["records"]:
            key = f'{record["ip"]}:{record["port"]}'
            if key not in merged:
                merged[key] = {
                    "ip": record["ip"],
                    "port": record["port"],
                    "sources": [],
                }
            if record["source_id"] not in merged[key]["sources"]:
                merged[key]["sources"].append(record["source_id"])

    records = sorted(
        merged.values(),
        key=lambda item: (ipaddress.IPv4Address(item["ip"]), item["port"]),
    )
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_OUT.write_text(
        "".join(f'{r["ip"]}:{r["port"]}#sources-{len(r["sources"])}\n' for r in records),
        encoding="utf-8",
    )
    summary = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "stage": "collection_only_not_speed_ranked",
        "source_count": len(sources),
        "successful_sources": sum(1 for r in results if r["ok"]),
        "failed_or_empty_sources": [
            {"id": r["id"], "name": r["name"], "error": r["error"]}
            for r in results if not r["ok"] or not r["count"]
        ],
        "unique_ip_port_count": len(records),
        "elapsed_seconds": round(time.time() - started, 2),
        "sources": [
            {k: r[k] for k in ("id", "name", "ok", "count", "error")}
            for r in results
        ],
        "records": records,
    }
    JSON_OUT.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f'Collected {len(records)} unique IPv4:port entries from '
        f'{summary["successful_sources"]}/{len(sources)} sources.'
    )
    if not records:
        print("No records collected; refusing to publish an empty list.", file=sys.stderr)
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
