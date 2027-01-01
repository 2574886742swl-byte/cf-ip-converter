import unittest,tempfile,json
from pathlib import Path
from source_policy import apply_policy,category
from source_audit import rows_for_run
class SourcePolicyTests(unittest.TestCase):
    def test_safe_default_and_reclassification(self):
        good="https://bestcf.pages.dev/wetest/ipv4.txt"
        domain="https://bestcf.pages.dev/vps789/top10.txt"
        random="https://bestcf.pages.dev/random-region/mix.txt"
        hidden="https://bestcf.pages.dev/unreviewed/all.txt"
        reg=[dict(id="bad",url=domain,enabled=True),dict(id="random",url=random,enabled=True)]
        m={good:dict(category="ipv4",reason="BestIP",enabled=True)}
        rows=apply_policy([good,domain,random,hidden],reg,m)
        got={x["url"]:x for x in rows}
        self.assertTrue(got[good]["enabled"])
        for url,typ in [(domain,"domain"),(random,"random"),(hidden,"review")]:
            self.assertEqual(got[url]["category"],typ);self.assertFalse(got[url]["enabled"])
    def test_manual_disable_and_approval(self):
        good="https://example.org/ips.txt"
        unknown="https://example.org/new.txt"
        reg=[dict(id="good",url=good,enabled=False),dict(id="unknown",url=unknown,enabled=True,approved_ipv4=True)]
        rows=apply_policy([],reg,{good:dict(category="ipv4",reason="verified",enabled=True)})
        self.assertFalse(next(x for x in rows if x["url"]==good)["enabled"])
        self.assertTrue(next(x for x in rows if x["url"]==unknown)["enabled"])
    def test_deferred_and_cache_not_failed(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t);(p/"data").mkdir()
            data=dict(sources=[dict(id="a",url="https://example.org/a.txt",count=0),dict(id="b",url="https://example.org/b.txt",count=2)],cache_dates={"a":"date"},records=[dict(ip="1.1.1.1",port=443,sources=["a","b"]),dict(ip="1.0.0.1",port=443,sources=["b"])])
            (p/"data"/"collected-ips.json").write_text(json.dumps(data))
            (p/"quick.jsonl").write_text('["1.1.1.1:443", {"mbps":1}]\n["1.0.0.1:443", {"mbps":1}]\n')
            (p/"selected.json").write_text('["1.1.1.1:443"]')
            (p/"outcomes.json").write_text('{"1.1.1.1:443":1}')
            a,b=rows_for_run(p)
            self.assertTrue(a["cached"]);self.assertEqual(b["quick_pass"],2)
            self.assertEqual(b["retested"],1);self.assertEqual(b["qualified"],1)
            self.assertEqual(b["unique"],1);self.assertEqual(b["retest_rate"],1)
