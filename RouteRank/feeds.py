import hashlib, json, re, html, time
from urllib.request import urlopen
from urllib.parse import urlsplit
from pathlib import Path
from local import read,save,ROOT

def discover(urls,registry):
    known={x['url'] for x in registry}
    report=[]
    for u in sorted(set(urls)-known):
        if re.search(r'ipv6|cfv6|/domain/|/warp/|/entryip/',u,re.I):
            state='other-type'
        elif not (u.startswith('https://bestcf.pages.dev/') or u.startswith('https://raw.githubusercontent.com/LancelotRar/best-cf-ips/')):
            state='review'
        else:
            state='new'
            registry.append(dict(id='auto-'+hashlib.sha256(u.encode()).hexdigest()[:16],name=u,url=u,
                                 group='discovered',enabled=True,default_port=443))
        report.append(dict(url=u,status=state))
    return report

def refresh(d):
    cfg=json.loads(read(ROOT/'sources.json'))
    reg=cfg['sources']
    urls=json.loads(read(ROOT/'catalog.json'))
    try:
        with urlopen('https://bestcf.pages.dev/',timeout=10) as r:
            page=html.unescape(r.read(4000000).decode('utf8','replace'))
        urls+=re.findall(r'https://[\w.-]+/[\w./-]+\.txt(?![?\w])',page)
    except OSError as e: print('Catalog fallback:',type(e).__name__)
    extra=ROOT/'discovered.json'
    if extra.exists(): urls+=json.loads(read(extra))
    report=discover(urls,reg)
    save(extra,sorted(set(urls)))
    save(d/'discovery.json',report)
    save(d/'sources.json',cfg)

def health(d):
    db=ROOT/'health.json'
    history=json.loads(read(db)) if db.exists() else {}
    for x in json.loads(read(d/'data/collected-ips.json'))['sources']:
        h=history.setdefault(x['id'],dict(attempts=0,failures=0))
        h['attempts']+=1
        h['failures']=0 if x['count'] else h['failures']+1
        h.update(url=x['url'],count=x['count'],error=x['error'],
                 state='ok' if x['count'] else 'unstable' if h['failures']<3 else 'repeated failures')
    save(db,history)
    save(d/'health.json',history)
