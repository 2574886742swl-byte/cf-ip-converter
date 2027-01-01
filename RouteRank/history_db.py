"""Derived endpoint history. Only completed runs are considered."""
import json,re
from datetime import datetime,timedelta
from pathlib import Path

def load(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def stamp(d):
    return datetime.strptime(d.name,'%Y%m%d-%H%M%S-%f')

def completed(root):
    return [p.parent for p in sorted((root/'runs').glob('*/outcomes.json'))
            if re.fullmatch(r'\d{8}-\d{6}-\d{6}',p.parent.name)
            and (p.parent/'results'/'all-ranked.txt').is_file()]

def scan(root,now=None):
    now=now or datetime.now()
    days=int(load(root/'settings.json').get('history_days',14)) if (root/'settings.json').exists() else 14
    if not 1<=days<=90: raise ValueError('history_days must be 1..90')
    pool={}
    for d in completed(root):
        age=(now-stamp(d)).total_seconds()/86400
        if not 0<=age<days: continue
        outcomes=load(d/'outcomes.json')
        for k,v in outcomes.items():
            if v<2/3: pool.pop(k,None)
        for k,v in load(d/'results/speed-results.json').items():
            if outcomes.get(k,0)>=2/3:
                pool[k]={**{f:v[f] for f in ('score','success','ms','colo')},'seen':d.name,'weight':v['score']*.95**age}
    return pool

def full_due(root,now=None):
    now=now or datetime.now()
    batches=completed(root)
    if not batches: return False
    for d in reversed(batches):
        if (d/'settings.json').exists() and not load(d/'settings.json').get('limit',0):
            if (d/'mode').exists() and (d/'mode').read_text().strip()=='run':
                return now-stamp(d)>=timedelta(days=7)
    return now-stamp(batches[0])>=timedelta(days=7)

def quick_rows(d):
    path=d/'quick.jsonl'
    rows={}
    if path.exists():
        for line in path.read_text(encoding='utf8').splitlines():
            if not line.strip(): continue
            try: k,v=json.loads(line)
            except ValueError: continue
            if 'mbps' in v: rows[k]=v
            else: rows.pop(k,None)
    return rows
