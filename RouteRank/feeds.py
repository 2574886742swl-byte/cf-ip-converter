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
    from network_mode import opener,proxy
    from urllib.error import HTTPError
    from urllib.request import Request
    cfg=json.loads(read(ROOT/'sources.json'))
    reg=cfg['sources']
    extra=ROOT/'discovered.json'
    known=set(json.loads(read(ROOT/'catalog.json')))|{s['url'] for s in reg}
    urls=set(json.loads(read(extra))) if extra.exists() else set()
    prior=known|urls
    found=set()
    checks=[]
    client=opener(proxy())
    for attempt in range(2):
        try:
            req=Request('https://bestcf.pages.dev/',headers={'User-Agent':'RouteRank/2.9 (catalog reader)','Accept':'text/html'})
            with client.open(req,timeout=10) as r:
                page=html.unescape(r.read(4000000).decode('utf8','replace'))
                found=set(re.findall(r'https://[\w.-]+/[\w./-]+\.txt(?![?\w])',page))
                checks.append(dict(http=r.status,links=len(found)))
                print(f'BestCF 首页 HTTP {r.status}，识别到 {len(found)} 个 TXT 链接',flush=True)
            break
        except HTTPError as e:
            checks.append(dict(http=e.code,retry_after=e.headers.get('Retry-After') if e.headers else None))
            print('BestCF 首页 HTTP',e.code,flush=True)
            e.close()
            if e.code not in (408,500,502,503,504) or checks[-1]['retry_after']: break
        except OSError as e:
            detail=type(getattr(e,'reason',e)).__name__
            checks.append(dict(error=detail))
            print('BestCF 首页失败',detail,flush=True)
        if not attempt: time.sleep(2)
    added=found-prior
    report=discover(urls|found|set(json.loads(read(ROOT/'catalog.json'))),reg)
    enabled=sum(x['url'] in added and x['status']=='new' for x in report)
    rec=dict(attempts=checks,fallback=not found,new_links=len(added),new_enabled=enabled)
    save(d/'catalog-status.json',rec)
    if not found: print('未获取有效目录，继续沿用已知来源。',flush=True)
    else: print(f'首次发现 {len(added)} 个链接，其中新增启用 {enabled} 个来源。',flush=True)
    save(extra,sorted(urls|found))
    save(d/'discovery.json',report)
    save(d/'sources.json',cfg)
    return rec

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
