#!/usr/bin/env python3
"""Isolated batch tests. Fake capture output stays in temporary test directories."""
import importlib.util,json,os,pathlib,subprocess,tempfile,urllib.error
from unittest.mock import patch

here=pathlib.Path(__file__).resolve().parent
def module(name):
    spec=importlib.util.spec_from_file_location('test_'+name,here/(name+'.py'))
    value=importlib.util.module_from_spec(spec);spec.loader.exec_module(value);return value
runner=module('run');publisher=module('publish');checks=0
def ok(v,label):
    global checks
    checks+=1
    if not v:raise AssertionError(label)
def job(n):return {'job_id':str(n)*40,'url':'https://www.jesusschmuck.com/','scenario':'initial','source_fingerprint':'a'*64,'manifest':{}}

with tempfile.TemporaryDirectory() as directory:
    root=pathlib.Path(directory);(root/'quality').mkdir();(root/'quality/capture.py').write_bytes((here/'capture.py').read_bytes())
    calls=[]
    def capture(j):
        calls.append(j['job_id'])
        if j['job_id']=='2'*40:raise subprocess.TimeoutExpired(['private-fixture-command'],240)
        path=root/'results'/j['job_id'];path.mkdir(parents=True,exist_ok=True)
        for name in ('mobile.png','desktop.png'):(path/name).write_bytes(b'isolated fixture; never a public screenshot')
        runner.atomic_json(path/'report.json',{'test_fixture':True})
    with patch.object(runner,'ROOT',root),patch.object(runner,'run',capture):
        result=runner.process_jobs([job(1),job(2),job(3)],now=1000)
        ok(result['complete']==2 and result['failed']==1,'one failure does not stop following jobs')
        ok(len(calls)==3,'all three attempted')
        path=root/'results'/('2'*40)/'status.json';s=json.loads(path.read_text())
        ok(s['state']=='retry_wait' and s['attempts']==1 and s['next_retry_at']==1900,'first failure bounded backoff')
        ok(s['error_code']=='timeout' and 'private-fixture' not in path.read_text(),'no command or exception details published')
        runner.process_jobs([job(2)],now=1100);ok(len(calls)==3,'early retry deferred')
        runner.process_jobs([job(2)],now=1900);s=json.loads(path.read_text())
        ok(s['attempts']==2 and s['next_retry_at']==3700,'second retry has longer backoff')
        runner.process_jobs([job(2)],now=3700);s=json.loads(path.read_text())
        ok(s['state']=='needs_attention' and s['attempts']==3,'third failure stops automatic attempts')
        runner.process_jobs([job(2)],now=99999);ok(len(calls)==5,'terminal job stays stopped')
        runner.process_jobs([job(1),job(3)],now=99999);ok(len(calls)==5,'complete bundles are reused')
        result=runner.process_jobs([{'job_id':'../../secret'},job(4),job(4)],now=99999)
        ok(result['invalid']==1 and result['complete']==1,'invalid entry isolated and duplicates ignored')
        partial=root/'results'/('5'*40);partial.mkdir();(partial/'mobile.png').write_bytes(b'partial')
        runner.atomic_json(partial/'status.json',{'state':'retry_wait'})
        files=publisher.files_to_publish(root/'results')
        ok(partial/'status.json' in files and partial/'mobile.png' not in files,'partial PNG excluded but status retained')
        ok(root/'results'/('3'*40)/'report.json' in files,'successful later job selected for publication')
        (partial/'secret.txt').write_text('private fixture')
        ok(partial/'secret.txt' not in publisher.files_to_publish(root/'results'),'publication is allowlisted')
        malformed=root/'results'/('6'*40);malformed.mkdir();runner.atomic_json(malformed/'status.json',{'source_fingerprint':'a'*64,'worker_sha256':runner.provenance()['worker_sha256'],'attempts':'corrupt'})
        ok(runner.process_jobs([job(6)],now=99999)['complete']==1,'corrupt sidecar does not break batch')

class Response:
    def __init__(self,data):self.data=data
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def read(self,n):return self.data
calls=[]
def intermittent(*a,**kw):
    calls.append(kw)
    if len(calls)<3:raise urllib.error.URLError('fixture timeout')
    return Response(b'{"verified":true,"jobs":[]}')
with patch.object(runner.urllib.request,'urlopen',intermittent),patch.object(runner.time,'sleep'):
    ok(runner.get_queue()==[] and len(calls)==3,'network retries bounded and verified empty queue accepted')
for body in (b'{"verified":false,"jobs":[]}',b'{"jobs":[]}',b'{"verified":true,"jobs":{}}'):
    with patch.object(runner.urllib.request,'urlopen',return_value=Response(body)):
        try:runner.get_queue()
        except ValueError:ok(True,'unverified queue cannot become empty success')
        else:raise AssertionError('unverified queue accepted')
calls=[]
def denied(*a,**kw):calls.append(kw);raise urllib.error.HTTPError(runner.QUEUE,403,'denied',{},None)
with patch.object(runner.urllib.request,'urlopen',denied):
    try:runner.get_queue()
    except urllib.error.HTTPError:ok(len(calls)==1,'HTTP 403 is not bypassed or retried')
    else:raise AssertionError('denial ignored')
with tempfile.TemporaryDirectory() as directory:
    root=pathlib.Path(directory);(root/'quality').mkdir();(root/'quality/capture.py').write_bytes((here/'capture.py').read_bytes())
    with patch.object(runner,'ROOT',root),patch.object(runner,'get_queue',side_effect=TimeoutError('private fixture detail')):
        ok(runner.main()==1,'unavailable queue makes run unsuccessful')
        health=json.loads((root/'results/worker-status.json').read_text())
        ok(not health['queue_verified'] and health['state']=='queue_unavailable','unavailable worker heartbeat honest')
        ok('private fixture' not in json.dumps(health),'heartbeat contains no raw exception')
with tempfile.TemporaryDirectory() as directory:
    root=pathlib.Path(directory);(root/'quality').mkdir();(root/'quality/capture.py').write_bytes((here/'capture.py').read_bytes())
    def mixed_capture(j):
        if j['job_id']=='2'*40:raise TimeoutError('private fixture detail')
        p=root/'results'/j['job_id'];p.mkdir(parents=True,exist_ok=True)
        for name in ('report.json','mobile.png','desktop.png'):(p/name).write_text('isolated fixture')
    with patch.object(runner,'ROOT',root),patch.object(runner,'get_queue',return_value=[job(1),job(2),job(3)]),patch.object(runner,'run',mixed_capture):
        ok(runner.main()==1,'mixed batch marks workflow unsuccessful')
        health=json.loads((root/'results/worker-status.json').read_text())
        ok(health['state']=='partial_failure' and health['counts']['complete']==2,'partial success remains recorded despite workflow failure')
print(f'PASS {checks} batch isolation, retry, privacy, heartbeat and publication checks')
