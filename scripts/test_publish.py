from pathlib import Path
import shutil,subprocess,tempfile,os,sys
source=Path(__file__).resolve().parents[1]
python=sys.executable
def run(args,cwd):return subprocess.run([str(x) for x in args],cwd=cwd,text=True,capture_output=True,check=True).stdout.strip()
with tempfile.TemporaryDirectory(prefix='hfb-public-docs-test-') as tmp:
 root=Path(tmp);work=root/'source';work.mkdir();bare=root/'remote.git'
 shutil.copytree(source/'docs',work/'docs',ignore=shutil.ignore_patterns('site','.venv'))
 shutil.copytree(source/'scripts',work/'scripts');shutil.copy2(source/'.gitignore',work/'.gitignore')
 run(['git','init','--bare',bare],root);run(['git','init','-b','main'],work)
 run(['git','config','user.name','HFB Docs Test'],work);run(['git','config','user.email','docs@example.invalid'],work)
 run(['git','remote','add','origin',bare],work)
 stale=work/'docs/pages/assets/stale.txt';stale.write_text('fixture')
 run(['git','add','.'],work);run(['git','commit','-m','test source'],work);main=run(['git','rev-parse','HEAD'],work)
 run([python,'scripts/publish.py','--publish'],work)
 first=run(['git','--git-dir',bare,'rev-parse','gh-pages'],root)
 assert run(['git','rev-parse','HEAD'],work)==main
 assert run(['git','status','--porcelain'],work)==''
 assert run(['git','--git-dir',bare,'show','gh-pages:assets/stale.txt'],root)=='fixture'
 stale.unlink();run(['git','add','-u'],work);run(['git','commit','-m','remove stale generated fixture'],work)
 main=run(['git','rev-parse','HEAD'],work);run([python,'scripts/publish.py','--publish'],work)
 assert run(['git','--git-dir',bare,'rev-parse','gh-pages^'],root)==first
 tree=run(['git','--git-dir',bare,'ls-tree','-r','--name-only','gh-pages'],root).splitlines()
 assert 'index.html' in tree and '.nojekyll' in tree and 'assets/stale.txt' not in tree
 assert run(['git','rev-parse','HEAD'],work)==main
 assert run(['git','status','--porcelain'],work)==''
 print('PASS two local publications: fast-forward history, stale output removed, source branch/working tree preserved; no network')
