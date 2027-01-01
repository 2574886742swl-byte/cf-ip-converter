from unittest import TestCase
from unittest.mock import patch,MagicMock
from urllib.error import HTTPError
from pathlib import Path
import tempfile,feeds
class Check(TestCase):
 def test_catalog(self):
    with tempfile.TemporaryDirectory() as t,patch('network_mode.opener') as op,patch('feeds.time.sleep'):
        d=Path(t); out=d/'run';out.mkdir()
        for name in ('sources.json','catalog.json'):
            (d/name).write_bytes((feeds.ROOT/name).read_bytes())
        with patch.object(feeds,'ROOT',d):
            err=lambda n:HTTPError('https://bestcf.pages.dev/',n,'',{},None)
            op.return_value.open.side_effect=[err(403)]
            self.assertEqual(feeds.refresh(out)['attempts'][0]['http'],403)
            r=MagicMock();r.__enter__.return_value=r;r.status=200;r.read.return_value=b'https://bestcf.pages.dev/demo/one.txt'
            op.return_value.open.side_effect=[err(503),r,r]
            self.assertEqual(feeds.refresh(out)['new_enabled'],0)
            self.assertEqual(feeds.refresh(out)['new_enabled'],0)
