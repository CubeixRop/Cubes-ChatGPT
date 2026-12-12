"""Windows executable check: retain stdout in a descendant without losing tail output."""
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import tempfile
import threading
import time

if os.name != 'nt':
    raise SystemExit('This check needs the actual Windows CLI')
cli = Path(os.environ['COMPANY_PROXY_UNDER_TEST']).resolve()
source = r'''
using System;
using System.Diagnostics;
using System.IO;
using System.Text;
using System.Threading;
public static class PipeFixture {
 public static int Main(string[] args) {
  if (args.Length == 1 && args[0] == "holder") { Thread.Sleep(20000); return 0; }
  while (Console.ReadLine() != null) {}
  ProcessStartInfo start = new ProcessStartInfo(System.Reflection.Assembly.GetExecutingAssembly().Location, "holder");
  start.UseShellExecute=false; start.CreateNoWindow=true;
  Process holder=Process.Start(start);
  File.WriteAllText(Environment.GetEnvironmentVariable("PIPE_HOLDER_PID"),holder.Id.ToString());
  Stream output=Console.OpenStandardOutput();
  byte[] bom=new byte[]{239,187,191}; output.Write(bom,0,bom.Length);
  for (int i=0;i<300;i++) {
   string line="{\"method\":\"fixture/tail\",\"params\":{\"sequence\":"+i+",\"text\":\"中🙂 café "+new string('x',170)+"\"}}";
   string end=i==299?"":(i%3==0?"\r\n":i%3==1?"\r":"\n");
   byte[] bytes=Encoding.UTF8.GetBytes(line+end);
   if(i==0) { for(int j=0;j<bytes.Length;j++){output.WriteByte(bytes[j]);output.Flush();Thread.Sleep(1);} }
   else output.Write(bytes,0,bytes.Length);
  }
  output.Flush(); return 17;
 }
}
'''
kernel = ctypes.WinDLL('kernel32', use_last_error=True)
kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel.OpenProcess.restype = wintypes.HANDLE
kernel.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
kernel.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
kernel.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
kernel.CloseHandle.argtypes = [wintypes.HANDLE]
with tempfile.TemporaryDirectory(prefix='cube-cli-pipe-') as directory:
    root = Path(directory)
    native = root / 'native.exe'
    (root / 'native.cs').write_text(source, encoding='utf-8')
    compiler = Path(os.environ['SystemRoot']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(compiler), '/nologo', '/target:exe', '/out:'+str(native), str(root/'native.cs')], check=True)
    env = dict(os.environ, COMPANY_REAL_CODEX=str(native), COMPANY_COMPACTION_STATE_DIR=str(root/'counters'), PIPE_HOLDER_PID=str(root/'holder.pid'))
    process = subprocess.Popen([str(cli), 'app-server', '--listen', 'stdio://'], env=env,
                               stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    chunks, errors = [], []
    out = threading.Thread(target=lambda: chunks.append(process.stdout.read()), daemon=True)
    err = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
    out.start(); err.start()
    handle = None
    try:
        started = time.monotonic()
        process.stdin.close()
        deadline = time.monotonic() + 5
        while not (root/'holder.pid').exists() and time.monotonic() < deadline:
            time.sleep(.01)
        pid = int((root/'holder.pid').read_text())
        handle = kernel.OpenProcess(0x1000 | 0x1, False, pid)
        assert handle, 'Owned descendant is still alive after the CLI exits'
        image, count = ctypes.create_unicode_buffer(32768), wintypes.DWORD(32768)
        assert kernel.QueryFullProcessImageNameW(handle, 0, image, ctypes.byref(count))
        assert Path(image.value).resolve() == native.resolve(), 'Cleanup is bound to the fixture executable'
        process.wait(timeout=8)
        elapsed = time.monotonic() - started
        assert process.returncode == 17, process.returncode
        code = wintypes.DWORD()
        assert kernel.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value == 259
        kernel.TerminateProcess(handle, 0)
        out.join(timeout=5); err.join(timeout=5)
        assert not out.is_alive() and not err.is_alive()
        rows = [json.loads(line) for line in b''.join(chunks).decode('utf-8').splitlines()]
        assert len(rows) == 300 and [r['params']['sequence'] for r in rows] == list(range(300))
        assert all(r['params']['text'] == '中🙂 café '+'x'*170 for r in rows)
        assert not b''.join(errors)
        print(json.dumps({'passed': True, 'records': len(rows), 'nativeExitCode': 17,
                          'cliExitedBeforeDescendant': True, 'closeSeconds': round(elapsed, 3),
                          'splitUtf8AndBom': True, 'crLfAndUnterminatedTail': True}))
    finally:
        if process.poll() is None:
            process.terminate(); process.wait(timeout=5)
        if handle:
            kernel.TerminateProcess(handle, 0); kernel.CloseHandle(handle)
