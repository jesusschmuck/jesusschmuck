#!/usr/bin/env python3
"""Anonymous public-shop checks; bounded retries and isolated job outcomes."""
import hashlib, json, os, pathlib, re, shutil, subprocess, sys, tempfile, time
import urllib.request, urllib.error, urllib.parse

ROOT=pathlib.Path(__file__).resolve().parents[1]
ORIGIN='https://www.jesusschmuck.com/'
QUEUE=ORIGIN+'wp-json/jsagent-public/v1/visual-queue'
MAX_ATTEMPTS=3

def atomic_json(path,value):
    path.parent.mkdir(parents=True,exist_ok=True)
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(value,ensure_ascii=False,indent=2))
    temp.replace(path)

def get_queue():
    req=urllib.request.Request(QUEUE,headers={'User-Agent':'Jesusschmuck-Public-Quality/1.1'})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req,timeout=30) as response:data=response.read(1024*1024+1)
            break
        except (urllib.error.URLError,TimeoutError,OSError) as exc:
            retryable=not isinstance(exc,urllib.error.HTTPError) or exc.code in (408,429) or exc.code>=500
            if not retryable or attempt==2:raise
            print('Public queue temporarily unavailable; retrying read',attempt+1)
            time.sleep(2*(attempt+1))
    if len(data)>1024*1024:raise ValueError('queue size')
    value=json.loads(data)
    if value.get('verified') is not True or not isinstance(value.get('jobs'),list):raise ValueError('queue not verified')
    return value['jobs']

def validate_job(job):
    if not isinstance(job,dict):raise ValueError('job structure')
    if not re.fullmatch('[a-f0-9]{40}',str(job.get('job_id',''))):raise ValueError('job id')
    if job.get('scenario') not in ('initial','variation_selection'):raise ValueError('scenario')
    if not re.fullmatch('[a-f0-9]{64}',str(job.get('source_fingerprint',''))):raise ValueError('source')
    parsed=urllib.parse.urlsplit(job.get('url',''))
    if parsed.scheme!='https' or parsed.hostname!='www.jesusschmuck.com' or parsed.port or parsed.username or parsed.password or parsed.query or parsed.fragment:raise ValueError('public origin')
    denied=('wp-admin','wp-json','wp-login','checkout','warenkorb','/cart','/kasse','my-account','mein-konto','order-pay','order-received','..')
    if any(x in urllib.parse.unquote(parsed.path).lower() for x in denied):raise ValueError('private target')

def provenance():
    return {'run_id':os.environ.get('GITHUB_RUN_ID',''),'source_commit':os.environ.get('GITHUB_SHA',''),
            'worker_sha256':hashlib.sha256((ROOT/'quality/capture.py').read_bytes()).hexdigest()}

def run(job):
    jid=job['job_id'];output=ROOT/'results'/jid
    chrome=shutil.which('google-chrome') or shutil.which('chromium')
    if not chrome:raise FileNotFoundError('Sandboxed Chrome unavailable')
    with tempfile.TemporaryDirectory() as tmp:
        manifest=pathlib.Path(tmp)/'manifest.json';manifest.write_text(json.dumps(job.get('manifest',{})))
        browser_env={k:v for k,v in os.environ.items() if k in ('PATH','HOME','LANG','LC_ALL','TMPDIR')}
        subprocess.run([sys.executable,str(ROOT/'quality/capture.py'),'--job-id',jid,'--url',job['url'],
                        '--origin',ORIGIN,'--scenario',job['scenario'],'--chromium',chrome,'--output',tmp,
                        '--manifest',str(manifest)],check=True,timeout=180,env=browser_env)
        report=json.loads((pathlib.Path(tmp)/'report.json').read_text())
        report['source_fingerprint']=job['source_fingerprint']
        report['runner']={'provider':'github_actions',**provenance(),'sandbox_disabled':False,'authenticated':False}
        output.mkdir(parents=True,exist_ok=True)
        for capture in report['captures']:
            name=capture['viewport']+'.png';capture.pop('png_base64');capture['file']=name
            shutil.copyfile(pathlib.Path(tmp)/name,output/name)
        atomic_json(output/'report.json',report)
    print('Completed public visual job',jid)

def error_code(exc):
    if isinstance(exc,(subprocess.TimeoutExpired,TimeoutError)):return 'timeout'
    if isinstance(exc,urllib.error.HTTPError) and exc.code in (401,403):return 'access_denied'
    if isinstance(exc,urllib.error.URLError):return 'connection_failed'
    if isinstance(exc,FileNotFoundError):return 'worker_unavailable'
    if isinstance(exc,subprocess.CalledProcessError):return 'browser_failed'
    return 'report_invalid'

def process_jobs(jobs,now=None):
    now=int(time.time()) if now is None else now
    counts={'complete':0,'failed':0,'deferred':0,'invalid':0}
    seen=set();attempted=0
    for job in jobs:
        try:validate_job(job)
        except (ValueError,TypeError):counts['invalid']+=1;continue
        jid=job['job_id']
        if jid in seen:continue
        seen.add(jid);output=ROOT/'results'/jid
        if all((output/name).is_file() for name in ('report.json','mobile.png','desktop.png')):continue
        old={}
        try:old=json.loads((output/'status.json').read_text())
        except (OSError,ValueError):pass
        same=old.get('source_fingerprint')==job['source_fingerprint'] and old.get('worker_sha256')==provenance()['worker_sha256'] and type(old.get('attempts')) is int and 1<=old['attempts']<=3 and type(old.get('next_retry_at')) is int
        if same and (old.get('state')=='needs_attention' or old.get('next_retry_at',0)>now):counts['deferred']+=1;continue
        attempts=(int(old.get('attempts',0)) if same else 0)+1
        status={'schema_version':1,'job_id':jid,'url':job['url'],'scenario':job['scenario'],
                'source_fingerprint':job['source_fingerprint'],**provenance(),'attempts':attempts,'attempted_at':now}
        try:
            run(job)
            status.update(state='complete',next_retry_at=0,error_code='none');counts['complete']+=1
        except Exception as exc:
            code=error_code(exc)
            stop=attempts>=MAX_ATTEMPTS or code in ('access_denied','report_invalid')
            status.update(state='needs_attention' if stop else 'retry_wait',next_retry_at=0 if stop else now+900*attempts,error_code=code)
            counts['failed']+=1
            # No exception message, command, credential or page dump enters public status.
            print('Public visual job failed:',jid,code)
        atomic_json(output/'status.json',status)
        attempted+=1
        if attempted>=3:break
    return counts

def main():
    requests=[]
    for path in sorted((ROOT/'requests').glob('*.json')):
        try:requests.append(json.loads(path.read_text()))
        except (OSError,ValueError):print('Rejected invalid explicit request file')
    health={'schema_version':1,'at':int(time.time()),**provenance(),'queue_verified':False}
    try:requests+=get_queue();health['queue_verified']=True
    except Exception as exc:
        health['error_code']=error_code(exc)
        print('Queue read failed:',health['error_code'])
    counts=process_jobs(requests)
    health.update(counts=counts,state='queue_unavailable' if not health['queue_verified'] else ('partial_failure' if counts['failed'] or counts['invalid'] else 'ok'))
    atomic_json(ROOT/'results/worker-status.json',health)
    print(json.dumps({'public_worker':health['state'],'counts':counts}))
    return 1 if health['state']!='ok' else 0

if __name__=='__main__':raise SystemExit(main())
