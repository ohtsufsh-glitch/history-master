"""Issue #92: 課金の実TX・再開完全性・結果の正本を独立DBで検証。"""
import json
import math
import unittest
import plush_test as plush
from runner_difficulty_cases import SOLUTIONS


class RunnerSessionTest(unittest.TestCase):
    setUpClass = classmethod(plush.PlushTest.setUpClass.__func__)
    tearDownClass = classmethod(plush.PlushTest.tearDownClass.__func__)

    def setUp(self):
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        self.page.goto(self.url)
        self.page.wait_for_function('appReady')
        self.page.evaluate(plush.FIXTURE_HELPERS)
        self.page.evaluate("""async()=>{
          window.m=await loadRunnerModel();
          window.install=async(balance=30)=>{
            const d=plushFixture([], 'test');d.coinEvents=[];d.reviewEvents=[];d.coinSpends=[];
            d.arcadePlays=[];d.arcadePrizes=[];
            for(let i=0;i<balance;i++)d.reviewEvents.push({key:'r'+i,profile:'student',amount:1});
            await plushInstall(d);
          };
          window.buy=(extra={})=>purchaseRunnerPlay({profile:'student',stageId:'S01',characterId:'shiba',...extra});
          window.rejected=async f=>{try{await f();return false;}catch{return true;}};
          await install();
        }""")

    def tearDown(self):
        self.context.close()

    def test_balance_boundaries_free_profile_and_repeat(self):
        self.assertEqual(self.page.evaluate("""async()=>{
          const out=[];
          for(const balance of [0,29,30,31]) {
            await install(balance);const ok=!await rejected(()=>buy());
            const d=await snapshotAllStores();out.push([ok,d.runnerPlays.length,d.coinSpends.length]);
          }
          const p=await buy(),again=await buy({id:'other'}),free=await buy({profile:'test'});
          return {out,same:p.id===again.id,free:free.profile,
            spends:(await readAll('coinSpends')).map(s=>s.amount).sort((a,b)=>a-b)};
        }"""),dict(out=[[False,0,0],[False,0,0],[True,1,1],[True,1,1]],same=True,free='test',spends=[0,30]))

    def test_s07_s08_paid_clear_resume_retry_unlock_and_mixed_backup(self):
        self.check_s07_s08_paid_clear(2, 'shiba')

    def test_s07_v1_paid_resume_preserves_c1_and_unlock(self):
        self.check_s07_s08_paid_clear(1, 'goldfish')

    def check_s07_s08_paid_clear(self, version, character):
        inputs = json.loads((plush.ROOT / 'tests/fixtures/runner229-preview-inputs.json').read_text())
        if version == 1:
            frames = next(route['frames'] for route in inputs['routes']
                          if (route['id'], route['character'], route['hz']) == ('S07', character, 60))
        else:
            frames = [math.ceil(time * 60 - 1e-9) for time in inputs['seconds']['S07']]
        self.page.evaluate("""async ({version, character, frames})=>{
          const check=(condition, message)=>{if(!condition)throw Error(message);};
          const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
          const unlocked=async who=>(await runnerLobbyData(who)).summary.unlockedStageIds;
          const seed=async reason=>{
            const at='2020-01-01T00:00:00.000Z',id='old-s06';
            await runnerTransaction(['runnerPlays','coinSpends'],tx=>{
              tx.objectStore('runnerPlays').put({id,profile:'student',game:'runner',schemaVersion:1,
                stageId:'S06',stageVersion:1,characterId:'bear',startedAt:at,updatedAt:at,
                status:'finished',score:0,result:{reason,at,livesRemaining:reason==='gameover'?0:1}});
              tx.objectStore('coinSpends').put({id,profile:'student',game:'runner',amount:30,at});
            });
          };
          const select=()=>buy({stageId:'S07',characterId:character});
          await install(59);
          for(const reason of ['gameover','retire']){
            await seed(reason);
            check(await rejected(select),'旧S06の未クリアでは解放しない');
          }
          await seed('clear');
          check((await unlocked('student')).includes('S07'),'旧S06の0点クリアで解放');
          check(await rejected(select),'29コインでは購入不可');
          const funded=plushFixture([], 'test');
          funded.coinEvents=[];funded.coinSpends=[];
          funded.reviewEvents=funded.reviewEvents.filter(r=>r.profile==='student').slice(0,30);
          await plushInstall(funded);await seed('clear');
          check(await rejected(()=>buy({stageId:'S08'})),'S08はまだ未解放');
          const [paid,duplicate]=await Promise.all([select(),select()]);
          check(paid.id===duplicate.id&&paid.stageVersion===2&&paid.snapshot.version===2,'30コイン・新版・二重購入');
          const storeOldPlay=async p=>{
            p.stageVersion=1;
            p.snapshot=m.snapshotRunner(m.createRunnerState(m.getStage(p.stageId,1),p.characterId));
            await runnerTransaction(['runnerPlays'],tx=>tx.objectStore('runnerPlays').put(p));
          };
          if(version===1)await storeOldPlay(paid);
          check(await rejected(()=>openRunnerSession('test',paid.id)),'別プロフィールでは再開不可');
          const testPlay=await buy({profile:'test',stageId:'S08',characterId:'sloth'});
          if(version===2)await storeOldPlay(testPlay);
          let session=await openRunnerSession('student',paid.id,{lifecycle:false});
          const fresh=version===1 ? m.createRunnerState(m.getStage('S07',1),character)
            : m.createPreviewRunnerState('S07',2,character);
          check(same(session.view.state,{...fresh,mode:'paused'}),'購入時の版と補正');
          await session.resume();
          const jumps=new Set(frames);
          let resumed=false;
          for(let f=0;session.view.state.mode==='running';f++){
            check(f<3600,'攻略時間上限');
            if(jumps.has(f))await session.jump();
            await session.advance(1/60);
            const state=session.view.state;
            if(!resumed&&state.lifts.some(l=>l.id===state.supportId)){
              await session.close();
              const paused=session.view.state;
              const backup={backupFormat:BACKUP_FORMAT,backupVersion:BACKUP_VERSION,data:await snapshotAllStores()};
              check(backup.backupVersion===12&&db.version===12,'保存版');
              await replaceAllStores(validateBackup(JSON.parse(JSON.stringify(backup))));
              check(same(await snapshotAllStores(),backup.data),'新旧混在バックアップ');
              const unknown=structuredClone(backup);
              unknown.data.runnerPlays.find(p=>p.id===paid.id).stageVersion=99;
              check(await rejected(()=>validateBackup(unknown)),'未知版拒否');
              session=await openRunnerSession('student',paid.id,{lifecycle:false});
              check(same(session.view.state,paused),'乗車中の復元状態');
              check((await select()).id===paid.id&&(await readAll('coinSpends')).length===3,'再開時の追加課金なし');
              await session.resume();resumed=true;
            }
          }
          const finish=session.view.savedPlay;
          check(resumed&&finish.result?.reason==='clear'&&finish.score===100&&finish.stageVersion===version
            &&(version===1||finish.result.livesRemaining===2),'購入済みS07の攻略');
          const before=await snapshotAllStores();
          check(same(await saveRunnerState('student',paid.id,paid.updatedAt,m.snapshotRunner(session.view.state)),finish)
            &&same(await snapshotAllStores(),before),'終了の二重記録なし');
          const summary=(await runnerLobbyData('student')).summary;
          check(summary.bestByStage.S07.id===paid.id&&summary.unlockedStageIds.includes('S08')
            &&!(await unlocked('test')).includes('S08'),'正式記録とプロフィール別解放');
          const testState=(await openRunnerSession('test',testPlay.id,{lifecycle:false})).view.state;
          const expectedTest=m.createRunnerState(m.getStage('S08',testPlay.stageVersion),'sloth');
          check(same(testState,{...expectedTest,mode:'paused'})&&testState.speed===34,'無料の正式テスト');
          check(await rejected(select),'再挑戦にも30コイン必要');
          const topUp=()=>runnerTransaction(['reviewEvents'],tx=>{
            for(const row of funded.reviewEvents.slice(0,15)){
              tx.objectStore('reviewEvents').add({...row,key:'review:student:'+crypto.randomUUID()});
            }
          });
          await topUp();
          const retry=await select();
          check(retry.id!==paid.id&&retry.stageVersion===2&&retry.score===0&&retry.snapshot.distance===0
            &&(await readAll('coinSpends')).filter(s=>s.profile==='student').every(s=>s.amount===30)
            &&(await readAll('coinSpends')).length===4,'新規再挑戦の支払い');
          const retrySession=await openRunnerSession('student',retry.id,{lifecycle:false});
          check(same(retrySession.view.state,{...m.createPreviewRunnerState('S07',2,character),mode:'paused'}),'再挑戦時の補正');
          check(retrySession.beginRetire(),'再挑戦後のリタイア');
          await retrySession.retire();
          await topUp();
          const s08=await buy({stageId:'S08',characterId:'salamander'});
          const s08Session=await openRunnerSession('student',s08.id,{lifecycle:false});
          const s08Preview=m.createPreviewRunnerState('S08',2,'salamander');
          check(same(s08Session.view.state,{...s08Preview,mode:'paused'}),'S08の正式購入と新版補正');
          check((await readAll('coinSpends')).find(s=>s.id===s08.id)?.amount===30,'S08の購入料金');
        }""", dict(version=version, character=character, frames=frames))

    def test_two_tabs_double_tap_and_ufo_spend_serialize(self):
        other=self.context.new_page();other.goto(self.url);other.wait_for_function('appReady')
        self.page.evaluate("window.pending=Promise.all(Array.from({length:5},()=>buy()))")
        other.evaluate("window.pending=purchaseRunnerPlay({profile:'student',stageId:'S01',characterId:'goldfish'})")
        first=self.page.evaluate('async()=> (await pending).map(p=>p.id)')
        second=other.evaluate('async()=> (await pending).id')
        self.assertEqual(set(first+[second]),{first[0]})
        self.assertEqual(self.page.evaluate("async()=>{await install(100);const r=await Promise.allSettled([buy(),purchaseCranePlay(newArcadePlay('student'))]);const d=await snapshotAllStores();return [r.filter(x=>x.status==='fulfilled').length,availableCoins(d.coinEvents,d.reviewEvents,d.coinSpends,'student')>=0,d.coinSpends.length];}"),[1,True,1])

    def test_purchase_rollback_on_sync_and_async_storage_failure(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          for(const asyncFailure of [false,true]) {
            const original=IDBObjectStore.prototype.add;
            IDBObjectStore.prototype.add=function(value){
              if(this.name==='runnerPlays') {
                if(!asyncFailure)throw new DOMException('test','QuotaExceededError');
                original.call(this,value);return original.call(this,value);
              }return original.call(this,value);
            };
            let failed;
            try{failed=await rejected(()=>buy());}finally{IDBObjectStore.prototype.add=original;}
            if(!failed||(await readAll('coinSpends')).length||(await readAll('runnerPlays')).length)return false;
          }return true;
        }"""))

    def test_entitlements_rechecked_and_profiles_isolated(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          if(!await rejected(()=>buy({stageId:'S02'}))||!await rejected(()=>buy({characterId:'secret_yuniko'})))return false;
          await runnerTransaction(['arcadePrizes'],tx=>tx.objectStore('arcadePrizes').put({id:'prize',profile:'test',prizeId:'secret_yuniko'}));
          if(!await rejected(()=>buy({characterId:'secret_yuniko'})))return false;
          const p=await buy({profile:'test',characterId:'secret_yuniko'});
          return p.characterId==='secret_yuniko'&&await rejected(()=>openRunnerSession('student',p.id));
        }"""))

    def test_exact_resume_on_platform_falling_air_jump_stars_shield(self):
        out=self.page.evaluate("""solutions=>{
          const seen=new Set();let samples=0;
          for(const characterId of ['shiba','secret_yuniko'])for(const path of ['perfect','fall','hit']) {
            const s=m.createRunnerState(m.getStage('S03',1),characterId);s.mode='running';let n=0;
            for(let frame=0;frame<1800&&s.mode!=='finished';frame++) {
              const inputs=solutions.S03.perfect;
              if(path==='hit'&&characterId==='secret_yuniko'&&frame===10)m.startJump(s);
              if(path!=='hit'&&n<inputs.length&&frame/60>=inputs[n]){m.startJump(s);n++;}
              if(characterId==='secret_yuniko'&&s.supportId===null&&s.airJumpsRemaining&&s.velocityY>0&&path==='hit')m.startJump(s);
              if(path==='fall'&&s.distance>2600&&s.distance<2800)n=inputs.length;
              m.updateRunner(s,1/60);
              if(s.mode==='finished')break;
              const p={stageId:'S03',characterId,stageVersion:1,score:s.score,snapshot:m.snapshotRunner(s)};
              const r=m.restoreRunner(p);m.resumeRunner(r);
              if(s.supportId!==null&&s.supportId!=='ground')seen.add('platform');
              if(s.airAction==='fall')seen.add('fall');
              if(characterId==='secret_yuniko'&&s.airJumpsRemaining===0)seen.add('airjump');
              if(s.score)seen.add('star');if(s.invincibleRemaining)seen.add('shield');
              m.updateRunner(r,1/60);
              const c=structuredClone(s);m.updateRunner(c,1/60);
              if(JSON.stringify(m.snapshotRunner(c))!==JSON.stringify(m.snapshotRunner(r)))throw new Error('復元後の軌道差異');
              samples++;
            }
          }return {seen:[...seen].sort(),samples};
        }""",SOLUTIONS)
        self.assertEqual(out['seen'],['airjump','fall','platform','shield','star'])
        self.assertGreater(out['samples'],1000)

    def test_save_reload_conflicts_failures_and_legacy_retention(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          const p=await buy();window.s=await openRunnerSession('student',p.id,{lifecycle:false});
          const stale=await openRunnerSession('student',p.id,{lifecycle:false});
          await s.resume();await s.advance(.25);await s.pause();
          if(!await rejected(()=>stale.resume()))return false;
          const resumed=await openRunnerSession('student',p.id,{lifecycle:false});
          if(resumed.view.state.distance!==s.view.state.distance)return false;
          const original=IDBObjectStore.prototype.put;
          IDBObjectStore.prototype.put=function(v){if(this.name==='runnerPlays')throw new Error('disk full');return original.call(this,v);};
          try{if(!await rejected(()=>resumed.resume())||!resumed.view.dirty||!resumed.view.error)return false;}
          finally{IDBObjectStore.prototype.put=original;}
          const d=await readAll('runnerPlays');d[0].stageVersion=99;
          await runnerTransaction(['runnerPlays'],tx=>tx.objectStore('runnerPlays').put(d[0]));
          if((await buy()).id!==p.id||!await rejected(()=>openRunnerSession('student',p.id)))return false;
          return (await readAll('coinSpends')).length===1;
        }"""))
        self.page.reload();self.page.wait_for_function('appReady')
        self.assertEqual(self.page.evaluate("async()=>[(await readAll('coinSpends')).length,(await readAll('runnerPlays'))[0].stageVersion]"),[1,99])

    def test_lifecycle_hide_pauses_and_commits_without_finishing(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          const p=await buy();const c=await openRunnerSession('student',p.id);
          const starting=c.resume();window.dispatchEvent(new Event('pagehide'));await starting.catch(()=>{});
          if(c.view.state.mode!=='paused')return false;
          window.dispatchEvent(new Event('pageshow'));await c.resume();await c.advance(.5);window.dispatchEvent(new Event('pagehide'));
          await c.checkpoint();window.dispatchEvent(new Event('pageshow'));
          return c.view.state.mode==='paused'&&!c.view.dirty&&c.view.savedPlay.status==='active';
        }"""))
        self.page.reload();self.page.wait_for_function('appReady')
        self.assertTrue(self.page.evaluate("""async()=>{
          const p=(await readAll('runnerPlays'))[0];const c=await openRunnerSession('student',p.id,{lifecycle:false});
          return c.view.state.mode==='paused'&&Math.abs(c.view.state.distance-100)<1e-6&&(await readAll('coinSpends')).length===1;
        }"""))

    def test_results_idempotent_retry_unlock_and_gameover_best(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          await install(100);const p=await buy(),s=m.createRunnerState(m.STAGES[0]);
          s.mode='running';while(s.mode!=='finished')m.updateRunner(s,.05);
          const snap=m.snapshotRunner(s);
          const [a,b]=await Promise.all([saveRunnerState('student',p.id,p.updatedAt,snap),saveRunnerState('student',p.id,p.updatedAt,snap)]);
          if(a.result.reason!=='gameover'||a.updatedAt!==b.updatedAt)return false;
          if(summarizeRunnerPlays([a],'student').unlockedStageIds.length!==1)return false;
          const retry=await buy();if(retry.id===p.id)return false;
          const c=m.createRunnerState(m.STAGES[0]);c.mode='running';c.invincibleRemaining=0;
          // ゴール0点は形式上有効な終了状態。実軌道は別の復元試験で検証。
          c.distance=c.goalDistance;c.nextSpawn=c.course.length;c.objects=c.course.map((e,id)=>({...e,id,spawnDistance:e.at*200,x:1008-(c.distance-e.at*200)})).filter(o=>o.x+40>=0);
          c.mode='finished';c.reason='clear';
          const clear=await saveRunnerState('student',retry.id,retry.updatedAt,m.snapshotRunner(c));
          const summary=summarizeRunnerPlays([a,clear],'student');
          return clear.score===0&&summary.unlockedStageIds.includes('S02')&&summary.bestByStage.S01.score===a.score&&(await readAll('coinSpends')).length===2;
        }"""))

    def test_controller_finishes_and_failed_result_preserves_paid_checkpoint(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          const p=await buy(),c=await openRunnerSession('student',p.id,{lifecycle:false});await c.resume();
          while(c.view.state.mode!=='finished')await c.advance(.05);
          if(c.view.dirty||c.view.savedPlay.result.reason!=='gameover')return false;
          await install(30);const next=await buy(),failed=await openRunnerSession('student',next.id,{lifecycle:false});await failed.resume();
          const original=IDBObjectStore.prototype.put;
          IDBObjectStore.prototype.put=function(v){if(this.name==='runnerPlays'&&v.status==='finished')throw new Error('disk full');return original.call(this,v);};
          try{while(failed.view.state.mode!=='finished')await failed.advance(.05);}catch{}finally{IDBObjectStore.prototype.put=original;}
          if(!failed.view.error||!failed.view.dirty||failed.view.savedPlay.status!=='active')return false;
          const recovered=await openRunnerSession('student',next.id,{lifecycle:false});
          return recovered.view.state.lives>0&&(await buy()).id===next.id&&(await readAll('coinSpends')).length===1;
        }"""))

    def test_invalid_snapshots_nonterminal_finish_and_100_gameover(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          const p=await buy();
          for(const mutation of [s=>s.nextSpawn++,s=>s.objects.push({id:0}),s=>s.supportId=42,
            s=>s.score=100,s=>s.mode='finished',s=>s.airJumpsRemaining=1,s=>s.extra=true]) {
            const snap=structuredClone(p.snapshot);mutation(snap);
            if(!await rejected(()=>saveRunnerState('student',p.id,p.updatedAt,snap)))return false;
          }
          if(JSON.stringify((await readAll('runnerPlays'))[0])!==JSON.stringify(p))return false;
          const s=m.createRunnerState(m.STAGES[0]);s.mode='running';
          while(s.mode!=='finished')m.updateRunner(s,.05);
          s.collectedStarIds=s.course.map((e,id)=>e.type==='star'?id:null).filter(id=>id!==null);
          s.nextSpawn=s.course.length;s.distance=s.goalDistance;s.objects=[];s.score=100;
          const result=await saveRunnerState('student',p.id,p.updatedAt,m.snapshotRunner(s));
          const summary=summarizeRunnerPlays([result],'student');
          return result.result.reason==='gameover'&&summary.bestByStage.S01.score===100&&summary.unlockedStageIds.length===1;
        }"""))

    def test_v2_backup_roundtrip_and_v1_retained_without_reconstruction(self):
        self.assertTrue(self.page.evaluate("""async()=>{
          const p=await buy();const before=await snapshotAllStores();
          // 合成残高は他テスト専用なので、ここでは実fixtureの有効な報酬を使う。
          const valid=plushFixture([], 'test');valid.runnerPlays=before.runnerPlays;valid.coinSpends=before.coinSpends;
          validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:10,data:valid});
          await replaceAllStores(valid);const after=await readAll('runnerPlays');
          if(JSON.stringify(after)!==JSON.stringify(before.runnerPlays))return false;
          const old=structuredClone(p);old.snapshot={version:1,distance:100,elapsedSeconds:2,livesRemaining:1,collectedStarIds:[],player:{x:186,y:470,vx:200,vy:0},shieldSeconds:0,airJumpsUsed:0};
          validateRunnerPlays([old]);await runnerTransaction(['runnerPlays'],tx=>tx.objectStore('runnerPlays').put(old));
          return !runnerCanResume(old)&&await rejected(()=>openRunnerSession('student',old.id))&&(await buy()).id===old.id;
        }"""))
