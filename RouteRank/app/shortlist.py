"""Choose finalists using quick measurements and prior completed selections only."""
def select(quick,limit,rotation,previous,size=16384):
    def cost(k):
        x=quick[k]
        return x['ttfb']+size*.008/max(x['mbps'],.0001)
    order=sorted((k for k,v in quick.items() if 'mbps' in v),key=lambda k:(cost(k),k))
    if limit==0 or len(order)<=limit: return order
    if not 0<=rotation<limit: raise ValueError('Check rotation and limit')
    from metrics import body
    fast=sorted(order,key=lambda k:-(body(quick[k],size) or 0))
    responsive=sorted(order,key=lambda k:quick[k]['ttfb'])
    merged=dict.fromkeys(k for triple in zip(order,responsive,fast) for k in triple)
    core=list(merged)[:limit-rotation]
    chosen=set(core)
    rest=[k for k in order if k not in chosen]
    grouped={}
    for k in rest:
        grouped.setdefault(k.rsplit('.',1)[0],[]).append(k)
    depth={k:i for group in grouped.values() for i,k in enumerate(group)}
    rest.sort(key=lambda k:(previous.get(k,''),depth[k],cost(k),k))
    return core+rest[:rotation]
