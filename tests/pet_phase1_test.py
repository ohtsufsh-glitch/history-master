"""Phase 1: real assets, deterministic clock/random, independent browser contexts.
PET_BROWSER=webkit to run with installed Playwright WebKit. No private fixtures.
"""
import functools
import hashlib
import http.server
import json
import os
import re
from pathlib import Path
import shutil
import threading
import unittest
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
APP_VERSION = re.search(r'^const APP_VERSION = "(v[0-9]+\.[0-9]+\.[0-9]+)";',
                        (ROOT / 'index.html').read_text(), re.MULTILINE)[1]

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

class AssetTest(unittest.TestCase):
    def test_original_assets(self):
        base = ROOT / 'assets/pet/shiba'
        data = json.loads((base / 'feet_positions.json').read_text())
        self.assertEqual(len(data['order']), 8)
        for name in data['order']:
            f = data['frames'][name]
            b = (base / f['file']).read_bytes()
            self.assertEqual(hashlib.sha256(b).hexdigest(), f['sha256'])
            self.assertEqual(len(b), f['file_bytes'])
            self.assertEqual(b[12:16], b'VP8L')
            with Image.open(base / f['file']) as im:
                self.assertEqual(im.format, 'WEBP')
                self.assertEqual(im.size, (512, 512))
                self.assertEqual(im.mode, 'RGBA')
                self.assertEqual(im.getchannel('A').getextrema(), (0, 255))
                measured = json.loads((ROOT / 'docs/PET_ASSET_MEASUREMENTS.json').read_text())
                self.assertEqual(list(im.getchannel('A').getbbox()), measured['frames'][name]['alpha_gt_0_bbox'])
            self.assertEqual(f['feet_bottom_y'], 438)
            self.assertAlmostEqual(f['feetRatio'], 438 / 512, places=6)

class PetBrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(QuietHandler, directory=str(ROOT)))
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.pw = sync_playwright().start()
        kind = os.environ.get('PET_BROWSER', 'chromium')
        cls.browser = getattr(cls.pw, kind).launch(**({'executable_path': shutil.which('chromium')} if kind == 'chromium' and shutil.which('chromium') else {}))
        cls.url = f'http://127.0.0.1:{cls.server.server_port}'

    @classmethod
    def tearDownClass(cls):
        cls.browser.close(); cls.pw.stop(); cls.server.shutdown(); cls.server.server_close(); cls.thread.join()

    def setUp(self):
        self.context = self.browser.new_context(viewport={'width': 390, 'height': 844}, has_touch=True)
        self.page = self.context.new_page()
        self.page.set_default_timeout(5000)
        self.errors = []
        self.page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.page.add_init_script("""window.__dbCalls=0;
          indexedDB.open=()=>{window.__dbCalls++;throw Error('DB forbidden')};
          Storage.prototype.setItem=()=>{throw Error('storage forbidden')};
          let callbacks=new Map(), id=0; window.__time=0;
          window.requestAnimationFrame=cb=>{callbacks.set(++id,cb);return id};
          window.cancelAnimationFrame=id=>callbacks.delete(id);
          window.__step=seconds=>{for(let t=0;t<seconds-1e-9;t+=.01){window.__time+=10;const batch=[...callbacks.values()];callbacks.clear();batch.forEach(cb=>cb(window.__time))}};
          window.__loops=()=>callbacks.size; Math.random=()=>.5;
        """)
        self.page.goto(self.url + '/pet/')
        self.page.wait_for_function("!document.querySelector('#stroke').disabled", polling=50)
        self.page.evaluate("__step(.01)")

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.assertEqual(self.page.evaluate('__dbCalls'), 0)
        self.context.close()

    def mode(self, mode):
        self.page.select_option('#mode', mode,force=True)

    def step(self, seconds):
        self.page.evaluate('seconds=>__step(seconds)', seconds)

    def state(self):
        return self.page.locator('#room').get_attribute('data-state')

    def test_model_fps_speed_transitions_and_bounds(self):
        result = self.page.evaluate("""async()=>{
          const moduleURL=document.querySelector('script[type="module"]').src;
          const {PetModel}=await import(moduleURL);
          const {character,feetRatio,...DEFAULTS}=JSON.parse(document.querySelector('#json').value);
          let c={...DEFAULTS,mode:'walk'}, m=new PetModel(c,()=>.5);
          m.setMode();let frames=[];
          for(let i=0;i<5;i++){frames.push(m.frame());m.update(1/6,1000,250)}
          const delta=m.x-.5;
          let other=new PetModel({...c},()=>.5);other.setMode();for(let i=0;i<50;i++)other.update(1/60,1000,250);
          const rateError=Math.abs(other.x-m.x);
          c.speed=.24;m.x=.5;m.update(.5,1000,250);const faster=m.x;
          m.x=.874;m.update(.02,1000,250);const edge=[m.x,m.direction];
          m.update(0,1000,900);const resize=m.x;
          const accepted=m.stroke(),x=m.x;let repeated=[];for(let i=0;i<100;i++)repeated.push(m.stroke());
          m.update(.2,1000,250);const pet2=m.frame();m.update(.8,1000,250);const glow=m.state;
          m.update(1,1000,250);const resumed=m.state;
          c={...DEFAULTS};m=new PetModel(c,()=>.5);m.nextBlink=0;m.update(.01,1000,250);const blink=m.frame();
          m.update(.15,1000,250);const idle=m.state;m.update(3.5,1000,250);const walk=m.state;
          m.nextBlink=0;m.update(.01,1000,250);const noInterrupt=m.state;
          c.returnViaPet1=true;m.stroke();m.update(1,1000,250);const via=m.frame();m.update(.2,1000,250);
          return {frames,delta,rateError,faster,edge,resize,accepted,repeated,pet2,glow,resumed,blink,idle,walk,noInterrupt,via,viaState:m.state};
        }""")
        self.assertEqual(result['frames'], ['walk_1','walk_2','walk_3','walk_4','walk_1'])
        self.assertAlmostEqual(result['delta'], .1)
        self.assertLess(result['rateError'], 1e-9)
        self.assertAlmostEqual(result['faster'], .62)
        self.assertEqual(result['edge'], [.875,-1])
        self.assertLessEqual(result['resize'], .55)
        self.assertTrue(result['accepted']); self.assertFalse(any(result['repeated']))
        for k,v in {'pet2':'pet_2','glow':'afterglow','resumed':'walk','blink':'blink','idle':'idle','walk':'walk','noInterrupt':'walk','via':'pet_1','viaState':'afterglow'}.items():
            self.assertEqual(result[k],v,k)

    def test_inputs_cancel_recovery_and_heart_bound(self):
        self.mode('walk'); self.step(.3)
        self.page.locator('#pet').tap(force=True); self.assertEqual(self.state(),'pet')
        x=self.page.locator('#pet').bounding_box()['x']
        for _ in range(30): self.page.locator('#stroke').click(force=True)
        self.assertEqual(self.page.locator('#heart').count(),1)
        self.step(.3);self.assertAlmostEqual(self.page.locator('#pet').bounding_box()['x'],x,places=2)
        self.page.locator('#pet').dispatch_event('pointercancel',{'pointerId':1})
        self.step(2);self.assertEqual(self.state(),'walk')
        self.page.locator('#stroke').focus();self.page.keyboard.press('Enter');self.assertEqual(self.state(),'pet')
        self.step(2.1); self.mode('idle')
        box=self.page.locator('#pet').bounding_box()
        self.page.mouse.move(box['x']+10,box['y']+10);self.page.mouse.move(box['x']+35,box['y']+20)
        self.assertEqual(self.state(),'pet')
        self.step(2.1);self.assertEqual(self.state(),'idle')
        self.page.locator('#pet').focus();self.page.keyboard.press('Space');self.assertEqual(self.state(),'pet')

    def test_small_mouse_moves_accumulate_and_reset(self):
        self.mode('pet')  # Stable idle canvas, no auto-walk or breathing.
        box=self.page.locator('#pet').bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        self.page.mouse.move(x,y)
        # Back-and-forth path length counts, not displacement from the start.
        for dx in [2,0]:
            self.page.mouse.move(x+dx,y)
            self.assertEqual(self.state(),'idle')
        self.page.mouse.move(x+2,y)
        self.assertEqual(self.state(),'pet')  # 2 + 2 + 2 CSS px
        for _ in range(10):
            self.page.mouse.move(x,y);self.page.mouse.move(x+2,y)
        self.step(2.1);self.assertEqual(self.state(),'idle')
        self.assertEqual(self.page.evaluate('__loops()'),1)
        self.assertEqual(self.page.locator('#heart').count(),1)
        # Every release path clears both the last point and partial distance.
        for release in ['pointerup','pointercancel','lostpointercapture','pointerleave','outside','hidden']:
            self.page.locator('#pet').dispatch_event('pointerleave')
            self.page.mouse.move(x,y);self.page.mouse.move(x+2,y);self.page.mouse.move(x+4,y)
            self.assertEqual(self.state(),'idle')
            if release=='outside':
                self.page.mouse.move(1,1)
            elif release=='hidden':
                self.page.evaluate("Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
                self.page.evaluate("Object.defineProperty(document,'hidden',{value:false,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
            else:
                self.page.locator('#pet').dispatch_event(release,{'pointerId':1})
            # First event establishes a new origin; 4 px still cannot react.
            self.page.locator('#pet').dispatch_event('pointermove',{'pointerType':'mouse','clientX':x,'clientY':y})
            for dx in [2,4]:
                self.page.locator('#pet').dispatch_event('pointermove',{'pointerType':'mouse','clientX':x+dx,'clientY':y})
                self.assertEqual(self.state(),'idle',release)
            self.page.locator('#pet').dispatch_event('pointermove',{'pointerType':'mouse','clientX':x+6,'clientY':y})
            self.assertEqual(self.state(),'pet',release)
            self.step(2.1);self.assertEqual(self.state(),'idle')

    def test_small_touch_pointer_moves_accumulate(self):
        if os.environ.get('PET_BROWSER','chromium')!='chromium':
            self.skipTest('Native touch injection uses Chromium CDP; Safari/WebKit still unverified')
        self.mode('pet')
        box=self.page.locator('#pet').bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        self.page.evaluate("""window.__touchMoves=[];document.querySelector('#pet').addEventListener('pointermove',e=>{
          if(e.pointerType==='touch')__touchMoves.push([e.clientX,e.clientY]);
        })""")
        cdp=self.context.new_cdp_session(self.page)
        cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]})
        self.assertEqual(self.state(),'pet')  # Direct touch still reacts immediately.
        self.step(2.1);self.assertEqual(self.state(),'idle')
        for dx in [2,4]:
            cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x+dx,'y':y}]})
            self.assertEqual(self.state(),'idle')
        cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x+6,'y':y}]})
        self.assertEqual(self.state(),'pet')
        self.assertEqual(len(self.page.evaluate('__touchMoves')),3)
        cdp.send('Input.dispatchTouchEvent',{'type':'touchCancel','touchPoints':[]})
        self.step(2.1);self.assertEqual(self.state(),'idle')
        self.assertEqual(self.page.evaluate('__loops()'),1)
        cdp.detach()

    def test_continuous_touch_stop_release_and_long_hold(self):
        if os.environ.get('PET_BROWSER','chromium')!='chromium':
            self.skipTest('Native touch injection requires Chromium CDP')
        self.mode('walk'); self.step(.1)
        box=self.page.locator('#pet').bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        cdp=self.context.new_cdp_session(self.page)
        def touch(kind, dx=0):
            cdp.send('Input.dispatchTouchEvent',{'type':kind,'touchPoints':[] if kind in ['touchEnd','touchCancel'] else [{'x':x+dx,'y':y}]})
        touch('touchStart'); self.assertEqual(self.state(),'pet')
        # A real held touch must not replay on release via synthesized click.
        self.step(3); self.assertEqual(self.state(),'walk')
        touch('touchEnd'); self.assertEqual(self.state(),'walk')
        self.mode('walk'); self.step(.1)
        box=self.page.locator('#pet').bounding_box();x,y=box['x']+box['width']/2,box['y']+box['height']/2
        touch('touchStart'); start=self.page.locator('#pet').bounding_box()['x']
        states=[]; pulses=[]
        for i in range(100):  # 10s, 2px moves; a 6px threshold every 0.3s.
            touch('touchMove',2 if i%2 else 0);self.step(.1)
            states.append(self.state())
            pulses.append(self.page.locator('#heart').evaluate('e=>e.style.opacity'))
            self.assertAlmostEqual(self.page.locator('#pet').bounding_box()['x'],start,places=2)
        self.assertGreaterEqual(sum(a=='afterglow' and b=='pet' for a,b in zip(states,states[1:])),4)
        self.assertIn('1',pulses);self.assertTrue(any(float(v)<.5 for v in pulses))
        self.assertEqual(self.page.locator('#heart').count(),1)
        self.assertEqual(self.page.evaluate('__loops()'),1)
        # Stop moving while still down: finish the current reaction, then walk.
        self.step(2.5);self.assertEqual(self.state(),'walk')
        touch('touchEnd');self.assertEqual(self.state(),'walk')
        cdp.detach()

    def test_recent_movement_is_cleared_on_all_release_paths(self):
        for release in ['pointerup','pointercancel','lostpointercapture','pointerleave','outside','hidden','mode']:
            self.mode('pet');self.page.locator('#stroke').click(force=True)
            box=self.page.locator('#pet').bounding_box();x,y=box['x']+20,box['y']+20
            for i in range(19):
                for dx in [0,2,4,6]:
                    self.page.locator('#pet').dispatch_event('pointermove',{'pointerType':'mouse','clientX':x+dx,'clientY':y})
                self.step(.1)
            if release=='outside':
                self.page.locator('#pet').dispatch_event('pointermove',{'pointerType':'mouse','clientX':0,'clientY':0})
            elif release=='hidden':
                self.page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide'))")
                self.page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow'))")
            elif release=='mode': self.mode('idle');self.mode('pet')
            else: self.page.locator('#pet').dispatch_event(release,{'pointerId':1})
            self.step(.5);self.assertEqual(self.state(),'idle',release)
            self.step(3);self.assertEqual(self.state(),'idle',release)

    def test_pet_focus_and_touch_style_are_scoped(self):
        self.page.locator('#pet').tap(force=True)
        styles=self.page.locator('#pet').evaluate("e=>{let s=getComputedStyle(e);return [s.webkitTapHighlightColor,s.appearance,s.outlineStyle]}")
        self.assertEqual(styles,['rgba(0, 0, 0, 0)','none','none'])
        self.page.keyboard.press('Tab');self.page.keyboard.press('Shift+Tab')
        self.assertEqual(self.page.locator('#pet').evaluate('e=>getComputedStyle(e).outlineWidth'),'3px')
        self.page.keyboard.press('Tab')
        self.assertEqual(self.page.locator('#stroke').evaluate('e=>getComputedStyle(e).outlineWidth'),'3px')
        self.assertEqual(self.page.locator('#pet').get_attribute('aria-label'),'しば犬を撫でる')

    def test_real_pointer_release_and_no_page_scroll_lock(self):
        self.mode('idle')
        box=self.page.locator('#pet').bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        self.page.mouse.move(x,y);self.page.mouse.down()
        self.assertEqual(self.state(),'pet')
        self.page.locator('#pet').dispatch_event('pointercancel',{'pointerId':1})
        self.assertFalse(self.page.locator('#pet').evaluate('e=>e.hasPointerCapture(1)'))
        self.page.mouse.up();self.step(2.1)
        self.page.mouse.move(x,y);self.page.mouse.down();self.page.mouse.move(1,1);self.page.mouse.up()
        self.step(2.1);self.assertEqual(self.state(),'idle')
        self.assertEqual(self.page.locator('#pet').evaluate('e=>getComputedStyle(e).touchAction'),'none')
        self.assertNotEqual(self.page.locator('body').evaluate('e=>getComputedStyle(e).touchAction'),'none')
        self.assertNotEqual(self.page.locator('body').evaluate('e=>getComputedStyle(e).overflow'),'hidden')

    def test_panel_copy_reset_and_lifecycle(self):
        self.assertFalse(self.page.locator('#panel').evaluate('e=>e.open'))
        self.page.locator('summary').click(force=True)
        self.page.locator('#speed').evaluate("e=>{e.value=.25;e.dispatchEvent(new Event('input'))}")
        self.assertEqual(json.loads(self.page.locator('#json').input_value())['speed'],.25)
        self.page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:()=>Promise.reject(Error('denied'))},configurable:true})")
        self.page.locator('#copy').click(force=True);self.page.wait_for_function("document.querySelector('#copy-status').textContent.includes('選択')",polling=50)
        self.page.evaluate("navigator.clipboard.writeText=async text=>window.__copied=text")
        self.page.locator('#copy').click(force=True);self.page.wait_for_function('window.__copied',polling=50)
        self.assertEqual(json.loads(self.page.evaluate('__copied'))['speed'],.25)
        self.page.locator('#reset').click(force=True);self.assertEqual(json.loads(self.page.locator('#json').input_value())['speed'],.12)
        self.mode('walk');self.step(.1)
        self.page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}))")
        self.assertEqual(self.page.evaluate('__loops()'),0)
        x=self.page.locator('#pet').bounding_box()['x'];self.step(20)
        self.page.evaluate("for(let i=0;i<5;i++)window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))")
        self.assertEqual(self.page.evaluate('__loops()'),1)
        self.step(.01);self.assertAlmostEqual(self.page.locator('#pet').bounding_box()['x'],x,places=2)
        self.page.evaluate("Object.defineProperty(document,'hidden',{value:true,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
        self.assertEqual(self.page.evaluate('__loops()'),0)
        self.step(20)
        self.page.evaluate("Object.defineProperty(document,'hidden',{value:false,configurable:true});document.dispatchEvent(new Event('visibilitychange'))")
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_layout_frames_and_captures(self):
        for name,w,h in [('iphone-portrait',390,844),('iphone-landscape',844,390),('small-landscape',667,375),('large-landscape',874,402),('browser-bars',667,280),('split-landscape',700,500),('ipad-portrait',820,1180),('ipad-landscape',1180,820),('split-view',320,900)]:
            self.page.set_viewport_size({'width':w,'height':h});self.mode('still')
            if h<=500 and w>h:
                self.assertGreaterEqual(self.page.locator('#room').bounding_box()['height'],220)
            first_box=None
            for frame in ['idle','blink','walk_1','walk_2','walk_3','walk_4','pet_1','pet_2']:
                self.page.select_option('#frame',frame,force=True);self.step(.02)
                box=self.page.locator('#sprite').bounding_box()
                if first_box is None:first_box=box
                self.assertEqual(box,first_box)
                self.assertTrue(self.page.locator('#sprite').evaluate("e=>Math.abs(parseFloat(getComputedStyle(e).transformOrigin.split(' ')[1])/parseFloat(getComputedStyle(e).height)-438/512)<.0001"))
                self.assertTrue(self.page.evaluate("""()=>{const r=document.querySelector('#room').getBoundingClientRect(),p=document.querySelector('#sprite').getBoundingClientRect();return p.left>=r.left&&p.right<=r.right&&p.top>=r.top&&p.bottom<=r.bottom&&document.documentElement.scrollWidth<=innerWidth}"""))
            before=self.page.locator('#sprite').bounding_box();self.page.locator('#flip').evaluate("e=>{e.checked=true;e.dispatchEvent(new Event('change'))}");self.step(.01)
            after=self.page.locator('#sprite').bounding_box();self.assertEqual(before,after)
            self.page.locator('#flip').evaluate("e=>{e.checked=false;e.dispatchEvent(new Event('change'))}");self.page.select_option('#frame','idle',force=True);self.page.locator('#panel').evaluate('e=>e.open=false')
            # Captures are made separately using the real browser clock.
            self.mode('walk');self.step(20)
            self.assertEqual(self.state(),'walk')

    def test_rotation_panel_and_natural_scroll(self):
        self.mode('walk');self.step(10)
        for w,h in [(390,844),(667,375),(844,390),(874,402),(667,280),(820,1180),(1180,820),(320,900),(700,500),(390,844)]:
            self.page.set_viewport_size({'width':w,'height':h});self.step(.02)
            self.page.wait_for_function("document.querySelector('#room').clientWidth>0",polling=50)
            # ResizeObserver uses the real browser rendering cycle, not __step.
            self.page.wait_for_function("""()=>{const r=document.querySelector('#room').getBoundingClientRect(),p=document.querySelector('#pet').getBoundingClientRect();return p.left>=r.left&&p.right<=r.right&&p.top>=r.top&&p.bottom<=r.bottom&&document.documentElement.scrollWidth<=innerWidth}""",polling=50)
            self.assertEqual(self.page.evaluate('scrollY'),0)
        self.page.set_viewport_size({'width':667,'height':280})
        self.page.locator('#panel').evaluate('e=>e.open=true')
        self.assertEqual(self.page.evaluate('scrollY'),0)
        self.page.locator('#copy').scroll_into_view_if_needed()
        self.assertGreater(self.page.evaluate('scrollY'),0)
        self.assertTrue(self.page.locator('#copy').is_visible())
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),667)

    def test_reduced_motion_and_loading_failure(self):
        self.page.emulate_media(reduced_motion='reduce');self.page.reload();self.page.wait_for_function("!document.querySelector('#stroke').disabled",polling=50);self.step(20)
        self.assertNotEqual(self.state(),'walk')
        self.page.wait_for_function("!document.querySelector('#motion-note').hidden",polling=50)
        self.page.route('**/assets/pet/shiba/blink.webp',lambda r:r.abort())
        self.page.reload();self.page.wait_for_function("!document.querySelector('#error').hidden",polling=50)
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.assertEqual(self.page.evaluate('__loops()'),0)

    def test_main_boot_smoke(self):
        context=self.browser.new_context();page=context.new_page();page.goto(self.url+'/')
        page.wait_for_function("document.querySelectorAll('#era-list button').length===10")
        self.assertTrue(page.locator('#home').is_visible())
        self.assertEqual(page.evaluate('[DB_VERSION,BACKUP_VERSION]'),[10,10])
        self.assertEqual(page.evaluate('APP_VERSION'),APP_VERSION)
        context.close()
