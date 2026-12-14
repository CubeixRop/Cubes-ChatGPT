"""Offline executable-level protocol tests; never sends a model/API request."""
import json, os, queue, struct, subprocess, tempfile, threading, time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PROXY = Path(os.environ.get('COMPANY_PROXY_UNDER_TEST',str(HERE / 'company-cli.exe')))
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
    def event(self,method,params):
        return self.call('test/event',{'event':{'method':method,'params':params}})
    def usage(self,thread,turn,total,duplicate=False):
        usage={'totalTokens':total,'inputTokens':total-1,'outputTokens':1,'cachedInputTokens':0,'reasoningOutputTokens':0,'cacheWriteInputTokens':0}
        payload={'threadId':thread,'turnId':turn,'tokenUsage':{'last':usage,'total':usage,'modelContextWindow':1000000}}
        self.event('thread/tokenUsage/updated',payload)
        if duplicate:self.event('thread/tokenUsage/updated',payload)
    def held_turn(self,thread,turn):
        self.call('turn/start',{'threadId':thread,'input':[{'type':'text','text':'SYNTHETIC_SECRET_DO_NOT_PERSIST'}],'testTurnId':turn,'testStatus':'hold'})
    def finish(self,thread,turn,status='completed',error=None):
        value={'id':turn,'status':status,'items':[]}
        if error is not None:value['error']=error
        self.event('turn/completed',{'threadId':thread,'turn':value})
    def close(self):
        self.p.stdin.close(); self.p.wait(timeout=10)
        stderr=self.p.stderr.read(); assert self.p.returncode==0,(self.p.returncode,stderr)
        assert not stderr,stderr
        assert not any(str(m.get('id','')).startswith('company-compact:') for m in self.seen)

reports=[]
with tempfile.TemporaryDirectory(prefix='company-compact-tests-') as td:
    state=Path(td)/'main'
    s=Session(state,COMPANY_FAKE_DUPLICATE='1')
    s.turns('A',1,94)
    assert s.counter('A')['CompletedTurns']==94 and len(s.compacts('A'))==0
    # Drain the duplicate completion, then cross the boundary.
    s.call('test/barrier',{})
    s.turns('A',95,95); s.wait_compact('A'); s.call('test/barrier',{})
    assert s.counter('A')['CompletedTurns']==95 and len(s.compacts('A'))==1
    s.turns('B',1,94); s.call('test/barrier',{})
    assert len(s.compacts('B'))==0
    s.turns('B',95,95); s.wait_compact('B'); s.call('test/barrier',{})
    assert s.counter('B')['CompletedTurns']==95 and len(s.compacts('B'))==1
    s.turns('A',96,120); s.call('test/barrier',{})
    assert s.counter('A')['CompletedTurns']==120
    s.close()
    # Persisted count survives process restart; exactly 70 more reaches A190.
    s=Session(state,COMPANY_FAKE_DUPLICATE='1')
    s.turns('A',121,189); s.call('test/barrier',{})
    assert len(s.compacts('A'))==0 and s.counter('A')['CompletedTurns']==189
    s.turns('A',190,190); s.wait_compact('A'); s.call('test/barrier',{})
    assert s.counter('A')['CompletedTurns']==190 and s.counter('A')['CompactedThrough']==190 and len(s.compacts('A'))==1
    # Failed/interrupted turns, unrelated background turns and replay are excluded.
    for status in ('failed','interrupted'):
        rid='bad-'+status
        s.call('turn/start',{'threadId':'A','input':[],'testTurnId':rid,'testStatus':status})
        s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']==rid)
    s.call('test/event',{'event':{'method':'turn/completed','params':{'threadId':'A','turn':{'id':'background','status':'completed','items':[]}}}})
    s.call('test/event',{'event':{'method':'turn/completed','params':{'threadId':'A','turn':{'id':'A-190','status':'completed','items':[]}}}})
    assert s.counter('A')['CompletedTurns']==190
    response=s.call('test/echo',{'unicode':'你好','nested':{'hello':[1,2,3]}})
    assert response['result']['params']['unicode']=='你好'
    s.close()
    persisted=(state/'turn-counters.json').read_text()
    assert 'SYNTHETIC_SECRET' not in persisted and 'input' not in persisted and 'text' not in persisted
    reports.append('PASS: A94/A95/A189/A190, independent B95, duplicates, restart, failed/interrupted/background exclusion, GUI JSON/Unicode, metadata-only storage')

    s=Session(Path(td)/'failure',COMPANY_FAKE_COMPACT='fail-once')
    s.turns('F',1,95); s.call('test/barrier',{})
    assert s.counter('F')['Pending'] and s.counter('F')['CompletedTurns']==95
    # Before the next user turn, retry; on success queued input is forwarded.
    s.turns('F',96,96); s.call('test/barrier',{})
    assert s.counter('F')['CompletedTurns']==96 and not s.counter('F')['Pending'] and len(s.compacts('F'))==2
    s.close()
    reports.append('PASS: compaction JSON-RPC failure persists pending and retries; queued next user turn completes')

    s=Session(Path(td)/'held',COMPANY_FAKE_COMPACT='hold')
    s.turns('H',1,95)
    s.call('test/barrier',{})
    s.send('turn/start',{'threadId':'H','input':[],'testTurnId':'H-96'},'queued-user')
    s.call('test/barrier',{})
    assert not any(m.get('id')=='queued-user' for m in s.requests())
    s.call('test/release',{})
    # Release may have been consumed while waiting for the test/release response.
    if not any(m.get('id')=='queued-user' for m in s.seen): s.wait(lambda m:m.get('id')=='queued-user')
    if not any(m.get('method')=='turn/completed' and m['params']['turn']['id']=='H-96' for m in s.seen): s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']=='H-96')
    assert s.counter('H')['CompletedTurns']==96 and len(s.compacts('H'))==1
    requests=s.requests(); ci=next(i for i,m in enumerate(requests) if m.get('method')=='test/release'); ui=next(i for i,m in enumerate(requests) if m.get('id')=='queued-user')
    assert ci<ui
    s.close()
    reports.append('PASS: immediate user turn96 is held until compaction completes, then forwarded exactly once')

    s=Session(Path(td)/'late-failure',COMPANY_FAKE_COMPACT='hold-fail-once')
    s.turns('L',1,95); s.call('test/barrier',{})
    s.send('turn/start',{'threadId':'L','input':[],'testTurnId':'L-96'},'post-failure-user')
    s.call('test/release',{})
    if not any(m.get('method')=='turn/completed' and m['params']['turn']['id']=='L-96' for m in s.seen): s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']=='L-96')
    s.wait_compact('L'); s.call('test/barrier',{})
    assert s.counter('L')['CompletedTurns']==96 and s.counter('L')['CompactedThrough']==95 and len(s.compacts('L'))==2
    s.turns('L',97,189); s.call('test/barrier',{}); assert len(s.compacts('L'))==2
    s.turns('L',190,190); s.wait_compact('L'); s.call('test/barrier',{})
    assert s.counter('L')['CompletedTurns']==190 and s.counter('L')['CompactedThrough']==190 and len(s.compacts('L'))==3
    s.close()
    reports.append('PASS: asynchronous failed compaction releases queued turn96, retries, and preserves next boundary at190')

    # Pending work also survives shutdown/restart without resetting the counter.
    s=Session(Path(td)/'pending',COMPANY_FAKE_COMPACT='fail-once')
    s.turns('P',1,95); s.call('test/barrier',{}); assert s.counter('P')['Pending']; s.close()
    s=Session(Path(td)/'pending')
    s.call('thread/resume',{'threadId':'P'}); s.wait_compact('P'); s.call('test/barrier',{})
    assert s.counter('P')['CompactedThrough']==95 and s.counter('P')['CompletedTurns']==95
    s.close(); reports.append('PASS: pending compaction survives restart and resumes on chat load')

    s=Session(Path(td)/'watchdog',COMPANY_FAKE_COMPACT='hold',COMPANY_COMPACTION_TIMEOUT_SECONDS='1')
    s.turns('W',1,95); s.call('test/barrier',{})
    s.send('turn/start',{'threadId':'W','input':[],'testTurnId':'W-96'},'watchdog-user')
    s.wait(lambda m:m.get('method')=='turn/completed' and m['params']['turn']['id']=='W-96',timeout=12)
    s.call('test/barrier',{})
    assert s.counter('W')['CompletedTurns']==96 and s.counter('W')['Pending']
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
    # Completion can race the start response. Still compact exactly at95.
    for n in range(1,96):
        s.call('turn/start',{'threadId':'R','input':[],'testTurnId':'R-%d'%n})
    s.wait_compact('R'); s.call('test/barrier',{})
    assert s.counter('R')['CompletedTurns']==95 and len(s.compacts('R'))==1
    s.close(); reports.append('PASS: completion-before-start-response ordering still compacts at95')

    state=Path(td)/'sampling'
    s=Session(state)
    s.held_turn('S','single-user-turn')
    for n in range(1,95):s.usage('S','single-user-turn',n*13,duplicate=True)
    s.held_turn('OTHER','other-active')
    for n in range(1,11):s.usage('OTHER','other-active',n*13)
    assert s.counter('S')['ModelResponsesSinceCompaction']==94 and len(s.compacts('S'))==0
    assert s.counter('OTHER')['ModelResponsesSinceCompaction']==10
    s.usage('S','single-user-turn',95*13,duplicate=True)
    assert s.counter('S')['Pending'] and s.counter('S')['ModelResponsesSinceCompaction']==95
    assert not s.compacts('S'),'Sampling threshold must not interrupt active work'
    s.finish('S','single-user-turn');s.wait_compact('S');s.call('test/barrier',{})
    assert s.counter('S')['CompletedTurns']==1 and s.counter('S')['CompactedThrough']==0
    assert s.counter('S')['ModelResponsesSinceCompaction']==0 and not s.counter('S')['Pending']
    assert not s.compacts('OTHER') and s.counter('OTHER')['ModelResponsesSinceCompaction']==10
    s.close()
    s=Session(state)
    s.call('thread/resume',{'threadId':'S'})
    s.usage('S','single-user-turn',95*13,duplicate=True)
    assert s.counter('S')['ModelResponsesSinceCompaction']==0 and not s.compacts('S')
    s.close()
    reports.append('PASS:95 distinct model-usage snapshots in one userturn compact onlywhenidle; duplicate/restart replay and independentchats deduplicated; user95 cadence unchanged')

    state=Path(td)/'sampling-pending'
    s=Session(state,COMPANY_FAKE_COMPACT='fail-once')
    s.held_turn('SP','sp-active')
    for n in range(1,96):s.usage('SP','sp-active',n*15)
    s.finish('SP','sp-active');s.call('test/barrier',{})
    assert s.counter('SP')['Pending'] and s.counter('SP')['ModelResponsesSinceCompaction']==95
    s.close()
    s=Session(state)
    s.call('thread/resume',{'threadId':'SP'});s.wait_compact('SP');s.call('test/barrier',{})
    assert not s.counter('SP')['Pending'] and s.counter('SP')['ModelResponsesSinceCompaction']==0
    assert s.counter('SP')['CompletedTurns']==1
    s.close()
    reports.append('PASS: failed sampling compaction retainspending95 acrossrestart; proven successful retry resets onlymodelcount')

    limit_error={'message':'HTTP400 {"error":{"type":"invalid_request_error","code":"session_turn_limit_exceeded","message":"PROVIDER_ERROR_TEXT_MUST_NOT_BE_PERSISTED"}}','codexErrorInfo':'badRequest'}
    s=Session(Path(td)/'limit-recovery')
    s.held_turn('LIMIT','limit-active');s.usage('LIMIT','limit-active',20)
    payload={'threadId':'LIMIT','turnId':'limit-active','error':limit_error,'willRetry':False}
    s.event('error',payload);s.event('error',payload)
    assert s.counter('LIMIT')['LimitRepairPending'] and len(s.counter('LIMIT')['LimitTurnIds'])==1
    assert not s.compacts('LIMIT'),'Limit notice must not interrupt an active turn'
    assert sum(m.get('method')=='error' and m.get('params')==payload for m in s.seen)==2,'Providererrors must stayvisible'
    s.finish('LIMIT','limit-active','failed',limit_error);s.wait_compact('LIMIT');s.call('test/barrier',{})
    assert s.counter('LIMIT')['CompletedTurns']==0 and not s.counter('LIMIT')['LimitRepairPending']
    assert s.counter('LIMIT')['ModelResponsesSinceCompaction']==0 and len(s.compacts('LIMIT'))==1
    assert len([m for m in s.requests() if m.get('method')=='turn/start'])==1,'Never replay a failed userturn'
    for name,error in [('AUTH',{'message':'API_KEY_REQUIRED HTTP401'}),('OTHERERR',{'message':'HTTP500 server_error'}),('NEAR',{'message':'not_session_turn_limit_exceeded_other'})]:
        s.held_turn(name,name+'-active');s.event('error',{'threadId':name,'turnId':name+'-active','error':error,'willRetry':False});s.finish(name,name+'-active','failed',error)
        assert not s.compacts(name) and not s.counter(name)['LimitRepairPending']
    s.held_turn('TERMINAL','terminal-only')
    s.finish('TERMINAL','terminal-only','failed',{'message':'session_turn_limit_exceeded'})
    s.wait_compact('TERMINAL');s.call('test/barrier',{})
    assert not s.counter('TERMINAL')['LimitRepairPending'] and len(s.compacts('TERMINAL'))==1
    s.close()
    persisted=(Path(td)/'limit-recovery'/'turn-counters.json').read_text()
    assert 'SYNTHETIC_SECRET' not in persisted and 'PROVIDER_ERROR_TEXT' not in persisted and 'invalid_request_error' not in persisted
    reports.append('PASS: exactprovider100-turn error compactsafterfailedturn, errorsstayvisible, terminal-only detection, no401/other-erroraction, noreplay, metadatastorage')

    state=Path(td)/'limit-pending'
    s=Session(state,COMPANY_FAKE_COMPACT='fail-once')
    s.held_turn('LP','lp-turn');s.finish('LP','lp-turn','failed',limit_error);s.call('test/barrier',{})
    assert s.counter('LP')['LimitRepairPending'];s.close()
    s=Session(state)
    s.call('thread/resume',{'threadId':'LP'});s.wait_compact('LP');s.call('test/barrier',{})
    assert not s.counter('LP')['Pending'] and s.counter('LP')['CompletedTurns']==0
    s.close()
    reports.append('PASS: providerlimit repair stayspending aftercompactionfailure andrestart; successfulmanualproofrequired')

    s=Session(Path(td)/'manual')
    s.turns('MANUAL',1,50)
    for n in range(1,11):s.usage('MANUAL','MANUAL-50',n*20)
    assert s.counter('MANUAL')['ModelResponsesSinceCompaction']==10
    s.call('thread/compact/start',{'threadId':'MANUAL'});s.wait_compact('MANUAL');s.call('test/barrier',{})
    assert s.counter('MANUAL')['ModelResponsesSinceCompaction']==0
    assert s.counter('MANUAL')['CompletedTurns']==50 and s.counter('MANUAL')['CompactedThrough']==0
    s.turns('MANUAL',51,94);s.call('test/barrier',{});assert len(s.compacts('MANUAL'))==1
    s.turns('MANUAL',95,95);s.wait_compact('MANUAL');s.call('test/barrier',{})
    assert s.counter('MANUAL')['CompactedThrough']==95 and len(s.compacts('MANUAL'))==2
    s.close()
    reports.append('PASS: successfulmanualcompaction resetsmodelbudget whileoriginalcompleted-user95 schedule remainsfixed')

    s=Session(Path(td)/'manual-failed',COMPANY_FAKE_COMPACT='hold-fail-once')
    for n in range(1,11):s.usage('MF','earlier',n*20)
    s.call('thread/compact/start',{'threadId':'MF'})
    s.usage('MF','internal-1',9999,duplicate=True)
    s.call('test/release',{});s.call('test/barrier',{})
    assert s.counter('MF')['ModelResponsesSinceCompaction']==10 and not s.counter('MF')['Pending']
    s.close()
    reports.append('PASS: failedmanualcompaction neverresetsmodelcount orcountsitsownusage')

    state=Path(td)/'legacy';state.mkdir()
    (state/'turn-counters.json').write_text(json.dumps({'Version':1,'Chats':{'OLD':{'CompletedTurns':94,'CompactedThrough':0,'Pending':False,'CompletedTurnIds':['OLD-%d'%n for n in range(1,95)],'UserTurnIds':[],'IgnoredTurnIds':[]}}}))
    s=Session(state);s.turns('OLD',95,95);s.wait_compact('OLD');s.call('test/barrier',{})
    assert s.counter('OLD')['CompletedTurns']==95 and s.counter('OLD')['CompactedThrough']==95 and s.counter('OLD')['ModelResponsesSinceCompaction']==0
    s.close();reports.append('PASS: oldVersion1 counterfiles migrate withoutlosingcompleted-usercounts')

    # Real previous releases recorded multiples of80. Preserve their counts,
    # but use the new absolute95/190 boundaries instead of waiting until175/255.
    for old_boundary, next_boundary in ((80,95),(160,190)):
        state=Path(td)/('old80-cadence-'+str(old_boundary));state.mkdir()
        name='UPGRADE-'+str(old_boundary)
        (state/'turn-counters.json').write_text(json.dumps({'Version':1,'Chats':{name:{
            'CompletedTurns':old_boundary,'CompactedThrough':old_boundary,
            'Pending':False,'CompletedTurnIds':[name+'-'+str(n) for n in range(1,old_boundary+1)],
            'UserTurnIds':[],'IgnoredTurnIds':[]}}}))
        s=Session(state);s.call('thread/resume',{'threadId':name});s.call('test/barrier',{})
        assert s.counter(name)['CompletedTurns']==old_boundary and not s.compacts(name)
        s.turns(name,old_boundary+1,next_boundary-1);s.call('test/barrier',{})
        assert not s.compacts(name) and s.counter(name)['CompletedTurns']==next_boundary-1
        s.close();s=Session(state)
        s.turns(name,next_boundary,next_boundary);s.wait_compact(name);s.call('test/barrier',{})
        assert s.counter(name)['CompletedTurns']==next_boundary and s.counter(name)['CompactedThrough']==next_boundary
        assert len(s.compacts(name))==1
        s.close()
    reports.append('PASS: upgrade preserves old80/160 counters and uses95/190 boundaries acrossrestart withoutreset orduplicatecompaction')

    s=Session(Path(td)/'usage-optout')
    s.call('initialize',{'clientInfo':{'name':'test','version':'1'},'capabilities':{'optOutNotificationMethods':['thread/tokenUsage/updated','error','item/started','turn/completed','unrelated/notification']}})
    assert s.requests()[-1]['params']['capabilities']['optOutNotificationMethods']==['unrelated/notification']
    s.close();reports.append('PASS: lifecycle/usage/error opt-outs negotiated whileunrelatedpreferences preserved')

    s=Session(Path(td)/'resume-existing-limit')
    old_failure={'id':'previous-limit','status':'failed','items':[],'error':limit_error}
    s.call('thread/resume',{'threadId':'EXISTING','testTurns':[old_failure]})
    s.wait_compact('EXISTING');s.call('test/barrier',{})
    assert len(s.compacts('EXISTING'))==1 and not s.counter('EXISTING')['Pending']
    # The same previously repaired failure must remain idempotent on replay.
    s.call('thread/resume',{'threadId':'EXISTING','testTurns':[old_failure]});s.call('test/barrier',{})
    assert len(s.compacts('EXISTING'))==1
    for name,latest in [('STALE',{'id':'later-good','status':'completed','items':[]}),('STALE-MANUAL',{'id':'later-manual','status':'completed','items':[{'type':'contextCompaction','id':'manual'}]}),('OTHER-LATEST',{'id':'later-auth','status':'failed','items':[],'error':{'message':'HTTP401 API_KEY_REQUIRED'}})]:
        s.call('thread/resume',{'threadId':name,'testTurns':[old_failure,latest]});s.call('test/barrier',{})
        assert not s.compacts(name)
    s.close();reports.append('PASS: resume repairslatestpre-install providerlimit; repairedduplicates/oldererrors andlatermanualcompaction neverretrigger')

    s=Session(Path(td)/'late-terminal-response',COMPANY_FAKE_LATE_RESPONSE='1')
    s.call('turn/start',{'threadId':'LATE-LIMIT','input':[],'testTurnId':'late-limit-terminal','testStatus':'failed','testError':limit_error})
    s.wait_compact('LATE-LIMIT');s.call('test/barrier',{})
    assert len(s.compacts('LATE-LIMIT'))==1 and not s.counter('LATE-LIMIT')['Pending']
    assert s.counter('LATE-LIMIT')['CompletedTurns']==0
    assert 'late-limit-terminal' in s.counter('LATE-LIMIT')['IgnoredTurnIds']
    for status in ('failed','interrupted'):
        thread='LATE-'+status.upper();turn='late-'+status
        s.call('turn/start',{'threadId':thread,'input':[],'testTurnId':turn,'testStatus':status})
        assert turn in s.counter(thread)['IgnoredTurnIds'] and s.counter(thread)['CompletedTurns']==0
        # A terminal turn is idle even when its turn/start response arrives last.
        # Crossing the usage threshold must compact immediately, not stay busy.
        for n in range(1,96):s.usage(thread,turn,n*17)
        s.wait_compact(thread);s.call('test/barrier',{})
        assert len(s.compacts(thread))==1 and not s.counter(thread)['Pending']
        assert s.counter(thread)['ModelResponsesSinceCompaction']==0
    s.close();reports.append('PASS: failedlimit/ordinaryfailed/interrupted completion-before-start-response neverleavechatbusy; pendingrepairandusagecompaction proceed')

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

    s=Session(Path(td)/'credential-error-sanitization')
    leaked_fixture='sk-fixture-invalid-credential-do-not-persist'
    raw_error='Error running remote compact task: unexpected status 401 Unauthorized: Incorrect API key provided: '+leaked_fixture+'; auth error code: invalid_api_key'
    s.event('error',{'threadId':'AUTH-ERROR','error':{'code':401,'message':raw_error}})
    event=next(m for m in s.seen if m.get('method')=='error' and m.get('params',{}).get('threadId')=='AUTH-ERROR')
    serialized=json.dumps(event)
    assert leaked_fixture not in serialized
    assert 'Manage API keys' in serialized and 'rejected this saved API key' in serialized
    # Ordinary user content is passed through unchanged even if it discusses an
    # authentication error; the guard is restricted to protocol error surfaces.
    original='The docs explain what Incorrect API key provided means.'
    s.event('assistant/message',{'threadId':'AUTH-ERROR','text':original})
    ordinary=next(m for m in s.seen if m.get('method')=='assistant/message')
    assert ordinary['params']['text']==original
    s.close()
    reports.append('PASS: invalid-key remote-task errors are actionable and redact credential text; ordinary assistant content remains unchanged')

    s=Session(Path(td)/'gateway-error-sanitization')
    legacy='unexpected status 502 Bad Gateway: The provider rejected the request (provider_rejected). It was not automatically replayed, url: http://127.0.0.1:50807/v1/responses'
    for index, code in enumerate(('provider_gateway_error','provider_unavailable','provider_timeout','provider_server_error')):
        raw='native error: '+json.dumps({'error':{'code':code,'message':'safe broker error'}})+', url: http://127.0.0.1:50807/v1/responses'
        thread='GATEWAY-'+str(index)
        s.event('error',{'threadId':thread,'error':{'code':502,'message':raw}})
        event=next(m for m in s.seen if m.get('method')=='error' and m.get('params',{}).get('threadId')==thread)
        shown=event['params']['error']['message']
        assert 'Execution status is unknown' in shown and 'completed tool actions' in shown,shown
        assert '127.0.0.1' not in shown and 'safe broker error' not in shown,shown
    s.event('error',{'threadId':'GATEWAY-LEGACY','error':{'code':502,'message':legacy}})
    event=next(m for m in s.seen if m.get('method')=='error' and m.get('params',{}).get('threadId')=='GATEWAY-LEGACY')
    assert 'gateway failed (502)' in event['params']['error']['message'] and '127.0.0.1' not in json.dumps(event)
    for index, (status, prose) in enumerate(((502,'The provider gateway failed (502).'),
            (503,'The provider is temporarily unavailable (503).'), (504,'The provider gateway timed out (504).'),
            (500,'The provider returned a server error.'))):
        thread='NATIVE-PROSE-'+str(index)
        raw=f'unexpected status {status}: {prose} Execution status is unknown, url: http://127.0.0.1:50807/v1/responses'
        s.event('error',{'threadId':thread,'error':{'code':status,'message':raw}})
        event=next(m for m in s.seen if m.get('method')=='error' and m.get('params',{}).get('threadId')==thread)
        shown=event['params']['error']['message']
        assert prose in shown and 'completed tool actions' in shown and '127.0.0.1' not in shown,shown
    s.held_turn('GATEWAY-TURN','gateway-turn')
    s.finish('GATEWAY-TURN','gateway-turn','failed',{'code':'provider_gateway_error','message':legacy})
    s.call('test/barrier',{})
    turn=next(m for m in s.seen if m.get('method')=='turn/completed' and m['params']['threadId']=='GATEWAY-TURN')
    assert turn['params']['turn']['error']['code']=='provider_gateway_error'
    assert 'Execution status is unknown' in turn['params']['turn']['error']['message']
    assert not s.compacts('GATEWAY-TURN') and s.counter('GATEWAY-TURN')['CompletedTurns']==0
    s.event('error',{'threadId':'LIMIT-PRESERVED','error':{'code':'session_turn_limit_exceeded','message':legacy}})
    event=next(m for m in s.seen if m.get('method')=='error' and m.get('params',{}).get('threadId')=='LIMIT-PRESERVED')
    assert event['params']['error']['code']=='session_turn_limit_exceeded'
    assert event['params']['error']['message']==legacy, 'A structured turn-limit marker must suppress gateway relabeling throughout its error.'
    s.event('error',{'threadId':'CONTEXT-REVIEW','error':{'code':'opaque_context_credential_unknown',
        'message':'No context sent. Open Manage API keys and review context ABCD1234. Untrusted extra text.'}})
    event=next(m for m in s.seen if m.get('method')=='error' and m.get('params',{}).get('threadId')=='CONTEXT-REVIEW')
    assert 'review context ABCD1234' in event['params']['error']['message'] and 'Untrusted extra text' not in json.dumps(event)
    ordinary=legacy+'; docs: '+json.dumps({'code':'provider_gateway_error'})
    s.event('assistant/message',{'threadId':'ORDINARY-GATEWAY','text':ordinary})
    event=next(m for m in s.seen if m.get('method')=='assistant/message' and m.get('params',{}).get('threadId')=='ORDINARY-GATEWAY')
    assert event['params']['text']==ordinary
    s.close()
    reports.append('PASS: gateway errors explain uncertain execution without local URLs or replay; failed turns do not count or compact; ordinary content and turn-limit codes remain intact')

print('\n'.join(reports))
(HERE/'test-results.txt').write_text('\n'.join(reports)+'\n',encoding='utf-8')
