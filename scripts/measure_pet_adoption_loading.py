"""Additional-adoption benchmark reusing the formal HTTP/cache measurement server.
Synthetic test profile only. No Playwright routing or cache disabling.
"""
import argparse
import functools
import http.server
import json
from pathlib import Path
import platform
import shutil
import sys
import threading
import time

from playwright.sync_api import sync_playwright
import measure_pet_formal_loading as home

PROBE = """
window.__residents=residents;
setInterval(()=>{
  if(!parent.__target)return;
  const a=[...residents.values()],e=residents.get(parent.__target),m=parent.__marks,t=performance.timeOrigin+performance.now();
  if(!e)return;
  m.owned??=t;
  if(!e.pet.hidden)m.first??=t;
  if(e.images&&!document.querySelector('#stroke').disabled)m.operation??=t;
  if(a.every(e=>e.images))m.complete??=t;
},5);
"""


def run(root, out, repeats=5, networks=('normal','latency'), counts=(1,2,3)):
    sys.path.insert(0, str(home.ROOT/'tests'))
    import plush_test as base
    home.PROBE=PROBE
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(home.Handler,directory=str(root)))
    server.parallel=3;server.policy='selected';server.logs=[];server.delay=0;server.rate=0
    server.mutate=False;server.update=False;server.shared=False;server.lock=threading.Lock()
    server.next_slot=0;server.http_active=0;server.http_max=0
    threading.Thread(target=server.serve_forever,daemon=True).start()
    url=f'http://127.0.0.1:{server.server_port}/index.html'
    rows=[]
    with sync_playwright() as p:
        browser=p.chromium.launch(executable_path=shutil.which('chromium'))
        Path(str(out)+'.environment.json').write_text(json.dumps(dict(browser=browser.version,python=sys.version,platform=platform.platform(),viewport=[1180,820],poll_ms=5,cache='public,max-age=3600',latency_ms=80,entry='adoption button click after room/thumbnails settled',cold='target idle thumbnail already fetched; remaining target frames cold'),indent=2))
        for count in counts:
          for net in networks:
           server.delay=.08 if net=='latency' else 0
           for repeat in range(repeats):
            context=browser.new_context(viewport=dict(width=1180,height=820))
            page=context.new_page();page.on('dialog',lambda d:d.accept())
            for cache in ['cold','revisit']:
                page.goto(url);page.wait_for_function('appReady');page.evaluate(base.FIXTURE_HELPERS)
                page.evaluate("""async count=>{
                  await plushInstall(plushFixture([]));
                  const session={profile:'test',epoch:null};
                  const op=async(action,id=null)=>{
                    const r=await runnerTransaction(['petStates','petTransactions','coinEvents','reviewEvents','coinSpends','arcadePlays','runnerPlays','petGiftStates'],(tx,d)=>{
                      const r=petContract.apply(tx,d,session,{action,id,transactionId:crypto.randomUUID()},0);
                      tx.objectStore('petGiftStates').put(giftContract.initial('test',r.record.epoch,Date.now()));return r;
                    });session.epoch=r.record.epoch;
                  };
                  await op('load');
                  for(const [i,id] of ['shiba','sloth','bear'].slice(0,count-1).entries())await op(i?'adopt':'adopt-free',id);
                  profile='test';await navigate('home');window.__marks={};
                }""",count)
                page.click('#open-pet')
                page.frame_locator('#pet iframe').locator('[data-adopt]').first.wait_for()
                f=page.locator('#pet iframe').element_handle().content_frame()
                f.wait_for_function('n=>window.__residents?.size===n&&[...__residents.values()].every(e=>e.images)',arg=count-1)
                f.wait_for_function('[...document.querySelectorAll("#adoptions img")].every(i=>i.complete)')
                target=['shiba','sloth','bear'][count-1]
                f.evaluate('performance.clearResourceTimings()')
                server.logs=[];server.http_max=0
                f.locator('[data-adopt="'+target+'"]').evaluate("e=>e.addEventListener('click',()=>{parent.__target=e.dataset.adopt;parent.__marks={click:performance.timeOrigin+performance.now()}},{once:true})")
                f.locator('[data-adopt="'+target+'"]').click()
                page.wait_for_function('__marks.complete&&__marks.operation&&__marks.first',timeout=65000)
                marks=page.evaluate('__marks');origin=marks.pop('click')
                logical=marks.pop('logicalMax',None)
                resources=f.evaluate("performance.getEntriesByType('resource').filter(r=>r.name.includes('/assets/pet/')&&!r.name.includes('/gifts/')).map(r=>({url:r.name,transfer:r.transferSize,encoded:r.encodedBodySize,start:r.startTime,end:r.responseEnd}))")
                target_urls=[r['url'] for r in resources if '/'+target+'/' in r['url']]
                assert len(target_urls)==20 and len(set(target_urls))==20, target_urls
                assert not any('imageRetry=' in u for u in target_urls)
                assert logical==3, logical
                rows.append(dict(entry='adoption',count=count,network=net,cache=cache,repeat=repeat,target=target,logical_max=logical,http_max=server.http_max,**{k:v-origin for k,v in marks.items()},http=list(server.logs),resources=resources,failures=f.evaluate('[...__residents.values()].filter(e=>e.imageError).length')))
                out.write_text(json.dumps(rows,indent=2))
                page.click('#pet-home')
            context.close()
        browser.close()
    server.shutdown()


if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);a.add_argument('out',type=Path)
    a.add_argument('--repeats',type=int,default=5);a.add_argument('--networks',nargs='+',default=['normal','latency']);a.add_argument('--counts',nargs='+',type=int,default=[1,2,3])
    args=a.parse_args();run(args.root.resolve(),args.out,args.repeats,args.networks,args.counts)
