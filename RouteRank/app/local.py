"""Windows ranking pipeline with optional Git publication."""
import base64, csv, http.client, ipaddress, json, math, os, re, shutil
import socket, ssl, statistics, subprocess, sys, time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.parse import urlsplit, quote
from datetime import datetime

ROOT = Path(__file__).resolve().parent
# Installed sources live under app/; standalone run copies remain flat.
if ROOT.name == 'app' and (ROOT.parent/'RouteRank.pyw').is_file():
    ROOT = ROOT.parent
RUNS = ROOT/'runs'

HOST = 'speed.cloudflare.com'
TLS = ssl.create_default_context()
def read(p):
    return p.read_text(encoding='utf-8-sig')
def write(p,s):
    t=p.with_suffix(p.suffix+'.tmp')
    t.write_text(s,encoding='utf8')
    t.replace(p)
def save(p,x):
    write(p,json.dumps(x,ensure_ascii=False,indent=2))
def endpoint(ip,port):
    a=ipaddress.IPv4Address(ip)
    if not a.is_global or a.is_multicast or not 0<int(port)<65536:
        raise ValueError('Invalid public endpoint '+str(ip))
    return f'{a}:{int(port)}'

def audit(d):
    data=d/'data'
    pool={}
    for line in read(data/'collected-ips.txt').splitlines():
        if line.strip():
            pool[endpoint(*line.split('#')[0].strip().split(':'))]=line
    meta=data/'collected-ips.json'
    details={}
    if meta.exists():
        details={endpoint(x['ip'],x['port']):x for x in json.loads(read(meta))['records']}
        if details.keys()!=pool.keys():
            raise ValueError('JSON and TXT are from different collections')
    ok={}
    with (data/'cfbestip-connectivity.csv').open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            k=endpoint(row['IP地址'],row['端口'])
            if k not in pool or k in ok:
                raise ValueError('Foreign or duplicate CSV entry '+k)
            ok[k]=dict(ms=float(row['延迟(ms)']),region=row['地区'],colo=row['数据中心'],
                       city=row['城市'],source=details.get(k,{'label':pool[k]}))
    missing=[pool[k] for k in pool if k not in ok]
    write(d/'not-in-csv.txt',''.join(x+'\n' for x in missing))
    summary=dict(candidates=len(pool),ips=len({k.split(':')[0] for k in pool}),
                 returned=len(ok),absent=len(missing),source_json=meta.exists())
    print(summary)
    older=[x for x in sorted(RUNS.glob('*/data/collected-ips.txt')) if x.parent.parent<d and (x.parent.parent/'audit.json').exists()]
    if older:
        prev={line.partition('#')[0].strip() for line in read(older[-1]).splitlines() if line.strip()}
        save(d/'changes.json',dict(previous=older[-1].parent.parent.name,
             added=sorted(pool.keys()-prev),removed=sorted(prev-pool.keys())))
    save(d/'audit.json',summary)
    if not ok: raise ValueError('No connectivity results')
    return pool,ok

def measure(k,size):
    ip,port=k.split(':')
    start=time.monotonic()
    try:
        with socket.create_connection((ip,int(port)),timeout=3) as raw:
            tcp=time.monotonic()
            with TLS.wrap_socket(raw,server_hostname=HOST) as s:
                handshake=time.monotonic()
                s.sendall(f'GET /__down?bytes={size} HTTP/1.1\r\nHost: {HOST}\r\nAccept-Encoding: identity\r\nConnection: close\r\n\r\n'.encode())
                with http.client.HTTPResponse(s) as r:
                    r.begin()
                    if r.status!=200: return {'error':'HTTP '+str(r.status)}
                    first=time.monotonic()
                    n=0
                    while n<size:
                        left=9-(time.monotonic()-start)
                        if left<=0: raise TimeoutError()
                        s.settimeout(min(3,left))
                        b=r.read1(min(65536,size-n))
                        if not b: return {'error':'short body'}
                        n+=len(b)
                    end=time.monotonic()
                    elapsed=end-start
                    duration=end-first
                    return dict(tcp_ms=round(1000*(tcp-start)),tls_ms=round(1000*(handshake-tcp)),
                                headers_ms=round(1000*(first-handshake)),body_ms=round(1000*duration,2),
                                body_mbps=round(n*8/duration/1e6,4) if duration>=.01 else None,
                                mbps=round(8*n/elapsed/1e6,4),ttfb=round(1000*(first-start)),colo=r.getheader("CF-Ray","").split("-")[-1][:5])
    except (OSError,http.client.HTTPException,ValueError) as e:
        return {'error':type(e).__name__}

def stage(d,name,keys,size,workers):
    p=d/(name+'.jsonl')
    results={}
    if p.exists():
        for line in read(p).splitlines():
            try:
                k,v=json.loads(line)
                results[k]=v
            except ValueError: pass
    todo=[k for k in keys if k not in results]
    start=time.monotonic()
    if todo: print(name,len(results),"/",len(keys),flush=True)
    print(name,len(todo),'remaining, requested MB',round(len(todo)*size/1e6,2),flush=True)
    with p.open('a',encoding='utf8') as f, ThreadPoolExecutor(workers) as ex:
        f.write('\n')
        jobs={ex.submit(measure,k,size):k for k in todo}
        try:
            for job in as_completed(jobs):
                k=jobs[job]
                results[k]=job.result()
                f.write(json.dumps([k,results[k]])+'\n')
                f.flush()
                if len(results)%5==0 or len(results)==len(keys): print(name,len(results),'/',len(keys),flush=True)
        except KeyboardInterrupt:
            for job in jobs: job.cancel()
            raise
    if todo:
        with (d/'timing.jsonl').open('a',encoding='utf8') as f:
            print(json.dumps(dict(stage=name,requests=len(todo),seconds=round(time.monotonic()-start,2))),file=f)
    return results

def diversify(keys):
    groups={}
    for k in keys: groups.setdefault(k.rsplit('.',1)[0],[]).append(k)
    return [g[i] for i in range(max(map(len,groups.values()),default=0)) for g in groups.values() if len(g)>i]

def subscription(template,keys,labels=None):
    links=[]
    for i,k in enumerate(keys,1):
        label=labels[k] if labels else f'CF-{i:02d}'
        if template.startswith('vless://'):
            u=urlsplit(template)
            if not u.username or not u.hostname: raise ValueError()
            links.append(u._replace(netloc=u.netloc.rsplit('@',1)[0]+'@'+k,fragment=quote(label)).geturl())
        elif template.startswith('vmess://'):
            v=json.loads(base64.urlsafe_b64decode(template[8:]+'==='))
            if not v.get('id'): raise ValueError()
            v['add'],v['port']=k.split(':')
            v['ps']=label
            links.append('vmess://'+base64.b64encode(json.dumps(v).encode()).decode())
        else: raise ValueError()
    return base64.b64encode('\n'.join(links).encode()).decode()

def rank(d,pool,ok,cfg):
    from history_db import completed, recent_observations
    batches=completed(ROOT)
    if batches and batches[-1]>d:
        raise ValueError('已有更新的完整批次，不能用旧任务覆盖当前榜单。')
    quick=stage(d,'quick',diversify(list(ok)),cfg['quick_bytes'],cfg['quick_workers'])
    for k,v in quick.items():
        if 'ttfb' in v and k in ok:
            ok[k]['ms']=v['ttfb']
            ok[k]['colo']=v.get('colo','')
    from shortlist import select
    plan=d/'selected.json'
    if plan.exists():
        passed=json.loads(read(plan))
    else:
        previous={}
        for batch in batches:
            if batch<d and (batch/'selected.json').is_file():
                for k in json.loads(read(batch/'selected.json')): previous[k]=batch.name
        passed=select({k:quick[k] for k in ok},cfg.get('limit',0),cfg.get('rotation',0),previous,cfg['quick_bytes'])
        save(plan,passed)
    set_passed=set(passed)
    waiting=[k for k in ok if 'mbps' in quick[k] and k not in set_passed]
    write(d/'deferred.txt',''.join(k+'\n' for k in waiting))
    print('Finalists:',len(passed),'Deferred:',len(waiting),flush=True)
    rounds=[stage(d,'round-'+str(i+1),diversify(passed[i:]+passed[:i]),cfg['bytes'],cfg['workers']) for i in range(cfg['rounds'])]
    past=recent_observations(ROOT,d,passed)
    # Missing from a reused CSV is unknown, not a fresh failure. Deferred quick
    # passes are unknown too; only explicit measurements may evict a route.
    outcomes={k:0 for k,v in quick.items() if k in pool and 'error' in v}
    rows={}
    for k in passed:
        samples=[r[k] for r in rounds if 'mbps' in r[k]]
        rate=len(samples)/len(rounds)
        outcomes[k]=rate
        if rate<2/3: continue
        from metrics import score
        rows[k]={**ok[k],**score(samples,rate,past[k],cfg['bytes'])}
    order=sorted(rows,key=lambda k:(-rows[k]['score'],-rows[k]['mbps'],k))
    out=d/'results'
    out.mkdir(exist_ok=True)
    if not order: raise ValueError('No qualified endpoints. Check quick/round logs. Previous results preserved.')
    save(out/'speed-results.json',{k:rows[k] for k in order})
    def export(name,keys):
        write(out/(name+'.txt'),''.join(k+'\n' for k in keys))
    export('all-ranked',order)
    picks=diversify(order)
    for n in (10,20,50): export('top'+str(n),picks[:n])
    for label,field in [('speed','mbps'),('stable','stability')]:
        export('top-'+label,sorted(order,key=lambda k:-rows[k][field])[:10])
    (out/'by-region').mkdir(exist_ok=True)
    for region in set(x['region'] for x in rows.values()):
        export('by-region/region-'+re.sub(r'[^\w-]','_',region or 'unknown'),[k for k in order if rows[k]['region']==region])
    with (out/'ranking.csv').open('w',encoding='utf-8-sig',newline='') as f:
        fields=['score','success','stability','mbps','effective_mbps','body_samples','ms','colo','region','history_runs']
        w=csv.writer(f)
        w.writerow(['endpoint']+fields)
        for k in order: w.writerow([k]+[rows[k][x] for x in fields])
    if cfg.get('deep',0):
        targets=picks[:cfg['deep']]
        best={}
        for size in [524288,2097152,4194304]:
            if not targets: break
            measured=stage(d,'deep-'+str(size),targets,size,1)
            for k in targets:
                x=measured[k]
                if x.get('body_mbps'): best[k]=dict(size=size,**x)
            targets=[k for k in targets if measured[k].get('body_ms',9999)<750]
        save(out/'deep.json',best)
        export('deep-speed',sorted(best,key=lambda k:-best[k]['body_mbps']))
    save(d/'outcomes.json',outcomes)
    from export_ips import export
    export(out,ROOT)
    for name in ['top10.txt','ranking.csv','all-ranked.txt']:
        write(ROOT/name,read(out/name))
    write(ROOT/'latest.txt',str(out))
    print('Qualified:',len(order),'Results:',out)
    generate(out)

def generate(out):
    from verify import node,check
    t=ROOT/'template.txt'
    if not t.exists() or not read(t).strip():
        print('优选源已生成。未配置个人模板，跳过可选的本机节点订阅。')
        return
    template=read(t).strip()
    keys=diversify(read(out/'all-ranked.txt').splitlines())
    cfg=json.loads(read(ROOT/'settings.json'))
    import portal
    rows=json.loads(read(out/'speed-results.json'))
    original=keys
    keys=portal.candidates(keys,rows)
    if cfg.get('verify',True):
        exe=ROOT/'mihomo.exe'
        if not exe.exists(): raise FileNotFoundError('Need mihomo.exe for verification. Ranking saved.')
        try: nodes=[node(template,k) for k in keys[:40]]
        except Exception: raise ValueError('Expected one TLS + WS template with Host and UUID') from None
        selected=[]
        log={}
        for k,n in zip(keys,nodes):
            print('Proxy check',k,flush=True)
            log[k]=check(exe,n)
            save(out/'proxy-checks.json',log)
            if log[k] is not None: selected.append(k)
            if len(selected)>=10 and len(log)>=min(len(keys),24): break
        if not selected: raise ValueError('No proxy verified. Previous subscription retained.')
        keys=selected
    else:
        print('WARNING: proxy checks disabled.')
    valid=set(keys)
    keys=[k for k in original if k in valid]
    try: portal.publish(ROOT,template,keys,rows,subscription,cfg.get('verify',True),out.parent.name)
    except (ValueError,KeyError,TypeError): raise ValueError('Check template.txt and local-token.txt') from None
    save(ROOT/'subscription-status.json',dict(run=out.parent.name,verified=cfg.get('verify',True),keys=keys))
    print('Updated subscription.txt')

def fresh(d,cfg):
    pool={}
    for line in read(d/'data/collected-ips.txt').splitlines():
        pool[endpoint(*line.partition('#')[0].split(':'))]=line
    quick=stage(d,'quick',diversify(list(pool)),cfg['quick_bytes'],cfg['quick_workers'])
    records=json.loads(read(d/'data/collected-ips.json'))['records']
    with (d/'data/cfbestip-connectivity.csv').open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow(['IP地址','端口','延迟(ms)','地区','数据中心','城市'])
        for x in records:
            v=quick[endpoint(x['ip'],x['port'])]
            if 'mbps' in v:
                w.writerow([x['ip'],x['port'],v['ttfb'],'+'.join(x['regions']) or 'unknown',v.get('colo',''),''])

def main(mode):
    import feeds, network_mode
    if mode=='source-audit':
        from source_audit import audit as audit_sources
        return audit_sources(ROOT)
    if mode=='catalog':
        folder=RUNS/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        folder.mkdir(parents=True)
        rec=feeds.refresh(folder)
        if rec['fallback']: raise RuntimeError('首页未更新，已保留原目录。详情见 catalog-status.json')
        return
    if mode=='publish':
        from publish import publish
        return publish(ROOT/'BestCF-IP.zip')
    full=mode=="full"
    if full: mode="run"
    if mode=='subscribe':
        from history_db import latest_result
        return generate(latest_result(ROOT))
    active=ROOT/'active.txt'
    if mode=='resume':
        from history_db import completed
        d=RUNS/read(active).strip()
        batches=completed(ROOT)
        if batches and batches[-1]>d:
            raise ValueError('已有更新的完整批次，不能续测旧任务覆盖当前榜单。')
        cfg=json.loads(read(d/'settings.json'))
        mode=read(d/'mode')
    else:
        d=RUNS/datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        (d/'data').mkdir(parents=True)
        cfg=json.loads(read(ROOT/'settings.json'))
        if full: cfg['limit']=0
        save(d/'settings.json',cfg)
        write(d/'mode',mode)
        if mode in ('run','check'):
            addr=network_mode.proxy()
            print('采集代理',addr or '未检测到本机 HTTP 代理',flush=True)
            feeds.refresh(d)
            collector=ROOT/'app'/'collect.py'
            if not collector.is_file(): collector=ROOT/'collect.py'
            shutil.copy(collector,d)
            rc=subprocess.run([sys.executable,'collect.py'],cwd=d,env={**os.environ,'RR_LOOPBACK':addr})
            if (d/'data/collected-ips.json').exists(): feeds.health(d)
            stats=json.loads(read(d/'data/collected-ips.json'))
            report={k:stats[k] for k in ('successful_sources','enabled_source_count','cached_count')}
            report.update(attempted_source_count=stats.get('attempted_source_count',stats['enabled_source_count']),
                          standby_count=stats.get('standby_count',0))
            save(ROOT/'source-report.json',report)
            if mode=='check':
                try: print(network_mode.guard(stats),flush=True)
                except RuntimeError as e: print('来源提醒：',e,flush=True)
            else: print(network_mode.guard(stats),flush=True)
            if mode=='check':
                from source_audit import audit as audit_sources
                audit_sources(ROOT)
                return
            rc.check_returncode()
        else:
            source=ROOT/'data'
            if not (source/'cfbestip-connectivity.csv').exists():
                prior=sorted(RUNS.glob('*/data/cfbestip-connectivity.csv'))
                if not prior: raise SystemExit('Run run.bat first.')
                source=prior[-1].parent
            for p in source.glob('*'):
                if p.name in ('collected-ips.txt','collected-ips.json','cfbestip-connectivity.csv'): shutil.copy(p,d/'data')
    if mode=='audit': return audit(d)
    if cfg['rounds']<3 or min(cfg['bytes'],cfg['quick_bytes'])<1: raise ValueError('Check settings')
    write(active,d.name)
    if (d/'data/collected-ips.json').exists():
        source_info=json.loads(read(d/'data/collected-ips.json'))
        if 'sources' in source_info: network_mode.guard(source_info)
    print('测速使用原生套接字，未指定 HTTP 代理。请确认 TUN 已关闭。',flush=True)
    if mode=='run': fresh(d,cfg)
    pool,ok=audit(d)
    rank(d,pool,ok,cfg)
    from source_audit import audit as audit_sources
    audit_sources(ROOT)

if __name__=='__main__':
    import contextlib
    lock=(ROOT/'running.lock').open('a+')
    if os.name=='nt':
        import msvcrt
        lock.seek(0)
        try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError: sys.exit('RouteRank is already running.')
    mode=sys.argv[1] if len(sys.argv)>1 else 'run'
    def sync(task='run'):
        main(task)
        main('publish')
    if mode=='sync': sync()
    elif mode in ('auto','sync-auto'):
        while True:
            try:
                from history_db import full_due
                task='full' if full_due(ROOT) else 'run'
                print('计划任务：'+('每周全量' if task=='full' else '每日增量'),flush=True)
                sync(task) if mode=='sync-auto' else main(task)
            except Exception as err: print('Update failed:',err)
            print('Next update in 24 hours. Ctrl+C to stop.',flush=True)
            time.sleep(86400)
    else: main(mode)
