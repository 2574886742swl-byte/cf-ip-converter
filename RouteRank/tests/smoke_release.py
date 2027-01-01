"""Headless, real launcher smoke test; optional live source check, never publishes."""
import argparse,http.client,json,os,queue,subprocess,sys,threading,time
from pathlib import Path
from urllib.parse import urlsplit

ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(ROOT/'app'))

def run(check=False,export=False,timeout=180):
    q=queue.Queue()
    proc=subprocess.Popen([sys.executable,'-B','-u',str(ROOT/'RouteRank.pyw'),'--test'],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace',creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env={**os.environ,'PYTHONUTF8':'1'})
    def reader():
        for line in proc.stdout:q.put(line.strip())
        q.put(None)
    threading.Thread(target=reader,daemon=True).start()
    url=None
    def request(path,body=None,authorized=True,method='POST'):
        c=http.client.HTTPConnection(url.hostname,url.port,timeout=5)
        try:
            hdr={'Origin':'http://'+url.netloc,'Host':url.netloc}
            if authorized: hdr['X-RouteRank']=url.fragment
            if body is not None: body=json.dumps(body).encode();hdr['Content-Type']='application/json'
            c.request(method,path,body=body,headers=hdr)
            resp=c.getresponse(); raw=resp.read();return resp.status,raw
        finally:c.close()
    def api(path,body=None):
        status,raw=request(path,body)
        if status!=200:raise RuntimeError(f'{path}: HTTP {status}')
        data=json.loads(raw)
        if data.get('error'):raise RuntimeError(data['error'])
        return data
    def task(cmd):
        api('/action',{'cmd':cmd})
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            s=api('/state')
            if s['status'] not in ('running','stopping'):
                if s['status']!='ok':raise RuntimeError(f'{cmd} failed: {s["status"]}; {s.get("log",[])[-4:]}')
                print(cmd,'OK',flush=True);return s
            time.sleep(.5)
        raise TimeoutError(cmd)
    try:
        end=time.monotonic()+20
        while time.monotonic()<end:
            try:line=q.get(timeout=1)
            except queue.Empty:continue
            if line is None:raise RuntimeError('Launcher exited before HTTP ready')
            if line.startswith('http://127.0.0.1:'):
                url=urlsplit(line);break
        if url is None:raise TimeoutError('Launcher did not start')
        assert url.hostname=='127.0.0.1' and url.port and url.fragment
        status,html=request('/',authorized=False,method='GET')
        assert status==200 and b'RouteRank' in html and b'3.2' in html,'Wrong UI version'
        assert request('/info',authorized=False)[0]==403,'Unauthenticated API must reject'
        info=api('/info');assert info['version']=='3.2','Wrong backend version'
        assert request('/source-quality',authorized=False)[0]==403,'Audit API must require token'
        assert api('/source-quality')['status'] in ('missing','ready','invalid')
        print('Launcher, HTML, backend version and API authentication OK',flush=True)
        if check:
            task('check')
            report=json.loads((ROOT/'source-report.json').read_text(encoding='utf-8-sig'))
            enabled=report['enabled_source_count'];attempted=report.get('attempted_source_count',enabled);standby=report.get('standby_count',0)
            assert attempted+standby==enabled and report['successful_sources']<=attempted
            print('SOURCE_REPORT',json.dumps(report,ensure_ascii=False),flush=True)
        if (ROOT/'runs').is_dir():
            task('source-audit')
            audit=ROOT/'source-audit.json'
            if audit.is_file():
                data=json.loads(audit.read_text(encoding='utf-8-sig'))
                quality=api('/source-quality')
                assert quality['status']=='ready' and len(quality['rows'])==len(data['sources']), 'Audit page disagrees with audit results'
                print('AUDIT',json.dumps({'runs':data['runs'],'sources':len(data['sources']),'page_status':quality['status'],'skipped_rows':quality['skipped']},ensure_ascii=False),flush=True)
        if export:
            task('export')
            from publish import validated
            feeds=validated(ROOT/'BestCF-IP.zip')
            print('EXPORT',json.dumps({k:len(v.splitlines()) for k,v in feeds.items() if k in ('daily.txt','reserve.txt','latest.txt','all.txt','quick.txt')}),flush=True)
        # Check /info after actual tasks, not only the cold-start page.
        assert api('/info')['version']=='3.2'
    finally:
        if url is not None:
            try:
                s=api('/state')
                if s.get('status') in ('running','stopping'):
                    api('/action',{'cmd':'stop'})
                    for _ in range(40):
                        time.sleep(.25)
                        if api('/state').get('status') not in ('running','stopping'):break
                api('/action',{'cmd':'quit'})
            except Exception:pass
        try:proc.wait(timeout=6)
        except subprocess.TimeoutExpired:proc.terminate();proc.wait(timeout=6)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--check',action='store_true');p.add_argument('--export',action='store_true');p.add_argument('--timeout',type=int,default=180)
    args=p.parse_args();run(args.check,args.export,args.timeout)
