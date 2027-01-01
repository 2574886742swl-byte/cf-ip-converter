import csv,json,tempfile,shutil,unittest,contextlib,io
from unittest.mock import patch
from pathlib import Path
import local as a, feeds
class Replay(unittest.TestCase):
 def test_pipeline(self):
    with tempfile.TemporaryDirectory() as t,contextlib.redirect_stdout(io.StringIO()):
        root=Path(t);data=root/'data';data.mkdir()
        keys=['1.1.1.1:443','1.0.0.1:443','8.8.8.8:443','8.8.4.4:443']
        a.write(data/'collected-ips.txt','\n'.join(keys)+'\n')
        with (data/'cfbestip-connectivity.csv').open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.writer(f);w.writerow(['IP地址','端口','延迟(ms)','地区','数据中心','城市'])
            for k in keys:
                ip,port=k.split(':');w.writerow([ip,port,50,'TEST','TEST',''])
        shutil.copy(a.ROOT/'settings.json',root)
        with patch.object(a,'ROOT',root),patch.object(a,'RUNS',root/'runs'):
            pool,ok=a.main('audit')
            self.assertEqual((len(pool),len(ok)),(4,4))
            def fake(k,size): return dict(mbps=12,ttfb=50,colo='TEST')
            with patch.object(a,'measure',side_effect=fake) as m:
                a.main('reuse')
                before=m.call_count
                a.main('resume')
                self.assertEqual(m.call_count,before)
                out=Path(a.read(root/'latest.txt'))
                self.assertEqual(len(a.read(out/'all-ranked.txt').splitlines()),4)
 def test_discovery(self):
    reg=json.loads(a.read(a.ROOT/'sources.json'))['sources']
    u=json.loads(a.read(a.ROOT/'catalog.json'))
    rows=feeds.discover(u,reg)
    before=len(reg)
    self.assertEqual(len({s['id'] for s in reg}),before)
    self.assertEqual(len({s['url'] for s in reg}),before)
    feeds.discover(u,reg)
    self.assertEqual(len(reg),before)
    self.assertTrue(all(x['category']=='ipv4' for x in rows if x['enabled']))
