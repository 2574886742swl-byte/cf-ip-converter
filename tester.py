#!/usr/bin/env python3
"""Three-stage Cloudflare IPv4 tester for the user's local network.

Stage 1: TCP + TLS reachability for every candidate (no download payload).
Stage 2: one small download for the fastest reachable candidates.
Stage 3: repeated larger downloads for a small finalist set.
Download throughput timing starts after the HTTP response headers are received,
so TCP/TLS setup time is not folded into the download Mbps value.
"""
from __future__ import annotations

import concurrent.futures
import http.client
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


def load_candidates(path: Path) -> list[dict]:
    if not path.exists():
        raise FileNotFoundError(f"Candidate IP file not found: {path}")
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

    unique: dict[tuple[str, int], dict] = {}
    for row in rows:
        try:
            ip = str(ipaddress.IPv4Address(str(row["ip"]).strip()))
            port = int(row.get("port", 443))
            if not 1 <= port <= 65535:
                continue
        except (KeyError, ValueError, TypeError):
            continue
        key = (ip, port)
        if key not in unique:
            unique[key] = {
                "ip": ip,
                "port": port,
                "sources": list(row.get("sources", [])),
                "source_details": list(row.get("source_details", [])),
                "regions": list(row.get("regions", [])),
                "isps": list(row.get("isps", [])),
                "source_groups": list(row.get("source_groups", [])),
            }
        else:
            for field in ("sources", "source_details", "regions", "isps", "source_groups"):
                current = unique[key].get(field, [])
                for value in row.get(field, []):
                    if value not in current:
                        current.append(value)
                unique[key][field] = current
    return list(unique.values())


def open_tls(candidate: dict, host: str, timeout: float):
    """Return TLS socket, TCP milliseconds, and TLS milliseconds."""
    raw = None
    try:
        t0 = time.perf_counter()
        raw = socket.create_connection((candidate["ip"], candidate["port"]), timeout=timeout)
        tcp_ms = (time.perf_counter() - t0) * 1000
        context = ssl.create_default_context()
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        t1 = time.perf_counter()
        conn = context.wrap_socket(raw, server_hostname=host)
        tls_ms = (time.perf_counter() - t1) * 1000
        conn.settimeout(timeout)
        return conn, round(tcp_ms, 2), round(tls_ms, 2)
    except Exception:
        if raw is not None:
            try:
                raw.close()
            except OSError:
                pass
        raise


def probe_tls(candidate: dict, host: str, timeout: float) -> dict:
    conn = None
    started = time.perf_counter()
    tcp_ms = tls_ms = None
    try:
        conn, tcp_ms, tls_ms = open_tls(candidate, host, timeout)
        return {"ok": True, "tcp_ms": tcp_ms, "tls_ms": tls_ms, "error": None}
    except Exception as exc:
        return {
            "ok": False,
            "tcp_ms": tcp_ms,
            "tls_ms": tls_ms,
            "elapsed_seconds": round(time.perf_counter() - started, 3),
            "error": f"{type(exc).__name__}: {exc}"[:240],
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass


def classify_download_error(exc: Exception, http_status: int | None) -> str:
    if http_status is not None:
        return "http_error"
    if isinstance(exc, (socket.timeout, TimeoutError)):
        return "timeout"
    if isinstance(exc, ssl.SSLError):
        return "tls_error"
    if isinstance(exc, (ConnectionError, OSError)):
        return "network_error"
    if isinstance(exc, ValueError) and "incomplete download body" in str(exc):
        return "incomplete_body"
    return "protocol_or_other_error"


def probe_download(candidate: dict, host: str, size: int, timeout: float) -> dict:
    """Download exact bytes and time only the HTTP response-body transfer."""
    conn = None
    tcp_ms = tls_ms = None
    status = None
    try:
        conn, tcp_ms, tls_ms = open_tls(candidate, host, timeout)
        path = "/__down?" + urlencode({"bytes": size})
        request = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}\r\n"
            "User-Agent: cf-ip-converter-local-tester/2.0\r\n"
            "Accept: */*\r\n"
            "Accept-Encoding: identity\r\n"
            "Connection: close\r\n\r\n"
        )
        conn.sendall(request.encode("ascii"))
        response = http.client.HTTPResponse(conn)
        response.begin()
        status = response.status
        if status != 200:
            raise ValueError(f"HTTP {status}")

        download_started = time.perf_counter()
        body = response.read(size + 1)
        download_seconds = max(time.perf_counter() - download_started, 1e-6)
        downloaded = len(body)
        if downloaded != size:
            raise ValueError(f"incomplete download body ({downloaded}/{size} bytes)")
        mbps = (downloaded * 8 / 1_000_000) / download_seconds
        return {
            "ok": True,
            "tcp_ms": tcp_ms,
            "tls_ms": tls_ms,
            "download_bytes": downloaded,
            "download_seconds": round(download_seconds, 4),
            "download_mbps": round(mbps, 3),
            "http_status": status,
            "failure_category": None,
            "error": None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "tcp_ms": tcp_ms,
            "tls_ms": tls_ms,
            "download_bytes": 0,
            "download_seconds": None,
            "download_mbps": 0.0,
            "http_status": status,
            "failure_category": classify_download_error(exc, status),
            "error": f"{type(exc).__name__}: {exc}"[:240],
        }
    finally:
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass


def run_parallel(items: list[dict], workers: int, fn, progress_label: str, progress_step: int = 50) -> list[dict]:
    if not items:
        return []
    results: list[dict | None] = [None] * len(items)
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(fn, item): index for index, item in enumerate(items)}
        done = 0
        for future in concurrent.futures.as_completed(futures):
            index = futures[future]
            try:
                results[index] = future.result()
            except Exception as exc:
                results[index] = {"ok": False, "error": f"WorkerError: {exc}"[:240]}
            done += 1
            if done % progress_step == 0 or done == len(items):
                print(f"  {progress_label}: {done}/{len(items)}")
    return [
        item if item is not None else {"ok": False, "error": "missing worker result"}
        for item in results
    ]


def score_finalists(rows: list[dict], rounds: int, weights: dict) -> None:
    for row in rows:
        probes = row["stage3"]
        successes = [p for p in probes if p.get("ok")]
        speeds = [float(p["download_mbps"]) for p in successes]
        tls_values = [float(p["tls_ms"]) for p in successes if p.get("tls_ms") is not None]
        median_speed = statistics.median(speeds) if speeds else 0.0
        median_tls = statistics.median(tls_values) if tls_values else None
        speed_mad = statistics.median([abs(v - median_speed) for v in speeds]) if speeds else None
        relative_mad = speed_mad / median_speed if speed_mad is not None and median_speed > 0 else 1.0
        success_rate = len(successes) / rounds if rounds else 0.0
        latency_score = max(0.0, 100.0 * (1.0 - median_tls / 500.0)) if median_tls is not None else 0.0
        # Consistency measures variation only. Usable stability also accounts
        # for repeat success and avoids rewarding consistently unusable speeds.
        consistency_score = max(0.0, 100.0 * (1.0 - min(1.0, relative_mad))) if speeds else 0.0
        speed_adequacy = min(1.0, median_speed / 2.0) if speeds else 0.0
        usable_stability_score = consistency_score * success_rate * speed_adequacy
        speed_score = min(100.0, median_speed / 20.0 * 100.0) if speeds else 0.0
        total = (
            success_rate * 100.0 * weights["success_rate"]
            + latency_score * weights["latency"]
            + usable_stability_score * weights["stability"]
            + speed_score * weights["download_speed"]
        )
        row.update({
            "success_rate": round(success_rate, 4),
            "median_tls_ms": round(median_tls, 2) if median_tls is not None else None,
            "median_download_mbps": round(median_speed, 3),
            "download_speed_mad_mbps": round(speed_mad, 3) if speed_mad is not None else None,
            "score": round(total, 2),
            "successful_probes": len(successes),
            "total_probes": rounds,
            "stage3_speed_score": round(speed_score, 2),
            "stage3_latency_score": round(latency_score, 2),
            "stage3_stability_score": round(consistency_score, 2),
            "usable_stability_score": round(usable_stability_score, 2),
            "speed_adequacy_factor": round(speed_adequacy, 3),
        })
    rows.sort(
        key=lambda r: (r["score"], r["success_rate"], r["median_download_mbps"]),
        reverse=True,
    )
    for index, row in enumerate(rows, 1):
        row["rank"] = index


def write_rank_file(path: Path, rows: list[dict], field: str, suffix: str) -> None:
    path.write_text(
        "".join(f'{row["ip"]}:{row["port"]}#{suffix}-{row[field]}\n' for row in rows),
        encoding="utf-8",
    )


def select_diverse_candidates(rows: list[dict], limit: int) -> list[dict]:
    """Choose the fastest reachable candidate from each feed first, then round-robin.

    This avoids letting a few very large feeds monopolize the small-download
    stage. Remaining slots are filled by the fastest unselected endpoints.
    """
    ordered = sorted(
        rows,
        key=lambda row: row["stage1"].get("tls_ms", float("inf")),
    )
    pools: dict[str, list[dict]] = {}
    for row in ordered:
        for source_id in row.get("sources", []):
            pools.setdefault(source_id, []).append(row)

    selected: list[dict] = []
    selected_keys: set[tuple[str, int]] = set()
    cursors = {source_id: 0 for source_id in sorted(pools)}
    source_ids = sorted(pools)

    while len(selected) < limit:
        added_this_round = False
        for source_id in source_ids:
            pool = pools[source_id]
            cursor = cursors[source_id]
            while cursor < len(pool):
                row = pool[cursor]
                cursor += 1
                key = (row["ip"], row["port"])
                if key not in selected_keys:
                    selected.append(row)
                    selected_keys.add(key)
                    added_this_round = True
                    break
            cursors[source_id] = cursor
            if len(selected) >= limit:
                break
        if not added_this_round:
            break

    if len(selected) < limit:
        for row in ordered:
            key = (row["ip"], row["port"])
            if key not in selected_keys:
                selected.append(row)
                selected_keys.add(key)
                if len(selected) >= limit:
                    break
    return selected[:limit]


def select_diverse_finalists(
    rows: list[dict],
    limit: int,
    score_fn,
) -> list[dict]:
    """Select strong candidates first, then add qualified regional/source diversity.

    Diversity labels are hints, not quality measurements. A labelled candidate
    must reach 55% of the best preliminary score before receiving a reserved slot.
    Remaining slots are filled strictly by preliminary performance.
    """
    ordered = sorted(rows, key=score_fn, reverse=True)
    if not ordered or limit <= 0:
        return []
    quality_floor = score_fn(ordered[0]) * 0.55
    selected: list[dict] = []
    selected_keys: set[tuple[str, int]] = set()

    def add_best(predicate) -> None:
        for row in ordered:
            key = (row["ip"], row["port"])
            if key not in selected_keys and score_fn(row) >= quality_floor and predicate(row):
                selected.append(row)
                selected_keys.add(key)
                return

    # Region coverage first, so country/region lists are not crowded out by
    # the largest global feeds during the expensive multi-round stage.
    for region in ("HK", "SG", "JP", "KR", "US", "DE", "TW", "ASIA"):
        add_best(lambda row, tag=region: tag in row.get("regions", []))
        if len(selected) >= limit:
            return selected[:limit]

    # Then retain at least one strong representative of each source class.
    for group in ("core", "regional", "carrier", "aggregated", "supplemental", "residential"):
        add_best(lambda row, tag=group: tag in row.get("source_groups", []))
        if len(selected) >= limit:
            return selected[:limit]

    for row in ordered:
        key = (row["ip"], row["port"])
        if key not in selected_keys:
            selected.append(row)
            selected_keys.add(key)
            if len(selected) >= limit:
                break
    return selected[:limit]


def main() -> int:
    config = json.loads(DEFAULT_CONFIG.read_text(encoding="utf-8-sig")) if DEFAULT_CONFIG.exists() else {}
    input_path = ROOT / config.get("input_file", str(DEFAULT_INPUT.relative_to(ROOT)))
    output_path = ROOT / config.get("output_file", str(DEFAULT_OUT.relative_to(ROOT)))
    host = str(config.get("tls_host", DEFAULT_HOST))

    stage1_workers = max(1, min(100, int(config.get("stage1_workers", 60))))
    stage1_timeout = max(1.5, min(15.0, float(config.get("stage1_timeout_seconds", 3.5))))
    stage2_count = max(10, min(300, int(config.get("stage2_candidates", 120))))
    stage2_workers = max(1, min(50, int(config.get("stage2_workers", 16))))
    stage2_timeout = max(2.0, min(20.0, float(config.get("stage2_timeout_seconds", 6))))
    stage2_bytes = max(32_000, min(512_000, int(config.get("stage2_download_bytes", 128_000))))
    stage3_count = max(5, min(100, int(config.get("stage3_candidates", 40))))
    stage3_rounds = max(2, min(5, int(config.get("stage3_rounds", 3))))
    stage3_workers = max(1, min(30, int(config.get("stage3_workers", 8))))
    stage3_timeout = max(3.0, min(30.0, float(config.get("stage3_timeout_seconds", 8))))
    stage3_bytes = max(128_000, min(1_500_000, int(config.get("stage3_download_bytes", 512_000))))
    weights = config.get("score_weights", {
        "success_rate": 0.30, "latency": 0.20, "stability": 0.15, "download_speed": 0.35
    })
    required_weights = {"success_rate", "latency", "stability", "download_speed"}
    if set(weights) != required_weights or not math.isclose(
        sum(float(v) for v in weights.values()), 1.0, rel_tol=0, abs_tol=1e-6
    ):
        raise ValueError("score_weights must contain the four score keys and sum to 1.0")

    candidates = load_candidates(input_path)
    if not candidates:
        raise RuntimeError("Candidate list is empty. Run the collector first.")

    rows = [
        {
            "ip": c["ip"],
            "port": c["port"],
            "sources": c.get("sources", []),
            "source_details": c.get("source_details", []),
            "regions": c.get("regions", []),
            "isps": c.get("isps", []),
            "source_groups": c.get("source_groups", []),
            "stage1": None,
            "stage2": None,
            "stage3": [],
        }
        for c in candidates
    ]
    print(f"Candidates: {len(rows)} | Target: {host}")

    print("\nStage 1/3: TCP + TLS reachability (no download payload)...")
    stage1_results = run_parallel(
        candidates,
        stage1_workers,
        lambda c: probe_tls(c, host, stage1_timeout),
        "TLS checks completed",
        50,
    )
    for row, result in zip(rows, stage1_results):
        row["stage1"] = result

    reachable = [row for row in rows if row["stage1"].get("ok")]
    reachable.sort(key=lambda r: r["stage1"].get("tls_ms", float("inf")))
    stage2_rows = select_diverse_candidates(reachable, stage2_count)
    print(
        f"\nStage 1 result: {len(reachable)}/{len(rows)} reachable; "
        f"Stage 2 candidates: {len(stage2_rows)}"
    )

    print(f"\nStage 2/3: {stage2_bytes:,}-byte download screening...")
    stage2_results = run_parallel(
        stage2_rows,
        stage2_workers,
        lambda row: probe_download(row, host, stage2_bytes, stage2_timeout),
        "Download screens completed",
        25,
    )
    for row, result in zip(stage2_rows, stage2_results):
        row["stage2"] = result

    stage2_pass = [row for row in stage2_rows if row["stage2"].get("ok")]

    def preliminary_score(row: dict) -> float:
        speed = float(row["stage2"].get("download_mbps", 0.0))
        tls = float(row["stage2"].get("tls_ms") or row["stage1"].get("tls_ms") or 9999)
        speed_score = min(100.0, speed / 20.0 * 100.0)
        latency_score = max(0.0, 100.0 * (1.0 - tls / 500.0))
        return speed_score * 0.75 + latency_score * 0.25

    finalists = select_diverse_finalists(stage2_pass, stage3_count, preliminary_score)
    print(
        f"\nStage 2 result: {len(stage2_pass)} successful; "
        f"Stage 3 finalists: {len(finalists)}"
    )

    print(
        f"\nStage 3/3: {stage3_rounds} rounds x "
        f"{stage3_bytes:,} bytes for finalists..."
    )
    for round_no in range(1, stage3_rounds + 1):
        print(f"  Finalist round {round_no}/{stage3_rounds}...")
        results = run_parallel(
            finalists,
            stage3_workers,
            lambda row: probe_download(row, host, stage3_bytes, stage3_timeout),
            "Finalist tests completed",
            10,
        )
        for row, result in zip(finalists, results):
            row["stage3"].append(result)

    score_finalists(finalists, stage3_rounds, weights)
    overall = [row for row in finalists if row["successful_probes"] > 0]
    overall.sort(key=lambda row: row["rank"])
    by_speed = sorted(overall, key=lambda row: row["median_download_mbps"], reverse=True)
    by_stability = sorted(
        overall,
        key=lambda row: (
            row["usable_stability_score"],
            row["success_rate"],
            row["stage3_stability_score"],
            -(row["median_tls_ms"] or 999999),
        ),
        reverse=True,
    )

    # Region tags originate from feed labels. They are useful for exploration,
    # but are not independently verified geolocation data.
    region_tags = ("HK", "SG", "JP", "KR", "US", "DE", "TW", "ASIA")
    regional_rankings = {
        region: sorted(
            [row for row in overall if region in row.get("regions", [])],
            key=lambda row: row["score"],
            reverse=True,
        )[:10]
        for region in region_tags
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "measurement_scope": "This device and its current ISP/network route only.",
        "tls_host": host,
        "candidate_count": len(rows),
        "stage1_reachable": len(reachable),
        "stage2_tested": len(stage2_rows),
        "stage2_successful": len(stage2_pass),
        "stage3_finalists": len(finalists),
        "stage3_rounds": stage3_rounds,
        "stage2_download_bytes": stage2_bytes,
        "stage3_download_bytes": stage3_bytes,
        "estimated_payload_bytes_max": (
            stage2_count * stage2_bytes
            + stage3_count * stage3_rounds * stage3_bytes
        ),
        "score_weights": weights,
        "source_tag_note": (
            "regions and isps are labels supplied by upstream source feeds; "
            "they are provenance hints, not independently verified IP geolocation "
            "or a substitute for testing on the corresponding carrier."
        ),
        "regional_rankings": regional_rankings,
        "download_timing_note": (
            "Download Mbps is measured only while reading the HTTP response body, "
            "after TCP/TLS setup and HTTP headers; handshake time is excluded."
        ),
        "results": rows,
        "finalists": overall,
        "top_speed": by_speed[:10],
        "top_stable": by_stability[:10],
        "stability_metric_note": (
            "stage3_stability_score is speed consistency only (lower variation is better); "
            "usable_stability_score additionally factors repeat success and speed adequacy "
            "(reaches full speed adequacy at 2 Mbps). The top-stable file uses usable stability."
        ),
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    top_path = output_path.with_name("top10.txt")
    speed_path = output_path.with_name("top-speed.txt")
    stable_path = output_path.with_name("top-stable.txt")
    subscription_path = output_path.with_name("subscription.txt")

    write_rank_file(top_path, overall[:10], "score", "score")
    write_rank_file(speed_path, by_speed[:10], "median_download_mbps", "mbps")
    write_rank_file(stable_path, by_stability[:10], "usable_stability_score", "usable-stability")
    for region, region_rows in regional_rankings.items():
        if region_rows:
            write_rank_file(
                output_path.with_name(f"top-region-{region.lower()}.txt"),
                region_rows,
                "score",
                "score",
            )
    subscription_path.write_text(
        "".join(
            f'{row["ip"]}:{row["port"]}#CF-best-{index:02d}\n'
            for index, row in enumerate(overall[:20], 1)
        ),
        encoding="utf-8",
    )

    print("\nTesting complete.")
    print(f"Stage 1 reachable: {len(reachable)}/{len(rows)}")
    print(f"Stage 2 successful: {len(stage2_pass)}/{len(stage2_rows)}")
    print(f"Finalists with Stage 3 success: {len(overall)}/{len(finalists)}")
    print(f"Overall ranking: {top_path}")
    print(f"Speed ranking: {speed_path}")
    print(f"Stability ranking: {stable_path}")
    print(f"IP:port list: {subscription_path}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        raise SystemExit(1)
