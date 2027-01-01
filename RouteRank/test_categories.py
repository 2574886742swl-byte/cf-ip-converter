from unittest import TestCase
from pathlib import Path
from publish import validated,NAMES
class Categories(TestCase):
    def test_feeds(self):
        from fixtures import sample
        from tempfile import TemporaryDirectory
        with TemporaryDirectory() as t: data=validated(sample(Path(t)))
        self.assertTrue(all(k+'.txt' in data for k in NAMES))
        def entries(k): return data[k+'.txt'].decode().splitlines()
        def ips(k): return {x.split(':')[0] for x in entries(k)}
        for k in NAMES:
            if k+'.txt' not in data: continue
            self.assertEqual(len(ips(k)),len(entries(k)))
            self.assertTrue(all(x.endswith('100%') for x in entries(k)))
        if 'reserve.txt' in data:
            self.assertFalse(ips('reserve') & (ips('daily')|ips('mix')))
        if 'port443.txt' in data: self.assertTrue(all(':443#' in x for x in entries('port443')))
