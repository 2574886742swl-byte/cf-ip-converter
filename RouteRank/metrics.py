import statistics as st

def body(x,size):
    if 'body_mbps' in x: return x['body_mbps']
    if not x.get('mbps'): return None
    ms=size*.008/x['mbps']-x['ttfb']
    return round(size*.008/ms,4) if ms>=10 else None

def score(samples,rate,history,size):
    latency=st.median(x['ttfb'] for x in samples)
    effective=st.median(x['mbps'] for x in samples)
    values=[b for x in samples if (b:=body(x,size)) is not None]
    speed=st.median(values) if values else 0
    def variation(a): return st.pstdev(a)/max(st.mean(a),.0001)
    jitter=variation([x['ttfb'] for x in samples])
    scatter=variation(values) if len(values)>=2 else 1
    stable=(sum(history)+1/(1+jitter)+1/(1+scatter))/(len(history)+2)
    points=35*rate+25/(1+latency/200)+25*stable+15*speed/(speed+10)
    return dict(score=round(points,4),success=rate,stability=round(stable,4),
                mbps=speed,effective_mbps=effective,ms=latency,body_samples=len(values),
                history_runs=len(history))
