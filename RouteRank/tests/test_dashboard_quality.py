"""Local fixtures only: no upstream discovery, fetching, ranking or publishing."""
import csv
from contextlib import closing
import http.client
import json
import os
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import dashboard
from dashboard_audit import quality

OLD = "20270101-203000-000001"
NEW = "20270102-013000-000002"
LATER = "20270102-040000-000003"
MEASURES = ("candidates", "unique", "quick_tested", "quick_pass", "retested", "qualified")


def example(run, ident, **values):
    result = dict(run=run, source_id=ident, url="https://example.invalid/" + ident,
                  category="ipv4", real_count=1, cached=False, error="", daily_included="",
                  **dict.fromkeys(MEASURES, 0))
    result.update(values)
    return result


def report(root, rows):
    path = root / "source-audit-runs.csv"
    fields = list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return path


class SourceQuality(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_original_schema_unknown_is_not_failure_or_zero(self):
        rows = [
            example(OLD, "before", candidates=8, unique=5, quick_tested=6, quick_pass=4, retested=3, qualified=2),
            example(OLD, "now", candidates=4, unique=2, retested=2, qualified=0, daily_included=0),
            example(NEW, "now", candidates=2, unique=0),
            example(NEW, "cached", real_count=0, cached=True, error="HTTP Error 404: https://example.invalid/?key=PRIVATE_QUERY", candidates=3),
            example(NEW, "broken", real_count=0, error="URLError: timed out"),
            example(NEW, "empty", real_count=0),
        ]
        report(self.root, rows)
        data = quality(self.root)
        self.assertEqual((data["status"], data["latest"], data["batches"], data["skipped"]), ("ready", NEW, 2, 0))
        r = {x["id"]: x for x in data["rows"]}
        self.assertEqual(data["counts"], dict(live=1, cache=1, failed=2, standby=0, reused=0, unobserved=1))
        self.assertEqual((r["cached"]["issue"], r["broken"]["issue"], r["empty"]["issue"]),
                         ("HTTP 404", "请求超时", "没有可用记录"))
        self.assertEqual((r["now"]["latest_retested"], r["now"]["latest_qualified"], r["now"]["retested"], r["now"]["qualified"]), (0, 0, 2, 0))
        self.assertEqual((r["now"]["daily_included"], r["now"]["daily_observed_runs"], r["cached"]["daily_observed_runs"]), (0, 1, 0))
        self.assertEqual((r["before"]["status"], r["before"]["latest_retested"], r["before"]["last_retested"]), ("unobserved", None, OLD))
        self.assertNotIn("PRIVATE_QUERY", str(data))

    def test_standby_current_sidecar_dedup_and_no_batch_mix(self):
        before = example(OLD, "more", candidates=4, unique=1, retested=2, qualified=1)
        attempted = example(NEW, "main", candidates=3)
        watched = example(NEW, "held", status="standby", attempted=False, covered_by="main", covered_count=50)
        for run, keys in ((OLD, ("old_only",)), (NEW, ("main", "more", "held")), (LATER, ("future",))):
            path = self.root / "runs" / run / "data"
            path.mkdir(parents=True)
            (path / "collected-ips.json").write_text("{}")
            (path / "source-attempts.json").write_text(json.dumps(dict(standby_sources=[
                dict(url="https://example.invalid/" + k, id=k, covered_by="main", covered_count=25) for k in keys])))
        report(self.root, [attempted, watched, before])
        data = quality(self.root)
        self.assertTrue(data["stale"])
        self.assertEqual(data["counts"]["standby"], 2)
        r = {x["id"]: x for x in data["rows"]}
        self.assertEqual(set(r), {"more", "main", "held"})
        self.assertEqual((r["more"]["standby_runs"], r["more"]["attempts"], r["more"]["qualified"]), (1, 1, 1))
        self.assertEqual((r["held"]["attempts"], r["held"]["standby_runs"], r["held"]["issue"]), (0, 1, "50 条已被 main 覆盖"))
        self.assertEqual(r["main"]["status"], "live")
        self.assertIsNone(r["more"]["latest_candidates"])

    def test_reuse_does_not_turn_old_fetches_or_skips_into_new_attempts(self):
        report(self.root, [
            example(OLD, "main", candidates=6, unique=4, quick_tested=2, quick_pass=1, retested=1, qualified=1),
            example(NEW, "main", real_count=6, candidates=6, unique=4, quick_tested=3, quick_pass=3, retested=3, qualified=1, status="reused", reused=True, attempted=False),
            example(OLD, "stand", status="standby", reused=False, attempted=False),
            example(NEW, "stand", status="standby", reused=True, attempted=False),
        ])
        data = quality(self.root)
        self.assertEqual(data["counts"]["reused"], 2)
        self.assertEqual(sum(data["counts"][k] for k in ("live", "cache", "failed", "standby")), 0)
        r = {x["id"]: x for x in data["rows"]}
        self.assertEqual((r["main"]["attempts"], r["main"]["live_runs"], r["main"]["candidates"], r["main"]["unique"]), (1, 1, 6, 4))
        self.assertEqual((r["main"]["latest_retested"], r["main"]["latest_qualified"], r["main"]["quick_tested"], r["main"]["retested"]), (3, 1, 5, 4))
        self.assertEqual((r["stand"]["standby_runs"], r["stand"]["attempts"], r["stand"]["issue"]), (1, 0, "沿用原批次的备用记录"))

    def test_missing_malformed_duplicate_and_invalid_rows(self):
        self.assertEqual(quality(self.root)["status"], "missing")
        (self.root / "source-audit-runs.csv").write_text("foo,bar\n")
        self.assertEqual(quality(self.root)["status"], "invalid")
        row = example(NEW, "ok", candidates=1)
        report(self.root, [row, row, example(OLD, "bad", qualified=2, retested=1), example("../no", "bad-folder")])
        d = quality(self.root)
        self.assertEqual((d["status"], d["skipped"], len(d["rows"]), d["rows"][0]["attempts"]), ("ready", 3, 1, 1))

    def test_metadata_uses_safe_source_names_not_urls(self):
        secret = "https://user:PRIVATE_PASSWORD@example.invalid/custom/PRIVATE_PATH?token=PRIVATE_QUERY"
        base = [example(OLD, "safe", url=secret, real_count=0, error="TLS " + secret),
                example(OLD, "friendly")]
        (self.root / "sources.json").write_text(json.dumps(dict(sources=[
            dict(url=secret, name=secret), dict(url=base[1]["url"], name="本机测试源")
        ])), encoding="utf8")
        (self.root / "source-catalog-reviewed.json").write_text(json.dumps([dict(url=secret)]))
        report(self.root, base)
        d = quality(self.root)
        self.assertIn("本机测试源", str(d))
        self.assertNotIn("PRIVATE_", str(d))
        self.assertNotIn("https://", str(d))

    def test_missing_new_batch_and_same_batch_staleness(self):
        path = self.root / "runs" / NEW / "data"
        path.mkdir(parents=True)
        collected = path / "collected-ips.json"
        collected.write_text("{}")
        audit = report(self.root, [example(NEW, "test")])
        self.assertFalse(quality(self.root)["stale"])
        quick = path.parent / "quick.jsonl"
        quick.write_text('["example",{}]')
        later = audit.stat().st_mtime + 15
        os.utime(quick, (later, later))
        self.assertTrue(quality(self.root)["stale"])

    def test_controller_loopback_auth_version_and_lazy_route(self):
        # Startup checks content/backend versions together, not just copied HTML.
        (self.root / "settings.json").write_text("{}")
        (self.root / "source-report.json").write_text(json.dumps({
            "enabled_source_count": 5, "attempted_source_count": 3, "standby_count": 2,
            "successful_sources": 2, "cached_count": 1, "unrelated": "PRIVATE"
        }))
        report(self.root, [example(NEW, "test")])
        html = (Path(dashboard.__file__).with_name("dashboard.html")).read_bytes()
        self.assertNotIn(b'<script src=', html)
        self.assertIn("本地应用 · 3.2".encode(), html)
        with dashboard.ThreadingHTTPServer(("127.0.0.1", 0), dashboard.API) as server, patch.object(dashboard, "ROOT", self.root):
            server.ui = html
            thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
            host = "127.0.0.1:" + str(server.server_port)
            auth = {"Origin": "http://" + host, "X-RouteRank": dashboard.TOKEN}
            def request(method, path, headers=None):
                with closing(http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)) as conn:
                    conn.request(method, path, body=None if method == "GET" else "{}", headers=headers or {})
                    response = conn.getresponse()
                    return response.status, response.read()
            try:
                self.assertEqual(request("GET", "/")[1], html)
                self.assertEqual(request("GET", "/source-quality")[0], 404)
                self.assertEqual(request("POST", "/source-quality")[0], 403)
                with patch.object(dashboard, "quality", side_effect=AssertionError("audit read during poll")):
                    args = request("POST", "/info", auth)
                    self.assertEqual(args[0], 200)
                    info = json.loads(args[1])
                    self.assertEqual(info["version"], "3.2")
                    self.assertEqual(info["sources"]["attempted_source_count"], 3)
                    self.assertNotIn("PRIVATE", str(info))
                ok, payload = request("POST", "/source-quality", auth)
                self.assertEqual((ok, json.loads(payload)["rows"][0]["status"]), (200, "live"))
            finally:
                server.shutdown(); thread.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
