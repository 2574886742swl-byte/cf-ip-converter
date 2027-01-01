"""Verify TLS WebSocket templates through a short-lived local Mihomo process."""
import base64, json, tempfile, subprocess, socket, time, http.client, uuid
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

def node(template,k):
    ip,port=k.split(':')
    n=dict(name='edge',server=ip,port=int(port),network='ws',tls=True)
    if template.startswith('vless://'):
        u=urlsplit(template)
        q={k:v[0] for k,v in parse_qs(u.query).items()}
        if q.get('security')!='tls' or q.get('type')!='ws' or q.get('flow') or q.get('encryption','none')!='none':
            raise ValueError()
        host=q.get('host')
        sni=q.get('sni') or host
        path=q.get('path','/')
        n.update(type='vless',uuid=str(uuid.UUID(u.username)),servername=sni)
    elif template.startswith('vmess://'):
        v=json.loads(base64.urlsafe_b64decode(template[8:]+'==='))
        if v.get('tls')!='tls' or v.get('net')!='ws': raise ValueError()
        host=v.get('host')
        sni=v.get('sni') or host
        path=v.get('path') or '/'
        n.update(type='vmess',uuid=str(uuid.UUID(v['id'])),servername=sni,alterId=int(v.get('aid') or 0),cipher=v.get('scy') or 'auto')
    else: raise ValueError()
    if not host or not sni or not path.startswith('/'): raise ValueError()
    n['ws-opts']=dict(path=path,headers={'Host':host})
    return n

def check(exe,n):
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0))
            port=sock.getsockname()[1]
        cfg={'port':port,'allow-lan':False,'mode':'rule','log-level':'silent',
             'proxies':[n],'rules':['MATCH,edge']}
        p=Path(tmp)/'config.yaml'
        p.write_text(json.dumps(cfg),encoding='utf8')
        proc=subprocess.Popen([str(exe),'-d',tmp,'-f',str(p)],cwd=tmp,
                              stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                if proc.poll() is not None: raise RuntimeError('Mihomo startup failed')
                try:
                    with socket.create_connection(('127.0.0.1',port),.1): break
                except OSError: time.sleep(.1)
            else: raise RuntimeError('Mihomo startup timeout')
            c=http.client.HTTPSConnection('127.0.0.1',port,timeout=6)
            try:
                c.set_tunnel('www.gstatic.com',443)
                start=time.monotonic()
                c.request('GET','/generate_204')
                with c.getresponse() as r:
                    if r.status==204 and proc.poll() is None: return round((time.monotonic()-start)*1000)
            except (OSError,http.client.HTTPException): pass
            finally: c.close()
        finally:
            if proc.poll() is None: proc.terminate()
            try: proc.wait(timeout=3)
            except subprocess.TimeoutExpired: proc.kill(); proc.wait()
    return None
