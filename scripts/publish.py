#!/usr/bin/env python3
"""Build the documentation and optionally publish generated HTML to gh-pages."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]

def run(args, cwd=ROOT, capture=False, env=None):
    return subprocess.run([str(x) for x in args], cwd=cwd, check=True,
                          text=True, capture_output=capture, env=env)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--publish',action='store_true',help='publish compiled HTML with a fast-forward push')
    args=parser.parse_args()
    run([sys.executable,'-m','mkdocs','build','--strict','--config-file',ROOT/'docs/mkdocs.yml'])
    site=ROOT/'docs/site'
    if not (site/'index.html').is_file():raise RuntimeError('No compiled index.html')
    if not args.publish:
        print('Built: '+str(site/'index.html'));return
    # Resolve source Git identity before entering the temporary publication repo.
    remote=run(['git','remote','get-url','origin'],capture=True).stdout.strip()
    identity={}
    for key in ('name','email'):
        identity[key]=run(['git','config','user.'+key],capture=True).stdout.strip()
    head=run(['git','rev-parse','--short','HEAD'],capture=True).stdout.strip()
    with tempfile.TemporaryDirectory(prefix='hfb-sdk-pages-publish-') as tmp:
        folder=Path(tmp)
        run(['git','init','-b','gh-pages'],cwd=folder)
        run(['git','config','user.name',identity['name']],cwd=folder)
        run(['git','config','user.email',identity['email']],cwd=folder)
        run(['git','remote','add','origin',remote],cwd=folder)
        existing=run(['git','ls-remote','--heads','origin','refs/heads/gh-pages'],cwd=folder,capture=True).stdout.strip()
        if existing:
            run(['git','fetch','--depth','1','origin','gh-pages'],cwd=folder)
            run(['git','reset','--soft','FETCH_HEAD'],cwd=folder)
            # Only this disposable output checkout is cleared; source stays intact.
            run(['git','rm','-r','--cached','--ignore-unmatch','.'],cwd=folder)
        shutil.copytree(site,folder,dirs_exist_ok=True)
        (folder/'.nojekyll').touch()
        run(['git','add','--all'],cwd=folder)
        unchanged=subprocess.run(['git','diff','--cached','--quiet'],cwd=folder).returncode==0
        if unchanged and existing:
            print('Published HTML already up to date');return
        run(['git','commit','-m','Publish documentation from '+head],cwd=folder)
        run(['git','push','origin','HEAD:refs/heads/gh-pages'],cwd=folder)
    print('Published: https://fibofinanceoptimizer.github.io/hfb-sdk-docs/')

if __name__=='__main__':
    try:main()
    except (RuntimeError,subprocess.CalledProcessError) as error:
        print('Documentation publication failed: '+str(error),file=sys.stderr);sys.exit(1)
