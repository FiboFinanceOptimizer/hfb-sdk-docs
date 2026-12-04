#!/usr/bin/env python3
"""Build the documentation; optionally push committed main for automatic deployment."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
def run(args,capture=False):
    return subprocess.run([str(x) for x in args],cwd=ROOT,check=True,
                          text=True,capture_output=capture)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true',help='push a clean main checkout to trigger GitHub Actions')
    args=parser.parse_args()
    if args.publish:
        if run(['git','branch','--show-current'],True).stdout.strip()!='main':
            raise RuntimeError('Publication requires branch main; no branch was switched')
        if run(['git','status','--porcelain'],True).stdout.strip():
            raise RuntimeError('Commit source changes before publication; nothing was pushed')
    run([sys.executable,'-m','mkdocs','build','--strict','--config-file',ROOT/'docs/mkdocs.yml'])
    site=ROOT/'docs/site/index.html'
    if not site.is_file():raise RuntimeError('No compiled index.html')
    print('Built: '+str(site))
    if args.publish:
        run(['git','push','origin','main'])
        print('Main pushed. Follow the Documentation / GitHub Pages workflow for deployment status.')

if __name__=='__main__':
    try:main()
    except (RuntimeError,subprocess.CalledProcessError) as error:
        print('Documentation publication failed: '+str(error),file=sys.stderr);sys.exit(1)
