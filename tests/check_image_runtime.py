"""Actual runtime + broker native image execution against local compatible fixture."""
import argparse,base64,json,os,queue,subprocess,threading,time
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('--bundle',type=Path,required=True,help='Prepared ChatGPT-Company folder with matching company-cli.exe and app/resources/codex.exe')
parser.add_argument('--output',type=Path,required=True,help='New isolated evidence directory; must not already exist')
args=parser.parse_args()
ROOT=Path(__file__).resolve().parents[1]
HERE=args.output.resolve()
HERE.mkdir(parents=True,exist_ok=False)
RUNTIME=args.bundle.resolve()/'app/resources/codex.exe'
CLI=args.bundle.resolve()/'company-cli.exe'
if not RUNTIME.is_file() or not CLI.is_file():raise SystemExit('Bundle is missing the native runtime or CLI bridge')
if not (ROOT/'broker/build/company-broker.exe').is_file():raise SystemExit('Build broker/build/company-broker.exe before this check')
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/lGQAAAAASUVORK5CYII=')
CALL={'type':'function_call','id':'fc_image_fixture','call_id':'call_image_fixture','name':'imagegen','namespace':'image_gen','arguments':json.dumps({'prompt':'One blue cube on a white desk.','transparent_background':False})}
observed=[]
class Handler(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def do_POST(self):
  raw=self.rfile.read(int(self.headers.get('Content-Length','0')));d=json.loads(raw)
  observed.append({'path':self.path,'body':d,'authorization':self.headers.get('Authorization')})
  if self.path=='/v1/images/generations':
   out=json.dumps({'created':1700000000,'data':[{'b64_json':base64.b64encode(PNG).decode()}]}).encode();kind='application/json'
  else:
   seq=sum(x['path']=='/v1/responses' for x in observed)
   events=[]
   def event(t,**kwargs):events.append('event: '+t+'\ndata: '+json.dumps({'type':t,**kwargs})+'\n\n')
   event('response.created',response={'id':'resp_fixture_'+str(seq),'status':'in_progress','output':[]})
   if seq==1:
    event('response.output_item.added',output_index=0,item={**CALL,'arguments':''})
    event('response.function_call_arguments.delta',item_id=CALL['id'],output_index=0,delta=CALL['arguments'])
    event('response.function_call_arguments.done',item_id=CALL['id'],output_index=0,arguments=CALL['arguments'])
    event('response.output_item.done',output_index=0,item=CALL)
   event('response.completed',response={'id':'resp_fixture_'+str(seq),'status':'completed','output':[CALL] if seq==1 else [],'usage':{'input_tokens':1,'output_tokens':1,'total_tokens':2}})
   out=''.join(events).encode();kind='text/event-stream'
  self.send_response(200);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(out)));self.send_header('Connection','close');self.end_headers();self.wfile.write(out)
  self.close_connection=True
server=ThreadingHTTPServer(('127.0.0.1',0),Handler);threading.Thread(target=server.serve_forever,daemon=True).start()
run=HERE/'compatible-fixture';run.mkdir(exist_ok=True)
profile=run/'profile';profile.mkdir(exist_ok=True)
home=run/'codex-home';home.mkdir(exist_ok=True)
session=run/'session.json';session.unlink(missing_ok=True)
broker=subprocess.Popen([str(ROOT/'broker/build/company-broker.exe'),'--profile',str(profile),'--provider',f'http://127.0.0.1:{server.server_port}/v1','--model','gpt-6.1-sol','--session',str(session),'--owner-pid',str(os.getpid()),'--test-upstream-http'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
runtime=None
try:
 for _ in range(200):
  if session.exists():break
  if broker.poll() is not None:raise RuntimeError('broker exited')
  time.sleep(.05)
 s=json.loads(session.read_text())
 import urllib.request
 def admin(op,**kwargs):
  request=urllib.request.Request(s['adminUrl'],data=json.dumps({'op':op,**kwargs}).encode(),headers={'Authorization':'Bearer '+s['token'],'Content-Type':'application/json'})
  return json.load(urllib.request.urlopen(request,timeout=10))
 state=admin('state')
 if not state['keys']:
  state=admin('add',name='Synthetic image fixture',key='fixture-image-primary',model='gpt-6.1-sol')
 key=state['keys'][0]['id']
 admin('assign',id=key,model='gpt-image-2');admin('primary',id=key,model='gpt-image-2')
 (home/'config.toml').write_text('model="gpt-6.1-sol"\nmodel_provider="OpenAI"\nmodel_reasoning_effort="low"\napproval_policy="never"\nsandbox_mode="read-only"\n[model_providers.OpenAI]\nname="Fixture"\nbase_url="'+f'http://127.0.0.1:{server.server_port}/v1'+'"\nwire_api="responses"\nenv_key="OPENAI_API_KEY"\nhttp_headers={"x-openai-actor-authorization"="local-image-extension"}\n[features]\nimage_generation=true\napi_key_model_discovery=false\n[analytics]\nenabled=false\n')
 env=dict(os.environ,CODEX_HOME=str(home),COMPANY_REAL_CODEX=str(RUNTIME),CUBE_GPT_BROKER_SESSION=str(session),CUBE_GPT_PROVIDER_ID='OpenAI')
 runtime=subprocess.Popen([str(CLI),'app-server','--listen','stdio://'],cwd=run,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf8')
 q=queue.Queue()
 def read():
  for line in runtime.stdout:
   try:q.put(json.loads(line))
   except ValueError:pass
 threading.Thread(target=read,daemon=True).start()
 def send(m):runtime.stdin.write(json.dumps(m)+'\n');runtime.stdin.flush()
 def rpc(i,m,params):
  send({'id':i,'method':m,'params':params})
  while True:
   r=q.get(timeout=30)
   if r.get('id')==i:return r
 rpc(1,'initialize',{'clientInfo':{'name':'cube-compatible-image-fixture','version':'1.1.7'},'capabilities':{'experimentalApi':True}})
 send({'method':'initialized','params':{}})
 t=rpc(2,'thread/start',{'cwd':str(run),'approvalPolicy':'never','sandbox':'read-only','model':'gpt-6.1-sol'})
 tid=t['result']['thread']['id']
 rpc(3,'turn/start',{'threadId':tid,'input':[{'type':'text','text':'Generate one blue cube image.','text_elements':[]}]})
 items=[]
 end=time.monotonic()+45
 while time.monotonic()<end:
  r=q.get(timeout=45)
  if r.get('method') in ('item/started','item/completed'):
   item=r['params']['item']
   if item.get('type')=='imageGeneration':items.append(item)
  if r.get('method')=='turn/completed':break
 imagecalls=[r for r in observed if r['path']=='/v1/images/generations']
 saved=[i.get('savedPath') for i in items if i.get('savedPath')]
 result={'check':'actual bundled app-server + actual compiled broker + compatible local image fixture','liveProvider':False,'imageToolItems':[{k:i.get(k) for k in ['type','status','failure','savedPath']} for i in items], 'upstreamPaths':[r['path'] for r in observed],'imageRequestCount':len(imagecalls),'imageModelPreserved':bool(imagecalls and imagecalls[0]['body']['model']=='gpt-image-2'),'credentialAppliedPerRequest':all(r['authorization']=='Bearer fixture-image-primary' for r in observed),'savedImageExact':bool(saved and Path(saved[-1]).read_bytes()==PNG)}
 # Keep only synthetic request bodies and remove fixture authorization before saving evidence.
 for row in observed:row.pop('authorization',None)
 # Request bodies are intentionally not exported: the runtime may add local host instructions.
 # The result below contains only synthetic operation metadata.
 (HERE/'compatible-fixture-result.json').write_text(json.dumps(result,indent=2),encoding='utf8')
 print(json.dumps(result))
 assert len(imagecalls)==1 and result['savedImageExact'] and result['credentialAppliedPerRequest'] and result['imageModelPreserved'], 'Native image execution was not verified'
finally:
 if runtime:
  runtime.stdin.close()
  try:runtime.wait(timeout=10)
  except subprocess.TimeoutExpired:runtime.terminate();runtime.wait(timeout=5)
 broker.terminate();broker.wait(timeout=10);server.shutdown()
