"""Synthetic local-only fixtures. No live network calls."""
from pathlib import Path
import json
from export_ips import export

def sample(root):
    d=root/'results'
    d.mkdir()
    keys=[f'1.1.{i}.1:443' for i in range(120)]
    rows={k:dict(colo=['HKG','NRT','LAX','SIN'][i%4],ms=100+i,success=1,stability=.9,body_samples=3,mbps=5) for i,k in enumerate(keys)}
    (d/'speed-results.json').write_text(json.dumps(rows))
    (d/'all-ranked.txt').write_text('\n'.join(keys))
    (d/'top10.txt').write_text('\n'.join(keys[:10]))
    export(d,root)
    return root/'BestCF-IP.zip'

def replay_data(d):
    d.mkdir()
    keys=[f'1.1.{i//250}.{1+i%250}' for i in range(1399)]
    (d/'collected-ips.txt').write_text(''.join(k+':443\n' for k in keys))
    (d/'cfbestip-connectivity.csv').write_text('IP地址,端口,延迟(ms),地区,数据中心,城市\n'+''.join(k+',443,20,Asia,HKG,HK\n' for k in keys[:1216]),encoding='utf8')
