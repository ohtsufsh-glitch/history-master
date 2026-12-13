"""PR #200 review: real formal UI and deterministic lock scheduling; synthetic DB only."""
import unittest
import test_game_reset_test as base

class GameResetReviewTest(unittest.TestCase):
    setUpClass=classmethod(base.GameResetTest.setUpClass.__func__)
    tearDownClass=classmethod(base.GameResetTest.tearDownClass.__func__)
    setUp=base.GameResetTest.setUp
    tearDown=base.GameResetTest.tearDown
    ready=base.GameResetTest.ready
    install=base.GameResetTest.install
    snapshot=base.GameResetTest.snapshot
    reset=base.GameResetTest.reset

    def test_pet_reconnect_waits_for_shared_lease_and_re_adopts(self):
        self.install();self.page.evaluate("navigate('pet','test')")
        f=self.page.frame_locator('#pet iframe')
        f.locator('#stroke').wait_for()
        self.page.wait_for_function('petPending===0')
        self.page.evaluate("""()=>{
          window.oldBridge=connectFormalPet(formalPet.frame.contentWindow);
          window.originalLease=acquireAppLease;
          acquireAppLease=async()=>{window.reacquiring=true;await new Promise(r=>window.finishLease=r);return originalLease()};
          window.newConnections=[];
          const connect=connectFormalPet;
          window.connectFormalPet=source=>{try{const b=connect(source);newConnections.push({ok:true,resetting});return b}catch(e){newConnections.push({ok:false,resetting});throw e}};
          document.querySelector('#test-pet-reset').click();
        }""")
        self.page.wait_for_function('window.reacquiring')
        # Force the browser to finish any iframe startup while shared lease completion is held.
        # Before the fix this is the newly rendered iframe and its one-shot bridge is null.
        if self.page.evaluate("formalPet!==null"):
            self.page.wait_for_function("newConnections.length>0")
        self.assertEqual(self.page.evaluate('newConnections'),[],'new iframe must not connect before shared lease reacquisition')
        self.page.evaluate('finishLease()')
        self.page.wait_for_function('!resetting&&!gameResetOperation')
        f.locator('[data-adopt="shiba"]').click()
        f.locator('#stroke').wait_for(state='visible')
        self.page.wait_for_function("formalPet.frame.contentDocument.querySelector('#stroke')?.disabled===false")
        self.assertTrue(self.page.evaluate('newConnections.every(c=>c.ok&&!c.resetting)'))
        self.assertTrue(self.page.evaluate("async()=>{try{await oldBridge.transact('adopt-free','bear');return false}catch{return true}}"))

    def test_lock_api_failure_does_not_block_learning_or_normal_pet(self):
        for mode in ['unsupported','sync','reject','timeout']:
            with self.subTest(mode=mode):
                ctx=self.browser.new_context(viewport={'width':1180,'height':820},has_touch=True)
                try:
                    body={'unsupported':'undefined', 'sync':"{request(){throw new Error('synthetic sync lock failure')}}", 'reject':"{request(){return Promise.reject(new Error('synthetic rejected lock'))}}", 'timeout':"{request(name,options,callback){window.lateLock=callback;return new Promise(()=>{})}}"}[mode]
                    ctx.add_init_script("Object.defineProperty(navigator,'locks',{configurable:true,value:"+body+"})")
                    page=ctx.new_page();errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    page.on('dialog',lambda d:d.accept());page.goto(self.url);page.wait_for_function('appReady',timeout=12000)
                    self.assertEqual(page.evaluate('appLeaseState.status'),'unsupported' if mode=='unsupported' else 'failed')
                    if mode=='timeout':
                        page.evaluate('lateLock({})')
                        self.assertEqual(page.evaluate('appLeaseState.status'),'failed')
                    page.locator('#era-list button').first.click()
                    page.wait_for_function("!document.querySelector('#quiz').classList.contains('hidden')")
                    page.evaluate("navigateHome('student')");page.click('#open-pet')
                    f=page.frame_locator('#pet iframe');f.locator('[data-adopt="shiba"]').click()
                    f.locator('#stroke').wait_for();page.wait_for_function("formalPet.frame.contentDocument.querySelector('#stroke')?.disabled===false")
                    page.evaluate("navigate('pet','test')")
                    page.frame_locator('#pet iframe').locator('[data-adopt="shiba"]').wait_for()
                    page.wait_for_function('petPending===0')
                    page.evaluate('closeFormalPet()')
                    before=page.evaluate('snapshotAllStores()')
                    page.evaluate("resetTestGame('pet')")
                    self.assertIn('ロック',page.locator('#test-pet-status').inner_text())
                    self.assertEqual(before,page.evaluate('snapshotAllStores()'))
                    self.assertEqual(errors,[])
                finally:ctx.close()

    def test_exclusive_failure_and_timeout_roll_back_and_unlock_controls(self):
        for mode in ['sync','reject','timeout']:
            with self.subTest(mode=mode):
                self.install();self.page.evaluate("navigate('arcade','test')")
                self.page.evaluate("""mode=>{
                  window.nativeRequest=navigator.locks.request.bind(navigator.locks);
                  navigator.locks.request=(name,options,callback)=>{
                    if(options.ifAvailable){
                      if(mode==='sync')throw Error('synthetic exclusive sync');
                      if(mode==='reject')return Promise.reject(Error('synthetic exclusive rejection'));
                      window.lateExclusive=callback;return new Promise(()=>{});
                    }
                    return nativeRequest(name,options,callback);
                  };
                }""",mode)
                before=self.snapshot();self.assertIn('初期化していません',self.reset('arcade'))
                self.assertEqual(before,self.snapshot())
                self.assertEqual(self.page.evaluate("[appLeaseState.status,resetting,!!gameResetOperation,document.querySelector('#arcade').inert,document.querySelector('#test-arcade-reset').disabled]"),['shared',False,False,False,False])
                if mode=='timeout':
                    self.page.evaluate('lateExclusive({})');self.assertEqual(before,self.snapshot())
                self.page.evaluate('()=>{navigator.locks.request=nativeRequest}')

    def test_shared_reacquire_failure_after_commit_still_reconnects(self):
        for mode in ['sync','reject','timeout']:
            with self.subTest(mode=mode):
                self.install();self.page.evaluate("navigate('pet','test')")
                self.page.frame_locator('#pet iframe').locator('#stroke').wait_for()
                self.page.wait_for_function('petPending===0')
                self.page.evaluate("""mode=>{
                  window.nativeRequest=navigator.locks.request.bind(navigator.locks);
                  navigator.locks.request=(name,options,callback)=>{
                    if(options.mode==='shared'){
                      if(mode==='sync')throw Error('synthetic reacquire sync');
                      if(mode==='reject')return Promise.reject(Error('synthetic reacquire rejection'));
                      window.lateShared=callback;return new Promise(()=>{});
                    }
                    return nativeRequest(name,options,callback);
                  };
                }""",mode)
                self.assertIn('初期化は完了',self.reset('pet'))
                self.assertEqual(self.page.evaluate('appLeaseState.status'),'reacquire-failed')
                f=self.page.frame_locator('#pet iframe');f.locator('[data-adopt="shiba"]').click()
                self.page.wait_for_function("formalPet.frame.contentDocument.querySelector('#stroke')?.disabled===false")
                self.page.evaluate('closeFormalPet()')
                before=self.snapshot();self.assertIn('ロック',self.reset('pet'));self.assertEqual(before,self.snapshot())
                if mode=='timeout':
                    self.page.evaluate('lateShared({})');self.assertEqual(self.page.evaluate('appLeaseState.status'),'reacquire-failed')
                self.page.evaluate('navigator.locks.request=nativeRequest;acquireAppLease()')
                self.page.wait_for_function("appLeaseState.status==='shared'")

    def test_navigation_during_reacquire_preserves_new_profile_session(self):
        self.install();self.page.evaluate("navigate('pet','test')")
        self.page.frame_locator('#pet iframe').locator('#stroke').wait_for();self.page.wait_for_function('petPending===0')
        self.page.evaluate("""()=>{
          window.originalLease=acquireAppLease;
          acquireAppLease=async(...args)=>{window.reacquiring=true;await new Promise(r=>window.finishLease=r);return originalLease(...args)};
          document.querySelector('#test-pet-reset').click();
        }""")
        self.page.wait_for_function('window.reacquiring')
        self.page.evaluate("()=>{window.newRoute=navigate('pet','student')}")
        self.page.wait_for_function("profile==='student'")
        self.page.evaluate('finishLease()')
        self.page.evaluate('newRoute');self.page.wait_for_function('!gameResetOperation')
        self.assertEqual(self.page.evaluate('[profile,formalPet.profile,formalPet.active]'),['student','student',True])
        self.page.wait_for_function("formalPet.frame.contentDocument.querySelector('#stroke')?.disabled===false")
        self.assertFalse(self.page.evaluate("formalPet.frame.contentDocument.querySelector('#save-status').textContent.includes('学習ホーム')"))

    def test_rejected_startup_lock_keeps_app_ready(self):
        ctx=self.browser.new_context()
        try:
            ctx.add_init_script("Object.defineProperty(navigator,'locks',{value:{request(){return Promise.reject(Error('synthetic startup rejection'))}}})")
            page=ctx.new_page();page.goto(self.url)
            page.wait_for_function('appReady',timeout=7000)
            self.assertTrue(page.locator('#home').is_visible())
        finally:ctx.close()

    def test_navigation_while_runner_save_waits_keeps_new_route(self):
        self.install();self.page.evaluate("navigate('runner','test')")
        f=self.page.frame_locator('#runner iframe')
        f.locator('#runner-toggle').filter(has_text='ゲーム開始').click()
        self.page.wait_for_function("formalRunner.session?.view.state.mode==='running'")
        f.locator('#runner-toggle').click()
        self.page.wait_for_function("formalRunner.session?.view.state.mode==='paused'")
        self.page.evaluate("""()=>{
          window.oldRunner=formalRunner;
          const close=oldRunner.session.close;
          const gate=new Promise(r=>window.finishFlush=r);
          oldRunner.session.close=async()=>{window.flushWaiting=true;await gate;return close()};
          document.querySelector('#test-runner-reset').click();
        }""")
        self.page.wait_for_function('window.flushWaiting')
        self.page.evaluate("()=>{window.newRoute=navigate('runner','student')}")
        self.page.evaluate('finishFlush()')
        self.page.evaluate('newRoute')
        self.page.wait_for_function('!resetting&&!gameResetOperation')
        self.assertEqual(self.page.evaluate('[profile,formalRunner!==oldRunner,formalRunner.frame.isConnected]'),['student',True,True])
        self.page.frame_locator('#runner iframe').locator('#runner-toggle').filter(has_text='ゲーム開始').wait_for()

    def test_new_iframe_connects_before_ui_completion_without_reviving_old(self):
        self.install();self.page.evaluate("navigate('pet','test')")
        self.page.frame_locator('#pet iframe').locator('#stroke').wait_for();self.page.wait_for_function('petPending===0')
        self.page.evaluate("""()=>{
          window.oldBridge=connectFormalPet(formalPet.frame.contentWindow);
          const render=renderFormalPet;
          renderFormalPet=async(...args)=>{await render(...args);window.renderHeld=true;await new Promise(r=>window.finishRender=r)};
          window.connections=[];const connect=connectFormalPet;
          window.connectFormalPet=source=>{const b=connect(source);connections.push({resetting,busy:!!gameResetOperation});return b};
          document.querySelector('#test-pet-reset').click();
        }""")
        self.page.wait_for_function('window.renderHeld&&window.connections.length>0')
        self.assertTrue(self.page.evaluate('connections.every(c=>!c.resetting&&c.busy)'))
        self.assertTrue(self.page.evaluate("document.querySelector('#pet').inert"))
        # Bridge connectivity is permitted here, but maintenance stays locked until render completion.
        self.assertEqual(self.page.evaluate("""async()=>{
          const snapshot=snapshotAllStores,confirm=window.confirm;let snapshots=0,confirmations=0;
          snapshotAllStores=async()=>{snapshots++;return snapshot()};
          window.confirm=()=>{confirmations++;return true};
          try{await exportBackup();await applySelectedReset();await applyFullReset();await applyRestore();}
          finally{snapshotAllStores=snapshot;window.confirm=confirm;}
          return [snapshots,confirmations,resetting,!!gameResetOperation];
        }"""),[0,0,False,True])
        self.assertTrue(self.page.evaluate("async()=>{try{await oldBridge.transact('load');return false}catch{return true}}"))
        self.page.evaluate('finishRender()');self.page.wait_for_function('!resetting&&!gameResetOperation')
        self.page.frame_locator('#pet iframe').locator('[data-adopt="shiba"]').click()
        self.page.wait_for_function("formalPet.frame.contentDocument.querySelector('#stroke')?.disabled===false")
