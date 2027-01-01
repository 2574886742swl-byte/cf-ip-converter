import json,tempfile,unittest,hashlib,zipfile
from pathlib import Path
from source_audit import audit,rows_for_run
class AuditV32(unittest.TestCase):
    def test_standby_and_reuse(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);a=root/"runs"/"001";b=root/"runs"/"002"
            data=dict(generated_at="same",sources=[dict(id="main",url="https://example.org/main",count=2,status="live")],standby_sources=[dict(id="small",url="https://example.org/small",covered_by="main",covered_count=2,status="standby")],records=[dict(ip="1.1.1.1",port=443,sources=["main"]),dict(ip="1.0.0.1",port=443,sources=["main"])])
            for f in (a,b):
                (f/"data").mkdir(parents=True)
                (f/"data"/"collected-ips.json").write_text(json.dumps(data))
                (f/"quick.jsonl").write_text('["1.1.1.1:443", {"mbps":1}]\n["1.0.0.1:443", {"mbps":1}]\n')
                (f/"selected.json").write_text('["1.1.1.1:443","1.0.0.1:443"]')
                (f/"outcomes.json").write_text('{"1.1.1.1:443":1}')
            (b/"mode").write_text("reuse")
            r={x["source_id"]:x for x in rows_for_run(a)}
            self.assertEqual(r["main"]["retested"],1)
            self.assertFalse(r["small"]["attempted"])
            self.assertIsNone(r["small"]["quick_rate"])
            audit(root)
            x={s["url"]:s for s in json.loads((root/"source-audit.json").read_text())["sources"]}
            self.assertEqual(x["https://example.org/main"]["runs"],1)
            self.assertEqual(x["https://example.org/main"]["retested"],2)
            self.assertEqual(x["https://example.org/small"]["runs"],0)
            self.assertEqual(x["https://example.org/small"]["standby_skipped"],1)
            self.assertIsNone(x["https://example.org/small"]["live_rate"])


    def test_daily_export_provenance(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            ep="1.1.1.1:443"
            url="https://example.org/source"
            for name in ("001","002"):
                f=root/"runs"/name
                (f/"data").mkdir(parents=True);(f/"results").mkdir()
                data=dict(generated_at=name,sources=[dict(id="x",url=url,count=1,status="live")],records=[dict(ip="1.1.1.1",port=443,sources=["x"])])
                (f/"data"/"collected-ips.json").write_text(json.dumps(data))
                (f/"outcomes.json").write_text(json.dumps({ep:1}))
                (f/"results"/"all-ranked.txt").write_text(ep+"\n")
            archive=root/"BestCF-IP.zip"
            with zipfile.ZipFile(archive,"w") as z:
                z.writestr("latest.txt",ep+"#label\n");z.writestr("daily.txt",ep+"#label\n")
            audit(root)
            a=json.loads((root/"source-audit.json").read_text())["sources"][0]
            self.assertEqual(a["daily_observed_runs"],0)
            (root/"export-provenance.json").write_text(json.dumps(dict(run="001",sha256=hashlib.sha256(archive.read_bytes()).hexdigest())))
            audit(root)
            a=json.loads((root/"source-audit.json").read_text())["sources"][0]
            self.assertEqual(a["daily_observed_runs"],1)
            self.assertEqual(a["daily_included"],1)
