"""Pet prototype: real assets, deterministic clock/random, independent browser contexts.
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
import tempfile
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from pet_originals import extract
from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
APP_VERSION = re.search(r'^const APP_VERSION = "(v[0-9]+\.[0-9]+\.[0-9]+)";',
                        (ROOT / 'index.html').read_text(), re.MULTILINE)[1]

class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

class AssetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.originals = tempfile.TemporaryDirectory()
        cls.original_root = extract(Path(cls.originals.name))

    @classmethod
    def tearDownClass(cls):
        cls.originals.cleanup()

    def test_original_assets(self):
        base = self.original_root / 'assets/pet/shiba'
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

    def test_v2_revision_and_unchanged_bytes(self):
        base = self.original_root / 'assets/pet/shiba'
        fixture = json.loads((ROOT / 'tests/fixtures/pet-stage2-v2.json').read_text())
        self.assertEqual(len(list(base.glob('*.webp'))), 21)
        self.assertEqual(len(fixture['unchanged_sha256']), 14)  # 13 images + feet JSON
        for name, digest in fixture['unchanged_sha256'].items():
            self.assertEqual(hashlib.sha256((base / name).read_bytes()).hexdigest(), digest, name)
        actual = {}
        for stage in ['a', 'b']:
            data = json.loads((base / f'stage2{stage}_metadata.json').read_text())
            self.assertEqual(data['visual_revision'], fixture['source'])
            actual.update({item['file']: item for item in data['files']})
        for expected in fixture['revised_files']:
            item = actual[expected['file']]
            for key, value in expected.items():
                self.assertEqual(item[key], value, (expected['file'], key))
            with Image.open(base / expected['file']) as image:
                histogram = image.getchannel('A').histogram()
                self.assertEqual(histogram[0], expected['alpha_zero_pixels'])
                self.assertEqual(sum(histogram[1:255]), expected['alpha_partial_pixels'])
        # Edits must remain in the face, with the rest of each pose registered exactly.
        from PIL import ImageChops
        for first, second, region in [
            ('sit', 'sit_blink', (286, 123, 441, 204)),
            ('eat_1', 'eat_2', (351, 269, 422, 338)),
        ]:
            with Image.open(base / f'{first}.webp') as a, Image.open(base / f'{second}.webp') as b:
                diff = ImageChops.difference(a, b)
                self.assertEqual(diff.convert('RGB').getbbox(), region)
                left, top, right, bottom = region
                for box in [(0, 0, 512, top), (0, bottom, 512, 512),
                            (0, top, left, bottom), (right, top, 512, bottom)]:
                    self.assertEqual(a.crop(box).tobytes(), b.crop(box).tobytes())

    def test_stage2_assets_and_metadata(self):
        base = self.original_root / 'assets/pet/shiba'
        expected = {
            'a': ['sit', 'sit_blink', 'sleep', 'eat_1', 'eat_2', 'happy'],
            'b': ['walk_back_1', 'walk_back_2', 'walk_back_3', 'walk_back_4', 'jump_ready', 'jump_air', 'jump_land'],
        }
        mouth = {'eat_1.webp': [387, 307], 'eat_2.webp': [394, 292]}
        boxes = {}
        for stage, frames in expected.items():
            data = json.loads((base / f'stage2{stage}_metadata.json').read_text())
            self.assertEqual(data['asset_count'], len(frames))
            self.assertEqual({item['file'] for item in data['files']}, {f'{name}.webp' for name in frames})
            canvas = data['canvas']
            self.assertEqual(canvas.get('nominal_feet_y', canvas.get('nominal_feet_y_px')), 438)
            self.assertEqual(canvas['feet_ratio'], 438 / 512)
            for item in data['files']:
                name = item['file']
                with self.subTest(frame=name):
                    path = base / name
                    raw = path.read_bytes()
                    self.assertEqual(hashlib.sha256(raw).hexdigest(), item['sha256'])
                    self.assertEqual(len(raw), item['bytes'])
                    self.assertEqual((raw[:4], raw[8:16]), (b'RIFF', b'WEBPVP8L'))
                    self.assertTrue(item['lossless'] and item['alpha'])
                    with Image.open(path) as image:
                        self.assertEqual((image.format, image.size, image.mode), ('WEBP', (512, 512), 'RGBA'))
                        self.assertEqual(item['size_px'], [512, 512])
                        alpha = image.getchannel('A')
                        self.assertEqual(alpha.getextrema(), (0, 255))
                        bbox = alpha.getbbox()
                        boxes[name] = bbox
                        self.assertEqual(list(bbox), item['bbox_alpha_gt_0_exclusive'])
                        self.assertTrue(all(0 < limit < 512 for limit in bbox))
                        self.assertEqual(item['feet_nominal_px'], [256, 438])
                        self.assertEqual(item['feet_y_nominal_px'], 438)
                        self.assertEqual(item['feet_ratio'], 438 / 512)
                        if name in mouth:
                            self.assertEqual(item['mouth_anchor_px'], mouth[name])
                            self.assertGreater(alpha.getpixel(tuple(mouth[name])), 0)
                            for px, normalized in zip(mouth[name], item['mouth_anchor_normalized']):
                                self.assertAlmostEqual(px / 512, normalized, places=6)
        self.assertEqual(boxes['eat_1.webp'], boxes['eat_2.webp'])
        self.assertEqual(boxes['sit.webp'], boxes['sit_blink.webp'])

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
          const open=indexedDB.open.bind(indexedDB);
          indexedDB.open=(name,version)=>{window.__dbCalls++;if(name!=='history-master-pet-trial-v1')throw Error('main DB forbidden');return open(name,version)};
          Storage.prototype.setItem=()=>{throw Error('storage forbidden')};
          let callbacks=new Map(), id=0; window.__time=0;
          window.requestAnimationFrame=cb=>{callbacks.set(++id,cb);return id};
          window.cancelAnimationFrame=id=>callbacks.delete(id);
          window.__step=seconds=>{for(let t=0;t<seconds-1e-9;t+=.01){window.__time+=10;const batch=[...callbacks.values()];callbacks.clear();batch.forEach(cb=>cb(window.__time))}};
          window.__loops=()=>callbacks.size; Math.random=()=>.5;
        """)
        source = (ROOT / 'pet/pet.js').read_text()
        self.page.route('**/pet/pet.js?*', lambda route: route.fulfill(content_type='text/javascript', body=source+'\nwindow.__careIdle=()=>!saving&&!refreshing;window.__noImagesLoading=()=>![...residents.values()].some(e=>e.imageStatus===\'loading\');'))
        self.page.goto(self.url + '/pet/')
        self.page.wait_for_function('window.__careIdle?.()', polling=50)
        self.page.evaluate("async ()=>{const s=await import('/pet/storage.js?v=1.7.75');await s.transact('adopt-free','shiba')}")
        self.page.reload()
        self.page.wait_for_function("!document.querySelector('#stroke').disabled", polling=50)
        self.page.evaluate("__step(.01)")

    def tearDown(self):
        self.assertEqual(self.errors, [])
        self.assertGreaterEqual(self.page.evaluate('__dbCalls'), 1)
        self.context.close()

    def settle(self):
        self.page.wait_for_function("window.__careIdle?.()", polling=10)

    def mode(self, mode):
        self.settle()
        self.page.select_option('#mode', mode,force=True)

    def step(self, seconds):
        self.settle()
        self.page.evaluate('seconds=>__step(seconds)', seconds)

    def state(self):
        self.settle()
        return self.page.locator('#room').get_attribute('data-state')

    def frame(self):
        self.settle()
        return self.page.locator('#sprite').get_attribute('data-frame')

    def room_geometry(self):
        return self.page.evaluate("""()=>{
          const rect = id => document.getElementById(id).getBoundingClientRect().toJSON();
          return Object.fromEntries(['room', 'pet', 'sprite', 'shadow', 'heart'].map(id => [id, rect(id)]));
        }""")

    def assert_room_geometry(self, grounded=False):
        geometry = self.room_geometry()
        room, pet, sprite, shadow = (geometry[key] for key in ('room', 'pet', 'sprite', 'shadow'))
        self.assertAlmostEqual(pet['left'] + pet['width'] / 2, shadow['left'] + shadow['width'] / 2, delta=.06)
        for edge in ['top', 'bottom', 'left', 'right']:
            self.assertAlmostEqual(pet[edge], sprite[edge], delta=.06)
        self.assertGreaterEqual(sprite['left'], room['left'])
        self.assertGreaterEqual(sprite['top'], room['top'])
        self.assertLessEqual(sprite['right'], room['right'])
        self.assertLessEqual(sprite['bottom'], room['bottom'])
        if grounded:
            self.assertAlmostEqual(sprite['top'] + sprite['height'] * 438 / 512,
                                   shadow['top'] + shadow['height'] / 2, delta=.06)
        return geometry

    def test_image_delivery_cache_version(self):
        urls = self.page.evaluate("performance.getEntriesByType('resource').map(r => r.name).filter(n => n.includes('/assets/pet/shiba/'))")
        self.assertEqual(len(urls), 21)
        for url in urls:
            key = hashlib.sha256((ROOT / 'assets' / url.split('/assets/')[1].split('?')[0]).read_bytes()).hexdigest()
            self.assertTrue(url.endswith('?asset=' + key), url)

    def test_stage2_sit_blink_sleep_eat_and_happy(self):
        self.mode('sit')
        self.assertEqual(self.frame(), 'sit')
        self.step(4.5)
        self.assertEqual(self.frame(), 'sit_blink')
        self.step(.14)
        self.assertEqual(self.frame(), 'sit_blink')
        self.step(.01)
        self.assertEqual(self.frame(), 'sit')
        self.step(2.85)
        self.assertEqual(self.state(), 'idle')
        self.mode('sleep')
        self.assertEqual(self.frame(), 'sleep')
        before = self.assert_room_geometry(grounded=True)
        self.step(1.25)
        after = self.assert_room_geometry(grounded=True)
        self.assertNotAlmostEqual(before['sprite']['height'], after['sprite']['height'], delta=.05)
        self.step(6.24)
        self.assertEqual(self.state(), 'sleep')
        self.step(.01)
        self.assertEqual(self.state(), 'idle')
        self.mode('eat')
        first = self.room_geometry()['sprite']
        for seconds, frame in [(.24, 'eat_1'), (.01, 'eat_2'), (.24, 'eat_2'), (.01, 'eat_1')]:
            self.step(seconds)
            self.assertEqual(self.frame(), frame)
            self.assertEqual(self.room_geometry()['sprite'], first)
        self.step(2.49)
        self.assertEqual(self.state(), 'eat')
        self.step(.01)
        self.assertEqual(self.state(), 'idle')
        self.page.locator('#replay').evaluate('button => button.click()')
        self.assertEqual(self.frame(), 'eat_1')
        self.step(.25)
        self.assertEqual(self.frame(), 'eat_2')
        self.page.locator('#replay').evaluate('button => button.click()')
        self.assertEqual(self.frame(), 'eat_1')
        self.mode('happy')
        self.step(.64)
        self.assertEqual(self.frame(), 'happy')
        self.step(.01)
        self.assertEqual(self.state(), 'idle')

    def test_stage2_depth_and_jump_geometry(self):
        self.mode('still')
        front = self.assert_room_geometry(grounded=True)
        self.mode('depth')
        self.assertEqual(self.frame(), 'walk_back_1')
        self.step(.17)
        self.assertEqual(self.frame(), 'walk_back_2')
        self.step(2.81)
        self.assertTrue(self.frame().startswith('walk_') and not self.frame().startswith('walk_back_'))
        far = self.assert_room_geometry()
        self.assertAlmostEqual(far['sprite']['width'] / front['sprite']['width'], .75, delta=.004)
        self.assertLess(far['shadow']['top'], front['shadow']['top'])
        self.mode('jump')  # Repeat at depth, with the floor position held constant.
        self.assertEqual(self.frame(), 'jump_ready')
        self.assertTrue(self.page.locator('#replay').is_disabled())
        ready = self.assert_room_geometry(grounded=True)
        self.step(.10)
        self.assertEqual(self.frame(), 'jump_air')
        self.step(.25)
        peak = self.assert_room_geometry()
        self.assertEqual(peak['shadow']['y'], ready['shadow']['y'])
        self.assertAlmostEqual(ready['sprite']['y'] - peak['sprite']['y'], .15 * peak['sprite']['width'], delta=.06)
        self.step(.25)
        self.assertEqual(self.frame(), 'jump_land')
        self.assert_room_geometry(grounded=True)
        self.step(.10)
        self.assertEqual(self.state(), 'idle')
        self.mode('depth')
        self.step(7.2)
        self.assertEqual(self.state(), 'idle')

    def test_stage2_actions_and_stroke_priority(self):
        for mode in ['sit', 'eat', 'happy', 'depth']:
            self.mode(mode)
            self.page.locator('#stroke').evaluate('button => button.click()')
            self.assertEqual(self.state(), 'pet', mode)
            self.step(2.1)
            self.assertEqual(self.state(), 'idle', mode)
        self.mode('sleep')
        self.page.locator('#stroke').evaluate('button => button.click()')
        self.assertEqual(self.state(), 'wake')
        self.assertEqual(self.frame(), 'idle')
        self.step(.1)
        self.assertEqual(self.state(), 'pet')
        self.mode('jump')
        self.step(.25)
        self.page.evaluate("for(let n=0;n<50;n++)document.querySelector('#stroke').click()")
        self.assertEqual(self.frame(), 'jump_air')
        self.step(.35)
        self.assertEqual(self.frame(), 'jump_land')
        self.step(.10)
        self.assertEqual(self.state(), 'pet')
        self.step(2.1)
        self.assertEqual(self.state(), 'idle')
        self.assertEqual(self.page.locator('#heart').count(), 1)
        self.assertEqual(self.page.evaluate('__loops()'), 1)

    def test_stage2_deferred_stroke_clears_and_auto_reduced_motion(self):
        for cancel in ['visibility', 'mode', 'reset']:
            self.mode('jump')
            self.step(.25)
            self.page.locator('#stroke').evaluate('button => button.click()')
            if cancel == 'visibility':
                self.page.evaluate("""()=>{
                  for(const value of [true,false]){
                    Object.defineProperty(document,'hidden',{value,configurable:true});
                    document.dispatchEvent(new Event('visibilitychange'));
                  }
                }""")
                still_air = self.frame()
                self.step(.01)
                self.assertEqual(self.frame(), still_air)
            elif cancel == 'mode':
                self.mode('pet')
            else:
                self.page.locator('#reset').evaluate('button => button.click()')
            self.step(.8)
            self.assertEqual(self.state(), 'idle', cancel)
            self.assertTrue(self.page.locator('#heart').evaluate('e => e.hidden'))
            self.assertEqual(self.page.evaluate('__loops()'), 1)
        result = self.page.evaluate("""async()=>{
          const {PetModel} = await import(document.querySelector('script[type="module"]').src);
          const defaults = JSON.parse(document.querySelector('#json').value);
          const nextAction = (random, reduced=false) => {
            const model = new PetModel(defaults, () => random);
            model.update(5, 1000, 250, reduced);
            return model.state;
          };
          const jumpStates = [false, true].map(reduced => {
            const model = new PetModel(defaults, () => .5);
            model.clock = model.jumpAt;
            model.update(.01, 1000, 250, reduced);
            return model.state;
          });
          return [[.05,.2,.5,.9].map(random=>nextAction(random)),nextAction(.9,true), ...jumpStates];
        }""")
        self.assertEqual(result, [['sit', 'walk', 'walk', 'depth'], 'sit', 'jump', 'idle'])

    def test_stage2_controls_copy_restore_and_constrained_layout(self):
        self.page.locator('#panel').evaluate('e => e.open = true')
        defaults = json.loads(self.page.locator('#json').input_value())
        additions = {
            'sitMin': 2, 'sitMax': 8, 'sleepMin': 8, 'sleepMax': 16,
            'sleepBreathStrength': .013, 'sleepBreathPeriod': 6, 'eatFps': 5, 'eatDuration': 2,
            'happyDuration': .5, 'depthRange': .35, 'farScale': 1, 'depthSpeed': 1,
            'jumpHeight': .3, 'jumpAir': 1, 'jumpMin': 7, 'jumpMax': 11,
        }
        self.page.evaluate("""changes=>{
          for (const [id,value] of Object.entries({...changes,size:.7})) {
            const input=document.getElementById(id);
            input.value=value;
            input.dispatchEvent(new Event('input'));
          }
          Object.defineProperty(navigator,'clipboard',{value:{writeText:async text=>window.__copied=text},configurable:true});
          document.getElementById('copy').click();
        }""", additions)
        self.page.wait_for_function('window.__copied', polling=50)
        copied = json.loads(self.page.evaluate('window.__copied'))
        self.assertEqual({k:copied[k] for k in additions}, additions)
        self.page.locator('#panel').evaluate('e => e.open = false')
        self.mode('depth')
        self.step(1)
        self.mode('jump')
        self.step(.6)
        for width, height in [(320, 900), (667, 280), (390, 844), (1180, 820), (820, 1180)]:
            self.page.set_viewport_size({'width': width, 'height': height})
            self.page.wait_for_function("""()=>{
              const room = document.querySelector('#room').getBoundingClientRect();
              const pet = document.querySelector('#pet').getBoundingClientRect();
              return pet.left >= room.left && pet.right <= room.right && pet.top >= room.top && pet.bottom <= room.bottom;
            }""", polling=50)
            self.assert_room_geometry()
            self.assertEqual(self.page.evaluate('scrollY'), 0)
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), width)
        self.page.locator('#reset').evaluate('e => e.click()')
        self.assertEqual(json.loads(self.page.locator('#json').input_value()), defaults)

    def test_model_fps_speed_transitions_and_bounds(self):
        result = self.page.evaluate("""async()=>{
          const moduleURL=document.querySelector('script[type="module"]').src;
          const {PetModel}=await import(moduleURL);
          const {character,feetRatio,...DEFAULTS}=JSON.parse(document.querySelector('#json').value);
          let c={...DEFAULTS,speed:.12,fps:6,mode:'walk'}, m=new PetModel(c,()=>.5);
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
        self.page.locator('#panel summary').click(force=True)
        self.page.locator('#speed').evaluate("e=>{e.value=.25;e.dispatchEvent(new Event('input'))}")
        self.assertEqual(json.loads(self.page.locator('#json').input_value())['speed'],.25)
        self.page.evaluate("Object.defineProperty(navigator,'clipboard',{value:{writeText:()=>Promise.reject(Error('denied'))},configurable:true})")
        self.page.locator('#copy').click(force=True);self.page.wait_for_function("document.querySelector('#copy-status').textContent.includes('選択')",polling=50)
        self.page.evaluate("navigator.clipboard.writeText=async text=>window.__copied=text")
        self.page.locator('#copy').click(force=True);self.page.wait_for_function('window.__copied',polling=50)
        self.assertEqual(json.loads(self.page.evaluate('__copied'))['speed'],.25)
        self.page.locator('#reset').click(force=True);self.assertEqual(json.loads(self.page.locator('#json').input_value())['speed'],.144)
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
        frames = self.page.locator('#frame option').evaluate_all('options=>options.map(option=>option.value)')
        self.assertEqual(len(frames), 21)
        self.assertEqual(len(set(frames)), 21)
        for name,w,h in [('iphone-portrait',390,844),('iphone-landscape',844,390),('small-landscape',667,375),('large-landscape',874,402),('browser-bars',667,280),('split-landscape',700,500),('ipad-portrait',820,1180),('ipad-landscape',1180,820),('split-view',320,900)]:
            self.page.set_viewport_size({'width':w,'height':h});self.mode('still')
            if h<=500 and w>h:
                self.assertGreaterEqual(self.page.locator('#room').bounding_box()['height'],220)
            first_box=None
            for frame in frames:
                self.page.select_option('#frame',frame,force=True);self.step(.02)
                self.assertEqual(self.frame(), frame)
                self.assertEqual(self.page.locator('#sprite').evaluate("async e=>{await e.decode();return [e.naturalWidth,e.naturalHeight]}"), [512, 512])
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
        self.page.route('**/assets/pet/shiba/blink.webp*',lambda r:r.abort())
        self.page.reload();self.page.wait_for_function("!document.querySelector('#error').hidden",polling=50)
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.assertEqual(self.page.evaluate('__loops()'),1)
        self.step(.01)
        self.assertEqual(self.frame(),'sleep')
        self.assertTrue(self.page.locator('#pet').is_visible())
        still=self.page.locator('#pet').evaluate('e=>e.style.transform');self.step(1)
        self.assertEqual(still,self.page.locator('#pet').evaluate('e=>e.style.transform'))

    def test_main_boot_smoke(self):
        context=self.browser.new_context();page=context.new_page();page.goto(self.url+'/')
        page.wait_for_function("document.querySelectorAll('#era-list button').length===10")
        self.assertTrue(page.locator('#home').is_visible())
        self.assertEqual(page.evaluate('[DB_VERSION,BACKUP_VERSION]'),[12,12])
        self.assertEqual(page.evaluate('APP_VERSION'),APP_VERSION)
        context.close()
