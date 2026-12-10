#!/usr/bin/env python3
"""Anonymous public-shop checks; no credentials, purchases or off-origin fetches."""
import hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time, urllib.request, urllib.error

ROOT = pathlib.Path(__file__).resolve().parents[1]
ORIGIN = 'https://www.jesusschmuck.com/'
QUEUE = ORIGIN + 'wp-json/jsagent-public/v1/visual-queue'

def get_queue():
    req = urllib.request.Request(QUEUE, headers={'User-Agent':'Jesusschmuck-Public-Quality/1.0'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                data = r.read(1024*1024+1)
            break
        except (urllib.error.URLError,TimeoutError,OSError) as exc:
            retryable=not isinstance(exc,urllib.error.HTTPError) or exc.code in (408,429) or exc.code>=500
            if not retryable or attempt==2:raise
            print('Public queue temporarily unavailable; retrying read',attempt+1)
            time.sleep(2*(attempt+1))
    if len(data)>1024*1024: raise ValueError('queue too large')
    return json.loads(data)['jobs']

def run(job):
    jid = job['job_id']
    if not re.fullmatch('[a-f0-9]{40}',jid): raise ValueError('job id')
    if job['scenario'] not in ('initial','variation_selection'): raise ValueError('scenario')
    if not re.fullmatch('[a-f0-9]{64}', job['source_fingerprint']): raise ValueError('source')
    output = ROOT/'results'/jid
    if (output/'report.json').exists(): return
    chrome = shutil.which('google-chrome') or shutil.which('chromium')
    if not chrome: raise RuntimeError('Sandboxed Chrome missing')
    with tempfile.TemporaryDirectory() as tmp:
        manifest = pathlib.Path(tmp)/'manifest.json'
        manifest.write_text(json.dumps(job.get('manifest',{})))
        # No --no-sandbox, no profile reuse, no production-server changes.
        browser_env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','LANG','LC_ALL','TMPDIR')}
        subprocess.run([sys.executable,str(ROOT/'quality/capture.py'),'--job-id',jid,
                        '--url',job['url'],'--origin',ORIGIN,'--scenario',job['scenario'],
                        '--chromium',chrome,'--output',tmp,'--manifest',str(manifest)],check=True,timeout=240,env=browser_env)
        report=json.loads((pathlib.Path(tmp)/'report.json').read_text())
        report['source_fingerprint']=job['source_fingerprint']
        report['runner']={'provider':'github_actions','run_id':os.environ.get('GITHUB_RUN_ID',''),
                          'source_commit':os.environ.get('GITHUB_SHA',''),
                          'sandbox_disabled':False,'authenticated':False,
                          'worker_sha256':hashlib.sha256((ROOT/'quality/capture.py').read_bytes()).hexdigest()}
        output.mkdir(parents=True,exist_ok=True)
        for c in report['captures']:
            name=c['viewport']+'.png'
            c.pop('png_base64')
            c['file']=name
            shutil.copyfile(pathlib.Path(tmp)/name,output/name)
        (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2))
    print('Completed public visual job',jid)

if __name__=='__main__':
    requests=[]
    for path in sorted((ROOT/'requests').glob('*.json')):
        requests.append(json.loads(path.read_text()))
    try: requests += get_queue()
    except Exception as e:
        if not requests: raise
        print('Queue unavailable; using explicit requests:',type(e).__name__)
    seen=set()
    for job in requests:
        if job['job_id'] in seen or (ROOT/'results'/job['job_id']/'report.json').exists(): continue
        seen.add(job['job_id'])
        try: run(job)
        except Exception as e:
            print('Job failed:',job['job_id'],type(e).__name__,str(e)[:250])
            raise
        if len(seen)>=3: break
