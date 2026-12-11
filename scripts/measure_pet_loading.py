"""Real HTTP-cache benchmark. No Playwright routing; synthetic data only."""
import re
import shutil
import argparse, functools, hashlib, http.server, json, platform, sys, threading, time
from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright

class Handler(http.server.SimpleHTTPRequestHandler):
    def log_message(self,*args): pass
    def do_GET(self):
        path=urlsplit(self.path).path
        f=Path(self.translate_path(path))
        if path in ['/pet/', '/pet/index.html', '/pet/config.js'] or path.endswith('/pet.js'):
            if path == '/pet/': f=f/'index.html'
            data=f.read_text()
            if self.server.update: data=data.replace('?v=1.7.86','?v=9.0.0').replace('?v=1.7.87','?v=9.0.0')
            if self.server.mutate and path.endswith('/config.js'):
                for pet in ['shiba','sloth','bear']:
                    b=(Path(self.directory)/'assets/pet'/pet/'sleep.webp').read_bytes();old=hashlib.sha256(b).hexdigest();b=b[:4]+(len(b)).to_bytes(4,'little')+b[8:]+b'JUNK\0\0\0\0';data=data.replace(old,hashlib.sha256(b).hexdigest())
            data=re.sub(r'IMAGE_CONCURRENCY = [234]',f'IMAGE_CONCURRENCY = {self.server.parallel}',data)
            if path.endswith('/pet.js'): data+='\nwindow.__residents=residents;window.__idle=()=>!saving&&!refreshing;'
            b=data.encode();self.send_response(200);self.send_header('Content-Type','text/html' if path in ['/pet/','/pet/index.html'] else 'text/javascript');self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b);return
        if '/assets/pet/' not in path or not path.endswith('.webp'): return super().do_GET()
        b=f.read_bytes()
        # Synthetic content mutation changes valid WebP bytes by adding a RIFF JUNK chunk.
        if self.server.mutate and path.endswith('/sleep.webp'):
            b=b[:4]+(len(b)).to_bytes(4,'little')+b[8:]+b'JUNK\0\0\0\0'
        etag='"'+hashlib.sha256(b).hexdigest()+'"'
        if self.headers.get('If-None-Match')==etag:
            self.send_response(304);self.send_header('ETag',etag);self.end_headers();self.server.logs.append([self.path,304,0]);return
        time.sleep(self.server.delay)
        self.send_response(200);self.send_header('Content-Type','image/webp');self.send_header('Content-Length',str(len(b)));self.send_header('Cache-Control','public, max-age=3600');self.send_header('ETag',etag);self.end_headers()
        try:
            for i in range(0,len(b),32768):
                part=b[i:i+32768]
                if self.server.rate: time.sleep(len(part)/self.server.rate)
                self.wfile.write(part)
            self.server.logs.append([self.path,200,len(b)])
        except (BrokenPipeError,ConnectionResetError): pass

def run(root,out,parallel=3,repeats=5,browser_kind="chromium"):
    server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(Handler,directory=str(root)))
    server.parallel=parallel;server.logs=[];server.delay=0;server.rate=0;server.mutate=False;server.update=False
    threading.Thread(target=server.serve_forever,daemon=True).start();url=f'http://127.0.0.1:{server.server_port}'
    rows=[]
    with sync_playwright() as p:
        browser=getattr(p,browser_kind).launch(**({'executable_path':shutil.which('chromium')} if browser_kind=='chromium' and shutil.which('chromium') else {}))
        Path(out+'.environment.json').write_text(json.dumps(dict(browser=browser.version,python=sys.version,platform=platform.platform(),viewport='1280x720',cache_control='public, max-age=3600',etag='SHA-256',bandwidth_bytes_per_second_per_connection=500000,latency_seconds_per_request=.08),indent=2))
        for count in [1,3]:
          for net,delay,rate in [('normal',0,0),('bandwidth',0,500000),('latency',.08,0)]:
           server.delay=delay;server.rate=rate
           for repeat in range(repeats):
            context=browser.new_context();page=context.new_page();page.goto(url+'/seed')
            page.evaluate('''async count=>{const s=await import('/pet/storage.js');await s.transact('adopt-free','shiba');if(count===3){await s.transact('grant');await s.transact('grant');await s.transact('adopt','sloth');await s.transact('adopt','bear')}}''',count)
            # Seed synthetic trial records without requesting any character image.
            stable_urls=None
            for cache in ['cold','revisit','app-update','content-change']:
                server.mutate=cache=='content-change'
                # Simulate app-only update through module query (old loader inherits it).
                server.logs=[]
                server.update=cache in ['app-update','content-change']
                page.add_init_script("""window.__times={};window.__probe=setInterval(()=>{if(!window.__residents?.size)return;const a=[...__residents.values()],t=performance.now();if(a.some(e=>!e.pet.hidden))__times.first??=t;if(a.every(e=>!e.pet.hidden))__times.all??=t;if(a.find(e=>e.id==='shiba')?.images)__times.operation??=t;if(a.every(e=>e.images)){__times.complete??=t;if(__times.all)clearInterval(__probe)}},5)""")
                page.goto(url+'/pet/',wait_until='domcontentloaded')
                page.wait_for_function('__times.complete && __times.all',timeout=65000)
                row=dict(count=count,network=net,cache=cache,repeat=repeat,parallel=parallel,**page.evaluate('__times'))
                row['http']=list(server.logs);row['resources']=page.evaluate("performance.getEntriesByType('resource').filter(r=>r.name.includes('/assets/pet/')).map(r=>({url:r.name,transfer:r.transferSize,encoded:r.encodedBodySize}))")
                urls={r['url'] for r in row['resources']}
                if 'PET_IMAGE_HASHES' in (root/'pet/config.js').read_text():
                    if cache=='cold': stable_urls=urls
                    elif cache in ['revisit','app-update']: assert urls==stable_urls, 'app-only update changed character URLs'
                    else: assert len(urls ^ stable_urls)==count*2, 'synthetic content change did not update exactly the owned sleep URLs'
                row['failures']=page.evaluate('[...__residents.values()].filter(e=>e.imageError).length');rows.append(row)
                Path(out).write_text(json.dumps(rows,indent=2))
            context.close();server.mutate=False;server.update=False
        browser.close()
    server.shutdown()
if __name__=='__main__':
    a=argparse.ArgumentParser();a.add_argument('root',type=Path);a.add_argument('out');a.add_argument('--parallel',type=int,default=3);a.add_argument('--repeats',type=int,default=5);a.add_argument('--browser',choices=['chromium','webkit'],default='chromium');args=a.parse_args();run(args.root,args.out,args.parallel,args.repeats,args.browser)
