import http.client, json, unittest,threading,tempfile,time
from pathlib import Path
from unittest.mock import patch
import dashboard as app
from fixtures import sample
class DashboardTest(unittest.TestCase):
    def test_http(self):
        with app.ThreadingHTTPServer(('127.0.0.1',0),app.API) as server:
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                c=http.client.HTTPConnection('127.0.0.1',server.server_port)
                for token,expected in [('bad',403),(app.TOKEN,200)]:
                    c.request('POST','/info',body='{}',headers={'Origin':'http://127.0.0.1:'+str(server.server_port),'X-RouteRank':token})
                    r=c.getresponse()
                    self.assertEqual(r.status,expected)
                    payload=r.read()
                self.assertIn('catalog',json.loads(payload))
                c.close()
            finally: server.shutdown()
    def test_actions(self):
        with tempfile.TemporaryDirectory() as t, patch.object(app,'ROOT',Path(t)):
            root=Path(t)
            sample(root)
            (root/'settings.json').write_text('{}')
            self.assertEqual(len(app.snapshot()['rows']),120)
            (root/'local.py').write_text("import time,sys\nprint('round-1 5 / 20')\nif sys.argv[1]=='run': time.sleep(20)\n")
            with self.assertRaises(ValueError): app.action('unknown')
            for mode in ('run','audit'):
                app.action(mode)
                for _ in range(150):
                    if app.state['phase']=='round-1': break
                    time.sleep(.01)
                self.assertEqual(app.state['done'],5)
                if mode=='run':
                    with self.assertRaises(ValueError): app.action('run')
                    app.action('stop')
                for _ in range(150):
                    if app.state['status'] not in ('running','stopping'): break
                    time.sleep(.01)
                self.assertEqual(app.state['status'],'stopped' if mode=='run' else 'ok')
