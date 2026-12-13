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
        self.page.wait_for_function('!resetting&&!gameResetOperation')
        return self.page.locator('#test-'+game+'-status').inner_text()

    def assert_reset_records(self,game,before,after):
        kind={'pet':'pet','arcade':'crane','runner':'runner'}[game]
        spends=lambda data:[x for x in data['coinSpends'] if x['profile']=='test' and x['game']!=kind]
        self.assertEqual(spends(before),spends(after),'test other-game spends must be byte-for-byte equal')
        self.assertEqual([x for x in after['coinSpends'] if x['profile']=='test' and x['game']==kind],[])
        empty={'pet':['petTransactions','petGiftDiscoveries','petGiftResults'],'arcade':['arcadePlays','arcadePrizes'],'runner':['runnerPlays']}[game]
        for store in empty:self.assertEqual([x for x in after[store] if x['profile']=='test'],[],store)
        if game=='pet':
            pet=next(x for x in after['petStates'] if x['profile']=='test')
            gift=next(x for x in after['petGiftStates'] if x['profile']=='test')
            self.assertEqual(pet['pets'],{});self.assertIsNone(pet['selectedPetId'])
            self.assertEqual(pet['epoch'],gift['epoch'])
            self.assertNotEqual(pet['epoch'],next(x for x in before['petStates'] if x['profile']=='test')['epoch'])
            for key,value in [('seen',[]),('counts',{}),('unopened',0),('complete',False)]:self.assertEqual(gift[key],value,key)
        elif game=='arcade':
            board=next(x for x in after['arcadeBoards'] if x['profile']=='test')
            self.assertEqual(len(board['slots']),7)
            self.assertTrue(all(x and not x.startswith('secret_') for x in board['slots']))
        else:
            self.assertEqual(self.page.evaluate("records=>summarizeRunnerPlays(records, 'test')",after['runnerPlays']),{'unlockedStageIds':['S01'],'bestByStageCharacter':{},'bestByStage':{}})
            self.assertEqual(self.page.locator('#formal-stage').input_value(),'S01')
            self.assertEqual(self.page.locator('#formal-character').input_value(),'shiba')
            self.assertEqual(self.page.locator('#formal-stage option:disabled').count(),0)

    def seed_interrupted_ui(self,game):
        if game=='arcade':
            self.page.click('#crane-start')
            self.page.wait_for_function("arcadePlay?.status==='aiming'&&!arcadeBusy")
            self.page.click('#arcade-back');self.page.click('#open-arcade')
            self.page.wait_for_function('arcadeResumeRequired')
        elif game=='runner':
            f=self.page.frame_locator('#runner iframe')
            f.locator('#runner-toggle').filter(has_text='ゲーム開始').click()
            self.page.wait_for_function("formalRunner.session?.view.state.mode==='running'")
            f.locator('#runner-toggle').click()
            self.page.wait_for_function("formalRunner.session?.view.state.mode==='paused'")
            self.page.click('#runner-home');self.page.click('#open-runner')
            self.page.wait_for_function("formalRunner?.session?.view.state.mode==='paused'")

    def replay_after_reset(self,game):
        balance=self.page.evaluate("async()=>{const d=await snapshotAllStores();return availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'test')}")
        if game=='pet':
            f=self.page.frame_locator('#pet iframe')
            f.locator('[data-adopt="shiba"]').click()
            self.page.wait_for_function("formalPet.frame.contentDocument.querySelector('#stroke')?.disabled===false")
            self.assertTrue(f.locator('#sprite').evaluate('img=>img.complete&&img.naturalWidth>0'))
            self.assertTrue(f.locator('#loading').is_hidden())
            f.locator('#stroke').click()
            self.page.wait_for_function("async()=>{const p=(await readAll('petStates')).find(x=>x.profile==='test');return p.pets.shiba.strokes===1}")
            for control,item in [('food','meal'),('toy','ball')]:
                self.page.wait_for_function("control=>formalPet.frame.contentDocument.getElementById(control).getAttribute('aria-disabled')==='false'",arg=control)
                f.locator('#'+control).click();f.locator('[data-item="'+item+'"]').click()
                f.locator('#shop').wait_for(state='hidden')
            self.page.wait_for_function("async()=>(await readAll('petTransactions')).filter(t=>t.profile==='test').length===3")
            state=self.page.evaluate("async()=>(await readAll('petStates')).find(x=>x.profile==='test')")
            self.assertGreater(state['pets']['shiba']['points'],0)
            self.assertEqual(state['pets']['shiba']['strokes'],1)
            self.page.reload();self.ready()
            self.page.wait_for_function("formalPet?.frame.contentDocument.querySelector('#stroke')?.disabled===false")
            saved=self.page.evaluate("async()=>(await readAll('petStates')).find(x=>x.profile==='test')")
            self.assertEqual(saved['epoch'],state['epoch'])
            for key in ['points','strokes','lastStrokeAt']:
                self.assertEqual(saved['pets']['shiba'][key],state['pets']['shiba'][key])
            self.assertEqual(len(self.page.evaluate("async()=>(await readAll('petTransactions')).filter(x=>x.profile==='test')")),3)
        elif game=='arcade':
            self.assertEqual(self.page.locator('#crane-prizes img').count(),7)
            self.page.wait_for_function("[...document.querySelectorAll('#crane-prizes img')].every(i=>i.complete&&i.naturalWidth>0)")
            self.page.click('#crane-start')
            self.page.wait_for_function("arcadePlay?.status==='aiming'&&!arcadeBusy")
            # Fix only the random source and sweep position; catch/save/animation are real UI paths.
            self.page.evaluate("stopCraneSweep(false);arcadePlay.armX=14;window.savedRandom=Math.random;Math.random=()=>0")
            self.page.click('#crane-catch')
            self.page.wait_for_function("arcadePlay?.status==='finished'&&!arcadeBusy",timeout=20000)
            self.page.evaluate('Math.random=savedRandom')
            d=self.snapshot();plays=[x for x in d['arcadePlays'] if x['profile']=='test'];prizes=[x for x in d['arcadePrizes'] if x['profile']=='test']
            self.assertEqual(len(plays),1);self.assertTrue(plays[0]['result']['won'])
            self.assertEqual(len(prizes),1);self.assertEqual(prizes[0]['id'],plays[0]['id'])
            self.assertIsNotNone(self.page.evaluate('arcadeResult'))
        else:
            f=self.page.frame_locator('#runner iframe')
            f.locator('#runner-toggle').filter(has_text='ゲーム開始').click()
            self.page.wait_for_function("formalRunner.session?.view.state.mode==='running'")
            f.locator('#runner-jump').click()
            self.assertIsNone(self.page.evaluate('formalRunner.session.view.state.supportId'))
            f.locator('#runner-retire').click()
            self.page.click('#runner-retire-confirm')
            self.page.wait_for_function("formalRunner.session?.view.savedPlay.status==='finished'")
            self.page.locator('#runner-retire-dialog').wait_for(state='hidden')
            records=[x for x in self.snapshot()['runnerPlays'] if x['profile']=='test']
            self.assertEqual(len(records),1);self.assertEqual(records[0]['result']['reason'],'retire')
            self.assertNotIn('snapshot',records[0])
            f.locator('#runner-result-title').wait_for(state='visible')
            self.assertIn('記録なし',self.page.locator('#runner-stage-best').inner_text())
        self.assertEqual(balance,self.page.evaluate("async()=>{const d=await snapshotAllStores();return availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'test')}"))

    def test_target_only_backup_and_replay(self):
        for game in ['pet','arcade','runner']:
            with self.subTest(game=game):
                self.install()
                self.page.evaluate('(g)=>navigate(g)',game)
                self.seed_interrupted_ui(game)
                before=self.snapshot()
                balances=self.page.evaluate("async()=>{const d=await snapshotAllStores();return ['student','test'].map(p=>availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,p))}")
                self.assertIn('初期化しました',self.reset(game))
                after=self.snapshot()
                self.assert_reset_records(game,before,after)
                targeted={'pet':['petStates','petTransactions','petGiftStates','petGiftDiscoveries','petGiftResults'], 'arcade':['arcadePlays','arcadePrizes','arcadeBoards'], 'runner':['runnerPlays']}[game]
                for store in before:
                    if store in targeted or store=='coinSpends':
                        self.assertEqual([x for x in before[store] if x.get('profile')=='student'],[x for x in after[store] if x.get('profile')=='student'],store)
                    else:self.assertEqual(before[store],after[store],store)
                self.assertEqual(balances,self.page.evaluate("async()=>{const d=await snapshotAllStores();return ['student','test'].map(p=>availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,p))}"))
                self.replay_after_reset(game)
                self.assertTrue(self.page.evaluate("async()=>{const data=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:12,data});await replaceAllStores(data);return true;}"))
                self.assertEqual(self.page.evaluate('profile'),'test')
                self.assertTrue(self.page.locator('#'+game).is_visible())
                if game=='pet':self.assertEqual(after['petStates'][1 if after['petStates'][0]['profile']=='student' else 0]['pets'],{})
                if game=='runner':self.assertEqual([x for x in after['runnerPlays'] if x['profile']=='test'],[])
                if game=='arcade':self.assertFalse(self.page.evaluate("async()=>(await runnerLobbyData('test')).secret"))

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
        other.close()
        # WebKit can return from close() before the browser releases its Web Lock.
        # Observe the real release; do not retry the reset or weaken its refusal check.
        self.page.wait_for_function("async()=>{const q=await navigator.locks.query();return q.held.filter(l=>l.name===maintenanceLock).length===1}")
        self.assertIn('初期化しました',self.reset('runner'))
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
