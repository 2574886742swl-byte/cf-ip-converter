from collections import Counter
from portal import place
ASIA={'HK','JP','SG','TW','KR','IN','OM','MY','TH','PH','ID'}
NAMES=('daily','reserve','latency','stable','speed','asia','world','port443')
def build(order,rows,mix):
    def region(k): return place(rows[k])[0]
    def ip(k): return k.partition(':')[0]
    clean=[k for k in order if rows[k]['success']==1]
    def pick(keys,n,cap,blocked=()):
        seen={ip(k) for k in blocked}
        result=[]
        zones=Counter()
        nets=set()
        for strict in (True,False):
            for k in keys:
                z=region(k)
                net=ip(k).rsplit('.',1)[0]
                if ip(k) in seen or zones[z]>=cap or (strict and net in nets): continue
                seen.add(ip(k))
                nets.add(net)
                zones[z]+=1
                result.append(k)
                if len(result)==n: return result
        return result
    daily=pick(clean,50,15)
    return {name:v for name,v in {
        'daily':daily,
        'reserve':pick(clean,50,25,daily+mix),
        'latency':pick(sorted(clean,key=lambda k:rows[k]['ms']),30,30),
        'stable':pick(sorted(clean,key=lambda k:-rows[k]['stability']),30,15),
        'speed':pick(sorted([k for k in clean if rows[k]['body_samples']>=2],key=lambda k:-rows[k]['mbps']),30,30),
        'asia':pick([k for k in clean if region(k) in ASIA],40,15),
        'world':pick([k for k in clean if region(k)!='OTHER'],65,5),
        'port443':pick([k for k in clean if k.endswith(':443')],50,20)
    }.items() if v}
