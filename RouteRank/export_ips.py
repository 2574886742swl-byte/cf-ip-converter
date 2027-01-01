import json,ipaddress,shutil,tempfile,zipfile
from pathlib import Path
from collections import defaultdict
from portal import place
ROOT=Path(__file__).resolve().parent

def export(out,ROOT=ROOT):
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
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        site=Path(tmp)/'site'
        site.mkdir()
        for key,items in lists.items():
            (site/(key+'.txt')).write_bytes(('\n'.join(lines[k] for k in items)+'\n').encode())
        (site/'_headers').write_text('/*\n  Content-Type: text/plain; charset=utf-8\n  Cache-Control: public, max-age=300\n',encoding='ascii')
        archive=Path(tmp)/'BestCF-IP.zip'
        with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for p in sorted(site.iterdir()): z.write(p,p.name)
        archive.replace(ROOT/'BestCF-IP.zip')
        shutil.copyfile(site/'mix.txt',ROOT/'mix.txt')
    print('IP lists: BestCF-IP.zip / mix.txt')
if __name__=='__main__':
    paths=sorted((ROOT/'runs').glob('*/results/all-ranked.txt'))
    if not paths: raise SystemExit('Run run.bat first.')
    export(paths[-1].parent)
