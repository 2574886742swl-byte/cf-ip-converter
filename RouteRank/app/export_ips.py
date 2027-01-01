import hashlib,json,ipaddress,shutil,tempfile,zipfile
from pathlib import Path
from collections import defaultdict
from portal import place
ROOT=Path(__file__).resolve().parent
# Installed sources live under app/; standalone run copies remain flat.
if ROOT.name == 'app' and (ROOT.parent/'RouteRank.pyw').is_file():
    ROOT = ROOT.parent

def export(out,ROOT=ROOT):
    from history_db import completed, is_run_name, latest_result, quick_rows, scan
    from local import save
    # Never republish an old or uncommitted result, reviving a route a later
    # batch evicted. Non-timestamp imports are accepted only on an empty history.
    if out.parent.parent.resolve() != (ROOT/'runs').resolve() or out.name != 'results':
        raise ValueError('不是此工作区的测速结果。')
    managed=is_run_name(out.parent)
    if managed:
        if out.resolve() != latest_result(ROOT).resolve():
            raise ValueError('只能从最新的完整批次导出，当前榜单保持不变。')
    elif completed(ROOT) or not (out.parent/'outcomes.json').is_file():
        raise ValueError('无法用旧批次或未完成的批次覆盖当前榜单。')
    rows=json.loads((out/'speed-results.json').read_text(encoding='utf-8-sig'))
    order=(out/'all-ranked.txt').read_text(encoding='utf-8-sig').splitlines()
    if not order or len(set(order))!=len(order): raise ValueError('Invalid ranking')
    groups=defaultdict(list)
    lines={}
    for k in order:
        ip,port=k.split(':')
        if not ipaddress.IPv4Address(ip).is_global or not 1<=int(port)<=65535: raise ValueError('Invalid address')
        row=rows[k]
        code,name,colo=place(row)
        groups[code].append(k)
        lines[k]=f"{k}#RouteRank | {name} | {colo} | {row['ms']:.0f}ms | {row['success']:.0%}"
    top=(out/'top10.txt').read_text(encoding='utf-8-sig').splitlines()
    mixed=list(dict.fromkeys(top+[g[0] for g in groups.values()]+order))[:30]
    lists={'all':order,'top10':top,'top30':order[:30],'mix':mixed}
    for code,g in groups.items(): lists[code]=g[:10]
    from categories import build
    if any('stability' not in row for row in rows.values()):
        import csv
        with (out/'ranking.csv').open(encoding='utf-8-sig',newline='') as fh:
            for r in csv.DictReader(fh):
                rows[r['endpoint']].update({f:float(r[f]) for f in ('stability','body_samples','mbps')})
    lists.update(build(order,rows,mixed))
    pool=scan(ROOT)
    if managed:
        if any(k not in pool or pool[k]['seen']!=out.parent.name for k in order):
            raise ValueError('本轮榜单与观测记录不一致，已保留原导出。')
    else:
        for k in order:
            pool[k]=dict(rows[k],weight=rows[k].get('score',0),seen=out.parent.name)
    ranked=sorted(pool,key=lambda k:(-pool[k]['weight'],k))
    groups.clear()
    for k in ranked:
        row=pool[k]
        code,name,colo=place(row)
        groups[code].append(k)
        if k not in lines:
            lines[k]=f"{k}#RouteRank | {name} | {colo} | {row['ms']:.0f}ms | {row['success']:.0%}"
    lists['latest']=order
    lists['all']=ranked
    for code,g in groups.items(): lists[code]=g[:10]
    quick=quick_rows(out.parent)
    if quick: lists['quick']=sorted(quick,key=lambda k:(quick[k]['ttfb'],k))
    def render_line(key,k):
        if key!='quick': return lines[k]
        row=quick[k]
        _,name,colo=place(row)
        return f"{k}#初筛 | {name} | {colo} | {row['ttfb']:.0f}ms"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        site=Path(tmp)/'site'
        site.mkdir()
        for key,items in lists.items():
            (site/(key+'.txt')).write_bytes(('\n'.join(render_line(key,k) for k in items)+'\n').encode())
        (site/'_headers').write_text('/*\n  Content-Type: text/plain; charset=utf-8\n  Cache-Control: public, max-age=300\n',encoding='ascii')
        archive=Path(tmp)/'BestCF-IP.zip'
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(site.iterdir()): z.write(p,p.name)
        # Hash the exact archive we are about to install, not a file that a
        # simultaneous export might replace before it is hashed.
        digest=hashlib.sha256(archive.read_bytes()).hexdigest()
        archive.replace(ROOT/'BestCF-IP.zip')
        # This sidecar stays local. Audits must validate its digest before using
        # it, since the ZIP and the sidecar may be updated independently.
        save(ROOT/'export-provenance.json',dict(run=out.parent.name,sha256=digest))
        shutil.copyfile(site/'mix.txt',ROOT/'mix.txt')
    save(ROOT/'history-db.json',pool)
    print(f'历史合格 {len(pool)} · 本轮合格 {len(order)} · 初筛通过 {len(quick)}',flush=True)
    print('IP lists: BestCF-IP.zip / mix.txt')
if __name__=='__main__':
    from history_db import latest_result
    try:
        export(latest_result(ROOT))
    except ValueError as err:
        raise SystemExit(str(err)) from None
