"""Actual released source -> selected target native history/setting continuity.

Uses only synthetic conversations and an isolated local provider. No live API calls.
"""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import subprocess
import threading
import time
import urllib.request
import zipfile

BASELINES={
    '1.1.6':(1157238946,'8874a89202d2e2503b8cd813e2baae20b66e7691fde8a62d2bd7d7119372d8e7'),
    '1.1.7':(1156093658,'aefc42d33adc2a0353eab5c02c7065bfc08d17b57eb91055333849abfee39cff'),
    '1.1.8':(1156964196,'01a97e4da4c945aae514033515319c67e2766659f3fe0bbfa307d690fb2ce096'),
}
HERE=S0=S1=HOME=PROFILE=COUNTERS=None
MODEL='gpt-6.1-sol'
OLD_PROMPT='SYNTHETIC_UPGRADE_HISTORY_USER_116'
OLD_ANSWER='SYNTHETIC_UPGRADE_HISTORY_ASSISTANT_116'
NEW_PROMPT='SYNTHETIC_UPGRADE_CONTINUE_TARGET'
NEW_ANSWER='SYNTHETIC_UPGRADE_HISTORY_ASSISTANT_TARGET'
observed=[]

class Fixture(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    def log_message(self,*_):pass
    def do_POST(self):
        payload=json.loads(self.rfile.read(int(self.headers.get('Content-Length','0'))))
        text=json.dumps(payload,ensure_ascii=True)
        seq=len(observed)+1
        observed.append({'path':self.path,'seq':seq,'model':payload.get('model'),
                         'credentialCorrect':self.headers.get('Authorization')=='Bearer fixture-history-upgrade-key',
                         'originalUserInContext':OLD_PROMPT in text,'originalAnswerInContext':OLD_ANSWER in text,
                         'continuationUserInContext':NEW_PROMPT in text})
        answer=OLD_ANSWER if seq==1 else NEW_ANSWER
        item={'type':'message','role':'assistant','id':'msg_history_'+str(seq),'content':[{'type':'output_text','text':answer,'annotations':[]}]}
        events=[{'type':'response.created','response':{'id':'resp_history_'+str(seq),'status':'in_progress'}},
                {'type':'response.output_item.added','output_index':0,'item':{'type':'message','role':'assistant','id':item['id'],'content':[]}},
                {'type':'response.output_text.delta','item_id':item['id'],'output_index':0,'content_index':0,'delta':answer},
                {'type':'response.output_item.done','output_index':0,'item':item},
                {'type':'response.completed','response':{'id':'resp_history_'+str(seq),'status':'completed','output':[item],
                                                     'usage':{'input_tokens':1,'output_tokens':2,'total_tokens':3}}}]
        data=''.join('event: '+e['type']+'\ndata: '+json.dumps(e)+'\n\n' for e in events).encode()
        self.send_response(200);self.send_header('Content-Type','text/event-stream');self.send_header('Content-Length',str(len(data)));self.send_header('Connection','close');self.end_headers();self.wfile.write(data);self.close_connection=True

class Session:
    def __init__(self,bundle,label,session=None):
        self.label=label;self.events=[];self.q=queue.Queue();self.serial=0
        self.err=(HERE/(label+'-runtime-stderr.log')).open('w',encoding='utf8')
        env=dict(os.environ,CODEX_HOME=str(HOME),COMPANY_REAL_CODEX=str(bundle/'app/resources/codex.exe'),
                 COMPANY_COMPACTION_STATE_DIR=str(COUNTERS),OPENAI_API_KEY='fixture-history-upgrade-key')
        env.pop('CUBE_GPT_BROKER_SESSION',None);env.pop('CUBE_GPT_PROVIDER_ID',None)
        if session:
            env['CUBE_GPT_BROKER_SESSION']=str(session)
            env['CUBE_GPT_PROVIDER_ID']='OpenAI'
        self.p=subprocess.Popen([str(bundle/'company-cli.exe'),'app-server','--listen','stdio://'],cwd=HERE,env=env,
                                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,text=True,encoding='utf8')
        def read():
            for line in self.p.stdout:
                try:self.q.put(json.loads(line))
                except ValueError:pass
        threading.Thread(target=read,daemon=True).start()
        self.rpc('initialize',{'clientInfo':{'name':'cube-history-upgrade-check','version':label},'capabilities':{'experimentalApi':True}})
        self.send({'method':'initialized','params':{}})
    def send(self,value):
        self.p.stdin.write(json.dumps(value)+'\n');self.p.stdin.flush()
    def wait(self,predicate,timeout=40):
        until=time.monotonic()+timeout
        while time.monotonic()<until:
            try:m=self.q.get(timeout=max(.01,until-time.monotonic()))
            except queue.Empty:break
            self.events.append(m)
            if predicate(m):return m
        raise RuntimeError('Timed out waiting for native app-server; '+self.label+' exit='+str(self.p.poll())+' last methods='+str([e.get('method') for e in self.events[-8:]]))
    def rpc(self,method,params):
        self.serial+=1;rid=self.label+'-'+str(self.serial)
        self.send({'id':rid,'method':method,'params':params})
        answer=self.wait(lambda m:m.get('id')==rid)
        if 'error' in answer:raise RuntimeError('RPC failed '+method+': '+json.dumps(answer['error']))
        return answer['result']
    def turn(self,tid,text):
        start=self.rpc('turn/start',{'threadId':tid,'input':[{'type':'text','text':text,'text_elements':[]}]})
        done=self.wait(lambda m:m.get('method')=='turn/completed' and m['params']['threadId']==tid)
        assert done['params']['turn']['status']=='completed',done
        return done
    def close(self):
        self.p.stdin.close()
        try:self.p.wait(timeout=15)
        except subprocess.TimeoutExpired:self.p.terminate();self.p.wait(timeout=5)
        self.err.close()
        if self.p.returncode:raise RuntimeError('Native runtime exit '+str(self.p.returncode))

def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(4*1024**2),b''):h.update(block)
    return h.hexdigest()
def counters(tid):
    p=COUNTERS/'turn-counters.json'
    end=time.monotonic()+5
    while time.monotonic()<end:
        if p.exists():
            value=json.loads(p.read_text())
            if tid in value.get('Chats',{}):return value['Chats'][tid]
        time.sleep(.05)
    raise RuntimeError('Persisted compaction counter missing')

def main():
    global HERE,S0,S1,HOME,PROFILE,COUNTERS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--baseline-zip',type=Path,required=True,help='Pinned public full source ZIP; SHA-256 is verified before extraction')
    parser.add_argument('--source-version',choices=tuple(BASELINES),default='1.1.6')
    parser.add_argument('--bundle',type=Path,required=True,help='Actual matching prepared target ChatGPT-Company folder')
    parser.add_argument('--target-version',choices=('1.1.7','1.1.8','1.1.9'),default='1.1.9',help='Expected target PACKAGE-MANIFEST version')
    parser.add_argument('--output',type=Path,required=True,help='New isolated evidence directory; must not already exist')
    args=parser.parse_args()
    if os.name!='nt':parser.error('Windows DPAPI and the native Windows runtime are required')
    baseline=args.baseline_zip.resolve()
    baseline_bytes,baseline_hash=BASELINES[args.source_version]
    if not baseline.is_file() or baseline.stat().st_size!=baseline_bytes or sha(baseline)!=baseline_hash:
        parser.error('Baseline does not match the pinned released '+args.source_version+' full ZIP')
    S1=args.bundle.resolve()
    try:
        manifest=json.loads((S1/'PACKAGE-MANIFEST.json').read_text('utf-8-sig'))
        if manifest['version']!=args.target_version:raise ValueError('Expected '+args.target_version)
        rows={row['path']:row for row in manifest['files']}
        for name in ('company-cli.exe','company-broker.exe','app/resources/codex.exe','compaction-settings.json'):
            row=rows[name];path=S1/name
            if path.stat().st_size!=row['bytes'] or sha(path)!=row['sha256']:raise ValueError('Mismatched component: '+name)
    except (OSError,ValueError,KeyError) as error:
        parser.error('Bundle inventory verification failed: '+str(error))
    HERE=args.output.resolve()
    HERE.mkdir(parents=True,exist_ok=False)
    S0=HERE/('source-'+args.source_version)
    with zipfile.ZipFile(baseline) as archive:
        for name in ('company-cli.exe','compaction-settings.json','app/resources/codex.exe'):
            path=S0/name;path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(archive.read('ChatGPT-Company/'+name))
    HOME=HERE/'company-profile'/'codex-home'
    PROFILE=HOME.parent
    COUNTERS=PROFILE/'Compaction'
    HOME.mkdir(parents=True,exist_ok=False)
    server=ThreadingHTTPServer(('127.0.0.1',0),Fixture)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    endpoint=f'http://127.0.0.1:{server.server_port}/v1'
    config='''# Synthetic setting preserved across the version transition.
model="gpt-6.1-sol"
model_provider="OpenAI"
model_reasoning_effort="low"
approval_policy="never"
sandbox_mode="read-only"
web_search="disabled"
[model_providers.OpenAI]
name="Synthetic history upgrade fixture"
base_url="ENDPOINT"
wire_api="responses"
env_key="OPENAI_API_KEY"
requires_openai_auth=false
supports_websockets=false
request_max_retries=0
stream_max_retries=0
[features]
api_key_model_discovery=false
image_generation=true
[analytics]
enabled=false
[desktop]
appearanceTheme="dark"
'''.replace('ENDPOINT',endpoint)
    (HOME/'config.toml').write_text(config)
    config_before=sha(HOME/'config.toml')
    session=None;broker=None
    try:
        session=Session(S0,args.source_version)
        thread=session.rpc('thread/start',{'cwd':str(HERE),'approvalPolicy':'never','sandbox':'read-only','model':MODEL})['thread']
        tid=thread['id']
        session.turn(tid,OLD_PROMPT)
        session.close();session=None
        before=counters(tid)
        assert before['CompletedTurns']==1,before
        # The exact legacy storage format is produced with Windows PowerShell DPAPI.
        legacy=PROFILE/'openai-api-key.dpapi'
        ps="Import-Module ([IO.Path]::Combine($PSHOME,'Modules\\Microsoft.PowerShell.Security\\Microsoft.PowerShell.Security.psd1'));[IO.File]::WriteAllText('"+str(legacy).replace("'","''")+"',(ConvertFrom-SecureString (ConvertTo-SecureString 'fixture-history-upgrade-key' -AsPlainText -Force)))"
        subprocess.run(['powershell.exe','-NoLogo','-NoProfile','-NonInteractive','-Command',ps],check=True,capture_output=True)
        broker_session=PROFILE/'broker-session.json'
        broker=subprocess.Popen([str(S1/'company-broker.exe'),'--profile',str(PROFILE),'--provider',endpoint,'--model',MODEL,'--session',str(broker_session),'--owner-pid',str(os.getpid()),'--test-upstream-http'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        end=time.monotonic()+10
        while not broker_session.exists() and time.monotonic()<end:
            if broker.poll() is not None:raise RuntimeError('Broker exited before migration')
            time.sleep(.05)
        s=json.loads(broker_session.read_text())
        req=urllib.request.Request(s['adminUrl'],json.dumps({'op':'state','model':MODEL}).encode(),{'Content-Type':'application/json','Authorization':'Bearer '+s['token']})
        with urllib.request.urlopen(req,timeout=10) as response:state=json.load(response)
        assert len(state['keys'])==1 and state['keys'][0]['name']=='Primary key'
        assert state['pool']['primaryId']==state['keys'][0]['id']
        session=Session(S1,args.target_version,broker_session)
        resumed=session.rpc('thread/resume',{'threadId':tid,'cwd':str(HERE),'approvalPolicy':'never','sandbox':'read-only','model':MODEL})
        old_history=json.dumps(resumed)
        assert OLD_PROMPT in old_history and OLD_ANSWER in old_history,'Resumed real history did not contain both prior markers'
        assert counters(tid)['CompletedTurns']==1,'Resume counted a second completed turn'
        session.turn(tid,NEW_PROMPT)
        session.close();session=None
        after=counters(tid)
        assert after['CompletedTurns']==2,after
        assert len(observed)==2 and all(row['credentialCorrect'] for row in observed)
        assert observed[1]['originalUserInContext'] and observed[1]['originalAnswerInContext'] and observed[1]['continuationUserInContext'],observed
        assert sha(HOME/'config.toml')==config_before,'Custom configuration changed'
        report={'check':'actual released '+args.source_version+' CLI/runtime to matching '+args.target_version+' CLI/runtime and broker, same isolated CODEX_HOME','sourceVersion':args.source_version,'sourceZipSha256':baseline_hash,'targetVersion':args.target_version,'targetBrokerSha256':sha(S1/'company-broker.exe'),'targetManifestSha256':sha(S1/'PACKAGE-MANIFEST.json'),'targetCompactionSettingsSha256':sha(S1/'compaction-settings.json'),'liveProvider':False,'provider':'loopback fixture','sourceCliSha256':sha(S0/'company-cli.exe'),'targetCliSha256':sha(S1/'company-cli.exe'),'sourceRuntimeSha256':sha(S0/'app/resources/codex.exe'),'targetRuntimeSha256':sha(S1/'app/resources/codex.exe'),'historyResumed':True,'priorUserAndAssistantPresent':True,'continuationCarriedCompleteSyntheticHistory':True,'customSettingsByteIdentical':True,'legacyCredentialMigratedToPrimary':True,'completedTurnsBefore':before['CompletedTurns'],'completedTurnsAfter':after['CompletedTurns'],'resumeDidNotCountTurn':True,'providerRequests':observed,'limitations':['No personal or existing user chats were read.','Provider responses use a local fixture; no live-provider history compatibility claim.','This check uses actual native app-server transport; GUI restart was verified separately.']}
        (HERE/'history-upgrade-result.json').write_text(json.dumps(report,indent=2))
        print(json.dumps(report,indent=2))
    finally:
        if session:
            try:session.close()
            except Exception:pass
        if broker:
            broker.terminate();broker.wait(timeout=10)
        server.shutdown();server.server_close()

if __name__=='__main__':main()
