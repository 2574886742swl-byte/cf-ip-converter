import os, json
from urllib import request
from urllib.parse import urlsplit
from pathlib import Path
ROOT=Path(__file__).resolve().parent
# Installed sources live under app/; standalone run copies remain flat.
if ROOT.name == 'app' and (ROOT.parent/'RouteRank.pyw').is_file():
    ROOT = ROOT.parent

def proxy():
    cfg=json.loads((ROOT/'settings.json').read_text(encoding='utf-8-sig'))
    port=int(cfg.get('proxy_port',0))
    if port:
        if not 1<=port<=65535: raise ValueError('Invalid proxy_port')
        return f'http://127.0.0.1:{port}'
    opts=[]
    if os.name=='nt':
        opts.append(request.getproxies_registry())
    opts.append(request.getproxies())
    for opt in opts:
        for key in ('https','http'):
            x=opt.get(key,'')
            if not x: continue
            try:
                p=urlsplit(x if '://' in x else 'http://'+x)
                if p.scheme=='http' and p.hostname in ('localhost','127.0.0.1') and p.port and not p.username:
                    return f'http://127.0.0.1:{p.port}'
            except ValueError: pass
    return ''

def opener(addr):
    return request.build_opener(request.ProxyHandler({'http':addr,'https':addr} if addr else {}))

def guard(data):
    ok=data['successful_sources']
    enabled=data['enabled_source_count']
    total=data.get('attempted_source_count',enabled)
    standby=data.get('standby_count',0)
    raw=[x for x in data['sources'] if x['url'].startswith('https://raw.githubusercontent.com/')]
    good=sum(bool(x['count']) for x in raw)
    msg=f"实时来源 {ok}/{total} · GitHub Raw {good}/{len(raw)} · 缓存补充 {data.get('cached_count',0)} 个源"
    if standby: msg+=f' · 已启用 {enabled} 个，其中 {standby} 个备用未请求'
    if total < 1 or ok<total*.75 or (raw and not good):
        raise RuntimeError(msg+'。来源异常，已在测速和发布前暂停。请检查 v2rayN 系统代理。')
    return msg

