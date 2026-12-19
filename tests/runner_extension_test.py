"""Issue #85 v8 targeted physics, published trajectories, paid saves and UI."""
import json
import os
from pathlib import Path
import unittest
import runner_canvas_test as canvas
import runner_phase1_test as phase1
from runner_extension_cases import INPUTS, V7_INPUTS, HISTORICAL
from runner_lift_cases import LIFT_STAGES, LIFT_INPUTS
BASE=json.loads((Path(__file__).parent/'fixtures/runner85-extension-base.json').read_text())
PROBE=(Path(__file__).parent/'runner_extension_probe.js').read_text()
FOLDER=Path('docs/screenshots/runner-85-extension')

def capture(name,data):
    if os.environ.get('RUNNER_CAPTURE'):
        FOLDER.mkdir(parents=True,exist_ok=True)
        (FOLDER/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')

class RunnerExtensionPhysicsTest(unittest.TestCase):
    setUpClass=classmethod(canvas.RunnerCanvasTest.setUpClass.__func__)
    tearDownClass=classmethod(canvas.RunnerCanvasTest.tearDownClass.__func__)
    model_runner=canvas.RunnerCanvasTest.model_runner
    manual_runner=canvas.RunnerCanvasTest.manual_runner
    open_runner=canvas.RunnerCanvasTest.open_runner
    assert_geometry=canvas.RunnerCanvasTest.assert_geometry
    assert_isolated=canvas.RunnerCanvasTest.assert_isolated
    def model(self):
        p,e,r=self.model_runner();p.evaluate('()=>{'+PROBE+';window.probe=extensionProbe(runnerModel);}')
        self.addCleanup(lambda:self.assert_isolated(p,e,r));return p
    def test_published_definitions_and_full_v7_frame_hashes(self):
        p=self.model()
        self.assertEqual(p.evaluate('ids=>ids.flatMap(id=>Array.from({length:7},(_,i)=>runnerModel.getStage(id,i+1)).filter(Boolean))', list(dict.fromkeys(s['stageId'] for s in BASE['stages']))), BASE['stages'])
        rows=p.evaluate("""async ({traces,plans})=>{
          const m=runnerModel,rows=[];
          for(const row of traces){const inputs=row.omit?plans[row.id].slice(0,row.id==='S05'?18:21):plans[row.id];
            let frames=0,all='';probe.run(m.getStage(row.id,7),inputs,row.hz,s=>{all+=JSON.stringify(m.snapshotRunner(s))+'\\n';frames++;});
            const hash=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(all));
            rows.push({...row,frames,sha256:[...new Uint8Array(hash)].map(b=>b.toString(16).padStart(2,'0')).join('')});
          }return rows;
        }""",dict(traces=BASE['traces'],plans=V7_INPUTS))
        self.assertEqual(rows,BASE['traces']);capture('v7-traces.json',rows)
    def test_preview_clear_30_60_120(self):
        p = self.model()
        # S07/S08_course_design_draft_v1.json の test.inputTimesSeconds。
        plans = {
            'S07': [1.55, 3.15, 5.35, 6.55, 8.08, 9.45, 10.55, 12.4, 13.55, 16.05,
                    17.05, 18.25, 19.45, 20.65, 22.05, 23.55, 25.05, 26.58, 27.95, 29.05,
                    30.75, 32.25, 33.7, 35.05, 36.58, 37.95, 39.05, 40.65, 42.05, 43.2],
            'S08': [3.05, 4.25, 5.45, 6.55, 8.08, 9.45, 10.75, 12.15, 13.55, 14.65,
                    15.95, 17.05, 18.25, 19.45, 20.65, 22.05, 23.55, 25.15, 26.55,
                    28.05, 29.58, 30.95, 32.05, 33.65, 35.1, 36.35, 37.55, 39.58,
                    40.95, 42.25, 43.65, 45.15, 46.65, 47.9],
        }
        rows = p.evaluate("""async ({plans, version}) => {
          const {PREVIEW_STAGES} = await import('./preview-stages.js?v=' + version);
          return Object.entries(plans).flatMap(([id, inputs]) => {
            const preview = PREVIEW_STAGES.find(s => s.stageId === id);
            const formal = runnerModel.getStage(id, 1);
            const {name, difficulty, ...stage} = formal;
            if (runnerModel.getStage(id, 2) !== preview) throw Error('試遊と正式の定義が不一致: ' + id);
            if (runnerModel.getStage('S09', stage.stageVersion)) throw Error('未知IDを許可');
            if (id === 'S08') {
              let hash = 2166136261;
              for (const c of JSON.stringify(stage)) hash = Math.imul(hash ^ c.charCodeAt(0), 16777619);
              if ((hash >>> 0).toString(16) !== '4b5161b8') throw Error('S08 stage hash');
            }
            return [30, 60, 120].map(hz => {
              const r = probe.run(formal, inputs, hz);
              const supports = r.landings.map(l => l.support);
              const platforms = supports.filter(support => support !== 'ground');
              const lifts = stage.lifts.filter(l => platforms.includes(l.id));
              return {id, hz, reason: r.reason, distance: r.distance, score: r.score, lives: r.lives,
                hits: r.hits.length, jumps: r.jumps.length, successful: r.jumps.filter(j => j.ok).length,
                stars: r.stars.flatMap(s => s.ids).length, platforms: new Set(platforms).size,
                landings: platforms.length, lifts: lifts.length, supports: supports.join(','),
                takeoffs: r.jumps.map(j => j.support).join(',')};
            });
          });
        }""", dict(plans=plans, version=canvas.APP_ASSET_VERSION))
        for row in rows:
            id, hz = row.pop('id'), row.pop('hz')
            with self.subTest(id=id, hz=hz):
                supports, takeoffs = row.pop('supports'), row.pop('takeoffs')
                if id == 'S08':
                    for chain in ('1,2,5', '24,25,26'):
                        self.assertIn(f',{chain},', f',{supports},')
                        self.assertIn(f',{chain},', f',{takeoffs},')
                    self.assertEqual(row['landings'], 18)
                del row['landings']
                s08 = id == 'S08'
                self.assertEqual(row, dict(reason='clear', distance=10000 if s08 else 9000,
                                           score=100, lives=2, hits=0, jumps=len(plans[id]),
                                           successful=len(plans[id]), stars=10,
                                           platforms=18, lifts=8 if s08 else 7))

    def test_v8_full_clear_all_stars_30_60_120(self):
        p=self.model();rows=p.evaluate("""plans=>['S05','S06'].flatMap(id=>[30,60,120].map(hz=>{
          const stage=runnerModel.getStage(id,8);if(stage.course.filter(e=>e.type==='star').length!==10)throw Error('stars');
          for(const c of stage.crumbling)if(stage.course[c.id].type!=='platform')throw Error('ID');
          return {id,hz,r:probe.run(stage,plans[id],hz)};}))""",INPUTS)
        for row in rows:
            r=row['r'];self.assertEqual((r['reason'],r['score'],r['lives'],r['distance']),('clear',100,2,8000 if row['id']=='S05' else 9000),row)
            self.assertTrue(all(j['ok'] for j in r['jumps']));self.assertEqual(len(r['stars']),10)
            self.assertEqual([l['height'] for l in r['landings'] if l['x']>(7100 if row['id']=='S05' else 7700) and l['support']!='ground'],[120,70] if row['id']=='S05' else [110,170,100])
        capture('physics.json',rows)
    def test_extension_input_windows_all_rates_and_published_exception(self):
        p=self.model();rows=p.evaluate("""plans=>{
          const rows=[];
          for(const id of ['S05','S06'])for(const hz of [30,60,120])for(let i=0;i<plans[id].length;i++){
            const t=plans[id][i],good=v=>{const inputs=plans[id].slice();inputs[i]=v;
              if(inputs.some((v,j)=>j&&v<=inputs[j-1]))return false;
              return probe.fast(runnerModel.getStage(id,8),inputs,hz);};
            let lo=t,hi=t;for(let n=1;n<=Math.ceil(.7*hz)&&good(t-n/hz);n++)lo=t-n/hz;
            for(let n=1;n<=Math.ceil(.7*hz)&&good(t+n/hz);n++)hi=t+n/hz;
            rows.push({id,hz,t,lo,hi,width:hi-lo});
          }return rows;
        }""",INPUTS)
        capture('input-windows.json',rows)
        for row in rows:
            # Preserve published early/middle geometry. Its 30Hz frame quantization is recorded.
            minimum=1/6 if (row['id'],row['hz'],row['t'])==('S05',30,22.65) else .2
            self.assertGreaterEqual(row['width']+1e-8,minimum,row)
    def test_omitted_extension_jumps_fail_and_no_ground_escape(self):
        p=self.model();rows=p.evaluate("""plans=>['S05','S06'].flatMap(id=>{
          const start=id==='S05'?35:38,stage=runnerModel.getStage(id,8);
          return [...plans[id].filter(t=>t>=start),'all-final','no-platforms'].map(skip=>({id,skip,r:probe.run(
            skip==='no-platforms'?{...stage,crumbling:stage.crumbling.slice(0,id==='S05'?4:7),course:stage.course.filter(e=>e.type!=='platform'||e.at*200+822<=(id==='S05'?7200:7750))}:stage,
            skip==='all-final'?plans[id].filter(t=>t<start):plans[id].filter(t=>t!==skip))}));
        })""",INPUTS)
        for row in rows:self.assertLess(row['r']['lives'],2,row)
        capture('failures.json',rows)
    def test_new_hazards_visible_before_contact_and_safe_goal_margin(self):
        p=self.model();self.assertTrue(p.evaluate("""()=>{
          const m=runnerModel;
          for(const id of ['S05','S06']){
            const s=m.getStage(id,8),old=m.getStage(id,7);
            for(const b of s.birds.slice(old.birds.length)){
              // From first visible circular edge to first possible horizontal contact.
              const warning=(960-m.CHARACTER_X-m.COLLISION.characterRadius)/(200+b.speed);
              if(warning<2)throw Error('bird visibility');
              if(s.goalDistance-b.x/1.6<200)throw Error('bird at goal');
            }
            for(const spike of s.spikes.slice(old.spikes.length)){
              if((960-m.CHARACTER_X-m.COLLISION.characterRadius)/200<3)throw Error('spike visibility');
              if(s.goalDistance-spike.x-m.SPIKE_RADIUS<200)throw Error('spike at goal');
              for(let t=0;t<spike.period;t+=.01){
                const state=m.createRunnerState(s);state.elapsed=t;
                const c=m.spikeCenter(state,spike);
                if(c.y-m.SPIKE_RADIUS<0||c.y+m.SPIKE_RADIUS>m.GROUND_Y)throw Error('hidden spike');
              }
            }
            if(s.goalDistance-s.holes.at(-1).end<200)throw Error('hole at goal');
          }return true;
        }"""))
    def test_record_good_and_missing_rejump_paths(self):
        p=self.model();rows=p.evaluate("""plans=>['S05','S06'].flatMap(id=>['good','missing-rejump'].map(route=>{
          const points=[],skip=id==='S05'?37.05:41.4;
          const result=probe.run(runnerModel.getStage(id,8),plans[id].filter(t=>route==='good'||t!==skip),60,s=>{
            if(s.distance>=(id==='S05'?6800:7400))points.push({t:s.elapsed,x:s.distance,height:470-s.feetY,support:s.supportId,lives:s.lives});
          });return {id,route,result,points};}))""",INPUTS)
        capture('route-comparison.json',rows)
        for row in rows:
            if row['route']=='good':self.assertEqual(row['result']['lives'],2)
            else:self.assertLess(row['result']['lives'],2)
    def test_v8_all_crumblers_timers_pause_collapse_and_restore(self):
        p=self.model();rows=p.evaluate("""plans=>{
          const m=runnerModel,rows=[];
          const restore=s=>{const r=m.restoreRunner({stageId:s.stageId,stageVersion:8,characterId:'shiba',score:s.score,snapshot:m.snapshotRunner(s)});m.resumeRunner(r);return r;};
          for(const id of ['S05','S06'])for(const c of m.getStage(id,8).crumbling)for(const hz of [30,60,120]){
            const s=probe.land(id,c.id,plans[id]),landed=s.landingUntil-.12,deadline=landed+c.seconds;
            while(s.animationTime<deadline-.001)m.updateRunner(s,Math.min(1/hz,deadline-.001-s.animationTime));
            if(s.supportId!==c.id||!s.objects.some(o=>o.id===c.id))throw Error('early release '+id+'/'+c.id);
            const pos=()=>JSON.stringify([s.birds.map(b=>m.birdCenter(s,b)),s.spikes.map(b=>m.spikeCenter(s,b))]);
            s.mode='paused';const before=JSON.stringify(m.snapshotRunner(s)),phase=pos();m.updateRunner(s,60);
            if(before!==JSON.stringify(m.snapshotRunner(s))||phase!==pos())throw Error('pause');
            m.resumeRunner(s);const r=restore(s);m.updateRunner(s,.001);m.updateRunner(r,.001);
            if(s.objects.some(o=>o.id===c.id)||s.supportId===c.id)throw Error('not collapsed');
            if(JSON.stringify(m.snapshotRunner(s))!==JSON.stringify(m.snapshotRunner(r)))throw Error('timer restore');
            const absent=restore(s);m.updateRunner(absent,1/hz);m.updateRunner(s,1/hz);
            if(JSON.stringify(m.snapshotRunner(s))!==JSON.stringify(m.snapshotRunner(absent)))throw Error('absence restore');
            rows.push({id,platform:c.id,hz,landed,deadline});
          }return rows;
        }""",INPUTS)
        capture('timers.json',rows)
    def test_every_v8_frame_restores_next_motion_and_hazard_phase(self):
        p=self.model();self.assertTrue(p.evaluate("""plans=>{
          const m=runnerModel;for(const id of ['S05','S06'])for(const hz of [30,60,120]){
            probe.run(m.getStage(id,8),plans[id],hz,s=>{
              const r=m.restoreRunner({stageId:id,stageVersion:8,characterId:'shiba',score:s.score,snapshot:m.snapshotRunner(s)});r.mode=s.mode;
              const copy=structuredClone(s);m.updateRunner(copy,1/hz);m.updateRunner(r,1/hz);
              if(JSON.stringify(m.snapshotRunner(copy))!==JSON.stringify(m.snapshotRunner(r)))throw Error('trajectory');
              for(const [objects,fn] of [[s.birds,m.birdCenter],[s.spikes,m.spikeCenter]])for(const o of objects){
                if(JSON.stringify(fn(copy,o))!==JSON.stringify(fn(r,o)))throw Error('phase');
              }
            });
          }return true;
        }""",INPUTS))

class RunnerExtensionCompatibilityTest(unittest.TestCase):
    setUpClass=classmethod(phase1.RunnerPhase1CompatibilityTest.setUpClass.__func__)
    tearDownClass=classmethod(phase1.RunnerPhase1CompatibilityTest.tearDownClass.__func__)
    tearDown=phase1.RunnerPhase1CompatibilityTest.tearDown
    def setUp(self):
        phase1.RunnerPhase1CompatibilityTest.setUp(self)
        self.page.evaluate('()=>{'+PROBE+';window.probe=extensionProbe(m);window.buyHistorical=('+HISTORICAL+');}')
    def test_paid_v7_resume_old_goals_and_v7_v8_mixed_backup(self):
        result=self.page.evaluate("""async plans=>{
          const rows=[];
          for(const id of ['S05','S06']){
            await installPhase();const old=await buyHistorical(id,7,'student');
            const c=await openRunnerSession('student',old.id,{lifecycle:false});await c.resume();await c.advance(.5);await c.pause();
            const before=m.snapshotRunner(c.view.state),count=(await readAll('coinSpends')).length;
            if((await buy({stageId:id})).id!==old.id||(await readAll('coinSpends')).length!==count)throw Error('recharge');
            const again=await openRunnerSession('student',old.id,{lifecycle:false});
            if(JSON.stringify(before)!==JSON.stringify(m.snapshotRunner(again.view.state))||again.view.state.goalDistance!==(id==='S05'?7200:8000))throw Error('v7 changed');
            const fresh=await buy({stageId:id,profile:'test',characterId:'bear'});
            if(fresh.stageVersion!==8||fresh.snapshot.lives!==3)throw Error('latest bear purchase');
            const data=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:10,data});await replaceAllStores(data);
            if(JSON.stringify(data)!==JSON.stringify(await snapshotAllStores()))throw Error('roundtrip');
            for(const p of [old,fresh]){const c=await openRunnerSession(p.profile,p.id,{lifecycle:false});
              rows.push({id,profile:p.profile,version:c.view.state.stageVersion,goal:c.view.state.goalDistance});}
            const end=probe.run(m.getStage(id,7),plans[id]);if(end.reason!=='clear'||end.distance!==(id==='S05'?7200:8000))throw Error('old goal');
          }return rows;
        }""",V7_INPUTS)
        capture('paid-v7-v8.json',result)
        self.page.reload();self.page.wait_for_function('appReady')
        self.assertEqual(self.page.evaluate("async()=>{const c=await openRunnerSession('student',(await readAll('runnerPlays')).find(p=>p.profile==='student'&&p.status==='active').id,{lifecycle:false});return [c.view.state.stageVersion,c.view.state.goalDistance];}"),[7,8000])
    def test_v8_collapsed_snapshot_backup_actual_reload_no_charge(self):
        for id in ['S05','S06']:
            if id=='S06':self.tearDown();self.setUp()
            saved=self.page.evaluate("""async ({id,plans})=>{
              await installPhase();const p=await buy({stageId:id}),stage=m.getStage(id,8),c=stage.crumbling.at(-1);
              const s=probe.land(id,c.id,plans[id]);m.updateRunner(s,.3);s.mode='paused';
              await saveRunnerState('student',p.id,p.updatedAt,m.snapshotRunner(s));
              return {id:p.id,target:c.id,remaining:c.seconds-.3,snapshot:m.snapshotRunner(s),charges:(await readAll('coinSpends')).length};
            }""",dict(id=id,plans=INPUTS))
            self.page.reload();self.page.wait_for_function('appReady')
            collapsed=self.page.evaluate("""async saved=>{
              const m=await loadRunnerModel(),c=await openRunnerSession('student',saved.id,{lifecycle:false});
              if(JSON.stringify(m.snapshotRunner(c.view.state))!==JSON.stringify(saved.snapshot))throw Error('reload timer');
              await c.resume();await c.advance(saved.remaining+.01);await c.pause();
              if(c.view.state.objects.some(o=>o.id===saved.target))throw Error('not disappeared');
              const data=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:10,data});await replaceAllStores(data);
              if((await readAll('coinSpends')).length!==saved.charges)throw Error('charge');
              return m.snapshotRunner(c.view.state);
            }""",saved)
            self.page.reload();self.page.wait_for_function('appReady')
            self.assertEqual(self.page.evaluate("async id=>{const m=await loadRunnerModel(),c=await openRunnerSession('student',id,{lifecycle:false});return m.snapshotRunner(c.view.state);}",saved['id']),collapsed)
    def test_new_official_v8_perfect_results_and_retire_choose_another(self):
        self.assertTrue(self.page.evaluate("""async plans=>{
          for(const profile of ['student','test'])for(const id of ['S05','S06']){
            await installPhase();const p=await buy({profile,stageId:id});
            let c=await openRunnerSession(profile,p.id,{lifecycle:false});await c.resume();let n=0;
            while(c.view.state.mode==='running'){
              if(n<plans[id].length&&c.view.state.elapsed+1e-9>=plans[id][n]){await c.jump();n++;}await c.advance(1/60);
            }await c.flush();if(c.view.savedPlay.result.reason!=='clear'||c.view.savedPlay.score!==100||c.view.savedPlay.result.livesRemaining!==2)throw Error('official clear');
            const d=await snapshotAllStores();validateBackup({backupFormat:BACKUP_FORMAT,backupVersion:10,data:d});
            if(d.coinSpends.find(s=>s.id===p.id).amount!==(profile==='student'?30:0))throw Error('price');
            const retire=await buy({profile,stageId:id,characterId:'bear'});c=await openRunnerSession(profile,retire.id,{lifecycle:false});await c.resume();await c.advance(.5);c.beginRetire();await c.retire();
            const summary=summarizeRunnerPlays(await readAll('runnerPlays'),profile);
            if(summary.bestByStageCharacter[id+':bear'])throw Error('retire best');
            const next=await buy({profile,stageId:'S01',characterId:'bear'});if(next.stageId!=='S01'||next.snapshot.lives!==3)throw Error('choose after retire');
          }return DB_VERSION===12&&BACKUP_VERSION===12;
        }""",INPUTS))

class RunnerExtensionFormalUITest(unittest.TestCase):
    setUpClass=classmethod(phase1.RunnerPhase1CompatibilityTest.setUpClass.__func__)
    tearDownClass=classmethod(phase1.RunnerPhase1CompatibilityTest.tearDownClass.__func__)
    setUp=phase1.RunnerPhase1CompatibilityTest.setUp
    tearDown=phase1.RunnerPhase1CompatibilityTest.tearDown
    def test_real_touch_extension_and_goal_phone_tablet(self):
        self.context.add_init_script('if(window.parent!==window){'+canvas.MANUAL_FRAMES+'}')
        for id in ['S05','S06']:
            for width,height in [(390,844),(844,390),(1024,768)]:
                self.page.set_viewport_size(dict(width=width,height=height))
                self.page.evaluate("async()=>{await navigate('home','student');await installPhase();}")
                self.page.locator('#open-runner').click()
                f=self.page.frame_locator('iframe')
                f.locator('#runner-toggle').filter(has_text='ゲーム開始').wait_for()
                self.page.locator(f'#formal-stage-cards [data-choice="{id}"]').click()
                self.page.wait_for_function('id=>formalRunner.bridge.view.state.stageId===id', arg=id)
                f.locator('body').evaluate('()=>runnerClock.step(0)');f.locator('#runner-toggle').click()
                self.page.wait_for_function("formalRunner.session?.view.state.mode==='running'")
                self.assertEqual(self.page.evaluate('formalRunner.session.view.savedPlay.stageId'), id)
                f.locator('body').evaluate('()=>runnerClock.step(0)')
                events=[(t,'jump') for t in INPUTS[id]]+[(36.65 if id=='S05' else 41.0,'extension'),(39.85 if id=='S05' else 44.85,'goal')]
                for t,kind in sorted(events):
                    self.page.evaluate("""async t=>{while(formalRunner.session.view.state.elapsed<t-1e-9){
                      if(formalRunner.session.view.state.mode!=='running')throw Error('route stopped');
                      await formalRunner.bridge.advance(Math.min(1/120,t-formalRunner.session.view.state.elapsed));}}""",t)
                    if kind=='jump':
                        f.locator('#runner-jump').dispatch_event('pointerdown',dict(pointerType='touch',isPrimary=True,button=0))
                        self.assertIsNone(self.page.evaluate('formalRunner.session.view.state.supportId'))
                    else:
                        f.locator('body').evaluate('()=>runnerClock.step(0)')
                        self.page.evaluate("()=>{const host=document.querySelector('#runner-frame-host'),h=document.querySelector('main > header');scrollTo(0,scrollY+host.getBoundingClientRect().top-h.getBoundingClientRect().height-8);}")
                        if kind=='extension':
                            # Real iframe hide and re-entry freezes game seconds and all phases.
                            f.locator('body').evaluate("()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'));}")
                            self.page.wait_for_function("formalRunner.session.view.state.mode==='paused'")
                            before=self.page.evaluate('JSON.stringify(formalRunner.session.view.state)')
                            f.locator('body').evaluate("()=>{runnerClock.step(10000);Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'));runnerClock.step(20000);}")
                            self.assertEqual(self.page.evaluate('JSON.stringify(formalRunner.session.view.state)'),before)
                            f.locator('#runner-toggle').click();self.page.wait_for_function("formalRunner.session.view.state.mode==='running'");f.locator('body').evaluate('()=>runnerClock.step(0)')
                        if os.environ.get('RUNNER_CAPTURE'):
                            FOLDER.mkdir(parents=True,exist_ok=True);self.page.screenshot(path=str(FOLDER/f'{id.lower()}-{width}x{height}-{kind}.png'))
                self.page.evaluate("async()=>{while(formalRunner.session.view.state.mode==='running')await formalRunner.bridge.advance(1/60);}")
                self.assertEqual(self.page.evaluate('[formalRunner.session.view.savedPlay.stageVersion,formalRunner.session.view.savedPlay.score,formalRunner.session.view.savedPlay.result.reason]'),[8,100,'clear'])
                self.assertEqual(self.page.evaluate("async()=>(await readAll('coinSpends')).filter(s=>s.id===formalRunner.session.view.savedPlay.id).map(s=>s.amount)"),[30])


# Issue #211: test-only definitions; existing CI entry point also runs PR1 acceptance.
from runner_vertical_test import TRIAL as DYNAMIC_TRIAL
from runner_dynamic_cases import STAGES as DYNAMIC_STAGES, INPUTS as DYNAMIC_INPUTS

class RunnerDynamicTest(unittest.TestCase):
    setUpClass=classmethod(canvas.RunnerCanvasTest.setUpClass.__func__)
    tearDownClass=classmethod(canvas.RunnerCanvasTest.tearDownClass.__func__)
    model_runner=canvas.RunnerCanvasTest.model_runner
    manual_runner=canvas.RunnerCanvasTest.manual_runner
    open_runner=canvas.RunnerCanvasTest.open_runner
    assert_geometry=canvas.RunnerCanvasTest.assert_geometry
    assert_isolated=canvas.RunnerCanvasTest.assert_isolated
    def model(self):
        p,e,r=self.model_runner()
        p.evaluate('data=>{window.cases=data;window.trial=('+DYNAMIC_TRIAL+');}',DYNAMIC_STAGES)
        self.addCleanup(lambda:self.assert_isolated(p,e,r))
        return p
    def test_clear_and_individual_input_windows_30_60_120(self):
        self.assert_clear_and_individual_input_windows(['T01','T03','T04'])

    def assert_clear_and_individual_input_windows(self, stage_ids):
        rows=self.model().evaluate("""({plans,ids})=>cases.filter(s=>ids.includes(s.stageId)).flatMap(stage=>[30,60,120].map(hz=>{
          const inputs=plans[stage.stageId],r=trial(stage,inputs,hz),windows=inputs.map((t,i)=>{
            const good=v=>{const a=inputs.slice();a[i]=v;const r=trial(stage,a,hz);return r.reason==='clear'&&r.lives===2&&r.jumps.every(j=>j.ok);};
            let lo=t,hi=t;for(let n=1;n<=hz*.7&&good(t-n/hz);n++)lo=t-n/hz;
            for(let n=1;n<=hz*.7&&good(t+n/hz);n++)hi=t+n/hz;
            return {t,lo,hi,width:hi-lo};});return {id:stage.stageId,hz,r,windows};}))""",dict(plans=DYNAMIC_INPUTS,ids=stage_ids))
        for row in rows:
            self.assertEqual((row['r']['reason'],row['r']['lives']),('clear',2),row)
            self.assertTrue(all(j['ok'] for j in row['r']['jumps']),row)
            for w in row['windows']: self.assertGreaterEqual(w['width']+1e-8,.2,(row['id'],row['hz'],w))
        Path('/tmp/runner211-windows.json').write_text(json.dumps(rows,indent=2))
    def test_t04_opposite_neighbours_sequential_wave_and_mistakes(self):
        p=self.model()
        self.assertTrue(p.evaluate("""()=>{
          const m=runnerModel,s=m.createRunnerState(cases[2]),[a,b,...rest]=s.spikes,wave=rest.slice(0,3);
          const near=(a,b)=>{if(!Number.isFinite(a)||!Number.isFinite(b)||Math.abs(a-b)>1e-8)throw Error('motion relationship '+a+'/'+b);};
          near(a.period,b.period);near(a.height,b.height);near(a.amplitude,b.amplitude);
          near(Math.cos(b.phase-a.phase),-1);
          const h=(spike,t)=>{s.elapsed=t;return 470-m.spikeCenter(s,spike).y;};
          // Sample a complete cycle at matching elapsed times, including turning points.
          for(let i=0;i<=24;i++){
            const t=i*a.period/24;near(h(a,t)+h(b,t),2*a.height);
            const va=h(a,t+.0001)-h(a,t-.0001),vb=h(b,t+.0001)-h(b,t-.0001);
            near(va,-vb);if(Math.abs(va)>1e-8&&va*vb>=0)throw Error('same direction');
          }
          near(h(a,3),40);near(h(b,5.4),160);
          wave.forEach((spike,i)=>near(h(spike,6.5+i*1.6),[40,145,145][i]));
          const delay=.8;
          for(let i=1;i<wave.length;i++){
            const prev=wave[i-1],next=wave[i];near(prev.period,2.4);near(next.period,prev.period);
            near(next.height,prev.height);near(next.amplitude,prev.amplitude);
            near(next.phase-prev.phase,-2*Math.PI/3);
            if(next.x<=prev.x)throw Error('wave order');
            for(let n=0;n<=24;n++)near(h(next,n*.1+delay),h(prev,n*.1));
          }
          // Peaks travel left to right at 7.7, 8.5, 9.3 seconds.
          wave.forEach((spike,i)=>near(h(spike,7.7+i*delay),180));
          return true;
        }"""))
        rows=p.evaluate("""plans=>[30,60,120].flatMap(hz=>plans.map((_,i)=>{
          const inputs=plans.filter((_,j)=>j!==i);return {hz,omitted:i,r:trial(cases[2],inputs,hz)};
        }))""",DYNAMIC_INPUTS['T04'])
        for row in rows: self.assertLess(row['r']['lives'],2,row)

    def test_representative_mistakes_and_visible_warning(self):
        p=self.model()
        rows=p.evaluate("""()=>[
          trial(cases[0],[]),trial(cases[0],[2.55,5.55]),
          trial(cases[1],[3.55,7.55]),trial(cases[1],[]),trial(cases[2],[])]""")
        for r in rows: self.assertLess(r['lives'],2,r)
        visible=p.evaluate("""()=>cases[1].fallingRocks.map(r=>{
          const s=runnerModel.createRunnerState(cases[1]);s.mode='running';let visible=0;
          while(s.elapsed<r.fallStartTime){const dt=Math.min(1/120,r.fallStartTime-s.elapsed),p=runnerModel.fallingRockPosition(s,r);
            if(p.phase==='warning'&&p.x-32>=0&&p.x+32<=960)visible+=dt;runnerModel.updateRunner(s,dt);}return visible;})""")
        for t in visible: self.assertGreaterEqual(t,1.49)
    def test_position_drawing_legacy_bird_and_rock_boundaries(self):
        self.assertTrue(self.model().evaluate("""()=>{
          const m=runnerModel,s=m.createRunnerState(cases[1]),r=cases[1].fallingRocks[0];
          const arcs=[],lines=[],ctx=new Proxy({arc(...a){arcs.push(a)},moveTo(...a){lines.push(a)}},{get:(o,k)=>o[k]??(()=>{}),set:(o,k,v)=>(o[k]=v,true)});
          for(const t of [0,2.1,3.6,3.975,4.35,10]){
            s.elapsed=t;s.distance=r.x;const p=m.fallingRockPosition(s,r);arcs.length=0;m.drawFallingRock(ctx,s,r);
            const expected=t<2.1?'hidden':t<3.6?'warning':t<4.35?'falling':'landed';
            if(p.phase!==expected)throw Error('phase '+t);
            if(expected==='hidden'&&arcs.length)throw Error('hidden drawing');
            if(expected==='falling'||expected==='landed'){
              if(arcs[0][0]!==p.x||arcs[0][1]!==p.y)throw Error('rock draw position');
              // Put the character exactly at the collision boundary; this is a geometry unit test.
              s.distance=r.x;s.feetY=p.y+43+r.radius+28;
              if(!m.touchesFallingRock(s,r))throw Error('boundary');s.feetY+=.001;
              if(m.touchesFallingRock(s,r))throw Error('outside');
            }else {s.feetY=p.y+43;if(m.touchesFallingRock(s,r))throw Error('early collision');}
          }
          for(const speed of [undefined,0,120])for(const t of [0,.5,2.4]){
            s.elapsed=t;s.distance=200*t;const b={x:960,height:100,speed};
            const a=m.birdCenter(s,b),z=m.birdCenter(s,{...b,amplitude:0});
            if(JSON.stringify(a)!==JSON.stringify(z)||a.x!==186+960-s.distance-(speed??0)*t||a.y!==370)throw Error('legacy');
            const paint=b=>{arcs.length=0;lines.length=0;m.drawBird(ctx,s,b);return JSON.stringify([arcs,lines]);};
            if(paint(b)!==paint({...b,amplitude:0}))throw Error('legacy drawing');
          }
          s.elapsed=1;s.distance=0;const b=cases[0].birds[0],p=m.birdCenter(s,b);s.distance=400;
          const q=m.birdCenter(s,b);arcs.length=0;m.drawBird(ctx,s,b);
          if(arcs[0][0]!==q.x||arcs[0][1]!==q.y||p.y!==470-b.height-b.amplitude*Math.sin(2*Math.PI/b.period+b.phase))throw Error('bird draw');
          // Real Canvas catches clipping/paint errors that a call recorder cannot detect.
          const canvas=document.createElement('canvas');canvas.width=960;canvas.height=540;
          const real=canvas.getContext('2d');s.elapsed=1;s.distance=400;
          const paint=b=>{real.clearRect(0,0,960,540);m.drawBird(real,s,b);return canvas.toDataURL();};
          const plain={...b,amplitude:0};
          if(paint(plain)!==paint({...plain,amplitude:undefined})||paint(b)===paint(plain))throw Error('real bird paint');
          const center=m.birdCenter(s,b);paint(b);
          if(real.getImageData(center.x,center.y,1,1).data[3]===0)throw Error('clipped bird');
          return true;
        }"""))
    def test_test_only_restore_pause_retry_and_next_step(self):
        p=self.model()
        # Replace the stage lookup only in a test-served module. Production restore/getStage stay unchanged.
        source=(canvas.ROOT/'runner/game.js').read_text().replace('const stage=getStage(play.stageId,play.stageVersion);',
            'const stage=globalThis.dynamicTestStages.find(s=>s.stageId===play.stageId&&s.stageVersion===play.stageVersion) ?? getStage(play.stageId,play.stageVersion);')
        p.route('**/runner/dynamic-test.js',lambda route:route.fulfill(status=200,content_type='text/javascript',body=source))
        p.evaluate("p=>globalThis.dynamicTestInputs=p",DYNAMIC_INPUTS)
        self.assertTrue(p.evaluate("""async()=>{
          globalThis.dynamicTestStages=cases;
          const m=await import('./dynamic-test.js'),original=runnerModel;
          for(const stage of cases){const s=m.createRunnerState(stage);s.mode='running';
            let n=0;const plans=globalThis.dynamicTestInputs[stage.stageId];
            for(const target of [1,2.5,3.6,4,4.5,7.5,8.3]){
              while(s.elapsed<target-1e-9){if(n<plans.length&&s.elapsed+1e-9>=plans[n]){m.startJump(s);n++;}m.updateRunner(s,Math.min(1/120,target-s.elapsed));}
              const play={stageId:stage.stageId,stageVersion:1,characterId:'shiba',score:s.score,snapshot:m.snapshotRunner(s)};
              try{original.restoreRunner(play);throw Error('unknown stage accepted');}catch(e){if(e.message==='unknown stage accepted')throw e;}
              const r=m.restoreRunner(play);s.mode='paused';const before=JSON.stringify(s);m.updateRunner(s,100);
              if(JSON.stringify(s)!==before)throw Error('pause');
              m.resumeRunner(s);m.resumeRunner(r);m.updateRunner(s,.01);m.updateRunner(r,.01);
              if(JSON.stringify(s)!==JSON.stringify(r))throw Error('next step '+stage.stageId);
              const bad=structuredClone(play);bad.snapshot.extra=1;
              try{m.restoreRunner(bad);throw Error('extra accepted');}catch(e){if(e.message==='extra accepted')throw e;}
            }
            const retry=m.createRunnerState(s),fresh=m.createRunnerState(stage);
            if(JSON.stringify(retry)!==JSON.stringify(fresh))throw Error('retry');
          }return true;
        }"""))

    def test_all_published_definitions_unchanged(self):
        import hashlib
        # Issue #225で正式化したS07/S08を含む公開カタログ全体を固定する。
        self.assertEqual(hashlib.sha256((canvas.ROOT/'runner/stages.js').read_bytes()).hexdigest(),
                         '6778187546c6106030c5079a53d74b785f4379227c2baab21ca2e568ae378450')

    def test_touch_warning_hide_resume_and_rotation(self):
        for width,height in [(390,844),(844,390),(1024,768)]:
            p,e,r=self.open_runner(width,height,setup=canvas.MANUAL_FRAMES,course=DYNAMIC_STAGES[1],probe=True)
            self.addCleanup(lambda p=p,e=e,r=r:self.assert_isolated(p,e,r))
            p.evaluate('runnerClock.step(0)');p.locator('#runner-toggle').click()
            p.evaluate('runnerClock.step(0);runnerClock.advance(2500)')
            p.locator('#runner-toggle').click()
            image=p.locator('#runner-canvas').evaluate('c=>c.toDataURL()')
            p.evaluate("""()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});document.dispatchEvent(new Event('visibilitychange'));runnerClock.step(10000);
              Object.defineProperty(document,'hidden',{configurable:true,get:()=>false});document.dispatchEvent(new Event('visibilitychange'));runnerClock.step(20000);}""")
            self.assertEqual(p.locator('#runner-canvas').evaluate('c=>c.toDataURL()'),image)
            self.assertEqual(p.locator('#runner-toggle').inner_text(),'再開')
            p.locator('#runner-toggle').click();p.evaluate('runnerClock.step(20000)')
            p.locator('#runner-jump').dispatch_event('pointerdown',dict(isPrimary=True,button=0,pointerType='touch'))
            self.assertEqual(p.evaluate('runnerJumpProbe.calls'),1)
            self.assertAlmostEqual(p.evaluate('runnerJumpProbe.state.elapsed'),2.5)
            p.evaluate("dispatchEvent(new Event('orientationchange'));runnerClock.step(30000)")
            self.assertEqual(p.locator('#runner-toggle').inner_text(),'再開')
            self.assertAlmostEqual(p.evaluate('runnerJumpProbe.state.elapsed'),2.5)


class RunnerLiftTest(unittest.TestCase):
    setUpClass = classmethod(canvas.RunnerCanvasTest.setUpClass.__func__)
    tearDownClass = classmethod(canvas.RunnerCanvasTest.tearDownClass.__func__)
    model_runner = canvas.RunnerCanvasTest.model_runner
    manual_runner = canvas.RunnerCanvasTest.manual_runner
    open_runner = canvas.RunnerCanvasTest.open_runner
    assert_isolated = canvas.RunnerCanvasTest.assert_isolated
    assert_geometry = canvas.RunnerCanvasTest.assert_geometry

    def model(self):
        p, errors, requests = self.model_runner()
        self.addCleanup(lambda: self.assert_isolated(p, errors, requests))
        p.evaluate('()=>{' + PROBE + ';window.probe=extensionProbe(runnerModel);}')
        return p

    def test_routes_and_input_windows(self):
        rows = self.model().evaluate("""({stages,plans})=>stages.flatMap(stage=>[30,60,120].map(hz=>{
          const m=runnerModel, inputs=plans[stage.stageId], supports=[...stage.lifts,...stage.crumbling].map(l=>l.id);
          const good=r=>r.reason==='clear'&&r.lives===2&&r.score===20&&
            r.jumps.length===inputs.length&&r.jumps.every(j=>j.ok)&&
            JSON.stringify(r.landings.filter(l=>l.support!=='ground').map(l=>l.support))===JSON.stringify(supports)&&
            r.collapses.length===stage.crumbling.length;
          let peak=0;
          const baseline=probe.run(stage,inputs,hz,s=>{peak=Math.max(peak,m.GROUND_Y-s.feetY);});
          if(!good(baseline)||peak>m.GROUND_Y-m.CHARACTER_SET.maxSize)throw Error(JSON.stringify({baseline,peak}));
          const windows=inputs.map((t,i)=>{
            const passes=v=>{const a=inputs.slice();a[i]=v;return a.every((v,j)=>!j||v>a[j-1])&&good(probe.run(stage,a,hz));};
            let lo=t,hi=t;
            for(let n=1;n<=hz*.7&&passes(t-n/hz);n++)lo=t-n/hz;
            for(let n=1;n<=hz*.7&&passes(t+n/hz);n++)hi=t+n/hz;
            return {t,lo,hi,width:hi-lo};
          });
          const without=probe.run({...stage,lifts:[],course:stage.course.filter(e=>e.type!=='platform'),
            crumbling:[]},inputs,hz);
          if(without.score!==0)throw Error('high stars reachable without platforms');
          if(stage.stageId==='T02'){
            for(const lift of stage.lifts){
              const contact=baseline.landings.find(l=>l.support===lift.id);
              const stop=lift.startTime+(lift.maxHeight-lift.minHeight)/lift.speed;
              if(!(contact.t>lift.startTime&&contact.t<stop))throw Error('landing outside first moving leg');
            }
          }else{
            if(baseline.jumps[1].support!==stage.lifts[0].id||baseline.jumps[2].support!==stage.lifts[1].id)
              throw Error('transfer bypass');
            if(probe.run(stage,inputs.slice(0,-1),hz).lives>=2)throw Error('bird bypass');
          }
          return {id:stage.stageId,hz,windows};
        }))""", dict(stages=LIFT_STAGES, plans=LIFT_INPUTS))
        for row in rows:
            for window in row['windows']:
                self.assertGreaterEqual(window['width'] + 1e-8, .20, row)
        capture('lift-windows.json', rows)

    def test_turn_landing_and_release_inside_single_substep(self):
        self.assertTrue(self.model().evaluate("""()=>{
          const m=runnerModel;
          const near=(a,b)=>{if(Math.abs(a-b)>1e-8)throw Error(a+' != '+b);};
          const setup=(feetY,velocityY)=>{
            const s=m.createRunnerState({goalDistance:1000,
              course:[{at:-3.61,type:'platform',width:320}],
              lifts:[{id:0,mode:'cycle',minHeight:100,maxHeight:180,startTime:0,speed:160}]});
            s.mode='running';m.updateRunner(s,.498);
            Object.assign(s,{feetY,velocityY,supportId:null});
            return s;
          };
          // At .5 the top reverses at y=290. These contacts bracket that instant.
          for(const [feet,velocity,land] of [[290.12,0,true],[288.9,280,true],[289.94,0,false],[295,-40,false]]){
            const s=setup(feet,velocity);
            m.updateRunner(s,.008);
            if((s.supportId===0)!==land)throw Error('relative crossing '+feet);
            if(land){near(s.feetY,290+.006*160);near(s.velocityY,0);}
          }
          const s=setup(0,0),o=s.objects[0],g=s.jump.gravity;
          s.supportId=0;s.feetY=m.platformBounds(o,s).top;
          o.x=m.CHARACTER_X-m.PLATFORM.footHalfWidth-o.width/2+s.speed*.004;
          const jump=structuredClone(s);
          if(!m.startJump(jump))throw Error('jump');
          near(jump.jumpOriginY,s.feetY);near(jump.velocityY,-s.jump.initialVelocity);
          m.updateRunner(s,.008);
          if(s.supportId!==null||s.airAction!=='fall')throw Error('edge release');
          near(s.jumpOriginY,290+.002*160);
          near(s.velocityY,g*.004);
          near(s.feetY,s.jumpOriginY+g*.004**2/2);
          return true;
        }"""))

    def test_restore_and_next_step_from_lift_air_and_edge(self):
        p = self.model()
        signature = 'const stage=getStage(play.stageId,play.stageVersion);'
        source = (canvas.ROOT / 'runner/game.js').read_text()
        self.assertIn(signature, source)
        source = source.replace(signature, '''const stage=globalThis.liftTestStages.find(
          s=>s.stageId===play.stageId&&s.stageVersion===play.stageVersion) ?? getStage(play.stageId,play.stageVersion);''')
        p.route('**/runner/lift-test.js', lambda route: route.fulfill(
            status=200, content_type='text/javascript', body=source))
        self.assertTrue(p.evaluate("""async({stages,plans})=>{
          globalThis.liftTestStages=stages;
          const m=await import('./lift-test.js'),snapshot=s=>JSON.stringify(m.snapshotRunner(s));
          const reject=(fn,play,msg)=>{try{fn(play);}catch(e){if(!e.message.includes(msg))throw e;return;}throw Error('accepted '+msg);};
          for(const stage of stages){
            if(runnerModel.getStage(stage.stageId,1))throw Error('test stage registered');
            const seen=new Set();
            probe.run(stage,plans[stage.stageId],120,s=>{
              const type=typeof s.supportId==='number'&&s.lifts.some(l=>l.id===s.supportId)?'lift':
                s.supportId===null?s.airAction:null;
              if(!type||seen.has(type)||type==='fall'&&s.jumpOriginY===m.GROUND_Y)return;
              seen.add(type);
              const play={stageId:stage.stageId,stageVersion:1,characterId:'shiba',score:s.score,snapshot:m.snapshotRunner(s)};
              reject(runnerModel.restoreRunner,play,'正確に再開');
              if('lifts' in play.snapshot)throw Error('lift serialized');
              const r=m.restoreRunner(play), original=structuredClone(s);
              original.mode='paused';
              if(snapshot(r)!==snapshot(original))throw Error('snapshot restore');
              m.updateRunner(r,20);
              if(snapshot(r)!==snapshot(original))throw Error('paused time advanced');
              m.resumeRunner(r);m.resumeRunner(original);
              m.updateRunner(r,.013);m.updateRunner(original,.013);
              if(snapshot(r)!==snapshot(original))throw Error('next step '+type);
              const bad=structuredClone(play);bad.snapshot.objects[0].liftHeight=100;
              reject(m.restoreRunner,bad,'コース状態');
              if(type==='lift'){
                const o=s.objects.find(o=>o.id===s.supportId);
                if(Math.abs(m.shadowY(s)-s.feetY)>1e-8)throw Error('shadow height');
                const bad=structuredClone(play);bad.snapshot.elapsed+=.1;
                reject(m.restoreRunner,bad,'足場状態');
                if(Math.abs(m.platformBounds(o,s).top-s.feetY)>1e-8)throw Error('support height');
              }
              if(snapshot(m.createRunnerState(s))!==snapshot(m.createRunnerState(stage)))
                throw Error('retry snapshot');
            });
            if(seen.size!==3)throw Error('missing state '+stage.stageId+' '+[...seen]);
          }
          return true;
        }""", dict(stages=LIFT_STAGES, plans=LIFT_INPUTS)))

    def test_lift_canvas_touch_hide_resume_rotation_and_retry(self):
        # A short UI run reaches retry without replaying the full model route.
        course = {**LIFT_STAGES[0], 'goalDistance': 630}
        for width, height in [(390,844), (844,390), (1024,768)]:
            p, errors, requests = self.open_runner(width, height, setup=canvas.MANUAL_FRAMES,
                                                   course=course, probe=True)
            self.addCleanup(lambda p=p,e=errors,r=requests: self.assert_isolated(p,e,r))
            toggle = p.locator('#runner-toggle')
            jump = p.locator('#runner-jump')
            p.evaluate('runnerClock.step(0)')
            self.assert_geometry(p)
            toggle.click()
            p.evaluate('runnerClock.step(0);runnerClock.advance(1550)')
            jump.dispatch_event('pointerdown', dict(isPrimary=True, button=0, pointerType='touch'))
            p.evaluate('runnerClock.advance(1000)')
            self.assertAlmostEqual(p.evaluate('runnerJumpProbe.state.elapsed'), 2.55)
            self.assertEqual(p.evaluate('runnerJumpProbe.state.supportId'), 0)
            self.assertAlmostEqual(p.evaluate('runnerClock.snapshot().platforms.find(p=>p.x<186&&p.x+p.width>186).y'),
                                   p.evaluate('runnerJumpProbe.state.feetY'))
            toggle.click()
            p.evaluate('runnerClock.advance(1000)')
            self.assertAlmostEqual(p.evaluate('runnerJumpProbe.state.elapsed'), 2.55)
            toggle.click()
            p.evaluate("""()=>{Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});
              document.dispatchEvent(new Event('visibilitychange'));runnerClock.advance(3000);
              delete document.hidden;document.dispatchEvent(new Event('visibilitychange'));runnerClock.advance(3000);}""")
            self.assertAlmostEqual(p.evaluate('runnerJumpProbe.state.elapsed'), 2.55)
            toggle.click()
            p.evaluate('runnerClock.advance(300);dispatchEvent(new Event("orientationchange"))')
            self.assertEqual(toggle.inner_text(), '再開')
            self.assertGreater(p.evaluate('runnerJumpProbe.state.elapsed'), 2.55)
            p.set_viewport_size(dict(width=height, height=width))
            p.evaluate('async()=>{await runnerClock.settle();runnerClock.advance(30);}')
            self.assert_geometry(p)
            p.evaluate('runnerClock.advance(1000)')
            self.assertLess(p.evaluate('runnerJumpProbe.state.elapsed'), 2.86)
            toggle.click()
            p.evaluate('runnerClock.advance(500,30)')
            self.assertEqual(toggle.inner_text(), 'もう一度')
            # The manual frame clock owns the transition. Trigger the real retry handler
            # without relying on Playwright's animation-frame stability polling.
            toggle.dispatch_event('click')
            jump.dispatch_event('pointerdown', dict(isPrimary=True, button=0, pointerType='touch'))
            self.assertEqual(p.evaluate('runnerJumpProbe.state.elapsed'), 0)
            self.assertEqual(p.evaluate('runnerJumpProbe.state.lifts.length'), 3)
