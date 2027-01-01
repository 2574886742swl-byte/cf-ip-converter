import json,tempfile,shutil,unittest,contextlib,io
from unittest.mock import patch
from pathlib import Path
import local as a, feeds, verify
class Replay(unittest.TestCase):
 def test_pipeline(self):
    source=a.ROOT
    with tempfile.TemporaryDirectory() as t,contextlib.redirect_stdout(io.StringIO()):
        root=Path(t)
        from fixtures import replay_data
        replay_data(root/'data')
        shutil.copy(source/'settings.json',root)
        with patch.object(a,'ROOT',root),patch.object(a,'RUNS',root/'runs'):
            pool,ok=a.main('audit')
            self.assertEqual((len(pool),len(ok)),(1399,1216))
            def fake(k,size): return dict(mbps=12,ttfb=50,colo='TEST')
            with patch.object(a,'measure',side_effect=fake) as m:
                a.main('reuse')
                a.main('resume')
                self.assertEqual(len(m.call_args_list),1216+192*3+10)
                out=Path(a.read(root/'latest.txt'))
                self.assertEqual(len(a.read(out/'all-ranked.txt').splitlines()),192)
                a.write(root/'template.txt','vless://12345678-1234-1234-1234-123456789012@test.invalid:443?security=tls&type=ws&host=test.invalid&path=%2Fws')
                (root/'mihomo.exe').touch()
                with patch.object(verify,'check',side_effect=[None]+[10]*39):
                    a.main('subscribe')
                old=a.read(root/'subscription.txt')
                with patch.object(verify,'check',return_value=None),self.assertRaises(ValueError):
                    a.main('subscribe')
                self.assertEqual(a.read(root/'subscription.txt'),old)
                d=root/'runs'/'9999'
                (d/'data').mkdir(parents=True)
                shutil.copy(root/'data/collected-ips.txt',d/'data')
                a.save(d/'data/collected-ips.json',dict(records=[dict(ip=k.split(':')[0],port=int(k.split(':')[1]),regions=['TEST']) for k in pool]))
                a.fresh(d,json.loads(a.read(root/'settings.json')))
                self.assertEqual(len(a.audit(d)[1]),1399)
 def test_discovery(self):
    reg=json.loads(a.read(a.ROOT/'sources.json'))['sources']
    u=json.loads(a.read(a.ROOT/'catalog.json'))
    feeds.discover(u,reg)
    feeds.discover(u,reg)
    self.assertEqual(len(reg),89)
