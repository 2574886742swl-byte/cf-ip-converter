"""Read-only view of RouteRank's on-disk audit; never collects or tests endpoints."""
import csv
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

_RUN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\Z")
_ID = re.compile(r"[a-zA-Z0-9_.-]{1,85}\Z")
_METRICS = ("candidates", "unique", "quick_tested", "quick_pass", "retested", "qualified")
_REQUIRED = {"run", "url", "source_id", "real_count", "cached", "error", *_METRICS}
_LIMIT = 64 * 1024 * 1024
_STATES = ("live", "cache", "failed", "standby", "reused", "unobserved")
_CATEGORIES = {"ipv4":"普通 IPv4", "domain":"域名", "warp":"WARP", "ipv6":"IPv6",
               "endpoint":"入口地址", "residential":"住宅来源", "random":"随机", "review":"待审"}


def _small_json(path, default):
    try:
        if path.stat().st_size > 4 * 1024 * 1024:
            return default
        with path.open(encoding="utf-8-sig") as f:
            return json.load(f)
    except (OSError, ValueError, RecursionError):
        return default


def _title(value):
    # Friendly names only. Discovery sometimes puts the complete URL in "name".
    if not isinstance(value, str) or not value or len(value) > 85 or not value.isprintable():
        return ""
    return "" if re.search(r"[:/=?@#&<>\\]", value) else value


def _label_map(root):
    registry = _small_json(root / "sources.json", {})
    labels = {}
    if isinstance(registry, dict) and isinstance(registry.get("sources"), list):
        for entry in registry["sources"]:
            if isinstance(entry, dict) and isinstance(entry.get("url"), str):
                labels[entry["url"]] = _title(entry.get("name"))
    # Only shorten URLs in the shipped review list, never print unknown URLs,
    # credentials, fragments, or query strings. Use IDs for private sources.
    manifest = _small_json(root / "source-catalog-reviewed.json", [])
    for entry in manifest if isinstance(manifest, list) else ():
        if not isinstance(entry, dict):
            continue
        url = entry.get("url")
        if not isinstance(url, str) or labels.get(url):
            continue
        try:
            parts = urlsplit(url)
            host = _title(parts.hostname)
            leaf = _title(parts.path.rstrip("/").rsplit("/", 1)[-1])
            if host and leaf and not (parts.username or parts.password or parts.query or parts.fragment):
                labels[url] = host + " · " + leaf
        except ValueError:
            pass
    return labels


def _issue(text):
    # Error strings can contain private URLs. Return a fixed short explanation.
    v = str(text or "").lower()
    code = re.search(r"\bhttp(?:error| error| status)?\s*[: ]?\s*([45]\d\d)\b", v)
    if code:
        return "HTTP " + code.group(1)
    if "timeout" in v or "timed out" in v:
        return "请求超时"
    if "ssl" in v or "tls" in v or "certificate" in v:
        return "TLS 连接失败"
    if not v or "no valid" in v or "no usable" in v or "empty" in v:
        return "没有可用记录"
    return "采集失败"


def _standby_note(source):
    parent = source.get("covered_by")
    count = str(source.get("covered_count", ""))
    if isinstance(parent, str) and _ID.fullmatch(parent) and re.fullmatch(r"[1-9][0-9]{0,5}", count):
        return f"{count} 条已被 {parent} 覆盖"
    return "本批未发请求"


def _number(row, key):
    value = row.get(key)
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,12}", value.strip()):
        raise ValueError("invalid count")
    return int(value)


def _entry(row, labels):
    raw_id = row.get("source_id", "")
    ident = raw_id if isinstance(raw_id, str) and _ID.fullmatch(raw_id) else ""
    return dict(id=ident, name=labels.get(row["url"]) or ident or "自定义来源",
                category=_CATEGORIES.get(row.get("category"), "未分类"),
                status="unobserved", issue="", attempts=0, live_runs=0, cache_runs=0,
                standby_runs=0, reused_runs=0, daily_observed_runs=0, daily_included=0,
                last_seen="", last_retested="", last_sample="", latest_retested=None,
                latest_qualified=None, latest_candidates=None, **dict.fromkeys(_METRICS, 0))


def _observations(root, report_time, latest):
    newer = False
    # Directory/mtime checks only, not the (potentially large) candidate payloads.
    runs = root / "runs"
    if not runs.is_dir():
        return False
    for folder in runs.iterdir():
        if not _RUN.fullmatch(folder.name) or not (folder / "data" / "collected-ips.json").is_file():
            continue
        if folder.name > latest:
            return True
        if folder.name == latest:
            for filename in ("data/collected-ips.json", "data/source-attempts.json",
                             "quick.jsonl", "selected.json", "outcomes.json", "results/all-ranked.txt"):
                path = folder / filename
                if path.is_file() and path.stat().st_mtime_ns > report_time:
                    newer = True
    archive = root / "BestCF-IP.zip"
    return newer or (archive.is_file() and archive.stat().st_mtime_ns > report_time)


def quality(root):
    """Summarize one CSV snapshot. The UI never receives raw URLs / exceptions."""
    root = Path(root)
    report = root / "source-audit-runs.csv"
    data = dict(status="missing", generated="", latest="", stale=False, skipped=0,
                batches=0, rows=[], counts=dict.fromkeys(_STATES, 0))
    try:
        stat = report.stat()
    except FileNotFoundError:
        return data
    except OSError:
        data["status"] = "invalid"
        return data
    try:
        if not 0 < stat.st_size <= _LIMIT:
            raise ValueError("audit size")
        labels = _label_map(root)
        items, seen, batches = {}, set(), set()
        latest = ""
        with report.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream, strict=True)
            if not _REQUIRED.issubset(reader.fieldnames or []):
                raise ValueError("incomplete schema")
            for row in reader:
                run, url = row.get("run"), row.get("url")
                if not (isinstance(run, str) and _RUN.fullmatch(run) and isinstance(url, str)
                        and 0 < len(url) <= 4096 and (run, url) not in seen):
                    data["skipped"] += 1
                    continue
                mode = (row.get("collection_status") or row.get("collection_state")
                        or row.get("source_status") or row.get("status") or "").lower()
                standby = mode in ("standby", "skipped", "standby_skipped")
                reused = mode == "reused" or str(row.get("reused", "")).strip().lower() in ("true", "1")
                if not standby:
                    try:
                        n = {k: _number(row, k) for k in _METRICS}
                        n["real_count"] = 0 if reused else _number(row, "real_count")
                        cached = str(row.get("cached", "")).strip().lower()
                        if not reused and cached not in ("false", "true", "0", "1"):
                            raise ValueError("invalid flag")
                        day = None if row.get("daily_included") in ("", None) else _number(row, "daily_included")
                        if (n["unique"] > n["candidates"] or n["quick_pass"] > n["quick_tested"]
                                or n["qualified"] > n["retested"] or day is not None and day > n["candidates"]):
                            raise ValueError("inconsistent counters")
                    except ValueError:
                        data["skipped"] += 1
                        continue
                if (len(items) >= 10000 and url not in items) or len(seen) >= 250000:
                    raise ValueError("audit capacity")
                seen.add((run, url))
                if url not in items:
                    items[url] = _entry(row, labels)
                t = items[url]
                latest = max(latest, run)
                batches.add(run)
                if standby:
                    t["standby_runs"] += not reused
                    t["reused_runs"] += reused
                    status, note = ("reused", "沿用原批次的备用记录") if reused else ("standby", _standby_note(row))
                else:
                    status = ("reused" if reused else "live" if n["real_count"] > 0
                              else "cache" if cached in ("true", "1") else "failed")
                    note = ("本批未重新采集" if reused else "" if status == "live" else _issue(row.get("error")))
                    t["attempts"] += not reused
                    t["reused_runs"] += reused
                    t["live_runs"] += status == "live"
                    t["cache_runs"] += status == "cache"
                    for k in _METRICS:
                        if not reused or k not in ("candidates", "unique"):
                            t[k] += n[k]
                    if day is not None:
                        t["daily_observed_runs"] += 1
                        t["daily_included"] += day
                    if n["retested"]:
                        t["last_retested"] = max(t["last_retested"], run)
                    t["last_sample"] = max(t["last_sample"], run)
                if run >= t["last_seen"]:
                    t.update(last_seen=run, status=status, issue=note,
                             latest_retested=None if standby else n["retested"],
                             latest_qualified=None if standby else n["qualified"],
                             latest_candidates=None if standby else n["candidates"])
        if not items:
            raise ValueError("audit has no usable rows")
        # Only merge per-run provenance from the same batch (never a newer one).
        side = _small_json(root / "runs" / latest / "data" / "source-attempts.json", {})
        reuse_batch = any(t["last_seen"] == latest and t["status"] == "reused" for t in items.values())
        entries = side.get("standby_sources", []) if isinstance(side, dict) and not reuse_batch else []
        for entry in entries if isinstance(entries, list) else []:
            if not isinstance(entry, dict) or not isinstance(entry.get("url"), str) or not entry["url"]:
                continue
            url = entry["url"]
            if (latest, url) in seen:
                continue
            seen.add((latest, url))
            if url not in items:
                items[url] = _entry(dict(url=url, source_id=entry.get("id"), category=entry.get("category")), labels)
            t = items[url]
            t.update(last_seen=latest, status="standby", issue=_standby_note(entry),
                     latest_retested=None, latest_qualified=None, latest_candidates=None)
            t["standby_runs"] += 1
        for t in items.values():
            if t["last_seen"] != latest:
                t.update(status="unobserved", issue="", latest_retested=None, latest_qualified=None, latest_candidates=None)
        if report.stat().st_mtime_ns != stat.st_mtime_ns or report.stat().st_size != stat.st_size:
            raise ValueError("report changed during reading")
        data.update(status="ready", latest=latest, batches=len(batches),
                    generated=datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
                    rows=sorted(items.values(), key=lambda r:(-r["qualified"], -r["unique"], r["name"], r["id"])),
                    stale=_observations(root, stat.st_mtime_ns, latest))
        data["counts"].update(Counter(r["status"] for r in data["rows"]))
    except (OSError, ValueError, csv.Error, OverflowError):
        data["status"] = "invalid"
    return data
