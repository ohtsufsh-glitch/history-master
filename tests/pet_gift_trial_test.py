"""Gift trial: real IndexedDB, separate tabs, durable receipts and UI."""
import unittest
import pet_phase1_test as pet

class GiftTrialTest(unittest.TestCase):
    setUpClass = classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass = classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    def setUp(self):
        self.context=self.browser.new_context(viewport={'width':390,'height':844})
        self.page=self.context.new_page()
        self.page.goto(self.url+'/pet/gift-trial.html')
        self.page.wait_for_function("document.querySelector('#save-status').textContent.includes('保存されます')")
    def tearDown(self): self.context.close()
    def js(self,code,args=None,page=None):
        return (page or self.page).evaluate("async arg=>{const s=await import('/pet/gift-storage.js?v="+pet.APP_VERSION[1:]+"');"+code+"}",args)
    def seed(self): self.js("await s.careTransact('adopt-free','shiba');")
    def test_gift_trial_loading_overlay_sleep_and_zero_owned(self):
        self.page.locator('[data-adopt="shiba"]').wait_for()
        self.assertTrue(self.page.locator('#loading').is_hidden())
        pending=[]
        phase={'sleep':False,'all':False}
        self.page.route('**/assets/pet/shiba/**',lambda r:r.continue_() if phase['all'] or phase['sleep'] and '/sleep.webp' in r.request.url else pending.append(r))
        self.page.once('dialog',lambda d:d.accept())
        self.page.locator('[data-adopt="shiba"]').click()
        self.page.locator('#loading').wait_for(state='visible')
        phase['sleep']=True
        for r in pending[:]:
            if '/sleep.webp' in r.request.url:r.continue_();pending.remove(r)
        self.page.locator('.pet:not([hidden])').wait_for()
        self.assertTrue(self.page.locator('#loading').is_hidden())
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        phase['all']=True
        for r in pending[:]:r.continue_();pending.remove(r)
        self.page.wait_for_function("!document.querySelector('#stroke').disabled")
        self.assertTrue(self.page.locator('#loading').is_hidden())

    def test_atomic_open_races_receipt_reload_snapshot(self):
        self.seed()
        r=self.js("return s.force('shiba',['gift_macaron','gift_macaron','gift_crown']);")
        ids=self.js('return s.snapshot();')['ids']
        self.js("await s.force('shiba',['gift_candy']);")
        other=self.context.new_page();other.goto(self.url+'/pet/gift-trial.html')
        # Import in each document's own realm, then release both through a shared barrier.
        for page in [self.page,other]:
            self.js("window.__raceDone=false;window.__raceChannel=new BroadcastChannel('gift-open-race');window.__raceChannel.onmessage=()=>{s.openGifts(arg).then(r=>window.__raceResult=r,e=>window.__raceError=e.message).finally(()=>{window.__raceDone=true;window.__raceChannel.close()});};",ids,page=page)
        self.page.evaluate("()=>{const start=new BroadcastChannel('gift-open-race');start.postMessage('start');start.close();}")
        for page in [self.page,other]:
            page.wait_for_function('window.__raceDone')
            self.assertIsNone(page.evaluate('window.__raceError??null'))
        result=[page.evaluate('window.__raceResult') for page in [self.page,other]]
        self.assertEqual(sum(len(x['result']['groups']) if x['result'] else 0 for x in result),2)
        m=self.js('return s.load();')['meta'];self.assertEqual(m['unopened'],1);self.assertEqual(m['counts']['gift_macaron']['count'],2)
        self.page.reload();self.page.locator('#gift-inbox').click()
        self.page.get_by_role('heading',name='プレゼントを開けたよ！').wait_for()
        self.assertIn('NEW',self.page.locator('#gift-content').inner_text())
        self.assertEqual(len(self.js('return s.pending();')['rows']),1)
        self.page.locator('#gift-close').click();self.assertEqual(self.js('return s.pending();')['rows'],[])
    def test_failure_rollback_retry_and_epoch(self):
        self.seed();self.js("await s.force('shiba',['gift_macaron']);")
        ids=self.js('return s.snapshot();')['ids']
        self.assertTrue(self.js("s.injectFailure(true);try{await s.openGifts(arg)}catch{return true}finally{s.injectFailure(false)}",ids))
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],1)
        self.assertIsNotNone(self.js('return s.openGifts(arg);',ids)['result'])
        other=self.context.new_page();other.goto(self.url+'/pet/gift-trial.html');self.js('return s.load();',page=other)
        self.js('return s.reset();')
        self.assertTrue(self.js('try{await s.load()}catch{return true}',page=other))
    def test_unopened_hidden_and_independent_databases(self):
        self.seed();self.js("await s.force('shiba',['gift_crown']);")
        self.page.locator('#gift-inbox').click()
        text=self.page.locator('#gift-dialog').inner_text()
        self.assertNotIn('きらめく王冠',text)
        self.assertNotIn('きらめく王冠',self.page.locator('#gift-dialog').get_attribute('aria-label') or '')
        self.assertEqual(self.page.evaluate('async()=> (await indexedDB.databases()).map(d=>d.name)'),['history-master-pet-gifts-trial-v1'])
    def test_book_first_discovery_stats_completion_once(self):
        self.seed()
        self.js("await s.careTransact('grant');await s.careTransact('grant');await s.careTransact('adopt','sloth');await s.careTransact('adopt','bear');")
        # Intentionally open the later discovery first; public earliest statistics must move back.
        self.js("await s.transaction((m,{finds,save})=>{s.addFind(m,finds,{giftId:'gift_macaron',petId:'shiba',at:100});s.addFind(m,finds,{giftId:'gift_macaron',petId:'bear',at:200});save();});")
        rows=self.js('return s.inbox();')['rows'];rows.sort(key=lambda f:f['at'])
        self.js('return s.openGifts([arg]);',rows[1]['id'])
        self.assertEqual(self.js('return s.load();')['meta']['counts']['gift_macaron']['firstPet'],'bear')
        self.js('return s.openGifts([arg]);',rows[0]['id'])
        self.assertEqual(self.js('return s.load();')['meta']['counts']['gift_macaron']['firstAt'],100)
        self.page.locator('#gift-book').click();self.page.locator('#gift-content .gift-card').first.wait_for();self.assertEqual(self.page.locator('#gift-content .gift-card').count(),25)
        self.assertNotIn('キャンディ',self.page.locator('#gift-content').inner_text())
        self.page.get_by_role('button',name='マカロン',exact=True).click()
        self.assertEqual(self.page.evaluate('document.activeElement.id'),'gift-title')
        self.assertIn('しば犬：1回',self.page.locator('#gift-content').inner_text());self.assertIn('くま：1回',self.page.locator('#gift-content').inner_text())
        self.page.locator('#gift-close').click()
        result=self.js("const {GIFTS}=await import('/pet/gift-config.js?v="+pet.APP_VERSION[1:]+"');for(const g of GIFTS)await s.force(g.exclusive||'shiba',[g.id]);return s.openGifts((await s.snapshot()).ids);")
        self.assertTrue(result['result']['complete']);self.assertEqual(len(result['meta']['counts']),25)
        self.js("await s.force('shiba',['gift_macaron']);")
        self.assertFalse(self.js('return s.openGifts((await s.snapshot()).ids);')['result']['complete'])
    def test_time_transactions_multi_tabs_mutation_failure_and_offline(self):
        self.seed()
        # End real UI observers so virtual ownership is entirely deterministic.
        self.page.evaluate("window.dispatchEvent(new Event('pagehide'))")
        t=self.js('return s.load();')['meta']['high']+20000
        self.js("return s.transaction((m,{save})=>{m.high=arg;m.lease=null;save();});",t)
        a=self.js("return s.heartbeat(true,arg,'a',()=>0);",t)
        other=self.context.new_page();other.goto(self.url+'/pet/gift-trial.html');other.evaluate("window.dispatchEvent(new Event('pagehide'))")
        self.js('return s.load();',page=other)
        self.js("return s.heartbeat(true,arg,'a',()=>0);",t+5000)
        r=self.js("return s.heartbeat(true,arg,'b',()=>0);",t+5000,page=other)
        day=list(r['meta']['days'].values())[-1];self.assertEqual(day['active'],5)
        r=self.js("return s.heartbeat(true,arg,'b',()=>0);",t+100000,page=other)
        self.assertEqual(r['added'][0]['mode'],'inactive')
        before=r['meta']['high']
        self.assertTrue(self.js("s.injectFailure(true);try{await s.heartbeat(true,arg,'b',()=>0)}catch{return true}finally{s.injectFailure(false)}",t+200000,page=other))
        self.assertEqual(self.js('return s.load();',page=other)['meta']['high'],before)
        self.assertEqual(self.js("return s.heartbeat(true,arg,'b',()=>0);",t-1000,page=other)['meta']['high'],before)
        r=self.js("return s.heartbeat(true,arg,'b',()=>0);",t+7*86400000,page=other)
        self.assertLessEqual(len(r['added']),4)
        self.assertTrue(all(f['at']>=t+6*86400000 for f in r['added']))
        self.assertEqual(self.js("return s.heartbeat(true,arg,'b',()=>0);",t+7*86400000,page=other)['added'],[])
    def test_synthetic_formal_and_old_trial_unchanged(self):
        # Test DBs contain original, nonprivate sentinel data only.
        self.page.evaluate('''async()=>{for(const [name,version] of [['history-master-sample-v1',11],['history-master-pet-trial-v1',3]]){
          const db=await new Promise(r=>{const q=indexedDB.open(name,version);q.onupgradeneeded=()=>q.result.createObjectStore('synthetic');q.onsuccess=()=>r(q.result)});
          await new Promise(r=>{const tx=db.transaction('synthetic','readwrite');tx.objectStore('synthetic').put({sample:'original-synthetic-only'},'sentinel');tx.oncomplete=r});db.close();}}''')
        def read(): return self.page.evaluate('''async()=>{const out=[];for(const name of ['history-master-sample-v1','history-master-pet-trial-v1']){const db=await new Promise(r=>{const q=indexedDB.open(name);q.onsuccess=()=>r(q.result)});out.push(await new Promise(r=>{const tx=db.transaction('synthetic');const q=tx.objectStore('synthetic').get('sentinel');tx.oncomplete=()=>r({version:db.version,stores:[...db.objectStoreNames],value:q.result})}));db.close();}return out;}''')
        before=read();self.seed();self.js("await s.force('shiba',['gift_crown']);await s.openGifts((await s.snapshot()).ids);await s.reset();")
        self.assertEqual(read(),before)
    def test_layout_motion_keyboard_images_and_captures(self):
        from pathlib import Path
        import os
        out=Path(os.environ.get('GIFT_CAPTURES','/tmp/pet-gift-captures'));out.mkdir(parents=True,exist_ok=True)
        self.js('await s.configure(3,10);');self.page.reload()
        self.page.wait_for_function("document.querySelector('#loading').hidden")
        self.page.emulate_media(reduced_motion='reduce')
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(500,700)]:
            self.page.set_viewport_size({'width':w,'height':h})
            self.page.locator('#gift-book').click();self.page.locator('#gift-content .gift-card').first.wait_for()
            self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),w)
            self.page.locator('#gift-close').scroll_into_view_if_needed()
            rect=self.page.locator('#gift-close').bounding_box();self.assertGreaterEqual(rect['height'],44);self.assertLessEqual(rect['y']+rect['height'],h)
            self.page.keyboard.press('Escape');self.page.locator('#gift-dialog').wait_for(state='hidden')
            self.page.screenshot(path=str(out/f'room-{w}x{h}.png'),full_page=True)
        self.page.set_viewport_size({'width':390,'height':844})
        self.page.locator('#gift-dev').evaluate('e=>e.open=true');self.page.screenshot(path=str(out/'development.png'),full_page=True)
        self.page.locator('#gift-tools select[aria-label="指定アイテム"]').select_option('gift_crown')
        self.page.get_by_role('button',name='指定したプレゼントを強制発見').click()
        self.page.locator('.gift-marker').wait_for();self.page.screenshot(path=str(out/'discovery.png'),full_page=True)
        self.page.locator('#gift-inbox').click();self.page.get_by_role('button',name='開ける',exact=True).first.wait_for();self.page.screenshot(path=str(out/'inbox.png'))
        self.page.emulate_media(reduced_motion='no-preference');self.page.get_by_role('button',name='開ける',exact=True).first.click()
        self.page.locator('.gift-shake').wait_for();self.page.screenshot(path=str(out/'opening.png'))
        self.page.locator('#gift-content .gift-card').first.wait_for();self.page.screenshot(path=str(out/'new-ur.png'))
        self.page.locator('#gift-close').click();self.page.locator('#gift-dialog').wait_for(state='hidden')
        self.js("await s.force('shiba',['gift_macaron','gift_macaron','gift_candy']);")
        self.page.locator('#gift-inbox').click();self.page.get_by_role('button',name='まとめて開ける（3個）').click()
        self.page.get_by_role('heading',name='プレゼントを開けたよ！').wait_for()
        self.page.locator('#gift-content .gift-card').first.wait_for();self.page.screenshot(path=str(out/'batch.png'))
        self.page.locator('#gift-close').click();self.page.locator('#gift-dialog').wait_for(state='hidden');self.page.locator('#gift-book').click();self.page.locator('#gift-content .gift-card').first.wait_for();self.page.screenshot(path=str(out/'book.png'))
        self.page.get_by_role('button',name='マカロン',exact=True).click();self.page.screenshot(path=str(out/'detail.png'))
        self.page.locator('#gift-close').click();self.js("await s.collectionFixture(true);")
        self.page.locator('#gift-inbox').click();self.page.get_by_role('button',name='まとめて開ける（25個）').click()
        self.page.get_by_role('heading',name='25種類コンプリート！ おめでとう！').wait_for();self.page.locator('#gift-content .gift-card').first.wait_for();self.page.screenshot(path=str(out/'complete.png'))
    def test_image_failure_retry_text_scale_rotation_and_receipt(self):
        self.seed();self.js("await s.force('shiba',['gift_crown']);")
        self.page.route('**/assets/pet/gifts/*.webp*',lambda route:route.abort())
        self.page.locator('#gift-inbox').click();self.page.get_by_role('button',name='開ける',exact=True).first.wait_for()
        self.page.get_by_role('button',name='開ける',exact=True).click()
        self.page.get_by_role('heading',name='プレゼントを開けたよ！').wait_for()
        self.page.locator('#gift-content .gift-card').first.wait_for()
        self.page.locator('#gift-content .gift-card').get_by_text('画像を読み込めませんでした。',exact=True).wait_for()
        self.assertEqual(self.js('return s.load();')['meta']['counts']['gift_crown']['count'],1)
        self.page.unroute('**/assets/pet/gifts/*.webp*')
        self.page.locator('#gift-content .gift-card').get_by_role('button',name='画像を再読み込み').click()
        self.page.wait_for_function("document.querySelector('#gift-content .gift-card img').naturalWidth===512")
        self.page.evaluate("document.documentElement.style.fontSize='200%'")
        self.page.set_viewport_size({'width':844,'height':390})
        self.page.locator('#gift-close').scroll_into_view_if_needed()
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'),844)
        self.page.reload();self.page.locator('#gift-inbox').click()
        self.page.get_by_role('heading',name='プレゼントを開けたよ！').wait_for()
        self.assertEqual(self.js('return s.load();')['meta']['counts']['gift_crown']['count'],1)
        self.page.keyboard.press('Escape');self.page.locator('#gift-dialog').wait_for(state='hidden')
    def test_care_not_interrupted_by_discovery(self):
        self.seed();self.page.reload();self.page.wait_for_function("document.querySelector('#loading').hidden")
        self.page.locator('#gift-dev').evaluate('e=>e.open=true')
        self.page.locator('#food').click();self.page.locator('#items button').first.click()
        self.page.wait_for_function("document.querySelector('#sprite').dataset.frame?.startsWith('eat_')")
        self.page.get_by_role('button',name='指定したプレゼントを強制発見').click()
        self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.assertTrue(self.page.locator('#sprite').get_attribute('data-frame').startswith('eat_'))
        self.page.locator('.gift-marker').wait_for()
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],1)

    def test_reset_clears_virtual_clock_and_keeps_old_epoch_rejected(self):
        self.seed();self.js("await s.simulate(10080,'inactive');")
        before=self.js('return s.load();')['meta']
        after=self.js('return s.reset();')['meta']
        self.assertEqual(after['offset'],0);self.assertLess(after['high'],before['high']-6*86400000)
        self.assertNotEqual(after['epoch'],before['epoch'])
        self.js("await s.careTransact('adopt-free','shiba');await s.careTransact('stroke');")
        self.assertEqual(self.js('return s.load();')['meta']['care']['pets']['shiba']['points'],5)

    def test_batch_snapshots_at_click_not_at_list_display(self):
        self.seed();self.js("await s.force('shiba',['gift_macaron']);")
        self.page.locator('#gift-inbox').click();self.page.get_by_role('button',name='まとめて開ける（1個）').wait_for()
        self.js("await s.force('shiba',['gift_candy']);")
        self.page.get_by_role('button',name='まとめて開ける（1個）').click()
        self.page.get_by_role('heading',name='プレゼントを開けたよ！').wait_for()
        receipt=self.js('return s.pending();')['rows'][0]
        self.assertEqual(sum(g['count'] for g in receipt['groups']),2)
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],0)
    def test_review_nonowner_care_and_ownership_share_active_lease(self):
        self.seed();self.page.evaluate("window.dispatchEvent(new Event('pagehide'))")
        other=self.context.new_page();other.goto(self.url+'/pet/gift-trial.html');other.evaluate("window.dispatchEvent(new Event('pagehide'))")
        t=self.js('return s.load();')['meta']['high']+100000
        self.js("return s.transaction((m,{save})=>{m.high=arg;m.days={};m.lease=null;m.care.coins=2500;m.care.pets.shiba.points=35;save();});",t)
        lease=self.js("return s.heartbeat(true,arg,'visible-owner',()=>.999999);",t)['meta']['lease']
        r=self.js("return s.careTransact('stroke',undefined,arg,arg,'shiba',()=>0);",t+1000,page=other)
        self.assertEqual(len(r['added']),5);self.assertTrue(all(f['mode']=='active' and f['level']==1 for f in r['added']))
        self.assertEqual(r['record']['pets']['shiba']['points'],40)
        for action,item,delta in [('buy','meal',2000),('adopt','sloth',3000),('select',None,4000)]:
            r=self.js("return s.careTransact(arg.action,arg.item,arg.time,arg.time,arg.action==='select'?'sloth':'shiba',()=>0);",{'action':action,'item':item,'time':t+delta},page=other)
            self.assertEqual(r['meta']['lease'],lease);self.assertEqual(r['meta']['high'],t+delta)
        r=self.js('return s.configure(3,10,arg,()=>0);',t+5000,page=other)
        self.assertEqual(r['meta']['lease'],lease);self.assertEqual(list(r['meta']['days'].values())[-1],{'active':5,'inactive':0})
        self.page.close()  # No unload heartbeat: simulate owner crash after its last observation.
        r=self.js("return s.careTransact('buy','meal',arg,arg,'shiba',()=>0);",t+60000,page=other)
        self.assertEqual(len(r['added']),2);self.assertTrue(all(f['mode']=='inactive' for f in r['added']))
        self.assertEqual(r['meta']['lease'],lease)
        self.assertEqual(self.js("return s.careTransact('load',undefined,arg,arg,undefined,()=>0);",t+60000,page=other)['added'],[])

    def gift_ui_setup(self, five=False):
        self.seed();self.page.reload();self.page.wait_for_function("document.querySelector('#loading').hidden")
        self.page.emulate_media(reduced_motion='reduce')
        self.page.locator('#gift-dev').evaluate('e=>e.open=true')
        self.page.get_by_role('button',name='同じ箱を5個生成（重複確認）' if five else '指定したプレゼントを強制発見').click()
        self.page.locator('#gift-inbox').click()
        self.page.get_by_role('button',name='開ける',exact=True).first.wait_for()

    def arm_open_failure(self, render=False):
        self.page.evaluate('''render=>{
          window.__openWrites=0;window.__metaWrites=0;window.__failOpen=!render;window.__failRender=render;
          const put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(v,...args){
            if(this.name==='meta')window.__metaWrites++;
            if(this.name==='finds'&&v.opened===1){if(window.__failOpen){window.__failOpen=false;throw new DOMException('保存障害テスト','QuotaExceededError')}window.__openWrites++;}
            return put.call(this,v,...args);
          };
          const append=Element.prototype.append;Element.prototype.append=function(...args){
            if(this.id==='gift-content'&&window.__failRender&&args.some(n=>n.className==='gift-grid')){window.__failRender=false;throw new Error('表示障害テスト')}
            return append.apply(this,args);
          };
        }''',render)

    def test_review_dialog_save_retry_survives_heartbeat_and_keeps_batch(self):
        self.gift_ui_setup(five=True)
        self.page.evaluate("()=>{window.__metaWrites=0;const p=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(...a){if(this.name==='meta')window.__metaWrites++;return p.apply(this,a)}}")
        self.page.locator('#gift-dialog-dev').evaluate('e=>e.open=true')
        self.page.locator('#gift-dialog-fail').click()
        self.page.get_by_role('button',name='まとめて開ける（5個）').click()
        self.page.locator('#gift-dialog-error').get_by_text('開封を保存できませんでした。',exact=False).wait_for()
        self.assertTrue(self.page.locator('#gift-dialog').is_visible())
        self.page.locator('#gift-dialog-recover').click()
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],5)
        writes=self.page.evaluate('__metaWrites')
        self.page.wait_for_function('n=>window.__metaWrites>n',arg=writes,timeout=8000)
        self.assertTrue(self.page.locator('#gift-dialog-retry').is_visible())
        self.assertIn('保存できません',self.page.locator('#gift-dialog-error').inner_text())
        self.js("await s.force('shiba',['gift_candy']);")
        self.page.locator('#gift-dialog-retry').click()
        self.page.get_by_role('heading',name='プレゼントを開けたよ！').wait_for()
        self.page.locator('#gift-content .gift-card').first.wait_for()
        self.page.wait_for_function("document.querySelector('#gift-dialog-error').textContent===''")
        self.assertEqual(self.page.locator('#gift-dialog-error').inner_text(),'')
        m=self.js('return s.load();')['meta'];self.assertEqual(m['unopened'],1);self.assertEqual(m['counts']['gift_macaron']['count'],5)
        self.assertNotIn('gift_candy',m['counts']);self.assertEqual(sum(g['count'] for g in self.js('return s.pending();')['rows'][0]['groups']),5)
        self.page.locator('#gift-dialog-fail').click();self.page.locator('#gift-close').click()
        self.page.wait_for_function("document.querySelector('#gift-dialog-error').textContent.includes('保存失敗')")
        self.page.locator('#gift-dialog-recover').click();self.page.locator('#gift-dialog-retry').click()
        self.page.locator('#gift-dialog').wait_for(state='hidden')
        self.assertEqual(self.js('return s.pending();')['rows'],[])

    def test_review_saved_display_failure_retries_receipt_without_opening(self):
        self.gift_ui_setup();self.arm_open_failure(render=True)
        self.page.get_by_role('button',name='開ける',exact=True).click()
        self.page.locator('#gift-dialog-error').get_by_text('開封は保存済みです。',exact=False).wait_for()
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],0)
        receipt=self.js('return s.pending();')['rows'][0]
        self.page.locator('#gift-dialog-retry').click()
        self.page.locator('#gift-content .gift-card').first.wait_for()
        self.assertEqual(self.page.evaluate('__openWrites'),1)
        self.assertEqual(self.js('return s.pending();')['rows'][0]['id'],receipt['id'])
        self.page.locator('#gift-close').click();self.page.locator('#gift-dialog').wait_for(state='hidden')
        self.assertEqual(self.js('return s.pending();')['rows'],[])

    def test_review_unshown_receipt_not_acknowledged_on_close(self):
        self.gift_ui_setup();self.arm_open_failure(render=True)
        self.page.get_by_role('button',name='開ける',exact=True).click()
        self.page.locator('#gift-dialog-error').get_by_text('開封は保存済みです。',exact=False).wait_for()
        receipt=self.js('return s.pending();')['rows'][0]
        self.page.locator('#gift-close').click();self.page.locator('#gift-dialog').wait_for(state='hidden')
        self.assertEqual(self.js('return s.pending();')['rows'][0]['id'],receipt['id'])
        self.page.locator('#gift-inbox').click();self.page.locator('#gift-content .gift-card').first.wait_for()
        self.assertEqual(self.page.evaluate('__openWrites'),1)
        self.page.locator('#gift-close').click();self.page.locator('#gift-dialog').wait_for(state='hidden')
        self.assertEqual(self.js('return s.pending();')['rows'],[])
    def animation_ui_setup(self):
        self.seed();self.page.reload();self.page.wait_for_function("document.querySelector('#loading').hidden")
        self.page.emulate_media(reduced_motion='reduce');self.page.locator('#gift-dev').evaluate('e=>e.open=true')
        self.page.evaluate('''()=>{window.__markerPeak=0;window.__markerAdded=0;new MutationObserver(records=>{
          for(const r of records)for(const n of r.addedNodes)if(n.classList?.contains('gift-marker'))window.__markerAdded++;
          window.__markerPeak=Math.max(window.__markerPeak,document.querySelectorAll('.gift-marker[data-pet-id="shiba"]').length);
        }).observe(document.querySelector('#room'),{childList:true});}''')
    def force_five_ui(self):
        self.page.get_by_role('button',name='同じ箱を5個生成（重複確認）').click()
        self.page.locator('.gift-marker').wait_for()

    def test_review_multiple_discoveries_serial_and_visibility_cleanup(self):
        self.animation_ui_setup();self.force_five_ui()
        self.page.wait_for_function('window.__markerAdded===5')
        self.page.wait_for_function("document.querySelectorAll('.gift-marker').length===0")
        self.assertEqual(self.page.evaluate('__markerPeak'),1)
        self.force_five_ui()
        self.page.evaluate("window.__hiddenReview=true;Object.defineProperty(document,'hidden',{configurable:true,get:()=>window.__hiddenReview});document.dispatchEvent(new Event('visibilitychange'))")
        self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.page.evaluate("window.__hiddenReview=false;document.dispatchEvent(new Event('visibilitychange'));window.dispatchEvent(new Event('pageshow'))")
        self.page.wait_for_timeout(1500)
        self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.force_five_ui();self.page.evaluate("window.dispatchEvent(new Event('pagehide'))")
        self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.page.evaluate("window.dispatchEvent(new Event('pageshow'))");self.page.wait_for_timeout(1500)
        self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],15)

    def test_review_queue_discarded_on_removal_and_cross_tab_reset(self):
        self.animation_ui_setup();self.force_five_ui()
        self.page.get_by_label('所有ペット数').select_option('0');self.page.get_by_role('button',name='所有数・レベルを設定').click()
        self.page.wait_for_function("document.querySelectorAll('.gift-marker').length===0")
        self.page.wait_for_timeout(1000);self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.page.get_by_label('所有ペット数').select_option('1');self.page.get_by_role('button',name='所有数・レベルを設定').click()
        self.page.wait_for_function("document.querySelector('#loading').hidden && !document.querySelector('#stroke').disabled")
        self.force_five_ui()
        self.page.once('dialog',lambda d:d.accept());self.page.get_by_role('button',name='プレゼント試作データを初期化').click()
        self.page.wait_for_function("document.querySelector('#gift-inbox-count').textContent==='0'")
        self.page.wait_for_timeout(1000);self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.page.get_by_role('button',name='所有数・レベルを設定').click()
        self.page.wait_for_function("document.querySelector('#loading').hidden && !document.querySelector('#stroke').disabled")
        self.force_five_ui()
        other=self.context.new_page();other.goto(self.url+'/pet/gift-trial.html');other.locator('#gift-dev').evaluate('e=>e.open=true')
        other.once('dialog',lambda d:d.accept());other.get_by_role('button',name='プレゼント試作データを初期化').click()
        self.page.wait_for_function("document.querySelectorAll('.gift-marker').length===0")
        self.page.wait_for_timeout(1500);self.assertEqual(self.page.locator('.gift-marker').count(),0)
        other.wait_for_function("document.querySelector('#gift-inbox-count').textContent==='0'")
        self.assertEqual(self.js('return s.load();',page=other)['meta']['unopened'],0)

    def test_review_offline_notice_acknowledgement_keeps_saved_gifts(self):
        self.seed();self.page.reload();self.page.locator('#gift-dev').evaluate('e=>e.open=true')
        self.page.evaluate('Math.random=()=>0')
        self.page.get_by_label('経過分',exact=True).fill('1440');self.page.get_by_label('時間判定モード').select_option('inactive')
        self.page.get_by_role('button',name='指定した分だけ時間を進める').click()
        self.page.wait_for_function("document.querySelector('#gift-notice').textContent.includes('お留守番中')")
        self.page.evaluate('Math.random=()=>.999999')
        before=self.js('return s.load();')['meta']['unopened'];self.assertEqual(before,4)
        self.page.locator('#gift-inbox').click();self.page.get_by_role('heading',name='未開封のプレゼント').wait_for()
        self.assertEqual(self.page.locator('#gift-notice').inner_text(),'')
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],before)
        self.page.locator('#gift-close').click();self.page.reload()
        self.page.wait_for_function("document.querySelector('#save-status').textContent.includes('保存されます')")
        self.assertNotIn('お留守番中',self.page.locator('#gift-notice').inner_text())
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],before)
    def test_review_queue_waits_for_play_and_stroke(self):
        self.animation_ui_setup()
        self.page.locator('#toy').click();self.page.locator('#items button').first.click()
        self.page.wait_for_function("document.querySelector('#sprite').dataset.frame==='happy'")
        started=self.page.evaluate('performance.now()')
        self.page.get_by_role('button',name='指定したプレゼントを強制発見').click()
        self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.page.locator('.gift-marker').wait_for()
        self.assertGreater(self.page.evaluate('performance.now()')-started,2000)
        self.page.wait_for_function("document.querySelectorAll('.gift-marker').length===0")
        self.page.locator('#stroke').click()
        self.page.wait_for_function("document.querySelector('#sprite').dataset.frame?.startsWith('pet_')")
        self.page.get_by_role('button',name='指定したプレゼントを強制発見').click()
        self.assertEqual(self.page.locator('.gift-marker').count(),0)
        self.page.locator('.gift-marker').wait_for()
        self.assertEqual(self.js('return s.load();')['meta']['unopened'],2)

    def test_review_close_during_animation_preserves_unseen_receipt(self):
        self.gift_ui_setup();self.page.emulate_media(reduced_motion='no-preference')
        self.page.get_by_role('button',name='開ける',exact=True).click()
        self.page.locator('.gift-shake').wait_for()
        self.page.locator('#gift-close').click();self.page.locator('#gift-dialog').wait_for(state='hidden')
        receipt=self.js('return s.pending();')['rows'][0]
        self.assertEqual(self.js('return s.load();')['meta']['counts']['gift_macaron']['count'],1)
        self.page.locator('#gift-inbox').click();self.page.locator('#gift-content .gift-card').first.wait_for()
        self.assertEqual(self.js('return s.pending();')['rows'][0]['id'],receipt['id'])
        self.page.locator('#gift-close').click();self.page.locator('#gift-dialog').wait_for(state='hidden')
        self.assertEqual(self.js('return s.pending();')['rows'],[])
