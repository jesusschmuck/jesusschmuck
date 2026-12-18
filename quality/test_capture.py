#!/usr/bin/env python3
"""Real sandboxed Chromium tests against an isolated anonymous local fixture."""
import argparse, base64, hashlib, http.server, importlib.util, json, os, pathlib, shutil, tempfile, threading, urllib.parse
from unittest import mock

here=pathlib.Path(__file__).resolve().parent
worker_path=here/'capture.py' if (here/'capture.py').exists() else here.parent/'worker/capture.py'
spec=importlib.util.spec_from_file_location('quality_worker',worker_path)
worker=importlib.util.module_from_spec(spec);spec.loader.exec_module(worker)
checks=0;posts=0
def ok(value,label):
    global checks
    checks+=1
    if not value: raise AssertionError(label)

def test_browser_startup():
    class Process:
        def __init__(self, code=None): self.code=code
        def poll(self): return self.code
    with tempfile.TemporaryDirectory() as tmp:
        portfile=pathlib.Path(tmp)/'DevToolsActivePort'
        clock=[0.0]
        def advance(seconds):
            clock[0]+=seconds
            if clock[0]>=20: portfile.write_text('9222\n')
        with mock.patch.object(worker.time,'monotonic',side_effect=lambda:clock[0]), mock.patch.object(worker.time,'sleep',side_effect=advance):
            ok(worker.wait_for_browser_port(Process(),portfile)==9222 and clock[0]>=20,'browser starting after old 12s limit is accepted')
        portfile.write_text('')
        with mock.patch.object(worker.time,'sleep',side_effect=lambda _:portfile.write_text('9333\n')):
            ok(worker.wait_for_browser_port(Process(),portfile)==9333,'partially written port file is retried')
        portfile.unlink()
        clock[0]=0.0
        with mock.patch.object(worker.time,'monotonic',side_effect=lambda:clock[0]), mock.patch.object(worker.time,'sleep',side_effect=lambda seconds:clock.__setitem__(0,clock[0]+seconds)):
            try: worker.wait_for_browser_port(Process(),portfile,timeout=1)
            except RuntimeError as exc: ok('timed out after 1s' in str(exc),'startup timeout is explicit and bounded')
            else: raise AssertionError('stalled browser accepted')
        portfile.write_text('9222\n')
        try: worker.wait_for_browser_port(Process(7),portfile)
        except RuntimeError as exc: ok('exit code 7' in str(exc),'exited browser rejected even with stale port file')
        else: raise AssertionError('exited browser accepted')

class Fixture(http.server.BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def do_GET(self):
        path=urllib.parse.urlsplit(self.path).path
        if path=='/missing.svg':self.send_error(404);return
        if path.endswith('.svg'):
            data=b'<svg xmlns="http://www.w3.org/2000/svg" width="40" height="40"><rect width="40" height="40" fill="gold"/></svg>'
            self.send_response(200);self.send_header('Content-Type','image/svg+xml');self.end_headers();self.wfile.write(data);return
        mode=path.strip('/')
        link='<a href="?attribute_colour=gold">Gold selection link</a>' if mode=='links' else ''
        broken='<img width="80" height="80" src="/missing.svg" alt="known broken fixture"><img width="80" height="80" src="https://outside.invalid/badge.svg" alt="policy-blocked fixture">' if mode=='broken' else ''
        html='''<!doctype html><meta name="viewport" content="width=device-width, initial-scale=1"><title>Isolated shop quality fixture</title>
<style>body{margin:0;font:20px sans-serif}main{max-width:900px;margin:auto;padding:16px;box-sizing:border-box}.space{height:1700px}img{display:block}button,select{padding:10px}</style>
<main><form class="variations_form"><select name="attribute_colour"><option value="">Select</option><option value="gold">Gold</option><option value="silver">Silver</option></select><input name="variation_id" value="0"><button type="button" class="single_add_to_cart_button" disabled>Cart</button></form>'''+link+'''
<div class="summary"><span class="price"><span class="amount">29,99 EUR</span></span></div><div class="woocommerce-product-gallery"><img width="160" height="160" class="wp-post-image" src="/gold.svg"></div>'''+broken+'''
<div class="space"></div><img class="lazy" width="160" height="160" alt="lazy fixture" data-src="/lazy.svg" src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7"><div class="space"></div></main>
<script>const s=document.querySelector('select');s.addEventListener('change',()=>{const gold=s.value==='gold';document.querySelector('[name=variation_id]').value=gold?'101':'102';document.querySelector('button').disabled=!gold;document.querySelector('.amount').textContent=gold?'29,99 EUR':'19,99 EUR';const i=document.querySelector('.wp-post-image');i.src=gold?'/gold.svg':'/silver.svg';i.setAttribute('data-large_image',location.origin+(gold?'/gold.svg':'/silver.svg'));});
if(new URLSearchParams(location.search).get('attribute_colour')){s.value='gold';s.dispatchEvent(new Event('change',{bubbles:true}));}
const io=new IntersectionObserver(items=>items.forEach(e=>{if(e.isIntersecting&&e.target.dataset.src){e.target.src=e.target.dataset.src;delete e.target.dataset.src;}}));io.observe(document.querySelector('.lazy'));
fetch('https://outside.invalid/blocked').catch(()=>{});</script>'''
        self.send_response(200);self.send_header('Content-Type','text/html');self.end_headers();self.wfile.write((html if mode=='links' else html.replace('class="woocommerce-product-gallery"','class="custom-gallery"').replace('class="wp-post-image"','class="pdp-img wp-post-image"')).encode())
    def do_POST(self):
        global posts
        posts+=1;self.send_error(500)

test_browser_startup()
server=http.server.ThreadingHTTPServer(('127.0.0.1',0),Fixture)
threading.Thread(target=server.serve_forever,daemon=True).start()
origin=f'http://127.0.0.1:{server.server_port}/'
chrome=os.environ.get('JS_AGENT_CHROMIUM') or shutil.which('google-chrome') or shutil.which('chromium')
worker.validate_url=lambda url,own: ok(url.startswith(origin) and own==origin,'isolated fixture only')
try:
    for mode in ('links','controls','broken'):
        with tempfile.TemporaryDirectory() as tmp:
            manifest={'product_id':1,'variants':[{'variation_id':101,'attributes':{'attribute_colour':'gold'},'price':29.99,'image_url':origin+'gold.svg','in_stock':True},{'variation_id':102,'attributes':{'attribute_colour':'silver'},'price':19.99,'image_url':origin+'silver.svg','in_stock':False}]}
            mp=pathlib.Path(tmp)/'manifest.json';mp.write_text(json.dumps(manifest))
            worker.capture(argparse.Namespace(job_id='isolated-'+mode+'-test',url=origin+mode,origin=origin,scenario='variation_selection',chromium=chrome,output=tmp,no_sandbox=False,manifest=str(mp)))
            report=json.loads((pathlib.Path(tmp)/'report.json').read_text())
            ok(len(report['captures'])==2,'two viewports')
            for c in report['captures']:
                raw=base64.b64decode(c['png_base64'],validate=True)
                ok(raw.startswith(b'\x89PNG') and hashlib.sha256(raw).hexdigest()==c['sha256'],'actual PNG/hash')
                summary=c['checks']['variation_check_summary']
                ok(summary['overall']=='pass','actual attributes ID price image stock match')
                ok(summary['method']==('selection_help_links' if mode=='links' else 'variation_controls'),'interaction methods distinguished')
                if mode!='links':
                    ok(summary['tested_variants']==2,'both public variants exercised')
                    ok(summary['selection_help_verified'] is False,'controls do not prove absent help links')
                image=c['checks']['image_checks']
                ok(image['pending']==0,'scroll loads lazy image')
                ok(image['blocked_by_policy']==(1 if mode=='broken' else 0),'policy-blocked external image is distinct from broken shop file')
                ok(image['broken']==(1 if mode=='broken' else 0),'actual broken image detection')
                ok(image['overall']==('fail' if mode=='broken' else 'pass'),'image status truthful')
                ok(any(x['host']=='outside.invalid' for x in c['checks']['blocked_requests']),'off-origin request blocked')
    ok(posts==0,'no purchase or form POST')
    # A missing variation ID remains unknown; an observed wrong price must fail.
    link={'attributes':{'attribute_colour':'gold'},'target_variation_id':101}
    state={'form':True,'attributes':{'attribute_colour':'gold'},'variation_id':0}
    ok(worker.evaluate_variant(link,state,manifest)['overall']=='not_verified','missing variant evidence unknown')
    state.update(variation_id=101,price_text='999,00 EUR',image_url=origin+'gold.svg',button_present=True,button_disabled=False)
    ok(worker.evaluate_variant(link,state,manifest)['price']=='fail','wrong price detected')
    ok(worker.evaluate_variant(link,dict(state,image_url=''),manifest)['image']=='not_verified','missing image observation is not a confirmed mismatch')
    ok(worker.evaluate_variant(link,dict(state,price_text='29,99 EUR',button_disabled=True),manifest)['stock']=='fail','contradictory purchase state fails')
    ok(worker.evaluate_variant(link,dict(state,button_present=False),manifest)['stock']=='not_verified','absent button remains unknown')
    class LargeCapture:
        def __init__(self):self.heights=[]
        def call(self,method,params,**kw):
            h=params['clip']['height'];self.heights.append(h)
            return {'data':base64.b64encode(b'x'*(200 if h>3000 else 20)).decode()}
    fake=LargeCapture();data,raw,h,limited=worker.bounded_screenshot(fake,1440,1000,10000,max_bytes=100)
    ok(limited and len(raw)<=100 and 1000<=h<10000,'oversize capture reduced within limit')
    ok(fake.heights==sorted(fake.heights,reverse=True),'capture height only decreases')
    class AlwaysLarge:
        def call(self,*a,**kw):return {'data':base64.b64encode(b'x'*200).decode()}
    try:worker.bounded_screenshot(AlwaysLarge(),375,812,812,max_bytes=100)
    except ValueError:ok(True,'even one oversize viewport is not falsely accepted')
    else:raise AssertionError('oversize viewport accepted')
    print(f'PASS {checks} sandboxed browser, lazy-image, broken-image, control, link, privacy and negative checks')
finally:
    server.shutdown();server.server_close()

