"""Bundled CLI schema/handshake smoke. Does not start a turn or call a model."""
import json,os,queue,subprocess,tempfile,threading
from pathlib import Path
HERE=Path(__file__).resolve().parent
# Keep the smoke test portable across release builds.  The old script pinned a
# deleted 1.1.0 staging directory and failed before launching the current CLI.
ROOT=Path(os.environ.get('COMPANY_REAL_SMOKE_ROOT', str(HERE.parent))).resolve()
if not (ROOT/'company-cli.exe').is_file():
    raise SystemExit('Set COMPANY_REAL_SMOKE_ROOT to a prepared ChatGPT-Company root containing company-cli.exe')
with tempfile.TemporaryDirectory(prefix='company-real-smoke-') as state:
    (Path(state)/'isolated-code-home').mkdir()
    env=dict(os.environ,COMPANY_REAL_CODEX=str(ROOT/'app/resources/codex.exe'),COMPANY_COMPACTION_STATE_DIR=state,CODEX_HOME=str(Path(state)/'isolated-code-home'))
    p=subprocess.Popen([str(ROOT/'company-cli.exe'),'app-server','--listen','stdio://'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8',env=env)
    q=queue.Queue()
    def read():
        for line in p.stdout:q.put(json.loads(line))
    threading.Thread(target=read,daemon=True).start()
    p.stdin.write(json.dumps({'id':1,'method':'initialize','params':{'clientInfo':{'name':'company-cli-offline-smoke','version':'1.1.0'},'capabilities':{'experimentalApi':True,'optOutNotificationMethods':['turn/completed','item/completed']}}})+'\n');p.stdin.flush()
    while True:
        m=q.get(timeout=25)
        if m.get('id')==1:
            assert 'result' in m,m
            print(json.dumps({'initialize':'PASS','resultKeys':list(m['result'].keys())}));break
    p.stdin.write(json.dumps({'method':'initialized','params':{}})+'\n');p.stdin.flush()
    p.stdin.close();p.wait(timeout=20)
    assert p.returncode==0,(p.returncode,p.stderr.read())
    # Bundled CLI warns that it refuses PATH helper aliases under Temp.
    # This is expected with the deliberately isolated offline test home.
    stderr=p.stderr.read()
    assert not stderr or ('Refusing to create helper binaries under temporary dir' in stderr and 'Error:' not in stderr),stderr
    out=Path(state)/'schema'
    r=subprocess.run([str(ROOT/'company-cli.exe'),'app-server','generate-json-schema','--out',str(out)],env=env,capture_output=True,text=True,timeout=30)
    assert r.returncode==0 and (out/'v2/ThreadCompactStartParams.json').exists(),r.stderr
    schema=json.loads((out/'v2/ThreadCompactStartParams.json').read_text())
    assert schema['required']==['threadId']
    args=['-c','features.code_mode_host=true','app-server','--analytics-default-enabled','--startup-oauth','--startup-client-info',json.dumps({'name':'codex_desktop','title':'Codex Desktop','version':'26.1201.41126'})]
    for executable in (ROOT/'app/resources/codex.exe',ROOT/'company-cli.exe'):
        startup=subprocess.Popen([str(executable)]+args,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
        output=queue.Queue()
        def read_startup(proc=startup,items=output):
            for line in proc.stdout:items.put(json.loads(line))
        threading.Thread(target=read_startup,daemon=True).start()
        startup.stdin.write(json.dumps({'id':101,'method':'configRequirements/read'})+'\n');startup.stdin.flush()
        response=output.get(timeout=15)
        assert response['id']==101 and 'requirements' in response['result'],response
        startup.stdin.close();assert startup.wait(timeout=10)==0
        stderr=startup.stderr.read()
        assert not stderr or ('Refusing to create helper binaries under temporary dir' in stderr and 'Error:' not in stderr),stderr
    result='PASS: bundled real codex app-server stdio initialize (experimentalApi=true and lifecycle opt-out negotiation), initialized notification, EOF clean exit 0; expected Temp-home helper warning only.\nPASS: bundled real codex schema generation through proxy; thread/compact/start exact required threadId verified.\nPASS: exact desktop startup argv including --startup-oauth and escaped --startup-client-info; configRequirements/read response received before EOF both directly and through proxy.\nNo chat/model API request was sent.\n'
    print(result)
    (HERE/'real-smoke-results.txt').write_text(result,encoding='utf-8')
