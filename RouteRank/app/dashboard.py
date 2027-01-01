"""Local RouteRank desktop controller. Only fixed commands and public feed data."""
import datetime, json, os, re, secrets, shutil, subprocess, sys, threading, time, webbrowser, zipfile
from collections import deque
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from directory import BASE,SECTIONS
from dashboard_audit import quality
ROOT=Path(__file__).resolve().parent
# Installed sources live under app/; standalone run copies remain flat.
if ROOT.name == 'app' and (ROOT.parent/'RouteRank.pyw').is_file():
    ROOT = ROOT.parent
TOKEN=secrets.token_hex(24)
PY=Path(sys.executable)
if PY.name.lower()=='pythonw.exe': PY=PY.with_name('python.exe')
CHECK='check'
MODES={'catalog','source-audit',CHECK,'run','full','reuse','publish','audit','export','subscribe','resume','sync','auto','sync-auto'}
LOCK=threading.RLock()
LOG=deque(maxlen=160)
proc=None
portal=None
state=dict(mode='',status='idle',started=0,elapsed=0,phase='',done=0,total=0)
def results():
    from history_db import completed
    return [folder/'results' for folder in reversed(completed(ROOT))]
def source_summary():
    fields=('successful_sources','enabled_source_count','attempted_source_count','standby_count','cached_count')
    try:
        data=json.loads((ROOT/'source-report.json').read_text(encoding='utf-8-sig'))
        return {k:data[k] for k in fields if isinstance(data,dict) and type(data.get(k)) is int and data[k]>=0}
    except (OSError,ValueError):
        return {}

def snapshot():
    archive=ROOT/'BestCF-IP.zip'
    feeds={}
    source='公开榜单快照 · 非本次实测'
    if archive.is_file():
        with zipfile.ZipFile(archive) as z:
            feeds={n[:-4]:z.read(n).decode().splitlines() for n in z.namelist() if n.endswith('.txt')}
        source='本机导出 · '+datetime.datetime.fromtimestamp(archive.stat().st_mtime).strftime('%m-%d %H:%M')
    else:
        for folder in (ROOT/'preview',ROOT.parent/'output'):
            if folder.is_dir():
                feeds={p.stem:p.read_text(encoding='utf8').splitlines() for p in folder.glob('*.txt')}
                break
    catalog=[]
    for section,items in SECTIONS.items():
        for key,name in items.items():
            if key in feeds: catalog.append([key,name,section,len(feeds[key])])
    rows=[]
    for line in feeds.get('all',[]):
        ip,_,label=line.partition('#')
        parts=[v.strip() for v in label.split('|')]
        if len(parts)==5: rows.append([ip,*parts[1:]])
    history=[]
    for d in results()[:30]:
        history.append([d.parent.name,len((d/'all-ranked.txt').read_text(encoding='utf-8-sig').splitlines())])
    from network_mode import proxy
    from history_db import full_due
    return dict(version='3.2',counts={k:len(feeds.get(k,[])) for k in ('quick','latest','all')},weekly=full_due(ROOT),sources=source_summary(),proxy=proxy(),source=source,rows=rows,catalog=catalog,base=BASE,history=history,
                config=json.loads((ROOT/'settings.json').read_text(encoding='utf-8-sig')),git=bool(shutil.which('git')))
def monitor(p):
    try:
        for line in p.stdout:
            line=line.strip()
            if not line: continue
            with LOCK:
                LOG.append(re.sub(r'(?:https?|vmess|vless)://\S+','[URL]',line)[:350])
                if line.startswith('Next update'): state.update(phase='wait',done=0,total=0)
                if line.startswith('Collected '): state.update(phase='collect',done=0,total=0)
                if line.startswith('Qualified:'): state.update(phase='rank',done=0,total=0)
                m=re.match(r'(quick|round-\d+|deep-\d+) (\d+) / (\d+)',line)
                if m: state.update(phase=m[1],done=int(m[2]),total=int(m[3]))
        p.stdout.close()
        p.wait()
    finally:
        with LOCK:
            state.update(status='stopped' if state['status']=='stopping' else ('ok' if p.returncode==0 else 'error'),elapsed=int(time.time()-state['started']))
def spawn(args):
    script=ROOT/'app'/args[0]
    if script.is_file(): args=[str(script),*args[1:]]
    return subprocess.Popen([str(PY),'-u',*args],cwd=ROOT,env={**os.environ,'PYTHONUTF8':'1'},stdin=subprocess.DEVNULL,
        creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding='utf8',errors='replace')
def action(cmd,idx=None):
    global proc,portal
    with LOCK:
        busy=state['status'] in ('running','stopping')
        if cmd=='stop':
            if busy and proc.poll() is None:
                state['status']='stopping'
                if os.name=='nt':
                    subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True)
                if proc.poll() is None: proc.terminate()
            return
        if cmd=='portal':
            if portal and portal.poll() is None: portal.terminate()
            else:
                if not (ROOT/'local-feeds.json').exists(): raise ValueError('请先配置模板并生成本机订阅')
                portal=spawn(['portal.py'])
            return
        if cmd=='open':
            path=ROOT if idx is None else results()[int(idx)]
            if os.name=='nt': os.startfile(path)
            else: webbrowser.open(path.as_uri())
            return
        if busy: raise ValueError('已有任务运行中')
        if cmd in ('check-sources','check_sources','只检查采集源','只检查源'): cmd=CHECK
        if cmd not in MODES: raise ValueError('此后台不支持该操作，请退出旧应用后重新启动 RouteRank 3.2')
        if cmd=='resume' and not (ROOT/'active.txt').exists(): raise ValueError('暂无可续测任务')
        if cmd=='publish' and not (ROOT/'BestCF-IP.zip').exists(): raise ValueError('需要先完成一次本地测速或导出')
        if cmd in ('sync','sync-auto','publish') and not shutil.which('git'): raise ValueError('请安装 Git for Windows 后重启应用')
        if cmd=='export': args=['export_ips.py']
        else: args=['local.py',cmd]
        proc=spawn(args)
        LOG.clear()
        state.update(status='running',mode=cmd,started=time.time(),elapsed=0,phase='start',total=0,done=0)
        threading.Thread(target=monitor,args=(proc,),daemon=True).start()
class API(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self,obj,typ='application/json'):
        b=obj if isinstance(obj,bytes) else json.dumps(obj,ensure_ascii=False).encode()
        self.send_response(200)
        self.send_header('Content-Type',typ+'; charset=utf-8')
        self.send_header('Content-Length',str(len(b)))
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.end_headers()
        self.wfile.write(b)
    def valid(self):
        return self.headers.get('Host')=='127.0.0.1:'+str(self.server.server_port)
    def do_GET(self):
        if not self.valid() or self.path!='/': return self.send_error(404)
        self.send(self.server.ui,'text/html')
    def do_POST(self):
        if not self.valid() or self.headers.get('X-RouteRank')!=TOKEN or self.headers.get('Origin')!='http://'+self.headers['Host']: return self.send_error(403)
        try:
            if self.path=='/info': return self.send(snapshot())
            if self.path=='/source-quality': return self.send(quality(ROOT))
            if self.path=='/state':
                with LOCK:
                    return self.send(dict(**state,log=list(LOG),portal=bool(portal and portal.poll() is None)))
            if self.path!='/action': return self.send_error(404)
            n=int(self.headers.get('Content-Length',0))
            if not 0<n<300: return self.send_error(400)
            data=json.loads(self.rfile.read(n))
            if data['cmd']=='quit':
                if state['status'] in ('running','stopping'): raise ValueError('请先停止当前任务')
                if portal and portal.poll() is None: portal.terminate()
                self.send({})
                self.server.shutdown()
                return
            action(data['cmd'],data.get('idx'))
            self.send({})
        except Exception as e: self.send({'error':str(e)})
def start():
    lock=(ROOT/'dashboard-v32.lock').open('a+')
    if os.name=='nt':
        import msvcrt
        lock.seek(0)
        try: msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            url=(ROOT/'dashboard-v32.url.txt').read_text().strip()
            if re.fullmatch(r'http://127\.0\.0\.1:\d+/#\w{48}',url): webbrowser.open(url)
            return
    with ThreadingHTTPServer(('127.0.0.1',0),API) as server:
        server.ui=Path(__file__).with_name('dashboard.html').read_bytes()
        url=f'http://127.0.0.1:{server.server_port}/#{TOKEN}'
        (ROOT/'dashboard-v32.url.txt').write_text(url)
        print(url,flush=True)
        if '--test' not in sys.argv: webbrowser.open(url)
        try: server.serve_forever()
        finally: (ROOT/'dashboard-v32.url.txt').unlink(missing_ok=True)
if __name__=='__main__': start()
