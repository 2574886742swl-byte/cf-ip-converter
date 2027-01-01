from pathlib import Path
import json
from local import diversify,read,ROOT
from shortlist import select
def compare(d):
    q=dict(json.loads(line) for line in read(d/'quick.jsonl').splitlines() if line)
    order=read(d/'results/all-ranked.txt').splitlines()
    reference=diversify(order)
    print(d.name,'finalists / qualified / overlap with original Top10,20,50')
    for n in [96,128,192,256]:
        p=set(select(q,n,32,{}))
        picks=diversify([k for k in order if k in p])
        print(len(p),len(picks),[len(set(picks[:i])&set(reference[:i])) for i in (10,20,50)])
if __name__=='__main__':
    for d in sorted((ROOT/'runs').glob('*')):
        if (d/'results/all-ranked.txt').exists() and (not (d/'deferred.txt').exists() or not read(d/'deferred.txt').strip()):
            compare(d)
