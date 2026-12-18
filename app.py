import argparse, ctypes, ctypes.wintypes as wt, hmac, http.server, ipaddress, json, os, re, secrets, socket, subprocess, sys, threading, time, urllib.parse
from collections import deque
from tkinter import ttk
from pathlib import Path
import tkinter as tk
import qrcode
from PIL import ImageTk

PORT=8849
PHONE=r"""<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><meta charset=utf-8><title>Screen Pult</title><style>body{background:#12141a;color:white;font:18px system-ui;max-width:480px;margin:auto;padding:24px}button,input{padding:14px;border:0;border-radius:12px;margin:6px;max-width:90%;font:inherit}button{background:#dce7ff}small{display:block;color:#aab}</style><h1>Screen Pult</h1><input id=v placeholder="Ссылка на YouTube"><button onclick="add()">В очередь</button><p><button onclick="send('play')">Играть</button><button onclick="send('pause')">Пауза</button><button onclick="send('seek',-10)">−10 с</button><button onclick="send('seek',10)">+10 с</button><button onclick="send('next')">Следующее</button></p><p><label for=m>Монитор ПК</label> <select id=m></select><button onclick="selectMonitor()">Перенести плеер</button></p><p id=vpn hidden><span id=vs></span><br><button onclick="send('vpn',true)">Включить VPN</button><button onclick="send('vpn',false)">Выключить VPN</button></p><ol id=q></ol><small id=s></small><script>
const token=location.hash.slice(1)||sessionStorage.token||localStorage.token;
if(location.hash){localStorage.token=token;history.replaceState(null,'',location.pathname)}
const say=t=>document.getElementById('s').textContent=t;
async function api(path,body){if(!token)throw Error('Отсканируй QR-код на ПК');const r=await fetch(path,{headers:{'X-Pult-Key':token,'Content-Type':'application/json'},...(body?{method:'POST',body:JSON.stringify(body)}:{})});if(!r.ok)throw Error(r.status===403?'Подключение истекло. Отсканируй QR ещё раз.':'Ссылка или команда не распознана');return r.json()}
async function status(){try{const d=await api('/state');document.getElementById('q').replaceChildren(...d.queue.map(id=>Object.assign(document.createElement('li'),{textContent:id})));const m=document.getElementById('m'),old=m.value||d.monitor;
if(JSON.stringify(d.displays)!==m.dataset.displays){m.replaceChildren(...d.displays.map(r=>new Option(r.label,r.id)));m.dataset.displays=JSON.stringify(d.displays);if([...m.options].some(o=>o.value===old))m.value=old}
document.getElementById('vpn').hidden=!d.vpn.available;document.getElementById('vs').textContent='VPN: '+d.vpn.status+(d.vpn.error?' — '+d.vpn.error:'');
say((d.online?'ПК подключён':'Открой плеер в программе на ПК')+(d.display_note?' — '+d.display_note:''))}catch(e){say(e.message)}}
async function send(cmd,value){try{await api('/command',{cmd,value});status()}catch(e){say(e.message)}}
function selectMonitor(){send('monitor',document.getElementById('m').value)}
function add(){send('add',document.getElementById('v').value.trim())}
status();setInterval(status,2000);
</script>"""
DESK=r"""<!doctype html><meta charset=utf-8><meta name=referrer content="strict-origin-when-cross-origin"><title>Screen Pult Player</title><style>body{background:#111;color:#ddd;font:18px system-ui;margin:0}#p{width:100%;height:90vh}</style><div id=p></div><p id=s></p><script>
const key=location.hash.slice(1);history.replaceState(null,'','/screen');let cursor=0,player,ready=false,current;
function onYouTubeIframeAPIReady(){player=new YT.Player('p',{playerVars:{origin:location.origin},events:{onReady:()=>ready=true,onStateChange:e=>{if(e.data===0) fetch('/advance',{method:'POST',headers:{'X-Pult-Screen':key,'Content-Type':'application/json'},body:JSON.stringify({id:current})})},onError:e=>document.getElementById('s').textContent='YouTube: '+e.data+' (видео может запрещать внешний плеер)'}})}
async function poll(){if(!ready)return;try{const r=await fetch('/poll?after='+cursor,{headers:{'X-Pult-Screen':key}});if(!r.ok)return;for(const c of (await r.json()).commands){cursor=c.seq;switch(c.cmd){case 'load':current=c.value;player.loadVideoById(c.value);break;case 'play':player.playVideo();break;case 'pause':player.pauseVideo();break;case 'seek':player.seekTo(Math.max(0,player.getCurrentTime()+c.value),true);break;}}}catch(e){}}
setInterval(poll,500);
</script><script src="https://www.youtube.com/iframe_api"></script>"""
key=secrets.token_urlsafe(24)
screen=secrets.token_urlsafe(24)
lock=threading.Lock()
commands=deque(maxlen=50)
queue=deque()
seq=0
current=None
last_poll=0
displays=[]
selected_monitor=None
pending_monitor=None
display_note=''
vpn= dict(available=False,status='не настроен',error='')
vpn_name=None
pending_vpn=None
vpn_busy=False
screen_marker='Screen Pult - '+secrets.token_hex(4)
data_dir=Path(os.environ.get('LOCALAPPDATA',os.getcwd()))/'ScreenPult'
config_path=data_dir/'settings.json'
def read_config():
 try:
  v=json.loads(config_path.read_text(encoding='utf-8'))
  return v if isinstance(v,dict) else {}
 except (OSError,ValueError):return {}
def save_config():
 data_dir.mkdir(parents=True,exist_ok=True)
 tmp=config_path.with_suffix('.tmp')
 tmp.write_text(json.dumps({'monitor':selected_monitor,'vpn_name':vpn_name},ensure_ascii=False),encoding='utf-8')
 tmp.replace(config_path)
def emit(cmd,value=None):
 global seq
 seq+=1;commands.append(dict(seq=seq,cmd=cmd,value=value))
def advance():
 global current
 if queue:
  current=queue.popleft();emit('load',current)
 else:
  current=None;emit('pause')
def parse_video(raw):
 try:
  if not isinstance(raw,str) or len(raw)>600: return None
  if re.fullmatch(r'[\w-]{11}',raw,re.ASCII): return raw
  u=urllib.parse.urlsplit(raw)
  if u.scheme not in ('http','https'): return None
  host=u.hostname
  if host=='youtu.be': v=u.path.strip('/')
  elif host in ('www.youtube.com','youtube.com','m.youtube.com'):
   v=(urllib.parse.parse_qs(u.query).get('v') or [''])[0] if u.path=='/watch' else ((u.path.split('/')[2:3] or [''])[0] if u.path.startswith(('/shorts/','/live/','/embed/')) else '')
  else: return None
  return v if re.fullmatch(r'[\w-]{11}',v,re.ASCII) else None
 except ValueError: return None
class Handler(http.server.BaseHTTPRequestHandler):
 def setup(self):
  super().setup();self.connection.settimeout(4)
 def log_message(self,*ignored):pass
 def reply(self,status,body=None,ct='application/json'):
  data=(json.dumps(body,ensure_ascii=False) if ct=='application/json' else body).encode()
  self.send_response(status);self.send_header('Content-Type',ct+'; charset=utf-8');self.send_header('Content-Length',str(len(data)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.end_headers();self.wfile.write(data)
 def auth(self,role):
  candidate=self.headers.get('X-Pult-Screen' if role=='screen' else 'X-Pult-Key','')
  return candidate.isascii() and hmac.compare_digest(screen if role=='screen' else key,candidate) and (role!='screen' or self.client_address[0]=='127.0.0.1')
 def hostgood(self):
  return self.headers.get('Host','') in {f'{self.server.addr}:{self.server.server_port}',f'127.0.0.1:{self.server.server_port}'}
 def do_GET(self):
  global last_poll
  if not self.hostgood():return self.reply(403,{})
  u=urllib.parse.urlsplit(self.path)
  if u.path=='/':return self.reply(200,PHONE,'text/html')
  if u.path=='/screen' and self.client_address[0]=='127.0.0.1':return self.reply(200,DESK.replace('<title>Screen Pult Player</title>','<title>'+screen_marker+'</title>'),'text/html')
  if u.path=='/state' and self.auth('phone'):
   with lock: return self.reply(200,dict(queue=list(queue),online=time.monotonic()-last_poll<4,displays=[{k:d[k] for k in ('id','label')} for d in displays],monitor=selected_monitor,display_note=display_note,vpn=dict(vpn)))
  if u.path=='/poll' and self.auth('screen'):
   try: after=int((urllib.parse.parse_qs(u.query).get('after') or ['0'])[0])
   except ValueError:return self.reply(400,{})
   with lock:
    last_poll=time.monotonic();return self.reply(200,dict(commands=list(c for c in commands if c['seq']>after) if after else ([dict(seq=seq,cmd='load',value=current)] if current else [])))
  return self.reply(403,{})
 def do_POST(self):
  global pending_monitor,pending_vpn
  if not self.hostgood() or self.path not in ('/command','/advance') or not self.auth('screen' if self.path=='/advance' else 'phone'):return self.reply(403,{})
  try:
   n=int(self.headers.get('Content-Length','0'))
   if not 1<=n<=2048:return self.reply(400,{})
   b=json.loads(self.rfile.read(n))
   if not isinstance(b,dict):return self.reply(400,{})
  except (ValueError,OSError):return self.reply(400,{})
  with lock:
   if self.path=='/advance':
    if current and b.get('id')==current:advance()
   else:
    cmd,v=b.get('cmd'),b.get('value')
    if cmd=='add':
     vid=parse_video(v)
     if not vid or len(queue)>=30:return self.reply(400,{})
     queue.append(vid)
     if not current:advance()
    elif cmd in ('play','pause'):emit(cmd)
    elif cmd=='seek' and v in (-10,10):emit(cmd,v)
    elif cmd=='next':advance()
    elif cmd=='monitor' and isinstance(v,str) and v in {d['id'] for d in displays}:
     pending_monitor=v
    elif cmd=='vpn' and type(v) is bool and vpn['available'] and not vpn_busy:
     pending_vpn=v
    else:return self.reply(400,{})
  return self.reply(200,{'ok':True})
def address():
 ps=r"""$p=Get-NetAdapter -Physical -ErrorAction Stop | Where-Object Status -eq 'Up'; Get-NetIPConfiguration | Where-Object { $_.InterfaceIndex -in $p.ifIndex -and $_.IPv4Address } | Sort-Object @{Expression={-not [bool]$_.IPv4DefaultGateway}},InterfaceIndex | ForEach-Object {$_.IPv4Address.IPAddress}"""
 try:
  scan=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',ps],capture_output=True,text=True,timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
  for line in scan.stdout.splitlines():
   try:
    ip=ipaddress.IPv4Address(line.strip())
    if ip.is_private and not (ip.is_link_local or ip.is_loopback or ip.is_unspecified): return str(ip)
   except ValueError:pass
 except (OSError,subprocess.SubprocessError):pass
 return '127.0.0.1'
def screens():
 class MonitorInfo(ctypes.Structure):
  _fields_=[('size',wt.DWORD),('box',wt.RECT),('work',wt.RECT),('flags',wt.DWORD),('device',wt.WCHAR*32)]
 found=[]
 def callback(h,d,p,l):
  info=MonitorInfo();info.size=ctypes.sizeof(info)
  if ctypes.windll.user32.GetMonitorInfoW(ctypes.c_void_p(h),ctypes.byref(info)):
   r=info.box;found.append((str(info.device),(r.left,r.top,r.right-r.left,r.bottom-r.top),bool(info.flags&1)))
  return 1
 typ=ctypes.WINFUNCTYPE(ctypes.c_int,wt.HANDLE,wt.HDC,ctypes.POINTER(wt.RECT),wt.LPARAM)
 ctypes.windll.user32.EnumDisplayMonitors(None,None,typ(callback),0)
 found.sort(key=lambda m:(not m[2],m[0]))
 return [dict(id=d,label=f'Экран {i+1} ({r[2]}×{r[3]})',rect=r) for i,(d,r,_) in enumerate(found)]
def monitors():
 return [x['rect'] for x in screens()]
def move_player(rect):
 moved=False
 typ=ctypes.WINFUNCTYPE(wt.BOOL,wt.HWND,wt.LPARAM)
 def cb(hwnd,lp):
  nonlocal moved
  u=ctypes.windll.user32
  if not u.IsWindowVisible(hwnd):return True
  n=u.GetWindowTextLengthW(hwnd)
  if n<1 or n>512:return True
  b=ctypes.create_unicode_buffer(n+1);u.GetWindowTextW(hwnd,b,len(b))
  if b.value not in (screen_marker,screen_marker+' - Google Chrome',screen_marker+' - Microsoft Edge'):return True
  x,y,w,h=rect
  if u.IsZoomed(hwnd):u.ShowWindow(hwnd,9)
  moved=bool(u.SetWindowPos(hwnd,None,x,y,w,h,0x0010|0x0004));return not moved
 ctypes.windll.user32.EnumWindows(typ(cb),0)
 return moved
def desktop(port,rect):
 url=f'http://127.0.0.1:{port}/screen#{screen}'
 for base in (os.getenv('ProgramFiles(x86)',''),os.getenv('ProgramFiles',''),os.getenv('LOCALAPPDATA','')):
  for rel in ('Google/Chrome/Application/chrome.exe','Microsoft/Edge/Application/msedge.exe'):
   exe=Path(base)/rel
   if base and exe.is_file():
    x,y,w,h=rect
    home=data_dir/'browser'
    subprocess.Popen([str(exe),f'--user-data-dir={home}',f'--app={url}',f'--window-position={x},{y}',f'--window-size={w},{h}','--no-first-run']);return
 raise OSError('Не найден Chrome или Edge')
def vpn_profile_name(name):
 return isinstance(name,str) and bool(re.fullmatch(r'[\w][\w .()_-]{0,62}',name))
def profiles():
 ps=r"""[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false); @(Get-VpnConnection -ErrorAction Stop | Select-Object Name,ConnectionStatus)|ConvertTo-Json -Compress"""
 try:
  r=subprocess.run(['powershell.exe','-NoProfile','-NonInteractive','-Command',ps],capture_output=True,encoding='utf-8',timeout=12,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),check=True)
  items=json.loads(r.stdout or '[]');items=items if isinstance(items,list) else [items]
  return {x['Name']:x['ConnectionStatus'] for x in items if isinstance(x,dict) and vpn_profile_name(x.get('Name'))}
 except (OSError,ValueError,subprocess.SubprocessError):return {}
def apply_vpn(name,on):
 if not vpn_profile_name(name) or type(on) is not bool:return 'Недопустимый профиль'
 options=profiles()
 if name not in options:return 'Профиль Windows не найден'
 if (on and options[name]=='Connected') or (not on and options[name]=='Disconnected'):return ''
 exe=str(Path(os.getenv('SystemRoot',r'C:\Windows'))/'System32'/'rasdial.exe')
 try:
  completed=subprocess.run([exe,name]+([] if on else ['/disconnect']),capture_output=True,timeout=35,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
  return '' if completed.returncode==0 else f'Windows не выполнила команду (код {completed.returncode})'
 except (OSError,subprocess.SubprocessError):return 'Не удалось получить ответ от Windows'
def vpn_worker():
 global pending_vpn,vpn_busy
 while True:
  with lock:
   name=vpn_name;todo=pending_vpn;pending_vpn=None
   vpn_busy=bool(name and todo is not None)
   if vpn_busy:vpn.update(available=True,status=('подключается' if todo else 'отключается'),error='')
  error=apply_vpn(name,todo) if vpn_busy else ''
  available=profiles() if name else {}
  state=available.get(name)
  with lock:
   if name==vpn_name:
    previous=vpn['error']
    vpn.update(available=bool(name),status={'Connected':'включён','Disconnected':'выключен','Connecting':'подключается','Disconnecting':'отключается'}.get(state,'не доступен' if name else 'не настроен'),error=(error if todo is not None else previous))
   vpn_busy=False
  time.sleep(2)
def main():
 global displays,selected_monitor,pending_monitor,display_note,vpn_name
 a=argparse.ArgumentParser();a.add_argument('--test',action='store_true');args=a.parse_args()
 if not args.test:
  ctypes.windll.user32.SetProcessDPIAware()
  displays=screens()
  c=read_config()
  if displays:selected_monitor=next((d['id'] for d in displays if d['id']==c.get('monitor')),displays[min(1,len(displays)-1)]['id'])
  if vpn_profile_name(c.get('vpn_name')):vpn_name=c['vpn_name']
 ip='127.0.0.1' if args.test else address()
 srv=http.server.ThreadingHTTPServer(('127.0.0.1',0 if args.test else PORT),Handler);srv.addr=ip
 port=srv.server_port
 lan=None
 if not args.test and ip!='127.0.0.1':
  lan=http.server.ThreadingHTTPServer((ip,port),Handler);lan.addr=ip
 for service in (srv,lan):
  if service: threading.Thread(target=service.serve_forever,daemon=True).start()
 if args.test:
  import urllib.request,urllib.error
  from unittest.mock import patch
  displays=[{'id':'test1','label':'Test 1'},{'id':'test2','label':'Test 2'}]
  vpn.update(available=True,status='test')
  base=f'http://127.0.0.1:{port}'
  def request(path,secret=None,payload=None,desk=False,expected=200):
   hdr={'X-Pult-Screen' if desk else 'X-Pult-Key':secret} if secret else {}
   try:
    with urllib.request.urlopen(urllib.request.Request(base+path,data=json.dumps(payload).encode() if payload else None,headers=hdr)) as r:
     assert r.status==expected; return r.read()
   except urllib.error.HTTPError as e: assert e.code==expected,(e.code,expected)
  assert len(request('/'))>100
  request('/state',expected=403)
  request('/command',key,dict(cmd='add',value='https://evil.example/YE7VzlLtp-4'),expected=400)
  request('/command',key,dict(cmd='add',value='https://youtu.be/YE7VzlLtp-4'))
  assert b'YE7VzlLtp-4' in request('/poll?after=0',screen,desk=True)
  request('/poll?after=0',key,desk=True,expected=403)
  request('/command',key,dict(cmd='pause'))
  assert b'pause' in request('/poll?after=1',screen,desk=True)
  assert json.loads(request('/state',key))['online']
  request('/command',None,dict(cmd='monitor',value='test2'),expected=403)
  request('/command',key,dict(cmd='monitor',value='unknown'),expected=400)
  request('/command',key,dict(cmd='monitor',value='test2'))
  assert globals()['pending_monitor']=='test2'
  assert json.loads(request('/state',key))['displays'][1]['id']=='test2'
  request('/command',None,dict(cmd='vpn',value=True),expected=403)
  request('/command',key,dict(cmd='vpn',value='arbitrary command'),expected=400)
  request('/command',key,dict(cmd='vpn',value=True))
  assert globals()['pending_vpn'] is True
  with patch(__name__+'.profiles',return_value={'Test VPN':'Disconnected'}),patch(__name__+'.subprocess.run') as proc:
   proc.return_value.returncode=0
   assert apply_vpn('Test VPN',True)==''
   assert proc.call_args.args[0][1:]==['Test VPN']
   assert apply_vpn('/unknown',True) and proc.call_count==1
  with patch(__name__+'.profiles',return_value={'Test VPN':'Connected'}),patch(__name__+'.subprocess.run') as proc:
   proc.return_value.returncode=0
   assert apply_vpn('Test VPN',False)==''
   assert proc.call_args.args[0][1:]==['Test VPN','/disconnect']
  url=base+'/#'+key
  assert qrcode.make(url).size[0]>100
  print('PASS: HTTP pages, pairing auth and command isolation, URL validation, queue dispatch, pause, connected state, QR, monitor auth/selection, mocked VPN on/off');srv.shutdown();return
 ui=tk.Tk();ui.title('Screen Pult')
 tk.Label(ui,text='Screen Pult',font=('Segoe UI',20)).pack(pady=8)
 tk.Label(ui,text='На iPhone подключись к той же Wi-Fi сети, затем сканируй QR.').pack()
 photo=ImageTk.PhotoImage(qrcode.make(f'http://{ip}:{port}/#{key}').get_image()); tk.Label(ui,image=photo).pack()
 tk.Label(ui,text=f'{ip}:{port}  •  код действует до закрытия').pack()
 box=tk.StringVar()
 choices=[d['label'] for d in displays]
 def sync_monitor():
  d=next((d for d in displays if d['id']==selected_monitor),None)
  if d:box.set(d['label'])
 sync_monitor()
 monitor_menu=ttk.Combobox(ui,textvariable=box,values=choices,state='readonly');monitor_menu.pack()
 selector=tk.StringVar(value=vpn_name or 'Без управления VPN')
 tk.Label(ui,text='Профиль VPN Windows (необязательно)').pack(pady=(8,0))
 vpnmenu=ttk.Combobox(ui,textvariable=selector,state='readonly',values=[selector.get()]);vpnmenu.pack()
 def choose_vpn(event=None):
  global vpn_name,pending_vpn
  with lock:
   v=selector.get();vpn_name=v if v!='Без управления VPN' else None;pending_vpn=None
   vpn.update(available=bool(vpn_name),status='проверяется' if vpn_name else 'не настроен',error='')
  save_config()
 vpnmenu.bind('<<ComboboxSelected>>',choose_vpn)
 tk.Button(ui,text='Найти VPN-профили',command=lambda:vpnmenu.configure(values=['Без управления VPN',*profiles()])).pack()
 threading.Thread(target=vpn_worker,daemon=True).start()
 status=tk.StringVar(value='Нажми «Открыть плеер» один раз на ПК.')
 def run():
  global selected_monitor,display_note
  target=next((d for d in displays if d['label']==box.get()),None)
  if not target:return
  try:
   if move_player(target['rect']):note='плеер перенесён'
   else:desktop(port,target['rect']);note='окно плеера открывается'
   status.set(note+'. Если видео не стартует, нажми Play на ПК.')
   with lock:selected_monitor=target['id'];display_note=note
   save_config()
  except OSError as e:
   status.set(str(e))
   with lock:display_note='не удалось открыть плеер'
 def refresh_displays():
  global displays,selected_monitor
  updated=screens()
  with lock:
   changed=updated!=displays
   if changed:
    displays=updated
    if updated and not any(d['id']==selected_monitor for d in updated):selected_monitor=updated[min(1,len(updated)-1)]['id']
  if changed:monitor_menu.configure(values=[d['label'] for d in displays]);sync_monitor()
  ui.after(2500,refresh_displays)
 ui.after(2500,refresh_displays)
 def tick():
  global pending_monitor
  with lock:
   req=pending_monitor;pending_monitor=None
  if req:
   name=next((d['label'] for d in displays if d['id']==req),None)
   if name:box.set(name);run()
  ui.after(300,tick)
 monitor_menu.bind('<<ComboboxSelected>>',lambda e:run())
 ui.after(300,tick)
 tk.Button(ui,text='Открыть плеер',command=run).pack(pady=8)
 tk.Label(ui,textvariable=status).pack(pady=8)
 ui.after(700,run)
 ui.mainloop();srv.shutdown()
 if lan:lan.shutdown()
if __name__=='__main__':main()

