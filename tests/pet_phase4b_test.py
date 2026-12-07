"""Phase 4B: approved assets, real three-species UI and atomic v3 transactions."""
import hashlib
import json
import unittest
from PIL import Image
import pet_phase1_test as pet
import pet_multi_test as multi

class ApprovedAssetsTest(unittest.TestCase):
    def test_all_42_original_images(self):
        names={p.name for p in (pet.ROOT/'assets/pet/shiba').glob('*.webp')}
        for id in ['sloth','bear']:
            base=pet.ROOT/'assets/pet'/id
            m=json.loads((base/'metadata.json').read_text())
            self.assertEqual(set(m['frames']),names)
            self.assertEqual(m['feetY'],438);self.assertEqual(m['feetRatio'],438/512)
            for name,f in m['frames'].items():
                b=(base/name).read_bytes()
                self.assertEqual(hashlib.sha256(b).hexdigest(),f['sha256']);self.assertEqual(len(b),f['bytes'])
                self.assertEqual(b[12:16],b'VP8L')
                with Image.open(base/name) as im:
                    self.assertEqual(im.size,(512,512));self.assertEqual(im.mode,'RGBA')
                    self.assertEqual(list(im.getchannel('A').getbbox()),f['bbox'])
                self.assertEqual(f['feetY'],438);self.assertEqual(f['feetRatio'],438/512)
            for frame in ['eat_1.webp','eat_2.webp']:
                self.assertEqual(m['frames'][frame]['mouth'],dict(x=403,y=294) if id=='sloth' else dict(x=383,y=310))

class Phase4BTest(unittest.TestCase):
    setUpClass=classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass=classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    setUp=pet.PetBrowserTest.setUp
    tearDown=pet.PetBrowserTest.tearDown
    settle=pet.PetBrowserTest.settle
    step=pet.PetBrowserTest.step
    record=multi.MultiPetTest.record
    put=multi.MultiPetTest.put
    reload=multi.MultiPetTest.reload
    call=multi.MultiPetTest.call

    def empty(self):
        self.call('reset');self.reload()

    def three(self):
        self.call('grant');self.call('grant')
        self.call('adopt','sloth');self.call('adopt','bear');self.reload()
        self.page.wait_for_function('document.querySelectorAll(".pet:not([hidden])").length===3')

    def expose(self):
        source=(pet.ROOT/'pet/pet.js').read_text()+"\nwindow.__careIdle=()=>!saving&&!refreshing;window.__residents=residents;"
        self.page.route('**/pet/pet.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source));self.reload()

    def test_unowned_thumbnails_and_each_free_choice(self):
        for id in ['shiba','sloth','bear']:
            self.empty()
            self.assertTrue(self.page.locator('#stroke').is_disabled())
            self.assertEqual(self.page.locator('[data-adopt]').count(),3)
            self.assertEqual(self.record()['pets'],{});self.assertEqual(self.record()['coins'],120)
            requests=self.page.evaluate("performance.getEntriesByType('resource').map(r=>r.name).filter(n=>n.includes('/assets/pet/'))")
            self.assertTrue(all('/idle.webp' in u for u in requests))
            self.page.once('dialog',lambda d:d.accept());self.page.locator(f'[data-adopt="{id}"]').click();self.settle()
            self.page.wait_for_function('!document.querySelector("#stroke").disabled',polling=10)
            self.assertEqual(list(self.record()['pets']),[id]);self.assertEqual(self.record()['coins'],120)
            self.assertTrue(self.page.locator('#pet-list').is_hidden())
            self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_free_race_different_species_even_with_large_balance(self):
        self.empty();self.call('grant')
        r=self.page.evaluate('''async ()=>{const s=await import('/pet/storage.js?v=1.7.74');return Promise.all(['sloth','bear'].map(id=>s.transact('adopt-free',id)))}''')
        self.assertEqual(sum(not v.get('error') for v in r),1)
        self.assertEqual(len(self.record()['pets']),1);self.assertEqual(self.record()['coins'],1120)

    def test_grant_concurrency_limit_and_abort(self):
        self.empty()
        self.page.evaluate('''async ()=>{const s=await import('/pet/storage.js?v=1.7.74');await Promise.all(Array.from({length:8},()=>s.transact('grant')))}''')
        self.assertEqual(self.record()['coins'],8120)
        r=self.record();r['coins']=2**53-1000;self.put(r)
        self.assertIn('上限',self.call('grant')['error']);self.assertEqual(self.record(),r)
        r['coins']=120;self.put(r)
        self.page.evaluate('()=>{window.__put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(){throw Error("disk full")}}')
        error=self.page.evaluate('''async ()=>{try{await (await import('/pet/storage.js?v=1.7.74')).transact('grant')}catch(e){return e.message}}''')
        self.assertIn('disk full',error);self.page.evaluate('()=>{IDBObjectStore.prototype.put=__put}');self.assertEqual(self.record(),r)

    def test_v2_migration_and_old_v2_rejection(self):
        r=self.record();r['schemaVersion']=2;r['coins']=57
        self.page.evaluate('''async r=>{await new Promise(ok=>indexedDB.deleteDatabase('history-master-pet-trial-v1').onsuccess=ok);
        const q=indexedDB.open('history-master-pet-trial-v1',2);q.onupgradeneeded=()=>q.result.createObjectStore('trial');await new Promise(ok=>q.onsuccess=ok);
        const db=q.result;await new Promise(ok=>{const t=db.transaction('trial','readwrite');t.objectStore('trial').put(r,'state');t.oncomplete=ok});db.close()}''',r)
        t=r['pets']['shiba']['updatedAt'];result=self.call(now=t)['record']
        self.assertEqual(result,dict(r,schemaVersion=3))
        self.assertEqual(self.page.evaluate('''()=>new Promise(ok=>{const q=indexedDB.open('history-master-pet-trial-v1',2);q.onerror=()=>ok(q.error.name)})'''),'VersionError')

    def test_real_settings_panel_and_independent_actions(self):
        self.three();self.expose()
        for id,speed,fps,pet1,pet2 in [('shiba',.12,6,.2,.8),('sloth',.066,3,.24,.96),('bear',.102,5,.18,.72)]:
            self.page.select_option('#pet-list',id);self.settle()
            c=json.loads(self.page.locator('#json').input_value())
            self.assertEqual(c['character'],id);self.assertEqual(c['feetRatio'],438/512)
            for key,value in dict(speed=speed,fps=fps,depthFps=fps,pet1=pet1,pet2=pet2).items():self.assertAlmostEqual(c[key],value)
            self.page.locator('#speed').evaluate('e=>{e.value="0.3";e.dispatchEvent(new Event("input"))}')
            self.page.locator('#reset').evaluate('e=>e.click()')
            self.assertAlmostEqual(json.loads(self.page.locator('#json').input_value())['speed'],speed)
        self.page.evaluate("for(const r of __residents.values())r.model.enter('walk')")
        before=self.page.evaluate('[...__residents.values()].map(r=>r.model.x)');self.step(.5)
        self.assertNotEqual(before,self.page.evaluate('[...__residents.values()].map(r=>r.model.x)'))
        self.assertEqual(self.page.evaluate('__loops()'),1)
        for node in self.page.locator('.pet').all():self.assertEqual(node.evaluate('e=>getComputedStyle(e).filter'),'none')

    def test_shop_target_prices_accessibility_and_floor(self):
        self.three();self.expose();self.call('grant');self.reload()
        self.page.locator('#food').click();self.page.select_option('#shop-target','sloth')
        self.assertIn('なまけもの',self.page.locator('#shop-title').inner_text())
        self.assertIn('なまけもの',self.page.locator('#items button').first.get_attribute('aria-label'))
        for row,cost in zip(self.page.locator('#items section').all(),[50,80,150]):
            self.assertEqual(row.inner_text().count('枚'),1);self.assertIn(f'{cost}枚',row.inner_text())
            self.assertEqual(row.locator('button').inner_text(),'購入する')
            self.assertEqual(row.locator('button').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(71, 118, 99)')
        before=self.record()['coins'];self.page.locator('#items button').first.click();self.settle();self.step(.2)
        self.assertEqual(self.record()['coins'],before-50);self.assertEqual(self.record()['pets']['sloth']['points'],3)
        for flip in [False,True]:
            for depth in [0,1]:
                self.page.evaluate('''a=>{const r=__residents.get('sloth');r.settings.flip=a.flip;r.model.depth=a.depth;r.model.enter('eat')}''',dict(flip=flip,depth=depth))
                for w,h in [(320,900),(844,390),(820,1180)]:
                    self.page.set_viewport_size(dict(width=w,height=h));self.step(.01)
                    delta=self.page.evaluate('''()=>{const r=__residents.get('sloth');const p=r.prop.getBoundingClientRect(),room=document.querySelector('#room').getBoundingClientRect();return p.bottom-room.top-document.querySelector('#room').clientTop-(r.geometry.floor-r.model.depth*r.geometry.depthRange)}''')
                    self.assertAlmostEqual(delta,0,delta=1)
        self.assertEqual(self.page.locator('#pet-sloth').evaluate('e=>getComputedStyle(e).opacity'),'1')

    def test_new_prices_all_effects_and_exact_consumption(self):
        for item,cost,points in [('meal',50,3),('snack',80,5),('feast',150,8),('ball',80,5),('plush',120,8)]:
            self.empty();self.call('adopt-free','bear');self.call('grant')
            result=self.call('buy',item,target='bear')
            self.assertFalse(result.get('error'));self.assertEqual(result['record']['coins'],1120-cost)
            self.assertEqual(result['record']['pets']['bear']['points'],points)

    def test_all_species_animation_frames_and_preview_isolation(self):
        self.three();self.expose();before=self.record()
        result=self.page.evaluate('''()=>{
          const result={};for(const r of __residents.values()){
            const m=r.model,c=r.settings;result[r.id]={};
            for(const state of ['walk','depth','sit','sleep','eat','happy','jump','pet']){
              m.enter(state);const frames=[];
              for(let n=0;n<90;n++){m.update(.01,r.geometry.width,r.geometry.size);frames.push(m.frame())}
              result[r.id][state]=[...new Set(frames)];
            }m.resume();
          }return result;
        }''')
        for id,states in result.items():
            for state,frames in states.items():self.assertTrue(frames,(id,state))
            self.assertEqual(set(states['eat']),{'eat_1','eat_2'})
            self.assertIn('jump_air',states['jump']);self.assertIn('pet_2',states['pet'])
        self.assertEqual(self.record(),before);self.assertEqual(self.page.evaluate('__loops()'),1)
        self.step(.01);self.page.locator('#room').screenshot(path='/tmp/pet-phase4b-three.png')
        self.page.locator('#food').click();self.page.set_viewport_size(dict(width=320,height=900))
        self.page.evaluate('document.documentElement.style.fontSize="200%"')
        self.assertLessEqual(self.page.locator('#shop').evaluate('e=>e.scrollWidth'),self.page.locator('#shop').evaluate('e=>e.clientWidth'))
        for button in self.page.locator('#items button').all():self.assertGreaterEqual(button.bounding_box()['height'],44)
        self.page.locator('#shop').screenshot(path='/tmp/pet-phase4b-shop.png')
