#!/usr/bin/env python3
"""Publish only allowlisted public status or complete screenshot bundles."""
import base64, json, os, pathlib, re, subprocess

def git(*args,**kw):return subprocess.run(['git',*args],check=True,**kw)

def files_to_publish(root):
    files=[]
    if (root/'worker-status.json').is_file():files.append(root/'worker-status.json')
    for path in sorted(root.glob('*')):
        if not path.is_dir() or not re.fullmatch('[a-f0-9]{40}',path.name):continue
        if (path/'status.json').is_file():files.append(path/'status.json')
        bundle=[path/name for name in ('report.json','mobile.png','desktop.png')]
        if all(p.is_file() and not p.is_symlink() for p in bundle):files+=bundle
    return [p for p in files if not p.is_symlink()]

def main():
    root=pathlib.Path('results');files=files_to_publish(root)
    if not files:return 0
    git('config','user.name','github-actions[bot]')
    git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
    git('add','--',*[str(p) for p in files])
    if subprocess.run(['git','diff','--cached','--quiet']).returncode==0:return 0
    git('commit','-m','Record public shop visual results and bounded status')
    env=dict(os.environ);token=env.pop('GH_TOKEN')
    env.update(GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='http.https://github.com/.extraheader',
               GIT_CONFIG_VALUE_0='AUTHORIZATION: basic '+base64.b64encode(('x-access-token:'+token).encode()).decode())
    git('push','origin','HEAD:refs/heads/shop-quality',env=env)
    return 0

if __name__=='__main__':raise SystemExit(main())
