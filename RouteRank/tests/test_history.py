import tempfile,unittest,json,threading,time,http.client,shutil
from unittest.mock import patch
from pathlib import Path
from datetime import datetime,timedelta
from history_db import scan,full_due
import dashboard as app
class TestHistory(unittest.TestCase):
 def test_retention_and_schedule(self):
    t=datetime(2027,1,1)
    with tempfile.TemporaryDirectory() as path:
        root=Path(path)
        for i in range(2):
            d=root/'runs'/(t+timedelta(days=i)).strftime('%Y%m%d-%H%M%S-%f')
            (d/'results').mkdir(parents=True)
            (d/'mode').write_text('run')
            (d/'settings.json').write_text(json.dumps({'limit':192*i}))
            (d/'results/all-ranked.txt').write_text('x')
            (d/'outcomes.json').write_text(json.dumps({'a':1,'b':1} if not i else {'a':0,'c':1}))
            row=dict(score=60,success=1,ms=10,colo='NRT')
            (d/'results/speed-results.json').write_text(json.dumps({k:row for k in ('ab' if not i else 'c')}))
        self.assertEqual(set(scan(root,t+timedelta(days=2))),{'b','c'})
        self.assertEqual(set(scan(root,t+timedelta(days=14))),{'c'})
        self.assertFalse(full_due(root,t+timedelta(days=6)))
        self.assertTrue(full_due(root,t+timedelta(days=7)))
 def test_check_http_to_collector(self):
    for organized in (False,True):
        with self.subTest(organized=organized):
            self._check_http_to_collector(organized)
 def _check_http_to_collector(self,organized):
    with tempfile.TemporaryDirectory() as path,app.ThreadingHTTPServer(('127.0.0.1',0),app.API) as server:
        d=Path(path)
        code=d/'app' if organized else d
        if organized:
            code.mkdir()
            (d/'RouteRank.pyw').touch()
        for n in ('local.py','settings.json','network_mode.py','collect.py','feeds.py','history_db.py','source_policy.py','source_audit.py'):
            shutil.copy(app.ROOT/'app'/n,code) if n.endswith('.py') else shutil.copy(app.ROOT/n,d)
        (d/'catalog.json').write_text('[]')
        (d/'source-catalog-reviewed.json').write_text('[]')
        (d/'sources.json').write_text('{"sources":[{"id":"sample","url":"https://example.invalid","enabled":true,"approved_ipv4":true}]}')
        # Redirect only the temporary test copy to an offline sample.
        f=code/'feeds.py'
        f.write_text(f.read_text(encoding='utf8').replace('client.open(req,timeout=10)','open(ROOT/"missing-page","rb")'),encoding='utf8')
        f=code/'collect.py'
        f.write_text(f.read_text(encoding='utf8').replace('client.open(request, timeout=TIMEOUT_SECONDS)','open(ROOT/"fixture","rb")').replace('    try:\n        request = Request','    try:\n        (ROOT/"fixture").write_bytes(b"1.1.1.1:443")\n        request = Request'),encoding='utf8')
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with patch.object(app,'ROOT',d):
                c=http.client.HTTPConnection('127.0.0.1',server.server_port)
                c.request('POST','/action',body='{"cmd":"check"}',headers={'Origin':'http://127.0.0.1:'+str(server.server_port),'X-RouteRank':app.TOKEN})
                self.assertEqual(json.loads(c.getresponse().read()),{})
                c.close()
                for _ in range(200):
                    if app.state['status']!='running':break
                    time.sleep(.05)
                self.assertEqual(app.state['status'],'ok',list(app.LOG))
                self.assertEqual(json.loads((d/'source-report.json').read_text())['successful_sources'],1)
                self.assertFalse(list(d.glob('runs/*/quick.jsonl')))
                self.assertFalse((d/'BestCF-IP.zip').exists())
        finally:server.shutdown()
