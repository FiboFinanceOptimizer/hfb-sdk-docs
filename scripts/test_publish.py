from pathlib import Path
import shutil,subprocess,tempfile,sys
source=Path(__file__).resolve().parents[1]
def run(args,cwd,ok=True):
    p=subprocess.run([str(x) for x in args],cwd=cwd,text=True,capture_output=True)
    if ok and p.returncode:raise RuntimeError(p.stdout+p.stderr)
    return p
with tempfile.TemporaryDirectory(prefix='hfb-docs-publish-test-') as tmp:
    root=Path(tmp);work=root/'source';work.mkdir();bare=root/'remote.git'
    shutil.copytree(source/'docs',work/'docs',ignore=shutil.ignore_patterns('site','.venv'))
    shutil.copytree(source/'scripts',work/'scripts');shutil.copy2(source/'.gitignore',work/'.gitignore')
    run(['git','init','--bare',bare],root);run(['git','init','-b','main'],work)
    run(['git','config','user.name','HFB Docs Test'],work);run(['git','config','user.email','docs@example.invalid'],work)
    run(['git','remote','add','origin',bare],work)
    run(['git','add','.'],work);run(['git','commit','-m','test source'],work)
    head=run(['git','rev-parse','HEAD'],work).stdout.strip()
    run([sys.executable,'scripts/publish.py','--publish'],work)
    assert run(['git','--git-dir',bare,'rev-parse','main'],root).stdout.strip()==head
    assert run(['git','status','--porcelain'],work).stdout.strip()==''
    (work/'docs/pages/index.md').write_text('uncommitted fixture')
    p=run([sys.executable,'scripts/publish.py','--publish'],work,False)
    assert p.returncode and 'Commit source changes' in p.stderr
    assert run(['git','--git-dir',bare,'rev-parse','main'],root).stdout.strip()==head
    run(['git','switch','-c','test-topic'],work)
    p=run([sys.executable,'scripts/publish.py','--publish'],work,False)
    assert p.returncode and 'requires branch main' in p.stderr
    assert run(['git','branch','--show-current'],work).stdout.strip()=='test-topic'
print('PASS local build/push; dirty tree and non-main refused; no automatic commits, branch switches or force pushes; no network')
