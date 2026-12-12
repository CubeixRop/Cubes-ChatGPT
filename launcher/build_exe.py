"""Build an offline single-file Cube-GPT launcher. No publishing credentials used."""
import argparse,hashlib,json,pathlib,re,struct,subprocess,zipfile
ROOT=pathlib.Path(__file__).resolve().parent
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(4*1024**2),b''):h.update(block)
    return h.hexdigest()

def validate_version(value):
    if not isinstance(value,str) or not re.fullmatch(r'(0|[1-9][0-9]{0,8})(?:\.(0|[1-9][0-9]{0,8})){2,3}',value):
        raise ValueError('Version must be x.y.z or x.y.z.w without prefixes, suffixes or leading zeros')
    if not all(len(part)<=9 and int(part)<=999999999 for part in value.split('.')):
        raise ValueError('Version component is too large')
    return value
def main():
    p=argparse.ArgumentParser();p.add_argument('--zip',type=pathlib.Path,required=True);p.add_argument('--output',type=pathlib.Path,required=True);a=p.parse_args()
    with zipfile.ZipFile(a.zip) as z:
        manifest=z.read('ChatGPT-Company/PACKAGE-MANIFEST.json');m=json.loads(manifest)
        assert len(z.namelist())==len(m['files'])+1 and z.testzip() is None
    version=validate_version(m['version']);digest=sha(a.zip);manifest_hash=hashlib.sha256(manifest).hexdigest();build=ROOT/'build';build.mkdir(exist_ok=True)
    info='namespace CubeGpt { public static class BuildInfo { public const string Version="'+version+'"; public const string PayloadSha256="'+digest+'"; public const long PayloadBytes='+str(a.zip.stat().st_size)+'L; public const string ManifestSha256="'+manifest_hash+'"; }}'
    (build/'BuildInfo.cs').write_text(info,encoding='utf8');stub=build/'Cube-GPT.stub.exe'
    csc=pathlib.Path('C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe')
    args=[str(csc),'/nologo','/target:winexe','/platform:x64','/optimize+','/debug-','/out:'+str(stub),'/win32manifest:'+str(ROOT/'app.manifest')]
    args += ['/reference:'+n for n in ['System.dll','System.Core.dll','System.Drawing.dll','System.Windows.Forms.dll','System.Security.dll','System.IO.Compression.dll','System.Web.Extensions.dll','System.Management.dll']]
    args += [str(ROOT/n) for n in ['CubeGpt.cs','CredentialStore.cs','BundleStore.cs']]+[str(build/'BuildInfo.cs')]
    subprocess.run(args,check=True)
    a.output.parent.mkdir(parents=True,exist_ok=True)
    with a.output.open('xb') as out:
        out.write(stub.read_bytes());offset=out.tell()
        with a.zip.open('rb') as inp:
            for block in iter(lambda:inp.read(4*1024**2),b''):out.write(block)
        out.write(struct.pack('<8sqqq',b'CUBEGPT1',offset,a.zip.stat().st_size,0))
    result={'name':a.output.name,'version':version,'bytes':a.output.stat().st_size,'sha256':sha(a.output),'payloadBytes':a.zip.stat().st_size,'payloadSha256':digest,'manifestSha256':manifest_hash,'offset':offset,'stubSha256':sha(stub),'apiKeyIncluded':False,'githubTokenIncluded':False,'authenticodeSigned':False}
    (build/'exe-build.json').write_text(json.dumps(result,indent=2),encoding='utf8');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
