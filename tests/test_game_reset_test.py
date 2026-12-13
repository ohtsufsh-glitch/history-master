"""Issue #199: formal entry points, synthetic records, no personal data."""
import os
from pathlib import Path
import unittest
import pet_formal_test as pet
import plush_test as plush

class GameResetTest(unittest.TestCase):
    setUpClass = classmethod(pet.FormalPetTest.setUpClass.__func__)
    tearDownClass = classmethod(pet.FormalPetTest.tearDownClass.__func__)
    setUp = pet.FormalPetTest.setUp
    tearDown = pet.FormalPetTest.tearDown
    ready = pet.FormalPetTest.ready

    def install(self):
        self.page.evaluate(plush.FIXTURE_HELPERS)
        self.page.evaluate("""async()=>{
          const d=plushFixture(['shiba','secret_yuniko']);
          const student=plushFixture(['bear'],'student');
          for(const n of ['arcadePlays','arcadePrizes','coinSpends'])d[n].push(...student[n]);
          const at='2020-01-01T00:00:00.000Z';
          for(const profile of ['student','test']) {
            const id='runner-'+profile;
            d.runnerPlays.push({id,profile,game:'runner',schemaVersion:1,stageId:'S01',characterId:'shiba',stageVersion:1,startedAt:at,updatedAt:at,status:'finished',score:50,result:{reason:'clear',at,livesRemaining:1}});
            d.coinSpends.push({id,profile,game:'runner',amount:profile==='test'?0:30,at});
          }
          await plushInstall(d);
          for(const who of ['student','test']) {
            await navigate('pet',who);
            const frame=document.querySelector('#pet iframe');
            const bridge=connectFormalPet(frame.contentWindow);
            await bridge.transact('load');
            await bridge.transact('adopt-free','shiba',null,null,null,crypto.randomUUID());
          }
          await navigateHome('test');
          await runnerTransaction(['petStates','petGiftStates','petGiftDiscoveries'],(tx,d)=>{
            for(const p of d.petStates) {
              const now=Date.now(),m=giftContract.initial(p.profile,p.epoch,now);
              m.unopened=2;m.seen=['gift_macaron'];m.days[Math.floor((now+32400000)/86400000)]={active:2,inactive:0};
              for(let i=0;i<2;i++)tx.objectStore('petGiftDiscoveries').add({id:crypto.randomUUID(),profile:p.profile,giftId:'gift_macaron',petId:'shiba',level:1,at:now,mode:'active',opened:0});
              tx.objectStore('petGiftStates').put(m);
            }
          });
          for(const p of await readAll('petStates')) {
            const session={profile:p.profile,epoch:p.epoch,owner:crypto.randomUUID()};
            const snapshot=await giftContract.operate(db,session,()=>true,'snapshot',null,true);
            await giftContract.operate(db,session,()=>true,'open',snapshot.ids.slice(0,1),true);
          }
        }""")

    def snapshot(self):
        return self.page.evaluate('snapshotAllStores()')

    def reset(self, game):
        self.page.click('#test-'+game+'-reset')
        self.page.wait_for_function('!resetting')
        return self.page.locator('#test-'+game+'-status').inner_text()

    def test_target_only_backup_and_replay(self):
        for game in ['pet','arcade','runner']:
            with self.subTest(game=game):
                self.install()
                self.page.evaluate('(g)=>navigate(g)',game)
                before=self.snapshot()
                balances=self.page.evaluate("async()=>{const d=await snapshotAllStores();return ['student','test'].map(p=>availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,p))}")
                self.assertIn('初期化しました',self.reset(game))
                after=self.snapshot()
                targeted={'pet':['petStates','petTransactions','petGiftStates','petGiftDiscoveries','petGiftResults'], 'arcade':['arcadePlays','arcadePrizes','arcadeBoards'], 'runner':['runnerPlays']}[game]
                for store in before:
                    if store in targeted or store=='coinSpends':
                        self.assertEqual([x for x in before[store] if x.get('profile')=='student'],[x for x in after[store] if x.get('profile')=='student'],store)
                    else:self.assertEqual(before[store],after[store],store)
                self.assertEqual(balances,self.page.evaluate("async()=>{const d=await snapshotAllStores();return ['student','test'].map(p=>availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,p))}"))
                self.assertTrue(self.page.evaluate("async()=>{const data=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data});await replaceAllStores(data);return true;}"))
                self.assertEqual(self.page.evaluate('profile'),'test')
                self.assertTrue(self.page.locator('#'+game).is_visible())
                if game=='pet':self.assertEqual(after['petStates'][1 if after['petStates'][0]['profile']=='student' else 0]['pets'],{})
                if game=='runner':self.assertEqual([x for x in after['runnerPlays'] if x['profile']=='test'],[])
                if game=='arcade':self.assertFalse(self.page.evaluate("async()=>(await runnerLobbyData('test')).secret"))
                self.page.evaluate("async()=>{await purchaseRunnerPlay({profile:'test',stageId:'S01',characterId:'shiba'});}")

    def test_cancel_normal_mode_nonzero_and_rollback(self):
        self.install();self.page.evaluate("navigate('arcade','test')")
        before=self.snapshot()
        self.page.remove_listener('dialog',self.dialog_handler)
        self.page.once('dialog',lambda d:d.dismiss())
        self.reset('arcade');self.assertEqual(before,self.snapshot())
        self.page.on('dialog',self.dialog_handler)
        self.page.evaluate("navigate('arcade','student')")
        self.page.evaluate("resetTestGame('arcade')")
        self.assertEqual(before,self.snapshot())
        self.page.evaluate("navigate('arcade','test')")
        self.page.evaluate("runnerTransaction(['coinSpends'],(tx,d)=>{const s=d.coinSpends.find(s=>s.profile==='test'&&s.game==='crane');tx.objectStore('coinSpends').put({...s,amount:100});})")
        charged=self.snapshot();self.assertIn('非0',self.reset('arcade'));self.assertEqual(charged,self.snapshot())
        self.install();self.page.evaluate("navigate('arcade','test')")
        self.page.evaluate("runnerTransaction(['coinSpends'],(tx,d)=>{const s=d.coinSpends.find(s=>s.profile==='test'&&s.game==='crane');tx.objectStore('coinSpends').put({...s,at:'2021-01-01T00:00:00.000Z'});})")
        mismatch=self.snapshot();self.assertIn('日時',self.reset('arcade'));self.assertEqual(mismatch,self.snapshot())
        self.install();self.page.evaluate("navigate('pet','test')")
        self.page.evaluate("closeFormalPet()")
        before=self.snapshot()
        self.page.evaluate("window.realInitial=giftContract;window.originalContract=petContract;petContract={...petContract,emptyState(){throw new Error('synthetic write failure')}}")
        self.assertIn('初期化していません',self.reset('pet'));self.assertEqual(before,self.snapshot())
        self.page.evaluate('petContract=originalContract')

    def test_other_tab_refusal_and_stale_save(self):
        self.install();self.page.evaluate("navigate('runner','test')")
        other=self.context.new_page();other.goto(self.url);other.wait_for_function('appReady')
        before=self.snapshot();self.assertIn('別タブ',self.reset('runner'));self.assertEqual(before,self.snapshot())
        other.close();self.assertIn('初期化しました',self.reset('runner'))
        self.assertTrue(self.page.evaluate("async()=>{try{await saveRunnerState('test','runner-test','2020-01-01T00:00:00.000Z',{});return false}catch(e){return true}}"))

    def test_yuniko_and_stale_pet_crane(self):
        self.install()
        self.page.evaluate("async()=>{await navigate('arcade');await purchaseRunnerPlay({profile:'test',stageId:'S01',characterId:'secret_yuniko'});}")
        before=self.snapshot();self.assertIn('ゆにこ',self.reset('arcade'));self.assertEqual(before,self.snapshot())
        self.page.evaluate("navigate('runner')")
        self.assertIn('初期化しました',self.reset('runner'))
        self.page.evaluate("navigate('arcade')")
        self.assertIn('初期化しました',self.reset('arcade'))
        self.page.evaluate("async()=>{const p=newArcadePlay('test');window.oldPlay=await purchaseCranePlay(p);await renderArcade();}")
        self.assertIn('初期化しました',self.reset('arcade'))
        self.assertTrue(self.page.evaluate("async()=>{try{await commitCraneOutcome(oldPlay,chooseCraneOutcome(oldPlay));return false}catch{return true}}"))
        self.page.evaluate("async()=>{await navigate('pet');window.oldPet=structuredClone((await readAll('petStates')).find(p=>p.profile==='test'));closeFormalPet();}")
        self.assertIn('初期化しました',self.reset('pet'))
        self.assertTrue(self.page.evaluate("async()=>{try{await runnerTransaction(['petStates','petTransactions','coinSpends','arcadePlays','runnerPlays'],(tx,d)=>petContract.apply(tx,d,{profile:'test',epoch:oldPet.epoch},{action:'adopt-free',id:'bear',transactionId:crypto.randomUUID()},0));return false}catch{return true}}"))

    def test_navigation_double_click_and_refresh_failure(self):
        self.install();self.page.evaluate("navigate('runner')")
        before=self.snapshot()
        self.page.evaluate("""async()=>{
          window.originalExclusive=exclusiveGameReset;
          exclusiveGameReset=async fn=>{await navigateHome();return originalExclusive(fn)};
          await Promise.all([resetTestGame('runner'),resetTestGame('runner')]);
          exclusiveGameReset=originalExclusive;
        }""")
        self.assertEqual(before,self.snapshot())
        self.page.evaluate("async()=>{await navigate('runner');window.originalLobby=renderRunnerLobby;renderRunnerLobby=async()=>{throw new Error('synthetic refresh failure')};await resetTestGame('runner');renderRunnerLobby=originalLobby;}")
        self.assertIn('初期化は完了',self.page.locator('#test-runner-status').inner_text())
        self.assertEqual([r for r in self.snapshot()['runnerPlays'] if r['profile']=='test'],[])

    def test_ui_comparison(self):
        self.install()
        out=Path(os.environ.get('RESET_CAPTURES','/tmp/game-reset-captures'))/os.environ.get('PET_BROWSER','chromium');out.mkdir(parents=True,exist_ok=True)
        self.page.evaluate("navigateHome('test')")
        style=self.page.locator('#test-home-panel').evaluate("e=>{const c=getComputedStyle(e);return [c.backgroundColor,c.border,c.borderRadius,c.padding,c.margin]}")
        for screen in ['home','pet','arcade','runner']:
            self.page.evaluate('(s)=>navigate(s)',screen)
            self.page.locator('#test-'+screen+'-panel').screenshot(path=str(out/(screen+'.png')))
            self.assertEqual(style,self.page.locator('#test-'+screen+'-panel').evaluate("e=>{const c=getComputedStyle(e);return [c.backgroundColor,c.border,c.borderRadius,c.padding,c.margin]}"))
            if screen=='home':continue
            for width,height in [(390,844),(844,390),(768,1024),(1024,768),(375,1024)]:
                self.page.set_viewport_size({'width':width,'height':height})
                self.page.evaluate("document.documentElement.style.fontSize='150%'")
                self.assertTrue(self.page.locator('#test-'+screen+'-reset').evaluate('e=>e.getBoundingClientRect().height>=44'))
                self.assertTrue(self.page.locator('#test-'+screen+'-panel').evaluate('e=>e.scrollWidth<=e.clientWidth'))
            self.page.evaluate("document.documentElement.style.fontSize=''")
            self.page.evaluate('(s)=>navigate(s,"student")',screen)
            self.assertTrue(self.page.locator('#test-'+screen+'-panel').is_hidden())
            self.page.evaluate("navigateHome('test')")
