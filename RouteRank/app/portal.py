import json,secrets,re,webbrowser
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from pathlib import Path
from collections import defaultdict

places={}
for line in """HK 香港 HKG
TW 台湾 TPE
JP 日本 NRT KIX HND
SG 新加坡 SIN
KR 韩国 ICN
US 美国 LAX SJC SEA ATL IAD ORD DFW EWR SFO MIA JFK DEN BOS
GB 英国 LHR MAN
DE 德国 FRA MUC
AU 澳大利亚 SYD MEL
NL 荷兰 AMS
FR 法国 CDG
OM 阿曼 MCT
IN 印度 BLR BOM DEL
CA 加拿大 YVR YYZ
MY 马来西亚 KUL
TH 泰国 BKK
PH 菲律宾 MNL
ID 印度尼西亚 CGK""".splitlines():
    code,name,*cities=line.split()
    for city in cities: places[city]=(code,name)

def place(row):
    colo=str(row.get('colo','')).upper()
    if not re.fullmatch('[A-Z]{3}',colo): colo='UNK'
    return (*places.get(colo,('OTHER','其他')),colo)

def candidates(keys,rows):
    groups=defaultdict(list)
    for k in keys: groups[place(rows[k])[0]].append(k)
    extra=[g[i] for i in range(2) for g in groups.values() if len(g)>i]
    return list(dict.fromkeys(keys[:10]+extra+keys[10:]))[:40]

def publish(root,template,keys,rows,subscription,verified,run):
    from local import write,save,read
    from verify import node
    groups=defaultdict(list)
    labels={}
    names={'all':'全部','top':'综合前十'}
    for i,k in enumerate(keys,1):
        row=rows[k]
        code,name,colo=place(row)
        groups[code].append(k)
        names[code]=name
        labels[k]=f"{name} {colo} | {i:02d} | {row['ms']:.0f}ms | 成功率{row['success']:.0%}"
    groups['all']=keys
    groups['top']=keys[:10]
    tokenfile=root/'local-token.txt'
    if not tokenfile.exists(): write(tokenfile,secrets.token_urlsafe(24))
    token=read(tokenfile).strip()
    if not re.fullmatch('[A-Za-z0-9_-]{24,}',token): raise ValueError('Invalid local token')
    base='http://127.0.0.1:18789/'+token+'/'
    payload={}
    links=[]
    for group in ['all','top']+sorted(set(groups)-{'all','top'}):
        items=groups[group]
        links.append(f"{names[group]} ({len(items)})")
        payload[group]=subscription(template,items,labels)
        links.append('Base64  '+base+group)
        try: proxies=[dict(node(template,k),name=labels[k]) for k in items]
        except Exception: continue
        profile={'mode':'rule','proxies':proxies,'proxy-groups':[{'name':'线路','type':'select','proxies':[labels[k] for k in items]}],'rules':['MATCH,线路']}
        payload[group+'.yaml']=json.dumps(profile,ensure_ascii=False,indent=2)
        links.append('Mihomo  '+base+group+'.yaml')
    save(root/'local-feeds.json',dict(token=token,payload=payload))
    write(root/'subscription.txt',payload['all'])
    write(root/'links.txt','\ufeff'+run+' | '+('已验证' if verified else '未验证')+' | 仅本机使用，请勿分享\n'+'\n'.join(links))
    print('Subscription links: links.txt')

class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        if self.headers.get('Host')!='127.0.0.1:'+str(self.server.server_port) or self.headers.get('Origin'):
            return self.send_error(403)
        data=json.loads((self.server.root/'local-feeds.json').read_text(encoding='utf8'))
        prefix='/'+data['token']+'/'
        key=self.path[len(prefix):]
        if not self.path.startswith(prefix) or key not in data['payload']: return self.send_error(404)
        b=data['payload'][key].encode()
        self.send_response(200)
        self.send_header('Content-Type',('application/yaml' if key.endswith('.yaml') else 'text/plain')+'; charset=utf-8')
        self.send_header('Cache-Control','no-store')
        self.send_header('Content-Length',str(len(b)))
        self.end_headers()
        self.wfile.write(b)

if __name__=='__main__':
    import os
    root=Path(__file__).resolve().parent
    if root.name == 'app' and (root.parent/'RouteRank.pyw').is_file():
        root=root.parent
    if not (root/'local-feeds.json').exists(): raise SystemExit('Add template.txt and run subscribe.bat first.')
    with ThreadingHTTPServer(('127.0.0.1',18789),Handler) as server:
        server.root=root
        print('Local subscriptions active. Keep this window open.')
        if os.name=='nt': os.startfile(root/'links.txt')
        server.serve_forever()
