import html
import http.client
import json
import re
import time
from html.parser import HTMLParser
from urllib.parse import urldefrag, urljoin, urlsplit
from local import read,save,ROOT

def discover(urls,registry):
    from source_policy import apply_policy
    return apply_policy(urls,registry)

def extract_catalog(html_text):
    """Read whole TXT link targets; unknown targets still go through source review."""
    from source_policy import public_https_url

    found = set()
    def add(raw, relative=False):
        if not raw or len(raw) > 4096: return
        try:
            full = urljoin('https://bestcf.pages.dev/', raw) if relative else raw
            url, _ = urldefrag(full)
            if public_https_url(url) and urlsplit(url).path.lower().endswith('.txt'):
                found.add(url)
        except ValueError:
            return  # malformed link, never truncate to a seemingly valid suffix

    class Links(HTMLParser):
        def handle_starttag(self, tag, attrs):
            if tag == 'a':
                for key, val in attrs:
                    if key == 'href': add(val, True)

    parser = Links()
    try:
        parser.feed(html_text)
        parser.close()
    except (AssertionError, ValueError):
        pass  # tolerate malformed markup; literal URLs are still independently reviewed
    # The current landing page also generates links from inline JS strings.
    for raw in re.findall(r"""https://[^\s"'<>\\\x00-\x1f]+""", html.unescape(html_text)):
        add(raw if '?' in raw or '#' in raw else raw.rstrip('.,;)]}'))
    return found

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
            req=Request('https://bestcf.pages.dev/',headers={'User-Agent':'RouteRank (reviewed catalog reader)','Accept':'text/html'})
            with client.open(req,timeout=10) as r:
                buf=r.read(4000001)
                if len(buf)>4000000:
                    checks.append(dict(http=r.status,error='catalog_too_large')); break
                found=extract_catalog(buf.decode('utf8','replace'))
                checks.append(dict(http=r.status,links=len(found)))
                print(f'BestCF 首页 HTTP {r.status}，识别到 {len(found)} 个 TXT 链接',flush=True)
            break
        except HTTPError as e:
            checks.append(dict(http=e.code,retry_after=e.headers.get('Retry-After') if e.headers else None))
            print('BestCF 首页 HTTP',e.code,flush=True)
            e.close()
            if e.code not in (408,500,502,503,504) or checks[-1]['retry_after']: break
        except (OSError, http.client.HTTPException) as e:
            detail=type(getattr(e,'reason',e)).__name__
            checks.append(dict(error=detail))
            print('BestCF 首页失败',detail,flush=True)
        if not attempt: time.sleep(2)
    added=found-prior
    report=discover(urls|found|set(json.loads(read(ROOT/'catalog.json'))),reg)
    enabled=sum(x['url'] in added and x['enabled'] for x in report)
    rec=dict(attempts=checks,fallback=not found,new_links=len(added),new_enabled=enabled)
    save(d/'catalog-status.json',rec)
    if not found: print('未获取有效目录，继续沿用已知来源。',flush=True)
    else: print(f'首次发现 {len(added)} 个链接，其中新增启用 {enabled} 个来源。',flush=True)
    save(extra,sorted(urls|found))
    save(d/'discovery.json',report)
    save(d/'sources.json',cfg)
    return rec

def health(d):
    """Persist live attempts separately from stale-cache and deliberately skipped tiers."""
    db=ROOT/'health.json'
    history=json.loads(read(db)) if db.exists() else {}
    data=json.loads(read(d/'data/collected-ips.json'))
    cache_dates=data.get('cache_dates',{})
    for x in data['sources']:
        h=history.setdefault(x['id'],dict(attempts=0,failures=0))
        h['attempts']+=1
        h['failures']=0 if x['count'] else h['failures']+1
        cache=cache_dates.get(x['id'])
        h.pop('covered_by',None)
        h.update(url=x['url'],count=x['count'],error=x.get('error'),cached_at=cache,
                 last_action='attempted',
                 state='ok' if x['count'] else 'cached' if cache else 'unstable' if h['failures']<3 else 'repeated failures')
    for x in data.get('standby_sources',[]):
        h=history.setdefault(x['id'],dict(attempts=0,failures=0))
        # Not an attempt. Preserve previous attempts and failures unchanged.
        h.update(url=x['url'],last_action='standby',covered_by=x['covered_by'])
    save(db,history)
    save(d/'health.json',history)
