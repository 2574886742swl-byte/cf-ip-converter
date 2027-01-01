"""Publish only the exported plaintext IP feeds; use Git's local sign-in."""
import ipaddress,re,subprocess,tempfile,zipfile,shutil
from pathlib import Path
from portal import places
REMOTE='https://github.com/2574886742swl-byte/cf-ip-converter.git'
ALLOWED={x[0]+'.txt' for x in places.values()}|{'OTHER.txt','mix.txt','all.txt','top10.txt','top30.txt'}
from categories import NAMES
ALLOWED.update({'latest.txt','quick.txt'})
ALLOWED.update(n+'.txt' for n in NAMES)
def validated(path):
    data={}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            if name=='_headers': continue
            if name not in ALLOWED or name in data: raise ValueError('Unexpected filename')
            buf=z.read(name)
            if not buf: raise ValueError('Empty list')
            seen=set()
            for line in buf.decode().splitlines():
                m=re.fullmatch(r'([0-9.]+):([0-9]{1,5})#RouteRank \| ([一-鿿]+) \| ([A-Z]{3}) \| [0-9]+ms \| ([0-9]{1,3})%',line)
                if name=='quick.txt':
                    m=re.fullmatch(r'([0-9.]+):([0-9]{1,5})#初筛 \| ([一-鿿]+) \| ([A-Z]{3}) \| [0-9]+ms',line)
                    if not m: raise ValueError('Invalid quick feed')
                    ip,port,label,colo=m.groups()
                    rate=0
                else:
                    if not m: raise ValueError('Unexpected feed format')
                    ip,port,label,colo,rate=m.groups()
                code,expected=places.get(colo,('OTHER','其他'))
                if label!=expected or int(rate)>100 or not 1<=int(port)<=65535 or not ipaddress.IPv4Address(ip).is_global or ip in ('0.0.0.0',): raise ValueError('Invalid entry')
                if len(name)==6 and name!=code+'.txt': raise ValueError('Region mismatch')
                if (ip,port) in seen: raise ValueError('Duplicate entry')
                seen.add((ip,port))
            data[name]=buf
    if not {'mix.txt','top10.txt','top30.txt','all.txt'}<=data.keys() or len(data['mix.txt'].splitlines())<10: raise ValueError('Too few results; previous feeds retained')
    allrows=set(data['all.txt'].splitlines())
    if any(not set(v.splitlines())<=allrows for n,v in data.items() if n!='quick.txt'): raise ValueError('Inconsistent feeds')
    return data

def publish(path,remote=REMOTE):
    from directory import render
    data=validated(path)
    from network_mode import proxy
    addr=proxy() if remote==REMOTE else ''
    data["README.md"]=render(data)
    if not shutil.which('git'): raise RuntimeError('Install Git for Windows, then retry publish.bat')
    with tempfile.TemporaryDirectory() as tmp:
        def git(*args,buf=None):
            return subprocess.run(['git','-C',tmp,*(['-c','http.proxy='+addr] if addr else []),*args],input=buf,stdout=subprocess.PIPE,check=True).stdout.decode().strip()
        git('init','-q')
        git('remote','add','origin',remote)
        git('fetch','-q','--depth=1','origin','refs/heads/main')
        parent=git('rev-parse','FETCH_HEAD')
        git('read-tree',parent)
        tracked=set(git('ls-tree','--name-only',parent+':output').splitlines()) if git('ls-tree',parent,'output') else set()
        for name in (tracked&ALLOWED)-data.keys():
            git('update-index','--force-remove','--','output/'+name)
        for name,content in data.items():
            blob=git('hash-object','-w','--stdin',buf=content)
            git('update-index','--add','--cacheinfo','100644',blob,'output/'+name)
        tree=git('write-tree')
        if tree==git('rev-parse',parent+'^{tree}'):
            print('No feed changes.')
            return parent
        head=git('-c','user.name=RouteRank','-c','user.email=routerank@users.noreply.github.com','commit-tree',tree,'-p',parent,'-m','Refresh RouteRank IP lists')
        git('push','origin',head+':refs/heads/main')
        print('Published',head)
        return head
