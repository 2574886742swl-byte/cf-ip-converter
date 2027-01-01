"""Offline source quality audit: collection attempts, standby, reuse and measurements."""
import csv,json,zipfile,hashlib
from pathlib import Path
from collections import defaultdict
ROOT=Path(__file__).resolve().parent
# Installed sources live under app/; standalone run copies remain flat.
if ROOT.name == 'app' and (ROOT.parent/'RouteRank.pyw').is_file():
    ROOT = ROOT.parent

def load(path,default=None):
    if not path.is_file(): return default
    value=json.loads(path.read_text(encoding="utf-8-sig"))
    return default if value is None else value

def quick_results(path):
    if not path.is_file(): return {}
    out={}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip(): continue
        try:
            key,value=json.loads(line)
            out[key]=isinstance(value,dict) and isinstance(value.get("mbps"),(int,float)) and value["mbps"]>0
        except (ValueError,TypeError): continue
    return out

def rows_for_run(folder,daily=None,reused=False):
    data=load(folder/"data"/"collected-ips.json",{})
    if not data: return []
    outcomes=load(folder/"outcomes.json",{})
    selected=set(load(folder/"selected.json",[]))
    quick=quick_results(folder/"quick.jsonl")
    done=(folder/"outcomes.json").is_file()
    cache=data.get("cache_dates") or {}
    stats={}
    def row(s,standby=False):
        ident=s["id"]
        cached=not standby and (ident in cache or s.get("status")=="cached")
        real_count=0 if standby else int(s.get("count",0) or 0)
        status="standby" if standby else ("reused" if reused else s.get("status") or ("live" if real_count else "cached" if cached else "empty" if s.get("ok") else "error"))
        return dict(run=folder.name,source_id=ident,url=s["url"],attempted=not standby and not reused,standby=standby,reused=bool(reused),status=status,real_count=real_count,cached=cached,error=s.get("error") or "",reason=s.get("reason") or "",covered_by=s.get("covered_by") or "",covered_count=s.get("covered_count",0) or 0,candidates=0,unique=0,quick_tested=0,quick_pass=0,retested=0,qualified=0,daily_included=0 if daily is not None and not standby else None,completed=done)
    for s in data.get("sources",[]):
        stats[s["id"]]=row(s)
    for s in data.get("standby_sources",[]):
        if s["id"] not in stats: stats[s["id"]]=row(s,True)
    for r in data.get("records",[]):
        key=f'{r["ip"]}:{r["port"]}'
        ids=[ident for ident in dict.fromkeys(r.get("sources",[])) if ident in stats and not stats[ident]["standby"]]
        for ident in ids:
            s=stats[ident];s["candidates"]+=1;s["unique"]+=len(ids)==1
            if daily is not None and key in daily: s["daily_included"]+=1
            if key in quick:
                s["quick_tested"]+=1;s["quick_pass"]+=quick[key]
            value=outcomes.get(key)
            # A selection alone is not proof that a retest completed. In older
            # runs without a selected list, quick-pass + an outcome is evidence.
            if done and isinstance(value,(int,float)) and (key in selected or (not selected and quick.get(key,False))):
                s["retested"]+=1;s["qualified"]+=value>=2/3
    for s in stats.values():
        s["quick_rate"]=round(s["quick_pass"]/s["quick_tested"],4) if s["quick_tested"] else None
        s["retest_rate"]=round(s["qualified"]/s["retested"],4) if s["retested"] else None
        s["overlap_rate"]=round(1-s["unique"]/s["candidates"],4) if s["candidates"] else None
    return list(stats.values())

def atomic_text(path,data):
    temp=path.with_suffix(path.suffix+".tmp")
    temp.write_text(data,encoding="utf8")
    temp.replace(path)

def audit(root=ROOT):
    from source_policy import load_manifest,category
    manifest=load_manifest()
    rows=[];latest=daily=None
    archive=root/"BestCF-IP.zip"
    if archive.is_file():
        try:
            with zipfile.ZipFile(archive) as z:
                latest={x.partition("#")[0].strip() for x in z.read("latest.txt").decode().splitlines() if x.strip()}
                daily={x.partition("#")[0].strip() for x in z.read("daily.txt").decode().splitlines() if x.strip()}
        except (KeyError,OSError,ValueError,zipfile.BadZipFile): pass
    folders=[p for p in sorted((root/"runs").glob("*")) if p.is_dir()]
    # Prefer verified export provenance. For old packages without sidecar,
    # attribute only a unique matching complete run; identical batches are ambiguous.
    daily_folder=None
    if latest is not None:
        try:
            provenance=load(root/"export-provenance.json",{})
            if provenance.get("sha256")==hashlib.sha256(archive.read_bytes()).hexdigest():
                daily_folder=next((f for f in folders if f.name==provenance.get("run") and (f/"outcomes.json").is_file()),None)
        except (OSError,ValueError,TypeError,AttributeError): pass
        if daily_folder is None:
            matches=[]
            for folder in folders:
                ranked=folder/"results"/"all-ranked.txt"
                try:
                    if (folder/"outcomes.json").is_file() and ranked.is_file() and {x.partition("#")[0].strip() for x in ranked.read_text(encoding="utf-8-sig").splitlines() if x.strip()}==latest:
                        matches.append(folder)
                except OSError: continue
            if len(matches)==1: daily_folder=matches[0]
    seen_collections=set()
    for folder in folders:
        try:
            info=load(folder/"data"/"collected-ips.json",{})
            # Reuse/audit may copy a previous collection. Measurements from a
            # replay are real observations, but not new source fetch attempts.
            stamp=info.get("generated_at")
            mode=(folder/"mode").read_text(encoding="utf-8-sig").strip() if (folder/"mode").is_file() else ""
            reused=mode in {"reuse","audit"} or bool(stamp and stamp in seen_collections)
            if stamp: seen_collections.add(stamp)
            rows.extend(rows_for_run(folder,daily if folder==daily_folder else None,reused))
        except (OSError,ValueError,TypeError,KeyError,AttributeError) as e:
            print("Skip unreadable run",folder.name,type(e).__name__)
    for row in rows:
        row["category"]=category(row["url"],manifest)[0]
    if not rows:
        print("No collection runs available for source audit."); return
    totals=defaultdict(lambda:dict(runs=0,observed_runs=0,standby_skipped=0,reused_runs=0,live_success=0,cached=0,candidates=0,unique=0,quick_tested=0,quick_pass=0,retested=0,qualified=0,daily_included=0,daily_observed_runs=0,latest_status="",latest_run="",latest_error=""))
    for s in rows:
        t=totals[s["url"]];t["observed_runs"]+=1
        if s["attempted"]:
            t["runs"]+=1;t["live_success"]+=s["real_count"]>0;t["cached"]+=s["cached"]
            t["candidates"]+=s["candidates"];t["unique"]+=s["unique"]
        if s["standby"] and not s["reused"]: t["standby_skipped"]+=1
        if s["reused"]:t["reused_runs"]+=1
        t.update(latest_status=s["status"],latest_run=s["run"],latest_error=s["error"])
        if s["daily_included"] is not None:
            t["daily_observed_runs"]+=1;t["daily_included"]+=s["daily_included"]
        for key in ("quick_tested","quick_pass","retested","qualified"):t[key]+=s[key]
    aggregate=[]
    for url,t in totals.items():
        t.update(url=url,category=category(url,manifest)[0])
        t["live_rate"]=round(t["live_success"]/t["runs"],4) if t["runs"] else None
        t["quick_rate"]=round(t["quick_pass"]/t["quick_tested"],4) if t["quick_tested"] else None
        t["retest_rate"]=round(t["qualified"]/t["retested"],4) if t["retested"] else None
        t["overlap_rate"]=round(1-t["unique"]/t["candidates"],4) if t["candidates"] else None
        aggregate.append(t)
    aggregate.sort(key=lambda s:(-s["qualified"],-s["unique"],s["url"]))
    for name,records in (("source-audit-runs.csv",rows),("source-audit-summary.csv",aggregate)):
        path=root/name;temp=path.with_suffix(path.suffix+".tmp")
        with temp.open("w",encoding="utf-8-sig",newline="") as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
        temp.replace(path)
    atomic_text(root/"source-audit.json",json.dumps({"runs":len(set(x["run"] for x in rows)),"sources":aggregate},ensure_ascii=False,indent=2))
    print("Source audit:",len(aggregate),"sources,",len(set(x["run"] for x in rows)),"runs. CSV files saved in RouteRank folder.",flush=True)
if __name__=="__main__": audit()

