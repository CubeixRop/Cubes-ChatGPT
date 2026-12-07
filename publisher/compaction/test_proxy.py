"""Offline executable-level protocol tests; never sends a model/API request."""
import json, os, queue, struct, subprocess, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
RELEASE = Path(r'C:\Users\cubei\AppData\Local\Temp\ChatGPT-Company-1.1.0-build\ChatGPT-Company')
PROXY = Path(os.environ.get('COMPANY_PROXY_UNDER_TEST',str(RELEASE / 'company-cli.exe')))
FAKE = HERE / 'fake-codex.exe'
CSC = Path(os.environ['WINDIR']) / r'Microsoft.NET\Framework64\v4.0.30319\csc.exe'
subprocess.run([str(CSC), '/nologo', '/target:exe', '/r:System.Web.Extensions.dll', '/out:'+str(FAKE), str(HERE/'FakeCodex.cs')], check=True)
pe=PROXY.read_bytes(); pe_offset=struct.unpack_from('<I',pe,0x3c)[0]
assert struct.unpack_from('<H',pe,pe_offset+24+68)[0]==2,'Proxy must use Windows GUI subsystem (no console)'

class Session:
    def __init__(self, state, **extras):
        self.state = Path(state); self.state.mkdir(exist_ok=True)
        self.log = self.state / ('child-%d.jsonl' % time.time_ns())
        env = dict(os.environ, COMPANY_REAL_CODEX=str(FAKE), COMPANY_COMPACTION_STATE_DIR=str(state), COMPANY_FAKE_LOG=str(self.log), **extras)
        # Use the exact desktop startup command shape, including persistent
        # startup OAuth mode, rather than a simplified app-server invocation.
        cli_args=['-c','features.code_mode_host=true','app-server','--analytics-default-enabled','--startup-oauth','--startup-client-info',json.dumps({'name':'codex_desktop','title':'Codex Desktop','version':'26.1201.41126'})]
        self.p = subprocess.Popen([str(PROXY)]+cli_args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8', env=env)
        self.q = queue.Queue(); self.seen=[]; self.serial=0
        def read():
            for line in self.p.stdout:
                try: self.q.put(json.loads(line))
                except Exception as e: self.q.put({'INVALID':line})
        threading.Thread(target=read, daemon=True).start()
        self.call('initialize', {'clientInfo':{'name':'offline-test','version':'1'}})
        self.send('initialized', {})
    def send(self,method,params,id=None):
        m={'method':method,'params':params}
        if id is not None: m['id']=id
        self.p.stdin.write(json.dumps(m)+'\n'); self.p.stdin.flush()
    def wait(self,predicate,timeout=10):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            try: m=self.q.get(timeout=max(.01,end-time.monotonic()))
            except queue.Empty: break
            self.seen.append(m)
            assert 'INVALID' not in m,m
            if predicate(m): return m
        raise AssertionError('Timed out; exit=%r; last=%r' % (self.p.poll(),self.seen[-5:]))
    def call(self,method,params):
        self.serial+=1; rid='gui-%d'%self.serial
        self.send(method,params,rid)
        return self.wait(lambda m:m.get('id')==rid)
    def turns(self,thread,first,last):
        for n in range(first,last+1):
            tid='%s-%d'%(thread,n)
            self.call('turn/start',{'threadId':thread,'input':[{'type':'text','text':'SYNTHETIC_SECRET_DO_NOT_PERSIST'}],'testTurnId':tid})
            self.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']==tid)
    def counter(self,thread):
        return json.loads((self.state/'turn-counters.json').read_text())['Chats'][thread]
    def wait_compact(self,thread):
        self.wait(lambda m:m.get('method')=='turn/completed' and m['params']['threadId']==thread and m['params']['turn']['id'].startswith('internal-'))
    def requests(self): return [json.loads(l) for l in self.log.read_text().splitlines()]
    def compacts(self,thread): return [m for m in self.requests() if m.get('method')=='thread/compact/start' and m['params']['threadId']==thread]
    def close(self):
        self.p.stdin.close(); self.p.wait(timeout=10)
        stderr=self.p.stderr.read(); assert self.p.returncode==0,(self.p.returncode,stderr)
        assert not stderr,stderr
        assert not any(str(m.get('id','')).startswith('company-compact:') for m in self.seen)

reports=[]
with tempfile.TemporaryDirectory(prefix='company-compact-tests-') as td:
    state=Path(td)/'main'
    s=Session(state,COMPANY_FAKE_DUPLICATE='1')
    s.turns('A',1,89)
    assert s.counter('A')['CompletedTurns']==89 and len(s.compacts('A'))==0
    # Drain the duplicate completion, then cross the boundary.
    s.call('test/barrier',{})
    s.turns('A',90,90); s.wait_compact('A'); s.call('test/barrier',{})
    assert s.counter('A')['CompletedTurns']==90 and len(s.compacts('A'))==1
    s.turns('B',1,89); s.call('test/barrier',{})
    assert len(s.compacts('B'))==0
    s.turns('B',90,90); s.wait_compact('B'); s.call('test/barrier',{})
    assert s.counter('B')['CompletedTurns']==90 and len(s.compacts('B'))==1
    s.turns('A',91,120); s.call('test/barrier',{})
    assert s.counter('A')['CompletedTurns']==120
    s.close()
    # Persisted count survives process restart; exactly 60 more reaches A180.
    s=Session(state,COMPANY_FAKE_DUPLICATE='1')
    s.turns('A',121,179); s.call('test/barrier',{})
    assert len(s.compacts('A'))==0 and s.counter('A')['CompletedTurns']==179
    s.turns('A',180,180); s.wait_compact('A'); s.call('test/barrier',{})
    assert s.counter('A')['CompletedTurns']==180 and s.counter('A')['CompactedThrough']==180 and len(s.compacts('A'))==1
    # Failed/interrupted turns, unrelated background turns and replay are excluded.
    for status in ('failed','interrupted'):
        rid='bad-'+status
        s.call('turn/start',{'threadId':'A','input':[],'testTurnId':rid,'testStatus':status})
        s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']==rid)
    s.call('test/event',{'event':{'method':'turn/completed','params':{'threadId':'A','turn':{'id':'background','status':'completed','items':[]}}}})
    s.call('test/event',{'event':{'method':'turn/completed','params':{'threadId':'A','turn':{'id':'A-180','status':'completed','items':[]}}}})
    assert s.counter('A')['CompletedTurns']==180
    response=s.call('test/echo',{'unicode':'你好','nested':{'hello':[1,2,3]}})
    assert response['result']['params']['unicode']=='你好'
    s.close()
    persisted=(state/'turn-counters.json').read_text()
    assert 'SYNTHETIC_SECRET' not in persisted and 'input' not in persisted and 'text' not in persisted
    reports.append('PASS: A89/A90/A179/A180, independent B90, duplicates, restart, failed/interrupted/background exclusion, GUI JSON/Unicode, metadata-only storage')

    s=Session(Path(td)/'failure',COMPANY_FAKE_COMPACT='fail-once')
    s.turns('F',1,90); s.call('test/barrier',{})
    assert s.counter('F')['Pending'] and s.counter('F')['CompletedTurns']==90
    # Before the next user turn, retry; on success queued input is forwarded.
    s.turns('F',91,91); s.call('test/barrier',{})
    assert s.counter('F')['CompletedTurns']==91 and not s.counter('F')['Pending'] and len(s.compacts('F'))==2
    s.close()
    reports.append('PASS: compaction JSON-RPC failure persists pending and retries; queued next user turn completes')

    s=Session(Path(td)/'held',COMPANY_FAKE_COMPACT='hold')
    s.turns('H',1,90)
    s.call('test/barrier',{})
    s.send('turn/start',{'threadId':'H','input':[],'testTurnId':'H-91'},'queued-user')
    s.call('test/barrier',{})
    assert not any(m.get('id')=='queued-user' for m in s.requests())
    s.call('test/release',{})
    # Release may have been consumed while waiting for the test/release response.
    if not any(m.get('id')=='queued-user' for m in s.seen): s.wait(lambda m:m.get('id')=='queued-user')
    if not any(m.get('method')=='turn/completed' and m['params']['turn']['id']=='H-91' for m in s.seen): s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']=='H-91')
    assert s.counter('H')['CompletedTurns']==91 and len(s.compacts('H'))==1
    requests=s.requests(); ci=next(i for i,m in enumerate(requests) if m.get('method')=='test/release'); ui=next(i for i,m in enumerate(requests) if m.get('id')=='queued-user')
    assert ci<ui
    s.close()
    reports.append('PASS: immediate user turn91 is held until compaction completes, then forwarded exactly once')

    s=Session(Path(td)/'late-failure',COMPANY_FAKE_COMPACT='hold-fail-once')
    s.turns('L',1,90); s.call('test/barrier',{})
    s.send('turn/start',{'threadId':'L','input':[],'testTurnId':'L-91'},'post-failure-user')
    s.call('test/release',{})
    if not any(m.get('method')=='turn/completed' and m['params']['turn']['id']=='L-91' for m in s.seen): s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']=='L-91')
    s.wait_compact('L'); s.call('test/barrier',{})
    assert s.counter('L')['CompletedTurns']==91 and s.counter('L')['CompactedThrough']==90 and len(s.compacts('L'))==2
    s.turns('L',92,179); s.call('test/barrier',{}); assert len(s.compacts('L'))==2
    s.turns('L',180,180); s.wait_compact('L'); s.call('test/barrier',{})
    assert s.counter('L')['CompletedTurns']==180 and s.counter('L')['CompactedThrough']==180 and len(s.compacts('L'))==3
    s.close()
    reports.append('PASS: asynchronous failed compaction releases queued turn91, retries, and preserves next boundary at180')

    # Pending work also survives shutdown/restart without resetting the counter.
    s=Session(Path(td)/'pending',COMPANY_FAKE_COMPACT='fail-once')
    s.turns('P',1,90); s.call('test/barrier',{}); assert s.counter('P')['Pending']; s.close()
    s=Session(Path(td)/'pending')
    s.call('thread/resume',{'threadId':'P'}); s.wait_compact('P'); s.call('test/barrier',{})
    assert s.counter('P')['CompactedThrough']==90 and s.counter('P')['CompletedTurns']==90
    s.close(); reports.append('PASS: pending compaction survives restart and resumes on chat load')

    s=Session(Path(td)/'watchdog',COMPANY_FAKE_COMPACT='hold',COMPANY_COMPACTION_TIMEOUT_SECONDS='1')
    s.turns('W',1,90); s.call('test/barrier',{})
    s.send('turn/start',{'threadId':'W','input':[],'testTurnId':'W-91'},'watchdog-user')
    s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']=='W-91',timeout=12)
    s.call('test/barrier',{})
    assert s.counter('W')['CompletedTurns']==91 and s.counter('W')['Pending']
    assert any(m.get('method')=='turn/interrupt' for m in s.requests())
    s.close()
    reports.append('PASS: stalled compaction watchdog interrupts, releases queued user turn, and preserves pending retry')

    state=Path(td)/'concurrent'
    left=Session(state); right=Session(state)
    left.turns('LEFT',1,25); right.turns('RIGHT',1,26); left.turns('LEFT',26,29)
    left.call('test/barrier',{}); right.call('test/barrier',{})
    persisted=json.loads((state/'turn-counters.json').read_text())['Chats']
    assert persisted['LEFT']['CompletedTurns']==29 and persisted['RIGHT']['CompletedTurns']==26
    left.close(); right.close()
    reports.append('PASS: independent simultaneous app-server processes merge counters without losing another chat')

    s=Session(Path(td)/'late-response',COMPANY_FAKE_LATE_RESPONSE='1')
    # Completion can race the start response. Still compact exactly at90.
    for n in range(1,91):
        s.call('turn/start',{'threadId':'R','input':[],'testTurnId':'R-%d'%n})
    s.wait_compact('R'); s.call('test/barrier',{})
    assert s.counter('R')['CompletedTurns']==90 and len(s.compacts('R'))==1
    s.close(); reports.append('PASS: completion-before-start-response ordering still compacts at90')

    env=dict(os.environ,COMPANY_REAL_CODEX=str(FAKE))
    unusual=['--exit17','space arg','trailing\\','quote"arg','$(literal)','你好']
    p=subprocess.run([str(PROXY)]+unusual,env=env,capture_output=True,text=True,encoding='utf-8',timeout=10)
    assert p.returncode==17 and json.loads(p.stdout)['args']==unusual,(p.returncode,p.stdout,p.stderr)
    for args in (['app-server','daemon','--exit17'],['app-server','proxy','--exit17'],['app-server','--print-startup-config','--exit17']):
        p=subprocess.run([str(PROXY)]+args,env=env,capture_output=True,text=True,encoding='utf-8',timeout=10)
        assert p.returncode==17 and json.loads(p.stdout)['args']==args,(p.returncode,p.stdout,p.stderr)
    reports.append('PASS: non-app-server arguments, Unicode, quotes, trailing slash and exit code transparently forwarded')
    echo=subprocess.Popen([str(PROXY),'--echo-stdin'],env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
    echoes=queue.Queue()
    threading.Thread(target=lambda:[echoes.put(line) for line in echo.stdout],daemon=True).start()
    echo.stdin.write('streaming-before-eof 你好\n');echo.stdin.flush()
    assert echoes.get(timeout=5)=='streaming-before-eof 你好\n'
    echo.stdin.close();assert echo.wait(timeout=5)==0 and not echo.stderr.read()
    reports.append('PASS: raw passthrough flushes streaming stdin before EOF (desktop startup regression)')

print('\n'.join(reports))
(HERE/'test-results.txt').write_text('\n'.join(reports)+'\n',encoding='utf-8')
