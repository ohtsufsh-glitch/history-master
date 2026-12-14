"""Real IndexedDB transactions: persistence, isolation, races and failure handling."""
import unittest
import pet_phase1_test as pet

MODULE = f'/pet/storage.js?v={pet.APP_VERSION[1:]}'

class TrialStorageTest(unittest.TestCase):
    setUpClass = classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass = classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    setUp = pet.PetBrowserTest.setUp
    tearDown = pet.PetBrowserTest.tearDown
    settle = pet.PetBrowserTest.settle
    step = pet.PetBrowserTest.step

    def transact(self, action='load', item=None, now=None, page=None):
        return (page or self.page).evaluate('''async ({module,action,item,now})=>{
          const s=await import(module);return s.transact(action,item,now??Date.now());
        }''', dict(module=MODULE, action=action, item=item, now=now))

    def record(self):
        return self.page.evaluate('''async ()=>{
          const db=await new Promise((r,j)=>{const q=indexedDB.open('history-master-pet-trial-v1',3);q.onsuccess=()=>r(q.result);q.onerror=()=>j(q.error)});
          try{return await new Promise((r,j)=>{const tx=db.transaction('trial');const q=tx.objectStore('trial').get('state');tx.oncomplete=()=>r(q.result);tx.onabort=()=>j(tx.error)})}finally{db.close()}
        }''')

    def put(self, record):
        self.page.evaluate('''async record=>{
          const db=await new Promise(r=>{const q=indexedDB.open('history-master-pet-trial-v1',3);q.onsuccess=()=>r(q.result)});
          await new Promise((r,j)=>{const tx=db.transaction('trial','readwrite');tx.objectStore('trial').put(record,'state');tx.oncomplete=r;tx.onabort=()=>j(tx.error)});db.close();
        }''', record)

    def reload(self):
        self.page.reload()
        self.page.wait_for_function('document.querySelector("#loading").hidden && window.__careIdle?.() && window.__noImagesLoading?.()', polling=10)
        self.page.evaluate('__step(.01)')

    def buy(self):
        self.page.locator('#food').evaluate('e=>e.click()')
        self.page.locator('#items button').first.evaluate('e=>{e.click();e.click()}')
        self.settle()

    def test_first_restore_structure_and_no_frame_writes(self):
        r=self.record();s=r['pets']['shiba']
        self.assertEqual([r['schemaVersion'],r['selectedPetId'],r['coins']], [3,'shiba',120])
        self.assertEqual([s['petId'],s['points'],s['strokes'],s['lastStrokeAt']], ['shiba',0,0,None])
        self.assertAlmostEqual(s['fullness'],70,places=3);self.assertAlmostEqual(s['mood'],70,places=3)
        self.assertNotIn('coins',s)
        self.page.evaluate('''()=>{window.__puts=0;const put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(...a){__puts++;return put.apply(this,a)}}''')
        self.page.emulate_media(reduced_motion='reduce')
        self.step(20)
        self.assertEqual(self.page.evaluate('__puts'),0)
        self.buy()
        self.assertEqual(self.record()['coins'],90)
        self.reload()
        self.assertEqual(self.page.locator('#coins').inner_text(),'90枚')
        self.assertEqual(self.page.locator('#points').inner_text(),'3 / 40 Pt')
        self.assertEqual(self.record()['pets']['shiba']['points'],3)
        self.assertIn('自動同期には対応していません', self.page.locator('.memory-note').inner_text())
        self.assertIn('Safari',self.page.locator('.memory-note').inner_text())

    def test_decay_reversal_and_repeated_restore(self):
        t=self.record()['pets']['shiba']['updatedAt']
        self.transact('reset',now=t)
        self.transact('adopt-free','shiba',t)
        self.transact('buy','ball',t)
        a=self.transact(now=t+1800000)['state']
        self.assertAlmostEqual(a['fullness'],69.5);self.assertAlmostEqual(a['mood'],94.75)
        for now in [t, t+1800000, t+1800000]:
            b=self.transact(now=now)['state']
            self.assertEqual(b,a)
        c=self.transact(now=t+3600000)['state']
        self.assertEqual(c['fullness'],69);self.assertEqual(c['mood'],94.5);self.assertEqual(c['points'],5)
        self.reload();self.assertEqual(self.page.locator('#fullness-value').inner_text(),'69')
        c=self.transact(now=t+1_000_000_000)['state']
        self.assertEqual([c['fullness'],c['mood'],c['points']],[0,0,5])

    def test_displayed_time_high_water_survives_clock_reversal(self):
        self.page.evaluate('window.__wall=Date.now();Date.now=()=>__wall;__wall+=3600000')
        self.step(.1)
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'69')
        self.page.evaluate('__wall-=1800000;window.dispatchEvent(new Event("focus"))');self.settle()
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'69')
        self.reload()
        self.assertEqual(self.page.locator('#fullness-value').inner_text(),'69')

    def test_jst_cooldown_day_cap_reload_and_concurrent_strokes(self):
        midnight=1796655600000  # 2026-12-07 15:00 UTC = JST midnight
        # Reload must not advance the persisted high-water clock to real wall time.
        self.page.add_init_script(f'Date.now=()=>{midnight-5000}')
        self.page.evaluate('(now)=>{Date.now=()=>now}',midnight-5000)
        self.transact('reset',now=midnight-5000)
        self.transact('adopt-free','shiba',midnight-5000)
        self.transact('stroke',now=midnight-5000)
        self.assertEqual(self.transact('stroke',now=midnight)['state']['points'],5)
        s=self.transact('stroke',now=midnight+5000)['state']
        self.assertEqual([s['points'],s['strokes']],[10,1])
        self.reload()
        self.assertEqual(self.transact('stroke',now=midnight+14999)['state']['points'],10)
        result=self.page.evaluate('''async ({module,now})=>{
          const {transact}=await import(module);
          return await Promise.all(Array.from({length:20},()=>transact('stroke',null,now)));
        }''',dict(module=MODULE,now=midnight+15000))
        self.assertEqual(result[-1]['state']['points'],15)
        for i in range(3,9): self.transact('stroke',now=midnight+i*10000)
        self.assertEqual(self.record()['pets']['shiba']['strokes'],6)
        self.assertEqual(self.record()['pets']['shiba']['points'],35)
        self.reload();self.assertEqual(self.transact('stroke',now=midnight+100000)['state']['points'],35)
        self.assertEqual(self.transact('stroke',now=midnight-86400000)['state']['points'],35)
        self.assertEqual(self.transact('stroke',now=midnight+86400000)['state']['points'],40)

    def test_two_tabs_atomic_last_coins_and_focus_refresh(self):
        r=self.record();r['coins']=30;self.put(r);self.reload()
        other=self.context.new_page();other.goto(self.url+'/pet/')
        # Opening the shop is allowed before image readiness; the race needs both buyers ready.
        other.wait_for_function('!document.querySelector("#stroke").disabled',polling=10)
        for page in [self.page,other]: page.locator('#food').evaluate('e=>e.click()')
        for page in [self.page,other]: page.locator('#items button').first.evaluate('e=>{e.click();e.click()}')
        self.settle()
        other.wait_for_function('document.querySelector("#coins").textContent==="0枚"',polling=10)
        r=self.record()
        self.assertEqual([r['coins'],r['pets']['shiba']['points']],[0,3])
        self.assertTrue('足りません' in other.locator('#shop-message').inner_text() or '足りません' in self.page.locator('#shop-message').inner_text())
        self.transact('reset')
        self.page.evaluate('window.dispatchEvent(new Event("focus"))');self.settle()
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')
        self.assertEqual(self.page.locator('#points').inner_text(),'0 / 40 Pt')
        other.close()

    def test_pending_commit_no_reward_abort_and_recovery(self):
        before=self.record()
        self.page.evaluate('''()=>{window.__put=IDBObjectStore.prototype.put;
          IDBObjectStore.prototype.put=function(...args){const q=__put.apply(this,args);this.transaction.abort();return q};}''')
        self.buy()
        self.assertEqual(self.record(),before)
        self.assertEqual(self.page.locator('#coins').inner_text(),'120枚')
        self.assertEqual(self.page.locator('#points').inner_text(),'0 / 40 Pt')
        self.assertEqual(self.page.locator('#growth').inner_text(),'')
        self.assertTrue(self.page.locator('#item-prop').is_hidden())
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.assertIn('止めています',self.page.locator('#save-status').inner_text())
        self.page.evaluate('()=>{IDBObjectStore.prototype.put=__put}')
        self.page.locator('#shop-cancel').click()
        self.page.locator('#save-retry').click();self.settle()
        self.buy();self.assertEqual(self.record()['coins'],90)

    def test_corrupt_unknown_ranges_and_confirmed_reset_isolation(self):
        # Sentinel in main DB, plus independent adjustment state.
        self.page.evaluate('''async ()=>{const q=IDBFactory.prototype.open.call(indexedDB,'history-master-sample-v1',10);
          await new Promise(r=>{q.onupgradeneeded=()=>q.result.createObjectStore('sentinel');q.onsuccess=r});const db=q.result;
          await new Promise(r=>{const tx=db.transaction('sentinel','readwrite');tx.objectStore('sentinel').put({coins:777,history:'unchanged'},'main');tx.oncomplete=r});db.close()}''')
        good=self.record()
        bads=[dict(good,schemaVersion=99),dict(good,coins='120'),dict(good,coins=-1)]
        for key,value in [('fullness',101),('mood',None),('points',901),('strokes',7),('updatedAt',-1),('strokeDay','today'),('lastStrokeAt','yesterday'),('petId','bear')]:
            r={**good,'pets':{'shiba':{**good['pets']['shiba'],key:value}}};bads.append(r)
        for bad in bads:
            with self.subTest(bad=bad):
                self.put(bad);self.reload()
                self.assertTrue(self.page.locator('#stroke').is_disabled())
                self.assertTrue(self.page.locator('#food').is_disabled())
                self.assertEqual(self.record(),bad)
                self.assertIn('そのまま残しています',self.page.locator('#save-status').inner_text())
        self.page.locator('#speed').evaluate('e=>{e.value="0.2";e.dispatchEvent(new Event("input"))}')
        settings=self.page.locator('#json').input_value()
        self.page.once('dialog',lambda d:d.dismiss());self.page.locator('#care-reset').click()
        self.assertEqual(self.record(),bads[-1])
        self.page.once('dialog',lambda d:d.accept());self.page.locator('#care-reset').click();self.settle()
        self.assertEqual(self.record()['coins'],120)
        self.assertIsNone(self.record()['selectedPetId'])
        self.assertEqual(self.record()['pets'],{})
        main=self.page.evaluate('''async ()=>{const q=IDBFactory.prototype.open.call(indexedDB,'history-master-sample-v1',10);await new Promise(r=>q.onsuccess=r);const db=q.result;const tx=db.transaction('sentinel'),get=tx.objectStore('sentinel').get('main');await new Promise(r=>tx.oncomplete=r);const result=[db.version,get.result];db.close();return result}''')
        self.assertEqual(main,[10,{'coins':777,'history':'unchanged'}])

    def test_present_undefined_is_corrupt_not_missing(self):
        self.page.evaluate("""async ()=>{const q=indexedDB.open('history-master-pet-trial-v1',3);await new Promise(r=>q.onsuccess=r);const db=q.result;await new Promise(r=>{const tx=db.transaction('trial','readwrite');tx.objectStore('trial').put(undefined,'state');tx.oncomplete=r});db.close()}""")
        self.reload()
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.assertIn('バージョン',self.page.locator('#save-status').inner_text())
        exists=self.page.evaluate("""async ()=>{const q=indexedDB.open('history-master-pet-trial-v1',3);await new Promise(r=>q.onsuccess=r);const db=q.result;const tx=db.transaction('trial'),s=tx.objectStore('trial'),c=s.count('state'),get=s.get('state');await new Promise(r=>tx.oncomplete=r);db.close();return [c.result,get.result===undefined]}""")
        self.assertEqual(exists,[1,True])

    def test_open_read_write_failure_and_loading_gate(self):
        before=self.record()
        self.page.add_init_script("indexedDB.open=()=>{window.__dbCalls++;throw new DOMException('blocked','SecurityError')}")
        self.reload()
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.assertTrue(self.page.locator('#food').is_disabled())
        self.assertTrue(self.page.locator('#pet').is_disabled())
        self.assertIn('読み込み・保存できません',self.page.locator('#save-status').inner_text())
        # Read old data through the unmodified prototype even when ordinary open fails.
        self.page.evaluate('()=>{indexedDB.open=IDBFactory.prototype.open.bind(indexedDB)}')
        self.assertEqual(self.record(),before)
        self.page.locator('#save-retry').click();self.settle()
        self.page.wait_for_function('!document.querySelector("#stroke").disabled',polling=10)
        before=self.record()
        self.page.evaluate("()=>{window.__get=IDBObjectStore.prototype.get;IDBObjectStore.prototype.get=()=>{throw Error('read failure')}}")
        self.page.locator('#save-retry').click();self.settle()
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.page.evaluate('()=>{IDBObjectStore.prototype.get=__get}')
        self.assertEqual(self.record(),before)

    def test_delayed_read_cannot_replace_newer_commit_and_pending_lock(self):
        self.transact('grant');self.reload()
        source=(pet.ROOT/'pet/storage.js').read_text().replace('export async function transact(', 'async function actualTransact(')
        source+='''\nexport async function transact(...args){const result=await actualTransact(...args);
          if(window.__holdNext){window.__holdNext=false;window.__waiting=true;await new Promise(r=>window.__release=r)}return result}'''
        self.page.route('**/pet/storage.js?*',lambda route:route.fulfill(content_type='text/javascript',body=source))
        self.reload()
        self.page.evaluate('window.__holdNext=true;document.querySelector("#save-retry").click()')
        self.page.wait_for_function('window.__waiting',polling=10)
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.transact('buy','ball')
        self.page.evaluate('window.dispatchEvent(new Event("pageshow"))');self.settle()
        self.buy()
        self.assertEqual(self.record()['coins'],1050)
        self.page.evaluate('__release()');self.settle()
        self.assertEqual(self.page.locator('#coins').inner_text(),'1050枚')
        self.assertEqual(self.page.locator('#points').inner_text(),'8 / 40 Pt')
        self.step(3.1)
        self.page.evaluate('window.__waiting=false;window.__holdNext=true;document.querySelector("#food").click();document.querySelector("#items button").click()')
        self.page.wait_for_function('__waiting && document.querySelector("#food").disabled',polling=10)
        self.assertEqual(self.page.locator('#coins').inner_text(),'1050枚')
        self.assertTrue(self.page.locator('#item-prop').is_hidden())
        self.assertTrue(self.page.locator('#shop-cancel').is_disabled())
        self.page.keyboard.press('Escape')
        self.assertTrue(self.page.locator('#shop').evaluate('e=>e.open'))
        self.page.evaluate('document.querySelector("#items button").click();document.querySelector("#stroke").click();document.querySelector("#care-reset").click();__release()')
        self.settle()
        self.assertEqual(self.record()['coins'],1020)
        self.assertEqual(self.page.locator('#points').inner_text(),'11 / 40 Pt')

        self.step(3.1)
        self.page.evaluate('window.__waiting=false;window.__holdNext=true;document.querySelector("#food").click();document.querySelector("#items button").click()')
        self.page.wait_for_function('__waiting',polling=10)
        self.page.evaluate('window.dispatchEvent(new Event("pagehide"));window.dispatchEvent(new Event("pageshow"));__release()')
        self.settle()
        self.assertEqual(self.record()['coins'],990)
        self.assertEqual(self.page.locator('#coins').inner_text(),'990枚')
        self.assertTrue(self.page.locator('#item-prop').is_hidden())
        self.assertEqual(self.page.evaluate('__loops()'),1)
