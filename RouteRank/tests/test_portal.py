import unittest, threading,tempfile,base64,json,http.client
from pathlib import Path
import local,portal

class TestFeed(unittest.TestCase):
 def test_http(self):
    with tempfile.TemporaryDirectory() as t,portal.ThreadingHTTPServer(('127.0.0.1',0),portal.Handler) as server:
        root=server.root=Path(t)
        rows={k:dict(ms=120,success=1,colo=c) for k,c in [('1.1.1.1:443','HKG'),('8.8.8.8:443','NRT')]}
        template='vless://12345678-1234-1234-1234-123456789012@test.invalid:443?security=tls&type=ws&host=test.invalid'
        portal.publish(root,template,list(rows),rows,local.subscription,False,'test')
        prefix='/'+local.read(root/'local-token.txt')+'/'
        threading.Thread(target=server.serve_forever,daemon=True).start()
        def get(path):
            c=http.client.HTTPConnection('127.0.0.1',server.server_port)
            c.request('GET',path)
            r=c.getresponse()
            data=r.read()
            c.close()
            return r.status,data
        try:
            self.assertEqual(get('/all')[0],404)
            self.assertEqual(len(base64.b64decode(get(prefix+'all')[1]).splitlines()),2)
            self.assertIn('香港 HKG',json.loads(get(prefix+'HK.yaml')[1])['proxies'][0]['name'])
            portal.publish(root,template,list(rows)[1:],rows,local.subscription,False,'test2')
            self.assertEqual(get(prefix+'HK')[0],404)
            self.assertEqual(len(base64.b64decode(get(prefix+'all')[1]).splitlines()),1)
        finally: server.shutdown()
