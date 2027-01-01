import base64, json, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import local as app

class Test(unittest.TestCase):
    def test_rank_resume(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            with patch.object(app,'ROOT',root),patch.object(app,'RUNS',root/'runs'):
                d=app.RUNS/'01'
                d.mkdir(parents=True)
                app.save(root/"settings.json",{"verify":False})
                keys=['1.1.1.1:443','1.1.1.2:443','8.8.8.8:443','8.8.4.4:443']
                ok={k:dict(ms=i+20,region='Asia',colo='TEST') for i,k in enumerate(keys)}
                cfg=json.loads(app.read(Path(__file__).resolve().parents[1]/'settings.json'))
                def fake(k,size):
                    if k==keys[-1] and size==cfg['bytes']: return {'error':'timeout'}
                    return dict(mbps=10,ttfb=30)
                app.write(root/'template.txt','vless://example@test.invalid:443?security=tls&sni=test.invalid#x')
                with patch.object(app,'measure',side_effect=fake) as m:
                    app.rank(d,keys,ok,cfg)
                    app.rank(d,keys,ok,cfg)
                    self.assertEqual(m.call_count,19)
                out=d/'results'
                self.assertEqual(app.read(out/'all-ranked.txt').splitlines(),keys[:3])
                self.assertEqual(app.read(out/'top10.txt').splitlines(),[keys[0],keys[2],keys[1]])
                self.assertIn(b'@1.1.1.1:443?security=tls&sni=test.invalid',base64.b64decode(app.read(root/'subscription.txt')))
    def test_vmess(self):
        s='vmess://'+base64.b64encode(b'{"id":"example","host":"test.invalid"}').decode()
        uri=base64.b64decode(app.subscription(s,['1.1.1.1:8443']))
        v=json.loads(base64.b64decode(uri[8:]))
        self.assertEqual((v['add'],v['port'],v['host']),('1.1.1.1','8443','test.invalid'))
if __name__=='__main__': unittest.main()
