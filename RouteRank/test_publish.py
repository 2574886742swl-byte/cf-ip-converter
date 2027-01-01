import unittest,tempfile,subprocess,zipfile
from pathlib import Path
from unittest.mock import patch
from publish import publish,validated
class Publish(unittest.TestCase):
 def test_local(self):
    from fixtures import sample
    with tempfile.TemporaryDirectory() as t:
        src=sample(Path(t))
        remote=Path(t)/'repo'
        def g(*args):
            return subprocess.check_output(['git','-C',str(remote),*args]).strip()
        remote.mkdir()
        g('init','-q','-b','main')
        (remote/'README').write_text('keep')
        g('add','README')
        g('-c','user.name=test','-c','user.email=test@example.org','commit','-qm','seed')
        g('checkout','-qb','other')
        url=remote.as_uri()
        first=publish(src,url)
        self.assertEqual(first,publish(src,url))
        self.assertIn(b'/daily.txt',g('show','main:output/README.md'))
        self.assertEqual(g('show','main:README'),b'keep')
        self.assertEqual(g('show','main:output/mix.txt'),validated(src)['mix.txt'].strip())
        bad=Path(t)/'bad.zip'
        with zipfile.ZipFile(bad,'w') as z: z.writestr('template.txt','dummy')
        with self.assertRaises(ValueError): publish(bad,url)
        reduced=Path(t)/'small.zip'
        with zipfile.ZipFile(reduced,'w') as z:
            for n,b in validated(src).items():
                if n!='HK.txt': z.writestr(n,b)
        original=subprocess.run
        def race(args,**kw):
            if args[3]=='push':
                g('branch','-f','main','other')
                g('checkout','-q','other')
                g('-c','user.name=test','-c','user.email=test@example.org','commit','--allow-empty','-qm','concurrent')
                g('branch','-f','main','other')
            return original(args,**kw)
        with patch('subprocess.run',side_effect=race), self.assertRaises(subprocess.CalledProcessError): publish(reduced,url)
        self.assertEqual(g('log','-1','--format=%s','main'),b'concurrent')
