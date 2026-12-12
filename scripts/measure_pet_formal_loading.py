"""Formal home entry benchmark; synthetic DB only, real HTTP cache, no routes.
Instrumentation exists only in server responses. Times in parent clock, ms from click.
"""
import argparse, functools, hashlib, http.server, json, platform, re, shutil, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
import measure_pet_loading as legacy
ROOT=Path(__file__).resolve().parents[1]
PROBE="""
window.__residents=residents;window.__selected=()=>selectedId;

const probe=setInterval(()=>{const a=[...residents.values()],m=parent.__marks,t=performance.timeOrigin+performance.now();
if(a.length)m.owned??=t; m.ready??={};for(const e of a)if(e.images)m.ready[e.id]??=t;
if(a.some(e=>!e.pet.hidden))m.first??=t;
if(a.length&&a.every(e=>!e.pet.hidden))m.all??=t;
if(a.find(e=>e.id===selectedId)?.images&&!document.querySelector('#stroke').disabled)m.operation??=t;
if(a.length&&a.every(e=>e.images))m.complete??=t;
if(m.complete&&m.operation&&m.all)clearInterval(probe);},5);
"""
class Handler(legacy.Handler):
    def do_GET(self):
        path=urlsplit(self.path).path
        image='/assets/pet/' in path and '/gifts/' not in path and path.endswith('.webp')
        if image:
            with self.server.lock:
                self.server.http_active+=1
                self.server.http_max=max(self.server.http_max,self.server.http_active)
        try:return self.serve_GET()
        finally:
            if image:
                with self.server.lock:self.server.http_active-=1
    def serve_GET(self):
        path=urlsplit(self.path).path
        f=Path(self.translate_path(path))
        if path in ['/index.html','/pet/pet.js'] or (self.server.update and path.endswith(('.js','.html'))):
            data=f.read_text()
            if path=='/index.html':
                data=data.replace('async function renderFormalPet() {','async function renderFormalPet() {\n__marks.parentStart=performance.timeOrigin+performance.now();')
                data=data.replace("const session={frame,profile:who", "__marks.db=performance.timeOrigin+performance.now();\n  const session={frame,profile:who")
                data=data.replace("$('pet-frame-host').replaceChildren(frame);","$('pet-frame-host').replaceChildren(frame);__marks.iframe=performance.timeOrigin+performance.now();frame.addEventListener('load',()=>{__marks.iframeLoad=performance.timeOrigin+performance.now()});")
            if path=='/pet/pet.js':
                data=re.sub(r'IMAGE_CONCURRENCY = [23]',f'IMAGE_CONCURRENCY = {self.server.parallel}',data)
                if self.server.policy=='fair' and 'imageTurn' in data:
                    start=data.index('      // Two selected dispatches');end=data.index('    }\n    ++imageActive;',start)
                    data=data[:start]+"      const ids = [...new Set(imageQueue.map(job => job.entity.id))];\n      const next = ids[(ids.indexOf(imageLastOther) + 1) % ids.length];\n      priority = imageQueue.findIndex(job => job.entity.id === next); imageLastOther = next;\n"+data[end:]
                data=data.replace('++imageActive; void imageQueue','++imageActive; parent.__marks.logicalMax=Math.max(parent.__marks.logicalMax??0,imageActive); void imageQueue')
                data="parent.__marks.module=performance.timeOrigin+performance.now();\n"+data.replace("ownershipKnown = true;","parent.__marks.owned??=performance.timeOrigin+performance.now();ownershipKnown = true;")+PROBE
            if self.server.update:data=re.sub(r'\?v=1\.7\.\d+', '?v=9.0.0',data)
            b=data.encode();self.send_response(200);self.send_header('Content-Type','text/html' if path.endswith('.html') else 'text/javascript');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
        if self.server.shared and '/assets/pet/' in path and path.endswith('.webp'):
            # Reserve aggregate payload slots across all HTTP connections.
            with self.server.lock:
                now=time.monotonic();start=max(now,self.server.next_slot);self.server.next_slot=start+f.stat().st_size/500000
                finish=self.server.next_slot
            time.sleep(max(0,finish-time.monotonic()))
        return super().do_GET()
def run(root,out,repeats,networks,counts=(1,2,3),parallel=3,policy="selected"):
    sys.path.insert(0,str(ROOT/'tests'));import plush_test as base
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(root)))
    server.parallel=parallel;server.policy=policy;server.logs=[];server.delay=0;server.rate=0;server.mutate=False;server.update=False;server.shared=False;server.lock=threading.Lock();server.next_slot=0;server.http_active=0;server.http_max=0
    threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}/index.html'
    rows=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        Path(str(out)+'.environment.json').write_text(json.dumps(dict(browser=browser.version,python=sys.version,platform=platform.platform(),viewport=[1180,820],cache='public,max-age=3600',etag='SHA256',poll_ms=5,bandwidth=500000,latency_ms=80,http_max='server image handlers incl thumbnails, not TCP connections',shared='aggregate payload reservation across connections; not physical link emulation'),indent=2))
        for count in counts:
          for net in networks:
           server.delay=.08 if net=='latency' else 0;server.rate=500000 if net=='connection' else 0;server.shared=net=='shared'
           for repeat in range(repeats):
            context=browser.new_context(viewport=dict(width=1180,height=820));page=context.new_page();page.goto(url);page.wait_for_function('appReady');home=page.evaluate('performance.now()')
            page.evaluate(base.FIXTURE_HELPERS)
            page.evaluate("""async count=>{await plushInstall(plushFixture([]));const session={profile:'test',epoch:null};const op=async(action,id=null)=>{const r=await runnerTransaction(['petStates','petTransactions','coinEvents','reviewEvents','coinSpends','arcadePlays','runnerPlays','petGiftStates'],(tx,d)=>{const r=petContract.apply(tx,d,session,{action,id,transactionId:crypto.randomUUID()},0);tx.objectStore('petGiftStates').put(giftContract.initial('test',r.record.epoch,Date.now()));return r;});session.epoch=r.record.epoch;};await op('load');for(const [i,id] of ['shiba','sloth','bear'].slice(0,count).entries())await op(i?'adopt':'adopt-free',id);profile='test';await navigate('home');}""",count)
            stable=None
            for cache in ['cold','revisit','app-update']:
                server.update=cache=='app-update';server.logs=[];server.next_slot=0;server.http_max=0
                if cache!='cold':page.goto(url);page.wait_for_function('appReady');home=page.evaluate('performance.now()');page.evaluate("profile='test';navigate('home')")
                page.evaluate("window.__marks={};document.querySelector('#open-pet').addEventListener('click',()=>{__marks.click=performance.timeOrigin+performance.now()},{once:true})")
                page.click('#open-pet')
                try:
                    page.wait_for_function('__marks.complete && __marks.all && __marks.iframeLoad && __marks.operation',timeout=65000)
                except Exception:
                    diagnostic=dict(count=count,network=net,cache=cache,repeat=repeat,marks=page.evaluate('__marks'),http=list(server.logs))
                    diagnostic['frames']=[f.evaluate("({url:location.href,states:window.__residents?[...__residents.values()].map(e=>({id:e.id,status:e.imageStatus,error:e.imageError})):null})") for f in page.frames]
                    Path(str(out)+'.failure.json').write_text(json.dumps(diagnostic,indent=2))
                    raise
                marks=page.evaluate('__marks');origin=marks.pop('click');logical=marks.pop('logicalMax',None);ready=marks.pop('ready')
                frame=page.locator('#pet iframe').element_handle().content_frame()
                resources=frame.evaluate("performance.getEntriesByType('resource').filter(r=>r.name.includes('/assets/pet/')&&!r.name.includes('/gifts/')).map(r=>({url:r.name,transfer:r.transferSize,encoded:r.encodedBodySize,start:r.startTime,end:r.responseEnd}))")
                urls={r['url'] for r in resources}
                assert len(urls)==count*21+(3-count), (count,len(urls))
                selected=frame.evaluate('__selected()')
                assert selected in ready and len(ready)==count
                events=sorted([(r['start'],1) for r in resources]+[(r['end'],-1) for r in resources]);active=physical=0
                for _,delta in events: active+=delta;physical=max(physical,active)
                if cache=='cold':stable=urls
                else:assert urls==stable
                row=dict(count=count,network=net,cache=cache,repeat=repeat,parallel=parallel,policy=policy,selected=selected,ready={k:v-origin for k,v in ready.items()},logical_max=logical,http_max=server.http_max,resource_overlap=physical,js_heap=frame.evaluate('performance.memory?.usedJSHeapSize??null'),home_app_ready_observed_ms=home,**{k:v-origin for k,v in marks.items()},http=list(server.logs),resources=resources,failures=frame.evaluate('[...__residents.values()].filter(e=>e.imageError).length'))
                rows.append(row);out.write_text(json.dumps(rows,indent=2))
                page.click('#pet-home')
            context.close();server.update=False
        browser.close()
    server.shutdown()
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);a.add_argument('out',type=Path);a.add_argument('--repeats',type=int,default=5);a.add_argument('--networks',nargs='+',default=['normal','connection','shared','latency']);a.add_argument('--counts',nargs='+',type=int,default=[1,2,3]);a.add_argument('--parallel',type=int,choices=[2,3],default=3);a.add_argument('--policy',choices=['fair','selected'],default='selected');s=a.parse_args();run(s.root.resolve(),s.out,s.repeats,s.networks,s.counts,s.parallel,s.policy)
