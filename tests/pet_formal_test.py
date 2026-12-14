"""Formal integration uses isolated synthetic browser databases only."""
import unittest
import functools
import http.server
import os
import shutil
import threading
from playwright.sync_api import sync_playwright, expect
import plush_test as base

class FormalPetTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = getattr(cls, 'root', base.ROOT)
        cls.server=http.server.ThreadingHTTPServer(('127.0.0.1',0),functools.partial(base.QuietHandler,directory=str(root)))
        cls.thread=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.thread.start()
        cls.playwright=sync_playwright().start()
        kind=os.environ.get('PET_BROWSER','chromium')
        executable=os.environ.get('HISTORY_MASTER_BROWSER') or shutil.which('chromium')
        cls.browser=getattr(cls.playwright,kind).launch(**({'executable_path':executable} if kind=='chromium' and executable else {}))
        cls.url=f'http://127.0.0.1:{cls.server.server_port}/index.html'

    tearDownClass = classmethod(base.PlushTest.tearDownClass.__func__)
    ready = base.PlushTest.ready
    def setUp(self):
        self.context=self.browser.new_context(viewport={'width':1180,'height':820},has_touch=True)
        self.context.add_init_script("window.openedDatabaseNames=[];const open=indexedDB.open.bind(indexedDB);indexedDB.open=(...args)=>{openedDatabaseNames.push(args[0]);return open(...args)}")
        self.page=self.context.new_page();self.page.set_default_timeout(7000)
        self.errors=[];self.page.on('pageerror',lambda e:self.errors.append(str(e)))
        self.dialog_handler=lambda d:d.accept();self.page.on('dialog',self.dialog_handler)
        self.page.goto(self.url);self.ready()

    tearDown = base.PlushTest.tearDown

    def install(self):
        self.page.evaluate(base.FIXTURE_HELPERS)
        self.page.evaluate("async()=>{await plushInstall(plushFixture([]));window.petSession={profile:'student',epoch:null};window.petOp=async(action,id=null,target=null,transactionId=crypto.randomUUID(),s=petSession)=>{const r=await runnerTransaction(['petStates','petTransactions','coinEvents','reviewEvents','coinSpends','arcadePlays','runnerPlays','petGiftStates'],(tx,d)=>{const r=petContract.apply(tx,d,s,{action,id,target,transactionId},availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,s.profile));const m=d.petGiftStates.find(m=>m.profile===s.profile);if(!m||m.epoch!==r.record.epoch)tx.objectStore('petGiftStates').put(giftContract.initial(s.profile,r.record.epoch,Date.now()));return r;});s.epoch=r.record.epoch;return r;};await petOp('load');}")

    def test_formal_loading_overlay_first_sleep_and_zero_owned(self):
        self.install()
        self.page.click('#open-pet')
        f=self.page.frame_locator('#pet iframe')
        f.locator('[data-adopt="shiba"]').wait_for()
        self.assertTrue(f.locator('#loading').is_hidden())
        self.page.click('#pet-home')
        self.page.evaluate("petOp('adopt-free','shiba')")
        pending=[]
        phase={'sleep':False,'all':False}
        self.page.route('**/assets/pet/shiba/**',lambda r:r.continue_() if phase['all'] or phase['sleep'] and '/sleep.webp' in r.request.url else pending.append(r))
        self.page.click('#open-pet')
        f.locator('#loading').wait_for(state='visible')
        phase['sleep']=True
        for r in pending[:]:
            if '/sleep.webp' in r.request.url:r.continue_();pending.remove(r)
        f.locator('.pet:not([hidden])').wait_for()
        self.assertTrue(f.locator('#loading').is_hidden())
        self.assertTrue(f.locator('#stroke').is_disabled())
        phase['all']=True
        for r in pending[:]:r.continue_();pending.remove(r)
        f.locator('#stroke').wait_for()
        self.page.frames[1].wait_for_function("!document.querySelector('#stroke').disabled")
        self.assertTrue(f.locator('#loading').is_hidden())

    def test_atomic_prices_idempotence_profiles_and_all_items(self):
        self.install()
        self.assertEqual(self.page.evaluate("async()=>{await petOp('adopt-free','sloth',null,'first');return (await petOp('adopt-free','sloth',null,'first')).replayed}"), True)
        self.assertTrue(self.page.evaluate("async()=>{try{await petOp('adopt-free','bear',null,'first');return false}catch{return true}}"))
        # Synthetic learning rewards, valid backup data; add enough review events.
        self.page.evaluate("async()=>{await runnerTransaction(['reviewEvents'],(tx,d)=>{for(let i=0;i<1000;i++)tx.objectStore('reviewEvents').put({key:'review:student:'+crypto.randomUUID(),profile:'student',questionId:'TEST-PLUSH-001',difficulty:'basic',amount:2,at:'2020-01-01T00:00:00.000Z'});});}")
        result=self.page.evaluate("""async()=>{
          const before=await snapshotAllStores(), balance=d=>availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'student');
          await petOp('adopt','bear');
          for(const id of ['meal','snack','feast','ball','plush'])await petOp('buy',id,'sloth');
          const test={profile:'test',epoch:null};await petOp('load',null,null,null,test);
          for(const [i,id] of ['shiba','sloth','bear'].entries())await petOp(i?'adopt':'adopt-free',id,null,crypto.randomUUID(),test);
          for(const id of ['meal','snack','feast','ball','plush'])await petOp('buy',id,'shiba',crypto.randomUUID(),test);
          const after=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:11,data:after});
          return {cost:balance(before)-balance(after),test:after.coinSpends.filter(s=>s.game==='pet'&&s.profile==='test').map(s=>s.amount),tx:after.petTransactions.length};
        }""")
        self.assertEqual(result['cost'],1230)
        self.assertEqual(result['test'],[0]*8)
        self.assertEqual(result['tx'],15)

    def test_concurrency_rollback_and_stale_epoch(self):
        self.install()
        r=self.page.evaluate("""async()=>{
          const rs=await Promise.all([petOp('adopt-free','shiba'),petOp('adopt-free','bear')]);
          const before=await snapshotAllStores();
          const original=IDBObjectStore.prototype.add;IDBObjectStore.prototype.add=function(v){if(this.name==='coinSpends')throw new Error('injected');return original.call(this,v)};
          let failed=false;try{await petOp('buy','meal',Object.keys(before.petStates[0].pets)[0]);}catch{failed=true}finally{IDBObjectStore.prototype.add=original}
          const after=await snapshotAllStores();
          await performReset({student:true});let stale=false;try{await petOp('adopt-free','sloth')}catch{stale=true}
          const cleared=await snapshotAllStores();
          return {successes:rs.filter(r=>!r.error).length,unchanged:JSON.stringify(before)===JSON.stringify(after),failed,stale,owned:cleared.petStates.find(s=>s.profile==='student').pets};
        }""")
        self.assertEqual(r,dict(successes=1,unchanged=True,failed=True,stale=True,owned={}))

    def test_backup_validation_and_old_compatibility(self):
        self.install()
        r=self.page.evaluate("""async()=>{
          await petOp('adopt-free','shiba');const data=await snapshotAllStores();
          const good=()=>validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:11,data:structuredClone(data)});
          good();let rejected=0;
          for(const edit of [d=>d.petStates[0].schemaVersion=2,d=>d.petStates[0].pets.shiba.points=901,d=>d.petTransactions[0].amount=1000,d=>d.coinSpends.pop(),d=>d.petTransactions.push(d.petTransactions[0]),d=>d.petStates[0].selectedPetId='bear']) {
            const d=structuredClone(data);edit(d);try{validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:11,data:d})}catch{rejected++}
          }
          let mixed=false;try{validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:10,data})}catch{mixed=true}
          const legacy=structuredClone(data);legacy.coinSpends=[];legacy.petTransactions=[];const old=validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:10,data:legacy});
          const epoch=petSession.epoch;await replaceAllStores(good());let stale=false;try{await petOp('stroke',null,'shiba')}catch{stale=true}
          return {rejected,mixed,empty:old.petStates.length,stale};
        }""")
        self.assertEqual(r,dict(rejected=6,mixed=True,empty=0,stale=True))

    def test_formal_ui_trial_isolation_navigation_and_development_guards(self):
        self.page.click('#open-pet')
        f=self.page.frame_locator('#pet iframe')
        f.locator('[data-adopt="shiba"]').wait_for()
        f.locator('[data-adopt="shiba"]').click()
        self.page.frames[1].wait_for_function("!document.querySelector('#pet').disabled")
        self.page.wait_for_function("async()=> (await readAll('petTransactions')).length===1")
        f.locator('#pet-name').filter(has_text='しば犬').wait_for()
        self.assertTrue(f.locator('#panel').is_hidden())
        self.assertTrue(self.page.evaluate("!openedDatabaseNames.includes('history-master-pet-trial-v1') && !document.querySelector('#pet iframe').contentWindow.openedDatabaseNames.includes('history-master-pet-trial-v1')"))
        before=self.page.evaluate('snapshotAllStores()')
        frame=self.page.frames[1]
        frame.evaluate("()=>{document.getElementById('grant-coins').dispatchEvent(new Event('click'));document.getElementById('care-reset').dispatchEvent(new Event('click'));document.getElementById('mode').value='sleep';document.getElementById('mode').dispatchEvent(new Event('change'));}")
        self.assertEqual(self.page.evaluate('snapshotAllStores()'),before)
        self.page.click('#pet-home');self.page.go_back();f.locator('#pet-name').filter(has_text='しば犬').wait_for()
        self.page.reload();self.page.wait_for_function('appReady');f.locator('#pet-name').filter(has_text='しば犬').wait_for()
        for width,height in [(390,844),(844,390),(820,1180),(1180,820),(500,700),(320,900)]:
            self.page.set_viewport_size(dict(width=width,height=height))
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
            self.page.frames[1].wait_for_function('Math.abs(document.documentElement.scrollHeight-innerHeight)<2')
        self.page.frames[1].evaluate("document.documentElement.style.fontSize='200%'")
        self.page.frames[1].wait_for_function('Math.abs(document.documentElement.scrollHeight-innerHeight)<2')
        self.page.evaluate('window.scrollTo(0,350)')
        position=self.page.evaluate('scrollY')
        self.page.evaluate("formalPet.frame.contentWindow.dispatchEvent(new Event('formal-layout'))")
        self.assertEqual(self.page.evaluate('scrollY'),position)
        self.page.click('#pet-home')
        self.page.goto(self.url.replace('index.html','pet/formal.html'))
        self.page.wait_for_function("document.getElementById('save-status').textContent.includes('保存できません')")
        self.assertTrue(self.page.locator('[data-adopt="shiba"]').is_disabled())

    def test_upgrade_preserves_seventeen_stores_and_v1_to_v10(self):
        import subprocess
        self.install()
        self.page.evaluate('db.close()')
        self.page.evaluate("()=>new Promise(ok=>{const r=indexedDB.deleteDatabase(DB_NAME);r.onsuccess=ok})")
        old=subprocess.check_output(['git','show','a043e617:index.html'],cwd=base.ROOT,text=True)
        self.page.route(self.url,lambda r:r.fulfill(body=old,content_type='text/html'))
        self.page.reload();self.page.wait_for_function('appReady');self.page.evaluate(base.FIXTURE_HELPERS)
        self.page.evaluate("async()=>plushInstall(plushFixture(['shiba']))")
        before=self.page.evaluate('snapshotAllStores()')
        self.assertEqual(len(before),17)
        self.page.unroute(self.url);self.page.reload();self.page.wait_for_function('appReady')
        after=self.page.evaluate('snapshotAllStores()')
        self.assertEqual({k:after[k] for k in before},before)
        self.assertEqual(after['petStates'],[])
        self.assertEqual(after['petTransactions'],[])
        versions=self.page.evaluate("""data=>{
          const ok=[];for(let v=1;v<=10;v++) {
            const d=structuredClone(data);if(v<6){d.coinClaims=[];d.coinEvents=[];d.reviewEvents=[];d.coinSpends=[];d.arcadePlays=[];d.arcadePrizes=[];d.arcadeBoards=[];}
            const result=validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:v,data:d});
            ok.push(result.petStates.length===0&&result.petTransactions.length===0);
          }return ok;
        }""",before)
        self.assertEqual(versions,[True]*10)

    def test_balance_boundary_other_game_competition_and_two_tabs(self):
        self.install()
        self.page.evaluate("petOp('adopt-free','shiba')")
        other=self.context.new_page();other.goto(self.url);other.wait_for_function('appReady')
        other.evaluate("async()=>{window.s={profile:'student',epoch:(await readAll('petStates')).find(s=>s.profile==='student').epoch};window.buy=()=>runnerTransaction(['petStates','petTransactions','coinEvents','reviewEvents','coinSpends','arcadePlays','runnerPlays'],(tx,d)=>petContract.apply(tx,d,s,{action:'adopt',id:'bear',transactionId:crypto.randomUUID()},availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'student')))}")
        self.assertTrue(other.evaluate("async()=>!!(await buy()).error"))
        r=self.page.evaluate("""async()=>{
          await runnerTransaction(['reviewEvents'],(tx,d)=>{for(let i=0;i<100;i++)tx.objectStore('reviewEvents').put({key:'review:student:'+crypto.randomUUID(),profile:'student',questionId:'TEST-PLUSH-001',difficulty:'basic',amount:2,at:'2020-01-01T00:00:00.000Z'})});
          const results=await Promise.allSettled([petOp('adopt','bear'),purchaseRunnerPlay({profile:'student',stageId:'S01',characterId:'shiba'})]);
          const d=await snapshotAllStores();return {balance:availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'student'),results:results.map(r=>r.status)};
        }""")
        self.assertGreaterEqual(r['balance'],0)
        self.assertTrue(other.evaluate("async()=>!!(await buy()).error"))
        self.page.evaluate('performReset({test:true})')
        self.assertGreaterEqual(self.page.evaluate("async()=>Object.keys((await readAll('petStates')).find(s=>s.profile==='student').pets).length"),1)
        self.page.evaluate('performReset({},true)')
        self.assertEqual(self.page.evaluate("async()=>(await readAll('petTransactions')).length"),0)
        other.close()

    def test_each_first_species_boundary_max_and_strokes(self):
        self.install()
        r=self.page.evaluate("""async()=>{
          const results=[];
          for(const id of ['shiba','sloth','bear']) {
            await performReset({student:true});petSession={profile:'student',epoch:null};await petOp('load');
            const a=await petOp('adopt-free',id);const duplicate=await petOp('adopt-free',id);
            results.push(!a.error&&!!duplicate.error);
          }
          const pet='bear';const a=await petOp('stroke',null,pet), b=await petOp('stroke',null,pet);
          await runnerTransaction(['petStates'],(tx,d)=>{const s=d.petStates[0];s.pets.bear={...s.pets.bear,points:900,fullness:100,mood:100,updatedAt:Date.now()+100000};tx.objectStore('petStates').put(s)});
          const before=await snapshotAllStores(),max=await petOp('buy','meal',pet),after=await snapshotAllStores();
          return {results,points:a.state.points,strokes:b.state.strokes,max:!!max.error,noSpend:before.coinSpends.length===after.coinSpends.length};
        }""")
        self.assertEqual(r,dict(results=[True]*3,points=5,strokes=1,max=True,noSpend=True))

    def test_owned_restore_async_failure_keeps_state_transactions_spends(self):
        self.install()
        r=self.page.evaluate("""async()=>{
          await petOp('adopt-free','sloth');const before=await snapshotAllStores();
          const invalid=structuredClone(before);invalid.answers.push({id:{}});
          let failed=false;try{await replaceAllStores(invalid)}catch{failed=true}
          const after=await snapshotAllStores();
          const valid=validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:11,data:before});
          await replaceAllStores(valid);const restored=await snapshotAllStores();
          const giftConsistency=restored.petGiftStates.every(g=>g.epoch===restored.petStates.find(p=>p.profile===g.profile).epoch&&g.unopened===0);
          const changedEpoch=restored.petStates[0].epoch!==before.petStates[0].epoch;
          restored.petStates[0].epoch=before.petStates[0].epoch;
          return {failed,unchanged:JSON.stringify(before)===JSON.stringify(after),changedEpoch,roundtrip:Object.keys(before).filter(k=>!k.startsWith('petGift')&&k!=='petStates').every(k=>JSON.stringify(before[k])===JSON.stringify(restored[k]))&&JSON.stringify(before.petStates)===JSON.stringify(restored.petStates)&&giftConsistency};
        }""")
        self.assertEqual(r,dict(failed=True,unchanged=True,changedEpoch=True,roundtrip=True))

    def ui_start(self, who='student', balance=3000):
        self.page.evaluate("""async amount=>{
          const d=plushFixture([]);d.coinEvents=[];d.coinClaims=[];d.reviewEvents=[];
          for(let i=0;i<amount/2;i++)d.reviewEvents.push({key:'review:student:'+crypto.randomUUID(),profile:'student',questionId:'TEST-PLUSH-001',difficulty:'basic',amount:2,at:'2020-01-01T00:00:00.000Z'});
          await plushInstall(d);
        }""",balance)
        self.page.evaluate('who=>navigateHome(who)',who)
        self.page.locator('#open-pet').click()
        self.ui=self.page.frame_locator('#pet iframe')
        self.ui.locator('[data-adopt="shiba"]').click()
        self.page.wait_for_function("async()=>(await readAll('petTransactions')).length===1")
        self.ui.locator('#food').wait_for(state='visible')

    def test_formal_dialog_fits_parent_visible_viewport(self):
        # Also exercise paid food/toy animations with reduced motion enabled.
        self.page.emulate_media(reduced_motion='reduce')
        self.ui_start('test',0)
        self.ui.locator('[data-adopt="sloth"]').click()
        self.page.wait_for_function("async()=>(await readAll('petTransactions')).length===2")
        for width,height in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(500,700)]:
            for kind in ['food','toy']:
                for offset in [0,60]:
                    with self.subTest(width=width,height=height,kind=kind,offset=offset):
                        self.page.set_viewport_size(dict(width=width,height=height))
                        opener=self.ui.locator('#'+kind)
                        opener.scroll_into_view_if_needed()
                        box=opener.bounding_box()
                        self.page.evaluate('y=>window.scrollBy(0,y-innerHeight/2)',box['y']+offset)
                        position=self.page.evaluate('scrollY')
                        phases={'before':position}
                        opener.tap()
                        try:
                            self.page.wait_for_function("""()=>{
                              const f=document.querySelector('#pet iframe'),r=f.contentDocument.querySelector('#shop').getBoundingClientRect();
                              return r.height>0&&f.getBoundingClientRect().top+r.top>=document.querySelector('main > header').getBoundingClientRect().bottom&&f.getBoundingClientRect().top+r.bottom<=innerHeight+1;
                            }""")
                            phases['open']=self.page.evaluate('scrollY')
                            self.assertAlmostEqual(phases['open'],position,delta=1,msg=str(phases))
                            frame=self.page.frames[1]
                            self.assertEqual(frame.evaluate("document.documentElement.hasAttribute('data-formal-landscape')"),width>height)
                            self.ui.locator('#shop-target').select_option('shiba')
                            self.assertEqual(self.ui.locator('#shop-target').input_value(),'shiba')
                            first=self.ui.locator('#items button').first
                            self.assertGreaterEqual(first.bounding_box()['height'],44)
                            # Use an actual wheel gesture over the dialog; narrow landscape must scroll.
                            sizes=self.ui.locator('#shop').evaluate('(s)=>[s.scrollHeight,s.clientHeight]')
                            if sizes[0]>sizes[1]+1:
                                rect=self.ui.locator('#shop').bounding_box()
                                self.page.mouse.move(rect['x']+rect['width']/2,rect['y']+rect['height']/2)
                                self.page.mouse.wheel(0,600)
                                frame.wait_for_function("(()=>{const s=document.querySelector('#shop');return Math.abs(s.scrollHeight-s.clientHeight-s.scrollTop)<2})()")
                            cancel=self.ui.locator('#shop-cancel')
                            cancel_box=cancel.bounding_box()
                            self.assertGreaterEqual(cancel_box['height'],44)
                            self.assertGreaterEqual(cancel_box['y'],0)
                            self.assertLessEqual(cancel_box['y']+cancel_box['height'],height+1)
                            phases['scrolled']=self.page.evaluate('scrollY')
                            if offset==0:
                                cancel.tap()
                            else:
                                # Tap the lowest product after a real wheel gesture. Do not
                                # use scrollIntoView, which can itself scroll iframe ancestors.
                                product=self.ui.locator('#items button').last
                                expect(product).to_be_enabled()
                                rect=product.bounding_box()
                                self.assertGreaterEqual(rect['y'],0)
                                self.assertLessEqual(rect['y']+rect['height'],cancel_box['y']+1)
                                self.page.touchscreen.tap(rect['x']+rect['width']/2,rect['y']+rect['height']/2)
                                phases['purchase']=self.page.evaluate('scrollY')
                                frame.wait_for_function("!document.querySelector('#shop').open")
                                frame.wait_for_function("['eat','play'].includes(document.querySelector('#room').dataset.state)")
                                frame.wait_for_function("!['eat','play'].includes(document.querySelector('#room').dataset.state)")
                            frame.wait_for_function('kind=>document.activeElement.id===kind',arg=kind)
                            phases['returned']=self.page.evaluate('scrollY')
                            self.assertAlmostEqual(phases['returned'],position,delta=1,msg=str(phases))
                        finally:
                            self.page.frames[1].evaluate("document.querySelector('#shop').close()")

    def ledger(self):
        return self.page.evaluate("""async()=>{
          const d=await snapshotAllStores();return {states:d.petStates,transactions:d.petTransactions,
            spends:d.coinSpends,balance:availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,profile)};
        }""")

    def ui_buy(self, item, kind, target, cost, points):
        # Removing an adoption card can leave WebKit's emulated mouse over a
        # resident after parent reflow. Park it outside before taking the ledger.
        self.page.mouse.move(0,0)
        self.page.frames[1].evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        self.page.frames[1].wait_for_function("!document.querySelector('#pet-list').disabled")
        self.ui.locator('#'+kind).tap()
        self.ui.locator('#shop-target').select_option(target)
        # Measure the purchase itself after dialog/target setup has locked room input.
        before=self.ledger()
        button=self.ui.locator(f'button[data-item="{item}"]')
        self.assertEqual(button.locator('..').locator('p').first.inner_text(),f'{cost}枚')
        button.tap()
        self.page.wait_for_function('()=>document.querySelector("#pet iframe").contentDocument.querySelector("#shop").open===false')
        self.page.frames[1].wait_for_function("kind=>document.querySelector('#room').dataset.state===kind",arg='eat' if kind=='food' else 'play')
        self.assertEqual(self.page.frames[1].evaluate('document.activeElement.id'),kind)
        after=self.ledger()
        transaction=next(t for t in after['transactions'] if t['id'] not in {t['id'] for t in before['transactions']})
        self.assertEqual((transaction['amount'],transaction['petId'],transaction['itemId']),(cost,target,item))
        self.assertEqual(after['balance'],before['balance']-cost)
        self.assertEqual(len(after['transactions']),len(before['transactions'])+1)
        self.assertEqual(len(after['spends']),len(before['spends'])+1)
        spend=next(s for s in after['spends'] if s['id']==transaction['id'])
        self.assertEqual(spend,{key:transaction[key] for key in ('id','profile','game','at','amount')})
        old=next(s for s in before['states'] if s['profile']==transaction['profile'])['pets'][target]
        new=next(s for s in after['states'] if s['profile']==transaction['profile'])['pets'][target]
        self.assertEqual(new['points'],old['points']+points)
        effects={'meal':(30,0),'snack':(20,15),'feast':(60,10),'ball':(0,25),'plush':(0,50)}[item]
        self.assertAlmostEqual(new['fullness'],min(100,old['fullness']+effects[0]),delta=.02)
        self.assertAlmostEqual(new['mood'],min(100,old['mood']+effects[1]),delta=.02)
        prop=self.ui.locator('.item-prop[data-item="'+item+'"]')
        self.assertTrue(prop.is_visible())
        self.page.frames[1].wait_for_function("!['eat','play'].includes(document.querySelector('#room').dataset.state)")
        # The native dialog must return keyboard focus to its opener.
        self.assertEqual(self.page.frames[1].evaluate('document.activeElement.id'),kind)

    def assert_ui_home_reload(self, balance):
        before=self.ledger()
        self.page.locator('#pet-home').click()
        self.page.locator('#home-coin-amount').filter(has_text=f'{balance:,}枚').wait_for()
        self.assertEqual(self.page.locator('#home-coin-amount').inner_text(),f'{balance:,}枚')
        self.page.locator('#open-pet').click()
        self.page.reload();self.page.wait_for_function('appReady')
        self.ui.locator('#food').wait_for(state='visible')
        self.page.frames[1].wait_for_function("!document.querySelector('#pet').disabled")
        after=self.ledger()
        self.assertEqual(after['balance'],balance)
        self.assertEqual(after['transactions'],before['transactions'])
        self.assertEqual(after['spends'],before['spends'])
        for old in before['states']:
            new=next(s for s in after['states'] if s['profile']==old['profile'])
            self.assertEqual(new['epoch'],old['epoch'])
            self.assertEqual(new['selectedPetId'],old['selectedPetId'])
            for id,p in old['pets'].items():
                for k in ['points','strokes','lastStrokeAt']:
                    self.assertEqual(new['pets'][id][k],p[k])
                for k in ['fullness','mood']:
                    self.assertAlmostEqual(new['pets'][id][k],p[k],delta=.02)

    def test_student_real_ui_paid_adoption_all_items_cancel_and_reload(self):
        self.ui_start('student',1230)
        before=self.ledger()
        # Cancel both an adoption confirmation and a product dialog.
        self.page.remove_listener('dialog',self.dialog_handler)
        self.page.once('dialog',lambda d:d.dismiss())
        self.ui.locator('[data-adopt="sloth"]').click()
        self.ui.locator('#food').click();self.ui.locator('#shop-cancel').click()
        self.assertEqual(self.ledger(),before)
        self.page.on('dialog',self.dialog_handler)
        self.ui.locator('[data-adopt="sloth"]').click()
        self.page.wait_for_function("async()=>(await readAll('petTransactions')).length===2")
        self.assertEqual(self.ledger()['balance'],230)
        for item,kind,target,cost,points in [
            ('meal','food','shiba',30,3), ('snack','food','sloth',40,5),
            ('feast','food','shiba',60,8), ('ball','toy','sloth',40,5),
            ('plush','toy','shiba',60,8),
        ]:
            self.ui_buy(item,kind,target,cost,points)
        self.assert_ui_home_reload(0)

    def test_test_real_ui_zero_balance_all_items_and_price_match(self):
        self.ui_start('test',0)
        student_before=self.page.evaluate("async()=>(await snapshotAllStores()).petStates.filter(s=>s.profile==='student')")
        for pet in ['sloth','bear']:
            self.assertIn('0枚',self.ui.locator(f'[data-adopt="{pet}"]').inner_text())
            self.ui.locator(f'[data-adopt="{pet}"]').click()
            self.page.wait_for_function('n=>document.querySelector("#pet iframe").contentDocument.querySelectorAll("#adoptions button").length===n',arg=1 if pet=='sloth' else 0)
        for item,kind,points in [('meal','food',3),('snack','food',5),('feast','food',8),('ball','toy',5),('plush','toy',8)]:
            self.ui_buy(item,kind,'shiba',0,points)
        d=self.ledger()
        self.assertEqual(len(d['transactions']),8)
        self.assertTrue(all(t['amount']==0 for t in d['transactions']))
        self.assertEqual(len(d['spends']),8)
        self.assertTrue(all(t['amount']==0 and t['profile']=='test' for t in d['spends']))
        self.assertEqual(self.page.evaluate("async()=>(await snapshotAllStores()).petStates.filter(s=>s.profile==='student')"),student_before)
        self.assert_ui_home_reload(0)

    def test_ui_insufficient_and_max_with_sufficient_balance(self):
        self.ui_start('student',28)
        before=self.ledger()
        self.assertTrue(self.ui.locator('[data-adopt="sloth"]').is_disabled())
        self.assertIn('あと972枚',self.ui.locator('#adoption-reason-sloth').inner_text())
        self.ui.locator('#food').click()
        button=self.ui.locator('[data-item="meal"]')
        self.assertTrue(button.is_disabled())
        self.assertIn('足りません',button.locator('..').locator('.item-reason').inner_text())
        self.ui.locator('#shop-cancel').click()
        self.assertEqual(self.ledger(),before)
        # Enough real coins; exact MAX values are kept by a fixed test clock.
        self.page.evaluate("""async()=>{
          await runnerTransaction(['petStates','reviewEvents'],(tx,d)=>{
            const state=d.petStates[0];state.pets.shiba={...state.pets.shiba,points:900,fullness:100,mood:100,updatedAt:Date.now()+60000};tx.objectStore('petStates').put(state);
            for(let i=0;i<986;i++)tx.objectStore('reviewEvents').put({key:'review:student:'+crypto.randomUUID(),profile:'student',questionId:'TEST-PLUSH-001',difficulty:'basic',amount:2,at:'2020-01-01T00:00:00.000Z'});
          });
        }""")
        self.page.evaluate("()=>formalPet.frame.contentWindow.dispatchEvent(new Event('formal-resume'))")
        expect(self.ui.locator('#coins')).to_have_text('2,000枚')
        before=self.ledger()
        for kind in ['food','toy']:
            self.ui.locator('#'+kind).click()
            for button in self.ui.locator('#items button').all():
                self.assertTrue(button.is_disabled())
                self.assertIn('すべてMAX',button.locator('..').locator('.item-reason').inner_text())
            self.ui.locator('#shop-cancel').click()
        self.assertEqual(self.ledger(),before)

    def control_shop_jumps(self):
        # Only in this isolated context: retain the real model, dialog, bridge and
        # IndexedDB transaction, with explicit control of the animation frames.
        def instrument(route):
            response = route.fetch()
            source = response.text().replace(
                'function schedule() {', 'function schedule() { if (window.manualPetFrames) return;')
            route.fulfill(response=response, body=source + """
              window.shopTest = {
                pause() {
                  window.manualPetFrames = true;
                  if (raf !== null) cancelAnimationFrame(raf);
                  raf = null; last = 0;
                  for (const {model} of residents.values()) {
                    model.random = () => .5;
                    model.resume(); model.scheduleJump();
                  }
                  renderCare(); render();
                },
                jump(id, phase) {
                  const m = residents.get(id).model;
                  m.enter('jump');
                  m.elapsed = ({ready: 0, air: m.settings.jumpReady, land: m.settings.jumpReady + m.settings.jumpAir})[phase];
                  renderCare(); render();
                  return m.frame();
                },
                step(seconds) {
                  window.manualPetFrames = true;
                  if (raf !== null) cancelAnimationFrame(raf);
                  raf = null;
                  for (let left = seconds; left > 0; left -= .05) tick((last ?? 0) + Math.min(.05, left) * 1000);
                },
                overdue() { for (const {model} of residents.values()) model.jumpAt = model.clock; },
                models() { return [...residents.values()].map(({model:m}) => [m.state, m.clock, m.jumpAt]); },
                layout() {
                  const dialog = $('shop'), items = $('items');
                  return [items.getBoundingClientRect().height,
                    ...[...items.querySelectorAll('button')].map(b => b.getBoundingClientRect().top),
                    dialog.getBoundingClientRect().height, dialog.scrollTop, parent.scrollY];
                }
              };
            """)
        self.context.route('**/pet/pet.js?*', instrument)

    def shop_frame(self):
        self.ui.locator('#food').wait_for()
        frame = self.page.frames[1]
        frame.wait_for_function("""window.shopTest && [...document.querySelectorAll('button.pet:not([hidden])')]
            .every(p => !p.disabled) && !document.querySelector('#food').disabled""")
        return frame

    def test_shop_initial_target_and_focus_for_each_ownership_count(self):
        self.control_shop_jumps()
        for who in ['student', 'test']:
            with self.subTest(profile=who):
                self.ui_start(who)
                for count, target in enumerate(['shiba', 'sloth', 'bear'], 1):
                    if count > 1:
                        self.ui.locator(f'[data-adopt="{target}"]').click()
                    expect(self.ui.locator('#pet-list option')).to_have_count(count)
                    frame = self.shop_frame()
                    other = 'shiba' if count > 1 else target
                    # Explicitly select a different resident than the latest adoption.
                    if count > 1:
                        self.ui.locator('#pet-list').select_option(other)
                    frame.wait_for_function("!document.querySelector('#food').disabled")
                    for kind in ['food', 'toy']:
                        self.ui.locator('#'+kind).tap()
                        self.assertEqual(frame.evaluate('document.activeElement.id'), 'shop-title')
                        self.assertEqual(self.ui.locator('#shop-target').input_value(), other)
                        self.assertEqual(self.ui.locator('#shop-target-label').is_visible(), count > 1)
                        if count > 1:
                            self.ui.locator('#shop-target').select_option(target)
                            self.assertIn({'sloth': 'なまけもの', 'bear': 'くま'}[target],
                                          self.ui.locator('#shop-title').inner_text())
                        scroll = self.page.evaluate('scrollY')
                        self.ui.locator('#shop-cancel').click()
                        self.assertEqual(frame.evaluate('document.activeElement.id'), kind)
                        self.assertAlmostEqual(self.page.evaluate('scrollY'), scroll, delta=1)
                self.page.locator('#pet-home').click()

    def test_shop_jump_phases_hold_layout_and_commit_once(self):
        self.page.set_viewport_size({'width': 390, 'height': 844})
        self.control_shop_jumps()
        self.ui_start()
        self.ui.locator('[data-adopt="sloth"]').click()
        self.ui.locator('[data-adopt="bear"]').click()
        frame = self.shop_frame()
        frame.evaluate('shopTest.pause()')
        for phase, kind, item, target, price, points in [
            ('ready', 'food', 'meal', 'shiba', 30, 3),
            ('air', 'toy', 'ball', 'sloth', 40, 5),
            ('land', 'food', 'snack', 'bear', 40, 5),
        ]:
            with self.subTest(phase=phase):
                frame.evaluate('shopTest.pause()')
                if phase != 'air':
                    self.ui.locator('#pet-list').select_option(target)
                    frame.wait_for_function("!document.querySelector('#food').disabled")
                    self.assertEqual(frame.evaluate('([id, phase]) => shopTest.jump(id, phase)', [target, phase]),
                                     'jump_'+phase)
                select = self.ui.locator('#shop-target')
                if phase == 'air':
                    # Switch to a pet already in the air while the modal is open.
                    self.assertEqual(frame.evaluate('shopTest.jump("sloth", "air")'), 'jump_air')
                self.ui.locator('#'+kind).tap()
                if phase == 'air':
                    select.select_option(target)
                expect(self.ui.locator(f'[data-item="{item}"]')).to_be_enabled()
                frame.evaluate('shopTest.step(1.3)')
                resting = frame.evaluate('shopTest.layout()')
                frame.evaluate('({target, phase}) => shopTest.jump(target, phase)', dict(target=target, phase=phase))
                jumping = frame.evaluate('shopTest.layout()')
                button = self.ui.locator(f'[data-item="{item}"]')
                expect(button).to_be_enabled()
                before = self.ledger()
                # Same-turn clicks cover rapid repeats as well as a different product.
                button.evaluate("""b => {
                  b.click(); b.click();
                  for (const product of document.querySelectorAll('#items button')) product.click();
                  const select = document.querySelector('#shop-target');
                  select.value = select.value === 'bear' ? 'shiba' : 'bear';
                  select.dispatchEvent(new Event('change'));
                }""")
                expect(button).to_be_disabled()
                expect(select).to_be_disabled()
                self.assertEqual(select.input_value(), target)
                self.assertEqual(before, self.ledger())
                reserved = frame.evaluate('shopTest.layout()')
                for geometry in [jumping, reserved]:
                    for prior, current in zip(resting, geometry, strict=True):
                        self.assertAlmostEqual(prior, current, delta=1)
                self.assertEqual(self.ui.locator('.item-reason').all_text_contents(),
                                 [''] * self.ui.locator('.item-reason').count())
                self.assertEqual(self.ui.locator('#shop-message').inner_text(), '')
                frame.evaluate('shopTest.step(1.3)')
                frame.wait_for_function("!document.querySelector('#shop').open")
                after = self.ledger()
                self.assertEqual(len(after['transactions']), len(before['transactions']) + 1)
                self.assertEqual(len(after['spends']), len(before['spends']) + 1)
                purchase = next(t for t in after['transactions'] if t['id'] not in {b['id'] for b in before['transactions']})
                self.assertEqual((purchase['petId'], purchase['itemId'], purchase['amount']), (target, item, price))
                self.assertEqual(after['balance'], before['balance'] - price)
                old = next(s for s in before['states'] if s['profile'] == 'student')
                new = next(s for s in after['states'] if s['profile'] == 'student')
                self.assertEqual(new['pets'][target]['points'], old['pets'][target]['points'] + points)
                self.assertEqual(new['selectedPetId'], target)
                self.assertEqual(frame.evaluate('document.activeElement.id'), kind)
                frame.evaluate('shopTest.step(3.1)')

        self.ui.locator('#toy').tap()
        frame.evaluate('shopTest.overdue(); shopTest.step(.2)')
        self.assertTrue(all(state != 'jump' for state, _, _ in frame.evaluate('shopTest.models()')))
        self.ui.locator('#shop-cancel').click()
        frame.evaluate('shopTest.step(.05)')
        self.assertTrue(all(deadline > clock for _, clock, deadline in frame.evaluate('shopTest.models()')))

    def test_shop_reservation_close_hidden_save_failure_and_departure(self):
        self.control_shop_jumps()
        self.ui_start('test', 0)
        frame = self.shop_frame()
        frame.evaluate('shopTest.pause()')
        before = self.ledger()
        self.ui.locator('#food').click()
        frame.evaluate("""() => {
          const item = document.querySelector('[data-item="meal"]');
          shopTest.jump('shiba', 'ready'); item.click();
          document.querySelector('#shop-cancel').click();
          document.querySelector('#food').click();
          document.querySelector('[data-item="meal"]').click();
        }""")
        # The queued close event belongs to the cancelled dialog, not its successor.
        frame.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        expect(self.ui.locator('[data-item="meal"]')).to_be_disabled()
        frame.evaluate("""() => {
          Object.defineProperty(document, 'hidden', {configurable:true, value:true});
          document.dispatchEvent(new Event('visibilitychange'));
          delete document.hidden;
          document.dispatchEvent(new Event('visibilitychange'));
        }""")
        expect(self.ui.locator('[data-item="meal"]')).to_be_enabled()
        frame.evaluate('shopTest.step(1.3)')
        resumed = self.ledger()
        for key in ['transactions', 'spends', 'balance']:
            self.assertEqual(before[key], resumed[key])
        self.assertEqual(resumed['states'][0]['pets']['shiba']['points'], 0)

        self.page.evaluate("""() => {
          window.shopTestAdd = IDBObjectStore.prototype.add;
          IDBObjectStore.prototype.add = function(value) {
            if(this.name === 'coinSpends') throw new Error('synthetic transaction failure');
            return shopTestAdd.call(this, value);
          };
        }""")
        frame.evaluate("""() => {
          shopTest.jump('shiba', 'air');
          document.querySelector('[data-item="meal"]').click();
          shopTest.step(1.3);
        }""")
        expect(self.ui.locator('#shop-message')).to_contain_text('保存できませんでした')
        expect(self.ui.locator('#shop-save-retry')).to_be_visible()
        self.assertEqual(resumed, self.ledger())
        self.page.evaluate('() => { IDBObjectStore.prototype.add = shopTestAdd; }')
        self.ui.locator('#shop-save-retry').click()
        expect(self.ui.locator('[data-item="meal"]')).to_be_enabled()

        frame.evaluate("shopTest.jump('shiba', 'land'); document.querySelector('[data-item=meal]').click()")
        self.page.locator('#pet-home').click()
        self.page.locator('#open-pet').click()
        frame = self.shop_frame()
        after_departure = self.ledger()
        for key in ['transactions', 'spends', 'balance']:
            self.assertEqual(before[key], after_departure[key])
        self.ui.locator('#food').click()
        frame.evaluate("""() => {
          shopTest.jump('shiba', 'air');
          document.querySelector('[data-item="meal"]').click();
          shopTest.step(1.3);
        }""")
        frame.wait_for_function("!document.querySelector('#shop').open")
        self.page.locator('#pet-home').click()
        self.page.locator('#open-pet').click()
        frame = self.shop_frame()
        after = self.ledger()
        self.assertEqual(len(after['transactions']), len(before['transactions']) + 1)
        self.assertEqual(len(after['spends']), len(before['spends']) + 1)
        self.assertEqual(after['balance'], before['balance'])

        # The maintenance operation rejects an open shop. Closing it allows the
        # normal reset to replace the iframe and epoch without reviving a request.
        self.ui.locator('#food').click()
        frame.evaluate("shopTest.pause(); shopTest.jump('shiba', 'ready'); document.querySelector('[data-item=meal]').click()")
        self.page.evaluate("resetTestGame('pet')")
        expect(self.page.locator('#test-pet-status')).to_contain_text('終了してから')
        self.ui.locator('#shop-cancel').click()
        self.page.locator('#pet-home').click()
        self.page.locator('#open-pet').click()
        self.shop_frame()
        self.page.wait_for_function('petPending===0')
        self.page.evaluate("document.querySelector('#test-pet-reset').click()")
        expect(self.page.locator('#test-pet-status')).to_contain_text('初期化しました')
        self.ui.locator('[data-adopt="shiba"]').click()
        new_frame = self.shop_frame()
        new_frame.evaluate('shopTest.step(1.3)')
        reset = self.ledger()
        self.assertEqual([t['action'] for t in reset['transactions']], ['adopt-free'])
        self.assertNotEqual(next(s['epoch'] for s in reset['states'] if s['profile'] == 'test'),
                            next(s['epoch'] for s in after['states'] if s['profile'] == 'test'))

    def test_shop_landing_checks_changes_from_another_tab(self):
        self.control_shop_jumps()
        self.ui_start('student', 200)
        frame = self.shop_frame()
        frame.evaluate('shopTest.pause()')
        self.ui.locator('#food').click()
        button = self.ui.locator('[data-item="meal"]')
        frame.evaluate("shopTest.jump('shiba', 'air')")
        button.evaluate('b => b.click()')
        before = self.ledger()
        expect(button).to_be_disabled()

        tab = self.context.new_page()
        try:
            tab.goto(self.url)
            tab.wait_for_function('appReady')
            # Use a synthetic independent DB connection while the original tab
            # receives no focus/resume event or local balance refresh.
            tab.evaluate("""() => runnerTransaction(['reviewEvents'], tx => tx.objectStore('reviewEvents').clear())""")
            frame.evaluate('shopTest.step(1.3)')
            expect(self.ui.locator('#shop-message')).to_contain_text('コインが足りません')
            after = self.ledger()
            self.assertEqual(after['balance'], 0)
            self.assertEqual(after['transactions'], before['transactions'])
            self.assertEqual(after['spends'], before['spends'])
            self.assertFalse(self.ui.locator('.item-prop[data-item]').count())
        finally:
            tab.close()

    def verify_competition(self, game, balance):
        self.install()
        # A clean, valid ledger at the exact shared-balance boundary.
        self.page.evaluate("""async amount=>{
          await runnerTransaction(['coinEvents','coinClaims','reviewEvents'],(tx,d)=>{
            for(const name of ['coinEvents','coinClaims','reviewEvents'])tx.objectStore(name).clear();
            for(let i=0;i<amount/2;i++)tx.objectStore('reviewEvents').put({key:'review:student:'+crypto.randomUUID(),profile:'student',questionId:'TEST-PLUSH-001',difficulty:'basic',amount:2,at:'2020-01-01T00:00:00.000Z'});
          });await petOp('adopt-free','shiba');
          window.originLedger=await snapshotAllStores();
          window.rewind=async()=>{await replaceAllStores(originLedger);petSession={profile:'student',epoch:null};await petOp('load')};
          window.attempt=async(kind)=>{
            try {
              if(kind==='pet') {const r=await petOp('adopt','sloth',null,'race-pet');return {ok:!r.error,error:r.error||null,id:'race-pet',cost:1000};}
              if(kind==='runner'){const r=await purchaseRunnerPlay({profile:'student',stageId:'S01',characterId:'shiba',id:'race-runner'});return {ok:true,id:r.id,cost:30};}
              if(kind==='crane'){const r=await purchaseCranePlay({...newArcadePlay('student'),id:'race-crane'});return {ok:true,id:r.id,cost:100};}
              const r=await petPeer.concurrentPet();return {ok:!r.error,error:r.error||null,id:'race-peer',cost:1000};
            } catch(e){return {ok:false,error:e.message};}
          };
        }""",balance)
        peer=None
        if game=='peer':
            with self.page.expect_popup() as popup:
                self.page.evaluate("window.petPeer=window.open(location.href,'pet-review-peer')")
            peer=popup.value;peer.wait_for_function('appReady')
            peer.evaluate("""()=>{
              window.concurrentPet=async()=>{
                const s={profile:'student',epoch:(await readAll('petStates')).find(s=>s.profile==='student').epoch};
                return runnerTransaction(['petStates','petTransactions','coinEvents','reviewEvents','coinSpends','arcadePlays','runnerPlays'],(tx,d)=>petContract.apply(tx,d,s,{action:'adopt',id:'bear',transactionId:'race-peer'},availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'student')));
              };
            }""")
        try:
            # Prove that each competing purchase succeeds alone from identical funds.
            for candidate in ['pet',game]:
                solo=self.page.evaluate('kind=>attempt(kind)',candidate)
                self.assertTrue(solo['ok'],solo)
                self.page.evaluate('rewind()')
            # Both creation orders exercise the winner and loser without assuming scheduling.
            for order in [['pet',game],[game,'pet']]:
                r=self.page.evaluate("""async order=>{
                  const results=await Promise.all(order.map(kind=>attempt(kind)));
                  const d=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:11,data:d});
                  return {results,balance:availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'student'),
                    pets:Object.keys(d.petStates.find(s=>s.profile==='student').pets),transactions:d.petTransactions,
                    spends:d.coinSpends,runner:d.runnerPlays,crane:d.arcadePlays};
                }""",order)
                winners=[x for x in r['results'] if x['ok']];losers=[x for x in r['results'] if not x['ok']]
                self.assertEqual((len(winners),len(losers)),(1,1),r)
                self.assertRegex(losers[0]['error'],'足り|不足')
                winner=winners[0];self.assertEqual(r['balance'],balance-winner['cost'])
                self.assertEqual(len(r['spends']),2)
                self.assertEqual({s['id'] for s in r['spends']},{t['id'] for t in r['transactions']}|{p['id'] for p in r['runner']}|{p['id'] for p in r['crane']})
                paid=next(s for s in r['spends'] if s['id']==winner['id'])
                self.assertEqual((paid['amount'],paid['profile']),(winner['cost'],'student'))
                if winner['id'] in ('race-pet','race-peer'):
                    target='sloth' if winner['id']=='race-pet' else 'bear'
                    self.assertEqual(set(r['pets']),{'shiba',target})
                    self.assertEqual(len(r['transactions']),2)
                    t=next(t for t in r['transactions'] if t['id']==winner['id'])
                    self.assertEqual((t['petId'],t['action'],t['amount']),(target,'adopt',1000))
                    self.assertEqual((len(r['runner']),len(r['crane'])),(0,0))
                else:
                    self.assertEqual(r['pets'],['shiba'])
                    self.assertEqual(len(r['transactions']),1)
                    self.assertEqual((len(r['runner']),len(r['crane'])),(1,0) if game=='runner' else (0,1))
                self.page.evaluate('rewind()')
        finally:
            if peer:peer.close()

    def test_competing_pet_and_runner_exact_records(self):
        self.verify_competition('runner',1020)

    def test_competing_pet_and_crane_exact_records(self):
        self.verify_competition('crane',1080)

    def test_competing_pet_tabs_exact_records(self):
        self.verify_competition('peer',1500)

    def test_phase6_layout_copy_and_home_cards(self):
        self.page.emulate_media(reduced_motion='reduce')
        cards=self.page.locator('.arcade-home-grid > .arcade-home-panel')
        self.assertEqual(cards.count(),3)
        for card in cards.all():
            for selector in ['.panel-head','.section-kicker','.arcade-home-cost','.arcade-home-body','.arcade-home-preview','.arcade-home-copy','.arcade-entry']:
                self.assertEqual(card.locator(selector).count(),1)
            self.assertEqual(card.locator('.section-kicker').inner_text(),'ARCADE')
        self.ui_start('student',2000)
        frame=self.page.frames[1]
        frame.wait_for_function("!document.querySelector('#pet').disabled")
        self.assertTrue(self.page.locator('#pet-host-status').is_hidden())
        for w,h in [(390,844),(844,390),(820,1180),(1180,820),(320,900),(500,700)]:
            for scale in ['100%','200%']:
                self.page.set_viewport_size(dict(width=w,height=h))
                frame.evaluate('(s)=>document.documentElement.style.fontSize=s',scale)
                frame.wait_for_function("document.documentElement.hasAttribute('data-formal-landscape')===(parent.innerWidth>parent.innerHeight)&&Math.abs(parseFloat(document.documentElement.style.getPropertyValue('--formal-vh'))-(parent.visualViewport?.height||parent.innerHeight))<1")
                frame.wait_for_function('Math.abs(document.documentElement.scrollHeight-innerHeight)<2')
                self.assertTrue(frame.evaluate("document.documentElement.scrollWidth<=innerWidth+1"))
                self.assertEqual(frame.evaluate("Array.from(document.querySelector('.care-layout').children).filter(e=>e.matches('#room,.actions,#care-status')).map(e=>e.id||e.className)"),['room','actions','care-status'])
                bounds=frame.evaluate("['#room','.actions','#care-status','#adoptions'].map(s=>{let r=document.querySelector(s).getBoundingClientRect();return {top:r.top,bottom:r.bottom}})")
                self.assertLessEqual(bounds[1]['bottom'],bounds[2]['top']+1)
                self.assertLessEqual(bounds[2]['bottom'],bounds[3]['top']+1)
                if w<h or w<760:self.assertLessEqual(bounds[0]['bottom'],bounds[1]['top']+1)
        text=frame.locator('body').inner_text()
        for phrase in ['ペットと、ひとやすみ。','コイン・この端末に保存','いっしょに、のんびりしよう。','育成データは','ペットをタップ']:
            self.assertNotIn(phrase,text)
        self.assertEqual(frame.locator('#save-status').text_content(),'')
        self.assertTrue(frame.locator('#save-status').is_hidden())

    def test_phase6_temporary_lock_color_guard_and_storage_error(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.ui_start('student',1600)
        frame=self.page.frames[1]
        frame.wait_for_function("!document.querySelector('#pet').disabled")
        b=frame.locator('[data-adopt="sloth"]')
        color=lambda:b.evaluate('e=>{let s=getComputedStyle(e);return [s.backgroundColor,s.color,s.opacity]}')
        # Clear the previous adoption button's emulated mouse hover before comparison.
        self.page.mouse.move(0,0)
        frame.wait_for_function("!document.querySelector('[data-adopt=sloth]').matches(':hover')")
        normal=color();before=self.ledger()
        b.evaluate('e=>window.__adoptionButton=e')
        frame.locator('#pet').hover(force=True);self.page.mouse.down()
        try:
            frame.wait_for_function("document.querySelector('[data-adopt=sloth]').disabled")
            self.assertEqual(color(),normal)
            for key in ['Enter','Space']:b.dispatch_event('keydown',dict(key=key))
            b.evaluate("e=>{for(let i=0;i<5;i++){e.click();e.dispatchEvent(new MouseEvent('click',{bubbles:true}))}}")
            self.assertEqual(self.ledger()['transactions'],before['transactions'])
        finally:self.page.mouse.up()
        frame.wait_for_function("!document.querySelector('[data-adopt=sloth]').disabled")
        self.assertEqual(color(),normal)
        self.assertTrue(b.evaluate('e=>e===__adoptionButton'))
        b.click()
        self.page.wait_for_function("async()=>(await readAll('petTransactions')).some(t=>t.action==='adopt')")
        frame.wait_for_function("!document.querySelector('#pet').disabled")
        self.assertIn('お迎えしました',frame.locator('#adoption-message').inner_text())
        self.assertIn('あと400枚',frame.locator('#adoption-reason-bear').inner_text())
        self.assertTrue(frame.locator('[data-adopt="bear"]').is_disabled())
        self.page.evaluate("()=>{window.__put=IDBObjectStore.prototype.put;IDBObjectStore.prototype.put=function(){throw Error('test disk full')}}")
        frame.evaluate("()=>window.dispatchEvent(new Event('formal-resume'))")
        frame.locator('#save-status').filter(has_text='保存できません').wait_for()
        self.assertTrue(frame.locator('#save-status').is_visible())
        self.assertTrue(frame.locator('#save-retry').is_visible())
        self.assertTrue(frame.locator('[data-adopt="bear"]').is_disabled())
        self.assertEqual(frame.locator('[data-adopt="bear"]').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(119, 119, 119)')
        self.page.evaluate('()=>{IDBObjectStore.prototype.put=__put}')
        frame.locator('#save-retry').click()
        frame.wait_for_function("!document.querySelector('#pet').disabled")
        self.assertTrue(frame.locator('#save-status').is_hidden())

    def test_phase6_selection_save_keeps_color_and_refuses_adoption(self):
        # Hold the actual selection save at the async boundary; production guards run unchanged.
        source=(base.ROOT/'pet/pet.js').read_text().replace(
            'const result = await transact(action, id,',
            "if (action === 'select') await new Promise(r=>window.__releaseSelection=r);\n    const result = await transact(action, id,")
        self.page.route('**/pet/pet.js?*',lambda r:r.fulfill(body=source,content_type='text/javascript'))
        self.page.emulate_media(reduced_motion='reduce');self.ui_start('student',3000)
        frame=self.page.frames[1]
        self.ui.locator('[data-adopt="sloth"]').click()
        frame.wait_for_function("!document.querySelector('#pet-list').disabled")
        b=frame.locator('[data-adopt="bear"]')
        css=lambda:b.evaluate('e=>{let s=getComputedStyle(e);return [s.backgroundColor,s.color,s.opacity]}')
        normal=css();before=self.ledger()
        self.ui.locator('#pet-list').select_option('shiba')
        frame.wait_for_function('!!window.__releaseSelection')
        self.assertTrue(b.is_disabled());self.assertEqual(css(),normal)
        for key in ['Enter','Space']:b.dispatch_event('keydown',dict(key=key))
        b.evaluate("e=>{e.click();e.dispatchEvent(new MouseEvent('click',{bubbles:true}))}")
        self.assertEqual(self.ledger()['transactions'],before['transactions'])
        frame.evaluate('__releaseSelection()')
        frame.wait_for_function("!document.querySelector('#pet-list').disabled")
        self.assertEqual(css(),normal)
        self.assertNotIn('bear',self.ledger()['states'][0]['pets'])
