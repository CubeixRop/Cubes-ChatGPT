"""Build the local Cube-GPT request manager without third-party dependencies."""
import argparse
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=pathlib.Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    csc = pathlib.Path('C:/Windows/Microsoft.NET/Framework64/v4.0.30319/csc.exe')
    subprocess.run([str(csc), '/nologo', '/target:exe', '/platform:x64', '/optimize+',
                    '/debug-', '/out:' + str(args.output), '/reference:System.dll',
                    '/reference:System.Core.dll', '/reference:System.Security.dll',
                    '/reference:System.Web.Extensions.dll', str(ROOT / 'CompanyBroker.cs')], check=True)

if __name__ == '__main__':
    main()
