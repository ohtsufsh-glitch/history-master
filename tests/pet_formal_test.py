"""Formal integration uses isolated synthetic browser databases only."""
import unittest
import plush_test as base

class FormalPetTest(unittest.TestCase):
    setUpClass = classmethod(base.PlushTest.setUpClass.__func__)
    tearDownClass = classmethod(base.PlushTest.tearDownClass.__func__)
    ready = base.PlushTest.ready
    setUp = base.PlushTest.setUp
    tearDown = base.PlushTest.tearDown

    def install(self):
        self.page.evaluate(base.FIXTURE_HELPERS)
        self.page.evaluate("async()=>{await plushInstall(plushFixture([]));window.petSession={profile:'student',epoch:null};window.petOp=async(action,id=null,target=null,transactionId=crypto.randomUUID(),s=petSession)=>{const r=await runnerTransaction(['petStates','petTransactions','coinEvents','reviewEvents','coinSpends','arcadePlays','runnerPlays'],(tx,d)=>petContract.apply(tx,d,s,{action,id,target,transactionId},availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,s.profile)));s.epoch=r.record.epoch;return r;};await petOp('load');}")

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
        self.assertEqual(result['cost'],1480)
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
        f.locator('#save-status').filter(has_text='このブラウザ').wait_for()
        self.page.wait_for_function("async()=> (await readAll('petTransactions')).length===1")
        f.locator('#pet-name').filter(has_text='しば犬').wait_for()
        self.assertTrue(f.locator('#panel').is_hidden())
        self.assertTrue(self.page.evaluate("async()=>!(await indexedDB.databases()).some(d=>d.name==='history-master-pet-trial-v1')"))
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
          const changedEpoch=restored.petStates[0].epoch!==before.petStates[0].epoch;
          restored.petStates[0].epoch=before.petStates[0].epoch;
          return {failed,unchanged:JSON.stringify(before)===JSON.stringify(after),changedEpoch,roundtrip:JSON.stringify(before)===JSON.stringify(restored)};
        }""")
        self.assertEqual(r,dict(failed=True,unchanged=True,changedEpoch=True,roundtrip=True))
