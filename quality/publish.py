#!/usr/bin/env python3
"""Commit only public results using the short-lived Actions token."""
import base64, os, pathlib, subprocess
def git(*args,**kw): return subprocess.run(['git',*args],check=True,**kw)
git('config','user.name','github-actions[bot]')
git('config','user.email','41898282+github-actions[bot]@users.noreply.github.com')
root=pathlib.Path('results')
if not root.exists(): raise SystemExit(0)
git('add','--','results')
if subprocess.run(['git','diff','--cached','--quiet']).returncode==0: raise SystemExit(0)
git('commit','-m','Record public shop visual checks')
env=dict(os.environ)
token=env.pop('GH_TOKEN')
env.update(GIT_CONFIG_COUNT='1',GIT_CONFIG_KEY_0='http.https://github.com/.extraheader',
           GIT_CONFIG_VALUE_0='AUTHORIZATION: basic '+base64.b64encode(('x-access-token:'+token).encode()).decode())
git('push','origin','HEAD:refs/heads/shop-quality',env=env)
