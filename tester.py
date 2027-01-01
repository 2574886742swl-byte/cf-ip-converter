#!/usr/bin/env python3
"""Mainland-network Cloudflare IP tester. Python 3.11+, standard library only."""
from __future__ import annotations

import argparse
import concurrent.futures
import ipaddress
import json
import math
import socket
import ssl
import statistics
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "tester-config.json"
DEFAULT_INPUT = ROOT / "data" / "collected-ips.json"
DEFAULT_OUT = ROOT / "data" / "speed-results.json"
DEFAULT_HOST = "speed.cloudflare.com"
DEFAULT_BYTES = 500_000
MAX_READ = 2_000_000

def load_candidates(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"找不到候选 IP 文件：{path}")
    if path.suffix.lower() == ".json":
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        rows = payload.get("records", []) if isinstance(payload, dict) else payload
    else:
        rows = []
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            value = line.strip().split("#", 1)[0].strip()
            if not value:
                continue
            host, sep, port = value.partition(":")
            rows.append({"ip": host, "port": int(port) if sep else 443})
    unique = {}
    for row in rows:
        try:
            ip = str(ipaddress.IPv4Address(str(row["ip"]).strip()))
            port = int(row.get("port", 443))
            if not 1 <= port <= 65535:
                continue
        except (KeyError, ValueError, TypeError):
            continue
        key = (ip, port)
        unique[key] = {"ip": ip, "port": port, "sources": row.get("sources", [])}
    return list(unique.values())

def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * p
    lo, hi = math.floor(index), math.ceil(index)
    return round(ordered[lo] * (hi - index) + ordered[hi] * (index - lo), 2) if lo != hi else round(ordered[lo], 2)

def one_probe(candidate: dict, host: str, size: int, timeout: float) -> dict:
    ip, port = candidate["ip"], candidate["port"]
    started = time.perf_counter()
    tcp_ms = tls_ms = None
    downloaded = 0
    status = None
    error = None
    try:
        t0 = time.perf_counter()
        raw = socket.create_connection((ip, port), timeout=timeout)
        tcp_ms = (time.perf_counter() - t0) * 1000
        context = ssl.create_default_context()
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        t1 = time.perf_counter()
        with raw:
            with context.wrap_socket(raw, server_hostname=host) as conn:
                tls_ms = (time.perf_counter() - t1) * 1000
                path = "/__down?" + urlencode({"bytes": size})
                request = (
                    f"GET {path} HTTP/1.1\r\nHost: {host}\r\n"
                    "User-Agent: cf-ip-converter-mainland-tester/1.0\r\n"
                    "Accept: */*\r\nConnection: close\r\n\r\n"
                )
                conn.settimeout(timeout)
                conn.sendall(request.encode("ascii"))
                chunks = bytearray()
                while len(chunks) < MAX_READ:
                    block = conn.recv(min(65536, MAX_READ - len(chunks)))
                    if not block:
                        break
                    chunks.extend(block)
                header, sep, body = bytes(chunks).partition(b"\r\n\r\n")
                if not sep:
                    raise ValueError("HTTP response header incomplete")
                first = header.split(b"\r\n", 1)[0].decode("latin1", "replace")
                try:
                    status = int(first.split()[1])
                except (IndexError, ValueError):
                    raise ValueError(f"invalid HTTP status: {first}")
                downloaded = len(body)
                if status != 200:
                    raise ValueError(f"HTTP {status}")
                if downloaded == 0:
                    raise ValueError("empty download body")
        elapsed = time.perf_counter() - started
        mbps = (downloaded * 8 / 1_000_000) / elapsed if elapsed > 0 else 0
        return {"ok": True, "tcp_ms": round(tcp_ms, 2), "tls_ms": round(tls_ms, 2),
                "latency_ms": round(tls_ms, 2), "download_bytes": downloaded,
                "elapsed_seconds": round(elapsed, 3), "download_mbps": round(mbps, 3),
                "http_status": status, "error": None}
    except Exception as exc:
        return {"ok": False, "tcp_ms": round(tcp_ms, 2) if tcp_ms is not None else None,
                "tls_ms": round(tls_ms, 2) if tls_ms is not None else None,
                "latency_ms": None, "download_bytes": downloaded,
                "elapsed_seconds": round(time.perf_counter() - started, 3),
                "download_mbps": 0, "http_status": status,
                "error": f"{type(exc).__name__}: {exc}"[:240]}

def score_results(rows: list[dict], rounds: int) -> None:
    for row in rows:
        probes = row["probes"]
        successes = [p for p in probes if p["ok"]]
        rate = len(successes) / rounds
        latencies = [p["latency_ms"] for p in successes if p["latency_ms"] is not None]
        speeds = [p["download_mbps"] for p in successes]
        median_latency = statistics.median(latencies) if latencies else None
        median_speed = statistics.median(speeds) if speeds else 0.0
        jitter = statistics.median([abs(x - median_latency) for x in latencies]) if latencies else None
        # Scores are bounded and comparable within this test batch.
        latency_score = max(0.0, 100.0 * (1.0 - median_latency / 1500.0)) if median_latency is not None else 0.0
        stability_score = max(0.0, 100.0 * (1.0 - jitter / 500.0)) if jitter is not None else 0.0
        speed_score = min(100.0, median_speed / 20.0 * 100.0) if successes else 0.0
        total = rate * 35 + latency_score * 0.25 + stability_score * 0.25 + speed_score * 0.15
        row.update({
            "success_rate": round(rate, 4),
            "median_latency_ms": round(median_latency, 2) if median_latency is not None else None,
            "latency_mad_ms": round(jitter, 2) if jitter is not None else None,
            "median_download_mbps": round(median_speed, 3),
            "score": round(total, 2),
            "successful_probes": len(successes),
            "total_probes": rounds,
        })
    rows.sort(key=lambda r: (r["score"], r["success_rate"], -(r["median_latency_ms"] or 999999)), reverse=True)
    for index, row in enumerate(rows, 1):
        row["rank"] = index

def main() -> int:
    parser = argparse.ArgumentParser(description="大陆网络 Cloudflare IPv4 多轮测速")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    config = json.loads(args.config.read_text(encoding="utf-8-sig")) if args.config.exists() else {}
    input_path = args.input or ROOT / config.get("input_file", str(DEFAULT_INPUT.relative_to(ROOT)))
    output_path = args.output or ROOT / config.get("output_file", str(DEFAULT_OUT.relative_to(ROOT)))
    rounds = max(1, min(10, int(config.get("rounds", 3))))
    workers = max(1, min(100, int(config.get("workers", 30))))
    timeout = max(2.0, min(30.0, float(config.get("timeout_seconds", 6))))
    host = str(config.get("tls_host", DEFAULT_HOST))
    size = max(100_000, min(1_500_000, int(config.get("download_bytes", DEFAULT_BYTES))))
    candidates = load_candidates(input_path)
    if not candidates:
        raise RuntimeError("候选列表为空；请先运行采集流程或检查输入文件。")
    print(f"候选 IP：{len(candidates)}；轮数：{rounds}；并发：{workers}；目标：{host}")
    rows = [{"ip": c["ip"], "port": c["port"], "sources": c["sources"], "probes": []} for c in candidates]
    for round_no in range(1, rounds + 1):
        print(f"\n第 {round_no}/{rounds} 轮...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            futures = {pool.submit(one_probe, c, host, size, timeout): i for i, c in enumerate(candidates)}
            done = 0
            for future in concurrent.futures.as_completed(futures):
                rows[futures[future]]["probes"].append(future.result())
                done += 1
                if done % 25 == 0 or done == len(candidates):
                    print(f"  已完成 {done}/{len(candidates)}")
    score_results(rows, rounds)
    successful = sum(1 for r in rows if r["success_rate"] > 0)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "measurement_location": "user_local_mainland_network",
        "tls_host": host,
        "download_bytes_requested": size,
        "rounds": rounds,
        "candidate_count": len(rows),
        "candidates_with_success": successful,
        "score_weights": {"success_rate": 0.35, "latency": 0.25, "stability": 0.25, "download_speed": 0.15},
        "note": "Results reflect only this device and its current ISP/network route; not a universal mainland ranking.",
        "results": rows,
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    top = [r for r in rows if r["success_rate"] > 0][:10]
    top_path = output_path.with_name("top10.txt")
    top_path.write_text("".join(f'{r["ip"]}:{r["port"]}#score-{r["score"]}\n' for r in top), encoding="utf-8")
    print(f"\n完成：{successful}/{len(rows)} 个 IP 至少成功一次")
    print(f"结果：{output_path}\n前十：{top_path}")
    print("注意：这是当前电脑/运营商/网络线路的实测结果。")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        raise SystemExit(1)
