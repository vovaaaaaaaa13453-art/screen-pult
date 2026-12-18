const {spawn}=require('node:child_process'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{let py,chrome,ws;const temp=fs.mkdtempSync(path.join(os.tmpdir(),'pult-yt-qa-'));try{
py=spawn(path.join('.venv','Scripts','python.exe'),['-u','-c',"import app; s=app.http.server.ThreadingHTTPServer(('127.0.0.1',0),app.Handler);s.addr='127.0.0.1';print(s.server_port,app.screen,app.key,flush=True);s.serve_forever()"],{stdio:['ignore','pipe','inherit']});
const [port,screen,key]=(await new Promise((ok,fail)=>{py.stdout.once('data',d=>ok(d.toString().trim()));py.once('error',fail)})).split(' ');
const base='http://127.0.0.1:'+port;
const ex=['C:/Program Files/Google/Chrome/Application/chrome.exe','C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(fs.existsSync);
chrome=spawn(ex,['--headless=new','--remote-debugging-port=0','--user-data-dir='+temp,'--autoplay-policy=no-user-gesture-required','--no-first-run',base+'/screen#'+screen],{stdio:'ignore'});for(let i=0;i<80&&!fs.existsSync(path.join(temp,'DevToolsActivePort'));i++)await sleep(250);
const cport=fs.readFileSync(path.join(temp,'DevToolsActivePort'),'utf8').trim().split(/\r?\n/)[0];const [tab]=(await(await fetch('http://127.0.0.1:'+cport+'/json/list')).json()).filter(t=>t.type==='page');
ws=new WebSocket(tab.webSocketDebuggerUrl);await new Promise((ok,fail)=>{ws.onopen=ok;ws.onerror=fail});let id=0;const ev=expression=>new Promise((resolve,reject)=>{let n=++id;const handler=e=>{let m=JSON.parse(e.data);if(m.id!==n)return;ws.removeEventListener('message',handler);m.error?reject(m.error):resolve(m.result.result.value)};ws.addEventListener('message',handler);ws.send(JSON.stringify({id:n,method:'Runtime.evaluate',params:{expression,returnByValue:true}}))});
const read=()=>ev("({ready:typeof ready!=='undefined'&&ready,state:typeof player!=='undefined'&&player&&player.getPlayerState&&player.getPlayerState()||0,at:typeof player!=='undefined'&&player&&player.getCurrentTime&&player.getCurrentTime()||0,msg:document.querySelector('#s')?.textContent})");
let result;for(let i=0;i<35;i++){result=await read();if(result?.ready)break;await sleep(500)}
console.log('IFRAME_INITIAL',JSON.stringify(result));if(!result?.ready)throw Error('IFrame API did not become ready in browser');
let res=await fetch(base+'/command',{method:'POST',headers:{'X-Pult-Key':key,'Content-Type':'application/json'},body:JSON.stringify({cmd:'add',value:'https://youtu.be/YE7VzlLtp-4'})});if(!res.ok)throw Error('Failed to queue clip');
for(let i=0;i<35;i++){result=await read();if(result?.at>0||result?.msg)break;await sleep(500)}
console.log('IFRAME_PLAYBACK',JSON.stringify(result));if(!(result?.at>0))throw Error('No observed media playback');
res=await fetch(base+'/command',{method:'POST',headers:{'X-Pult-Key':key,'Content-Type':'application/json'},body:JSON.stringify({cmd:'pause'})});await sleep(900);result=await read();console.log('IFRAME_PAUSE',JSON.stringify(result));if(!res.ok||result?.state!==2)throw Error('Pause not observed');
const send=(cmd,value)=>fetch(base+'/command',{method:'POST',headers:{'X-Pult-Key':key,'Content-Type':'application/json'},body:JSON.stringify({cmd,value})});
await send('seek',10);await sleep(1300);result=await read();console.log('IFRAME_SEEK',JSON.stringify(result));if(!(result.at>7))throw Error('Seek not observed');
await send('add','https://youtu.be/YE7VzlLtp-4'); const before=await(await fetch(base+'/state',{headers:{'X-Pult-Key':key}})).json(); if(before.queue.length!==1)throw Error('Queue not observed');
await send('next');await sleep(1300);result=await read();const after=await(await fetch(base+'/state',{headers:{'X-Pult-Key':key}})).json();console.log('IFRAME_NEXT',JSON.stringify(result),JSON.stringify(after));if(after.queue.length||result.state!==1||result.at>7)throw Error('Next did not reload')
}finally{ws?.close();chrome?.kill();py?.kill();await sleep(500);try{fs.rmSync(temp,{recursive:true,force:true})}catch{}}})().catch(e=>{console.error(e.message||e);process.exitCode=1});
