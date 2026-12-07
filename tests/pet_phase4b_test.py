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

    def reset_live(self):
        def confirm_reset(dialog):
            self.assertIn('動きの調整を初期化',dialog.message)
            self.assertIn('未所有',dialog.message)
            dialog.accept()
        self.page.once('dialog',confirm_reset)
        self.page.locator('#care-reset').evaluate('e=>e.click()');self.settle()
        self.assertEqual(self.record()['pets'],{})
        self.assertEqual(self.page.evaluate('__loops()'),0)

    def adopt_live(self,id):
        self.page.once('dialog',lambda d:d.accept())
        self.page.locator(f'[data-adopt="{id}"]').evaluate('e=>e.click()');self.settle()
        self.page.wait_for_function('!document.querySelector("#stroke").disabled',polling=10)
        self.step(.01)

    def test_reset_without_reload_uses_fresh_species_models(self):
        self.expose();self.reset_live()
        for first,second in [('sloth','shiba'),('bear','shiba'),('shiba','sloth'),('shiba','bear'),('shiba','shiba')]:
            with self.subTest(first=first,second=second):
                self.adopt_live(first)
                self.page.evaluate('''id=>{
                  window.__oldEntity=__residents.get(id);
                  __oldEntity.settings.speed=.31;__oldEntity.settings.mode='walk';
                  __oldEntity.model.pendingJumpStroke=true;
                  __oldEntity.input.gesture={id:77,cancelled:false};__oldEntity.input.down=77;
                  __oldEntity.activeProp={id:'ball',kind:'toy'};
                }''',first)
                self.reset_live();self.adopt_live(second)
                result=self.page.evaluate('''async id=>{
                  const {DEFAULTS,CHARACTERS}=await import('/pet/config.js?v=1.7.74');
                  const r=__residents.get(id);return {
                    fresh:r.model!==__oldEntity.model&&r.settings!==__oldEntity.settings,
                    settings:r.settings,expected:{...DEFAULTS,...CHARACTERS[id].settings},
                    oldClean:__oldEntity.images===null&&__oldEntity.activeProp===null&&
                      __oldEntity.input.gesture.cancelled&&__oldEntity.input.down===null&& !__oldEntity.model.pendingJumpStroke,
                    source:r.sprite.src,visible:!r.pet.hidden,clock:r.model.clock
                  };
                }''',second)
                self.assertTrue(result['fresh']);self.assertTrue(result['oldClean'])
                self.assertEqual(result['settings'],result['expected'])
                self.assertIn(f'/assets/pet/{second}/',result['source']);self.assertTrue(result['visible'])
                self.assertLess(result['clock'],1);self.assertEqual(self.page.evaluate('__loops()'),1)
                self.assertEqual(self.page.locator('.item-prop[data-item]').count(),0)
                self.reset_live()

    def test_existing_resident_tuning_survives_refresh_and_selection(self):
        self.three();self.expose()
        self.page.select_option('#pet-list','sloth');self.settle()
        self.page.evaluate("window.__kept=__residents.get('sloth');__kept.settings.speed=.31")
        self.page.evaluate('window.dispatchEvent(new Event("focus"))');self.settle()
        for id in ['bear','sloth']:
            self.page.select_option('#pet-list',id);self.settle()
        self.assertTrue(self.page.evaluate("__residents.get('sloth')===__kept && __residents.get('sloth').settings.speed===.31"))
        self.assertEqual(json.loads(self.page.locator('#json').input_value())['speed'],.31)
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_removed_resident_image_completion_cannot_restore_old_state(self):
        self.expose()
        for fail in [False,True]:
            with self.subTest(fail=fail):
                self.reset_live()
                self.page.evaluate('''()=>{
                  window.__decode=HTMLImageElement.prototype.decode;window.__pendingImages=[];
                  HTMLImageElement.prototype.decode=function(){const src=this.src;return __decode.call(this).then(()=>{
                    if(src.includes('/sloth/'))return new Promise((ok,no)=>__pendingImages.push({ok,no}));
                  })};
                }''')
                self.page.once('dialog',lambda d:d.accept())
                self.page.locator('[data-adopt="sloth"]').evaluate('e=>e.click()');self.settle()
                self.page.wait_for_function('__pendingImages.length===21',polling=10)
                self.reset_live();self.adopt_live('bear')
                self.page.evaluate('''fail=>{
                  HTMLImageElement.prototype.decode=__decode;
                  for(const p of __pendingImages)if(fail)p.no(Error('stale decode'));else p.ok();
                }''',fail)
                self.page.wait_for_function('document.querySelector("#loading").hidden',polling=10)
                self.step(.1)
                self.assertEqual(list(self.record()['pets']),['bear'])
                self.assertEqual(self.page.evaluate('[...__residents.keys()]'),['bear'])
                self.assertFalse(self.page.locator('#stroke').is_disabled())
                self.assertTrue(self.page.locator('#error').is_hidden())
                self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_paid_adoption_cancelled_after_other_tab_reset(self):
        self.call('grant')
        source=(pet.ROOT/'pet/storage.js').read_text().replace('export async function transact(', 'async function actualTransact(')
        source+='''\nexport async function transact(...args){
          if(args[0]==='adopt' && !window.__adoptWaiting){window.__adoptWaiting=true;await new Promise(r=>window.__releaseAdopt=r)}
          return actualTransact(...args)
        }'''
        self.page.route('**/pet/storage.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source));self.reload()
        other=self.context.new_page();other.goto(self.url+'/pet/')
        other.wait_for_function('!document.querySelector("#stroke").disabled',polling=10)
        try:
            def confirm_paid(dialog):
                self.assertIn('1000枚',dialog.message);dialog.accept()
            self.page.once('dialog',confirm_paid)
            self.page.locator('[data-adopt="sloth"]').click()
            self.page.wait_for_function('window.__adoptWaiting',polling=10)
            self.call('reset',page=other)
            expected=self.record();self.assertEqual(expected['pets'],{})
            self.page.evaluate('__releaseAdopt()');self.settle()
            self.assertEqual(self.record(),expected)
            self.assertIn('追加購入を中止',self.page.locator('#save-status').inner_text())
            self.assertIn('無料',self.page.locator('[data-adopt="sloth"]').inner_text())
            self.assertEqual(self.page.locator('.pet:not([hidden])').count(),0)
            self.assertEqual(self.page.evaluate('__loops()'),0)
        finally:other.close()
        # The paid API itself cannot create a free first resident, even with funds.
        self.call('grant');expected=self.record()
        self.assertIn('中止',self.call('adopt','bear')['error'])
        self.assertEqual(self.record(),expected)
        self.assertFalse(self.call('adopt-free','bear').get('error'))
        self.assertEqual(self.record()['coins'],1120)

    def test_shop_ignores_display_resident_jump_and_preview(self):
        self.three();self.expose();self.call('grant');self.reload()
        for state,kind,item,cost in [('jump','food','meal',50),('preview','toy','ball',80)]:
            with self.subTest(state=state):
                self.page.select_option('#pet-list','shiba');self.settle()
                self.page.evaluate('''state=>{
                  const a=__residents.get('shiba'),b=__residents.get('sloth');
                  a.settings.mode=state==='jump'?'auto':'walk';a.model.setMode();
                  a.model.enter(state==='jump'?'jump':'walk');
                  b.settings.mode='auto';b.model.setMode();
                }''',state)
                self.step(.01)
                self.assertFalse(self.page.locator('#'+kind).is_disabled())
                self.page.locator('#'+kind).click();self.page.select_option('#shop-target','sloth')
                self.assertFalse(self.page.locator('#items button').first.is_disabled())
                before=self.record();self.page.locator('#items button').first.click();self.settle();self.step(.01)
                r=self.record();self.assertEqual(r['coins'],before['coins']-cost)
                self.assertEqual(r['pets']['shiba']['points'],before['pets']['shiba']['points'])
                self.assertEqual(r['pets']['sloth']['points'],before['pets']['sloth']['points']+(3 if kind=='food' else 5))
                self.assertEqual(self.page.evaluate("__residents.get('sloth').model.state"),'eat' if kind=='food' else 'play')
                self.assertTrue(self.page.locator('#item-prop-sloth').is_visible())
                self.assertTrue(self.page.locator('#item-prop').is_hidden())
                self.step(3.1)

    def test_shop_target_jump_and_preview_block_only_that_target(self):
        self.three();self.expose()
        self.page.select_option('#pet-list','shiba');self.settle()
        self.page.locator('#food').click();self.page.select_option('#shop-target','sloth')
        for state,reason in [('jump','ジャンプ'),('preview','開発用確認中')]:
            with self.subTest(state=state):
                self.page.evaluate('''state=>{
                  const r=__residents.get('sloth');r.settings.mode=state==='jump'?'auto':'eat';
                  r.model.setMode();if(state==='jump')r.model.enter('jump');
                }''',state);self.step(.01)
                self.assertTrue(self.page.locator('#items button').first.is_disabled())
                self.assertIn(reason,self.page.locator('.item-reason').first.inner_text())
                before=self.record();self.page.locator('#items button').first.evaluate('e=>e.click()');self.settle()
                self.assertEqual(self.record(),before)
                self.page.select_option('#shop-target','bear')
                self.assertFalse(self.page.locator('#items button').first.is_disabled())
                self.page.select_option('#shop-target','sloth')
        self.page.evaluate("const r=__residents.get('sloth');r.settings.mode='auto';r.model.setMode()")
        self.step(.01);self.assertFalse(self.page.locator('#items button').first.is_disabled())
        before=self.record()['coins'];self.page.locator('#items button').first.click();self.settle()
        self.assertEqual(self.record()['coins'],before-50)
