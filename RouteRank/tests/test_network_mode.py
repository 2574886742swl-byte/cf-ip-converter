import unittest,tempfile,os,json
from pathlib import Path
from unittest.mock import patch
import network_mode as net,collect
class TestNetwork(unittest.TestCase):
 def test_guard(self):
    d=dict(successful_sources=34,enabled_source_count=66,sources=[dict(url='https://raw.githubusercontent.com/x',count=0)])
    with self.assertRaises(RuntimeError): net.guard(d)
    d.update(successful_sources=62)
    d['sources'][0]['count']=10
    self.assertIn('62/66',net.guard(d))
 def test_manual(self):
    with tempfile.TemporaryDirectory() as tmp,patch.object(net,'ROOT',Path(tmp)):
        (net.ROOT/'settings.json').write_text('{"proxy_port": 22222}')
        self.assertEqual(net.proxy(),'http://127.0.0.1:22222')
 def test_cache(self):
    with tempfile.TemporaryDirectory() as tmp,patch.object(collect,'ROOT',Path(tmp)/'runs'/'test'):
        rec=dict(id='demo',url='https://example.org',ok=True,count=1,records=[{'ip':'1.1.1.1'}])
        with patch.object(collect,'parse_source',return_value=rec): collect.fetch({})
        err=dict(rec,ok=False,count=0,records=[])
        with patch.object(collect,'parse_source',return_value=err) as m:
            x=collect.fetch({})
            self.assertEqual(m.call_count,2)
            self.assertEqual(x['count'],0)
            self.assertIn('cached_at',x)
            self.assertEqual(len(x['records']),1)
