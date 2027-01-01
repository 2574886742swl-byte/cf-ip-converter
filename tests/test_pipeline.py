from __future__ import annotations

import json
import socket
import threading
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import collect
import tester


class FakeResponse:
    def __init__(self, body: bytes):
        self.body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self, size: int = -1) -> bytes:
        return self.body if size < 0 else self.body[:size]


class CollectorTests(unittest.TestCase):
    def test_source_registry_has_unique_ids_and_urls(self):
        config = json.loads(Path("sources.json").read_text(encoding="utf-8"))
        sources = config["sources"]
        ids = [item["id"] for item in sources]
        urls = [item["url"] for item in sources]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len(urls), len(set(urls)))
        self.assertGreaterEqual(sum(1 for item in sources if item["enabled"]), 40)

    def test_collector_skips_page_markers_and_deduplicates(self):
        body = (
            b"162.159.198.1:443#List updated | BestCF.pages.dev\n"
            b"1.2.3.4:443#JP\n"
            b"1.2.3.4:443#duplicate\n"
            b"8.8.8.8:8443#US\n"
            b"162.159.197.1:443#Footer | \xe5\x88\x86\xe4\xba\xab\xe5\x85\x8d\xe8\xb4\xb9\xe4\xbc\x98\xe9\x80\x89\xe7\xbd\x91 BestCF.pages.dev\n"
            b"not an IP address\n"
            b"example.com:443\n"
        )
        source = {
            "id": "test_feed",
            "name": "test feed",
            "url": "https://invalid.example/feed.txt",
            "default_port": 443,
            "enabled": True,
            "group": "regional",
            "region": "JP",
            "isp": "ALL",
            "refresh": "1h",
        }
        with patch.object(collect, "urlopen", return_value=FakeResponse(body)):
            result = collect.parse_source(source)
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 2)
        self.assertEqual(
            {(row["ip"], row["port"]) for row in result["records"]},
            {("1.2.3.4", 443), ("8.8.8.8", 8443)},
        )
        self.assertEqual(result["metadata"]["region"], "JP")


class TesterTests(unittest.TestCase):
    def test_load_candidates_preserves_and_merges_provenance(self):
        payload = {
            "records": [
                {
                    "ip": "1.2.3.4", "port": 443, "sources": ["feed_a"],
                    "regions": ["JP"], "isps": [],
                    "source_details": [{"id": "feed_a", "region": "JP"}],
                    "source_groups": ["regional"],
                },
                {
                    "ip": "1.2.3.4", "port": 443, "sources": ["feed_b"],
                    "regions": ["HK"], "isps": ["CT"],
                    "source_details": [{"id": "feed_b", "region": "HK"}],
                    "source_groups": ["carrier"],
                },
            ]
        }
        with TemporaryDirectory() as directory:
            path = Path(directory) / "candidates.json"
            path.write_text(json.dumps(payload), encoding="utf-8")
            rows = tester.load_candidates(path)
        self.assertEqual(len(rows), 1)
        self.assertEqual(set(rows[0]["sources"]), {"feed_a", "feed_b"})
        self.assertEqual(set(rows[0]["regions"]), {"JP", "HK"})
        self.assertEqual(set(rows[0]["isps"]), {"CT"})

    def test_stage2_sampling_spreads_first_pass_across_sources(self):
        rows = [
            {"ip": "10.0.0.1", "port": 443, "sources": ["feed_a"], "stage1": {"tls_ms": 20}},
            {"ip": "10.0.0.2", "port": 443, "sources": ["feed_a"], "stage1": {"tls_ms": 10}},
            {"ip": "10.0.0.3", "port": 443, "sources": ["feed_b"], "stage1": {"tls_ms": 80}},
            {"ip": "10.0.0.4", "port": 443, "sources": ["feed_c"], "stage1": {"tls_ms": 90}},
            {"ip": "10.0.0.5", "port": 443, "sources": [], "stage1": {"tls_ms": 5}},
        ]
        selected = tester.select_diverse_candidates(rows, 3)
        self.assertEqual(
            [(row["ip"], row["port"]) for row in selected],
            [("10.0.0.2", 443), ("10.0.0.3", 443), ("10.0.0.4", 443)],
        )

    def test_finalist_sampling_ignores_low_quality_diversity_labels(self):
        rows = [
            {"ip": "10.0.2.1", "port": 443, "regions": [], "source_groups": [], "preliminary": 100},
            {"ip": "10.0.2.2", "port": 443, "regions": ["JP"], "source_groups": ["regional"], "preliminary": 20},
            {"ip": "10.0.2.3", "port": 443, "regions": [], "source_groups": [], "preliminary": 90},
        ]
        selected = tester.select_diverse_finalists(rows, 2, lambda row: row["preliminary"])
        self.assertEqual(
            {(row["ip"], row["port"]) for row in selected},
            {("10.0.2.1", 443), ("10.0.2.3", 443)},
        )

    def test_usable_stability_penalizes_consistently_slow_nodes(self):
        rows = [
            {"ip": "10.0.3.1", "port": 443, "stage3": [
                {"ok": True, "download_mbps": 0.108, "tls_ms": 215},
                {"ok": True, "download_mbps": 0.108, "tls_ms": 215},
                {"ok": True, "download_mbps": 0.108, "tls_ms": 215},
            ]},
            {"ip": "10.0.3.2", "port": 443, "stage3": [
                {"ok": True, "download_mbps": 3.0, "tls_ms": 100},
                {"ok": True, "download_mbps": 3.1, "tls_ms": 100},
                {"ok": True, "download_mbps": 2.9, "tls_ms": 100},
            ]},
        ]
        tester.score_finalists(rows, 3, {
            "success_rate": 0.30, "latency": 0.20,
            "stability": 0.15, "download_speed": 0.35,
        })
        slow = next(row for row in rows if row["ip"] == "10.0.3.1")
        faster = next(row for row in rows if row["ip"] == "10.0.3.2")
        self.assertEqual(slow["stage3_stability_score"], 100.0)
        self.assertLess(slow["usable_stability_score"], faster["usable_stability_score"])

    def test_download_error_categories_distinguish_http_timeout_and_tls(self):
        self.assertEqual(tester.classify_download_error(ValueError("HTTP 403"), 403), "http_error")
        self.assertEqual(tester.classify_download_error(socket.timeout("late"), None), "timeout")
        self.assertEqual(tester.classify_download_error(tester.ssl.SSLError("bad cert"), None), "tls_error")

    def test_finalist_sampling_reserves_region_coverage(self):
        rows = [
            {
                "ip": "10.0.1.1", "port": 443, "regions": [], "source_groups": ["core"],
                "source_details": [], "sources": [], "preliminary": 100,
            },
            {
                "ip": "10.0.1.2", "port": 443, "regions": ["JP"], "source_groups": ["regional"],
                "source_details": [], "sources": [], "preliminary": 70,
            },
            {
                "ip": "10.0.1.3", "port": 443, "regions": ["HK"], "source_groups": ["regional"],
                "source_details": [], "sources": [], "preliminary": 60,
            },
        ]
        selected = tester.select_diverse_finalists(rows, 2, lambda row: row["preliminary"])
        self.assertEqual(
            {(row["ip"], row["port"]) for row in selected},
            {("10.0.1.2", 443), ("10.0.1.3", 443)},
        )

    def _run_download_response(self, response: bytes, expected_bytes: int):
        client, server = socket.socketpair()

        def serve():
            try:
                server.recv(4096)
                server.sendall(response)
            finally:
                server.close()

        worker = threading.Thread(target=serve, daemon=True)
        worker.start()
        candidate = {"ip": "127.0.0.1", "port": 443}
        with patch.object(tester, "open_tls", return_value=(client, 1.0, 2.0)):
            result = tester.probe_download(candidate, "speed.cloudflare.com", expected_bytes, 2.0)
        worker.join(timeout=2.0)
        return result

    def test_download_speed_probe_supports_content_length(self):
        response = (
            b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n"
            b"Connection: close\r\n\r\nDATA"
        )
        result = self._run_download_response(response, 4)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["download_bytes"], 4)
        self.assertGreater(result["download_mbps"], 0)

    def test_download_speed_probe_supports_chunked_body(self):
        response = (
            b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n"
            b"Connection: close\r\n\r\n4\r\nDATA\r\n0\r\n\r\n"
        )
        result = self._run_download_response(response, 4)
        self.assertTrue(result["ok"], result)
        self.assertEqual(result["download_bytes"], 4)

    def test_download_speed_probe_rejects_incomplete_body(self):
        response = (
            b"HTTP/1.1 200 OK\r\nContent-Length: 4\r\n"
            b"Connection: close\r\n\r\nDA"
        )
        result = self._run_download_response(response, 4)
        self.assertFalse(result["ok"])
        self.assertEqual(result["download_bytes"], 0)


if __name__ == "__main__":
    unittest.main()
