"""Build the local Cube-GPT request manager without third-party dependencies."""
import argparse
import hashlib
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent
CODEX_MODELS = ROOT / 'codex-model-catalog-0.177.4.json'
CODEX_PROMPT = ROOT / 'codex-default-prompt-0.177.4.txt'
CODEX_LICENSE = ROOT / 'CODEX-APACHE-LICENSE.txt'
PINNED_RESOURCES = {
    CODEX_MODELS: '46a084eb29fd60c0c70794695f30cf0a427f02622e5c5888001bd010de64d8cb',
    CODEX_PROMPT: 'ac8ae107a0d72fe3476b430afb161ea4e67da2e446d778aefc44828160559807',
    CODEX_LICENSE: 'd17f227e4df5da1600391338865ce0f3055211760a36688f816941d58232d8dc',
}

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    if any(not resource.is_file() for resource in PINNED_RESOURCES):
        raise SystemExit('Pinned Codex 0.177.4 model metadata and license resources are required to build the broker.')
    for resource, expected in PINNED_RESOURCES.items():
        if hashlib.sha256(resource.read_bytes()).hexdigest() != expected:
            raise SystemExit('Pinned Codex resource hash mismatch: ' + resource.name)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    csc = pathlib.Path('C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe')
    subprocess.run([str(csc), '/nologo', '/target:exe', '/platform:x64', '/optimize+',
                    '/debug-', '/out:' + str(args.output), '/reference:System.dll',
                    '/reference:System.Core.dll', '/reference:System.Security.dll',
                    '/reference:System.Web.Extensions.dll',
                    '/resource:' + str(CODEX_MODELS) + ',CubeGpt.Broker.CodexModels.json',
                    '/resource:' + str(CODEX_PROMPT) + ',CubeGpt.Broker.CodexDefaultPrompt.txt',
                    '/resource:' + str(CODEX_LICENSE) + ',CubeGpt.Broker.CodexApacheLicense.txt',
                    str(ROOT / 'CompanyBroker.cs')], check=True)

if __name__ == '__main__':
    main()
