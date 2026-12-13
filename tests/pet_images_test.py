"""Real approved images and failure injection; runs in Chromium and Playwright WebKit."""
import unittest
import pet_phase1_test as pet
import pet_phase4b_test as phase4b

class PetImagesTest(unittest.TestCase):
    setUpClass=classmethod(pet.PetBrowserTest.setUpClass.__func__)
    tearDownClass=classmethod(pet.PetBrowserTest.tearDownClass.__func__)
    tearDown=pet.PetBrowserTest.tearDown
    settle=pet.PetBrowserTest.settle
    step=pet.PetBrowserTest.step
    record=phase4b.Phase4BTest.record
    put=phase4b.Phase4BTest.put
    call=phase4b.Phase4BTest.call
    three=phase4b.Phase4BTest.three
    expose=phase4b.Phase4BTest.expose
    reset_live=phase4b.Phase4BTest.reset_live
    adopt_live=phase4b.Phase4BTest.adopt_live

    def setUp(self):
        pet.PetBrowserTest.setUp(self)
        self.expose()

    def reload(self):
        self.page.reload(wait_until='domcontentloaded')
        self.page.wait_for_function('window.__careIdle?.()',polling=10)
        self.wait_images();self.step(.01)

    def wait_images(self):
        self.page.wait_for_function("window.__residents && [...__residents.values()].every(e=>e.imageStatus==='ready'||e.imageStatus==='failed')",polling=10)

    def test_loading_names_and_shop_wait_for_actual_residents(self):
        self.assertIn('role="status">ペットを呼んでいます…', (pet.ROOT/'pet/index.html').read_text())
        self.three(); full=self.record()
        names={'shiba':'しば犬','sloth':'なまけもの','bear':'くま'}
        for ids in [('shiba',),('sloth',),('bear',),('shiba','sloth'),('shiba','sloth','bear')]:
            with self.subTest(ids=ids):
                record={**full,'pets':{id:full['pets'][id] for id in ids},'selectedPetId':ids[0]}
                self.put(record)
                pending=[]
                self.page.route('**/assets/pet/**',lambda r:pending.append(r))
                self.page.reload(wait_until='domcontentloaded');self.settle()
                text='・'.join(names[id] for id in ids)+'を呼んでいます…'
                self.page.wait_for_function('text=>document.querySelector("#loading").textContent===text',arg=text)
                self.assertTrue(self.page.locator('#loading').is_visible())
                self.page.locator('#food').evaluate('e=>e.click()')
                for id in ids:
                    self.page.select_option('#shop-target',id,force=True)
                    self.assertEqual(self.page.locator('.item-reason').first.inner_text(),names[id]+'を呼んでいます…少し待ってね。')
                    self.assertTrue(self.page.locator('#items button').first.is_disabled())
                self.page.locator('#shop').evaluate('e=>e.close()')
                self.page.unroute('**/assets/pet/**')
                for route in pending:route.continue_()
                self.wait_images();self.step(.01)
                self.assertTrue(self.page.locator('#loading').is_hidden())
                self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_first_sleep_hides_overlay_while_other_pet_is_still_unseen(self):
        self.three(); self.expose()
        pending=[]
        def hold(route):
            if '/shiba/sleep.webp' in route.request.url: route.continue_()
            else: pending.append(route)
        self.page.route('**/assets/pet/**',hold)
        self.page.reload(wait_until='domcontentloaded')
        self.page.wait_for_function("window.__residents?.get('shiba')?.partialImages.sleep",polling=10)
        self.step(.01)
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),1)
        self.assertTrue(self.page.locator('#loading').is_hidden())
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.assertNotIn('読み込み',self.page.locator('#status').text_content())
        self.assertIn('画像を準備しています',self.page.locator('#image-loading-status').text_content())
        self.page.unroute('**/assets/pet/**')
        for r in pending:r.continue_()
        self.wait_images();self.step(.01)
        self.assertTrue(self.page.locator('#loading').is_hidden())

    def test_each_species_first_adoption_and_decode_rejection(self):
        self.expose()
        self.page.evaluate('''()=>{window.__decodeCalls=0;HTMLImageElement.prototype.decode=function(){__decodeCalls++;return Promise.reject(new DOMException('injected decode failure','EncodingError'))}}''')
        for id in ['shiba','sloth','bear']:
            self.reset_live();self.adopt_live(id)
            self.assertEqual(list(self.record()['pets']),[id]);self.assertEqual(self.record()['coins'],120)
            self.assertTrue(self.page.evaluate('id=>!!__residents.get(id).images',id))
            self.assertEqual(self.page.locator('.pet:not([hidden])').count(),1)
            self.assertTrue(self.page.locator('#error').is_hidden())
        self.assertEqual(self.page.evaluate('__decodeCalls'),0)

    def test_sleep_priority_breathing_transition_and_reduced_motion(self):
        self.three(); self.expose()
        pending=[]; requests=[]
        def hold(route):
            requests.append(route.request.url)
            if '/sleep.webp' in route.request.url: route.continue_()
            else: pending.append(route)
        self.page.route('**/assets/pet/**',hold)
        self.page.reload(wait_until='domcontentloaded')
        self.page.wait_for_function("window.__residents?.size===3 && [...__residents.values()].every(e=>e.partialImages.sleep)",polling=10)
        self.step(.01)
        self.assertTrue(all('/sleep.webp' in u for u in requests[:3]),requests)
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),3)
        self.assertTrue(self.page.locator('#loading').is_hidden())
        self.assertNotIn('読み込み', self.page.locator('#status').text_content())
        self.assertTrue(self.page.locator('#stroke').is_disabled())
        self.assertEqual(self.page.evaluate('[...__residents.values()].map(e=>e.sprite.dataset.frame)'),['sleep']*3)
        before=self.page.evaluate("[...__residents.values()].map(e=>[e.model.x,e.model.depth,e.model.direction,e.model.clock])")
        transform=self.page.locator('#pet').evaluate('e=>e.style.transform')
        self.step(1)
        self.assertNotEqual(transform,self.page.locator('#pet').evaluate('e=>e.style.transform'))
        self.page.emulate_media(reduced_motion='reduce')
        self.page.wait_for_function("document.querySelector('#pet').style.transform.endsWith('scaleY(1)')",polling=10)
        self.step(.01)
        still=self.page.locator('#pet').evaluate('e=>e.style.transform');self.step(1)
        self.assertEqual(still,self.page.locator('#pet').evaluate('e=>e.style.transform'))
        self.assertEqual(before,self.page.evaluate("[...__residents.values()].map(e=>[e.model.x,e.model.depth,e.model.direction,e.model.clock])"))
        self.assertEqual(self.page.evaluate('__loops()'),1)
        from pathlib import Path
        Path('/tmp/pet187-captures').mkdir(exist_ok=True)
        self.page.screenshot(path='/tmp/pet187-captures/sleep.png')
        self.page.unroute('**/assets/pet/**')
        for r in pending:r.continue_()
        self.wait_images()  # completion must not require a sleep presentation timer
        self.assertEqual(before,self.page.evaluate("[...__residents.values()].map(e=>[e.model.x,e.model.depth,e.model.direction,e.model.clock])"))
        self.assertFalse(self.page.locator('#stroke').is_disabled())
        self.assertEqual(self.page.evaluate('__loops()'),1)
        self.step(.01);self.page.screenshot(path='/tmp/pet187-captures/normal.png')

    def test_sleep_failure_does_not_block_other_residents(self):
        self.three(); self.expose()
        self.page.route('**/assets/pet/bear/sleep.webp*',lambda r:r.abort())
        self.page.route('**/assets/pet/sloth/blink.webp*',lambda r:r.abort())
        self.reload();self.wait_images();self.step(.01)
        self.assertEqual(self.page.evaluate("__residents.get('shiba').imageStatus"),'ready')
        self.assertEqual(self.page.evaluate("__residents.get('sloth').sprite.dataset.frame"),'sleep')
        self.assertEqual(self.page.evaluate("__residents.get('bear').imageStatus"),'failed')
        self.assertTrue(self.page.locator('#image-retry').is_enabled())
        from pathlib import Path
        Path('/tmp/pet187-captures').mkdir(exist_ok=True)
        self.page.locator('#image-retry').scroll_into_view_if_needed()
        self.page.screenshot(path='/tmp/pet187-captures/failure.png')
        self.page.unroute('**/assets/pet/bear/sleep.webp*');self.page.unroute('**/assets/pet/sloth/blink.webp*')
        urls=[];self.page.on('request',lambda r:urls.append(r.url))
        self.page.locator('#image-retry').click();self.wait_images();self.step(.01)
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),3)
        self.assertTrue(any('&imageRetry=' in u for u in urls))
        self.assertFalse(any('/sloth/sleep.webp' in u for u in urls))

    def test_paid_adoption_and_three_owned_startup_limit(self):
        self.expose();self.call('grant');self.call('grant');self.reload()
        self.page.evaluate('window.__maxImageActive=0')
        # Observe actual new image requests on the shared queue, including after reload.
        source=(pet.ROOT/'pet/pet.js').read_text().replace('++imageActive; void imageQueue', '++imageActive; window.__maxImageActive=Math.max(window.__maxImageActive??0,imageActive); void imageQueue')
        source+='\nwindow.__careIdle=()=>!saving&&!refreshing;window.__residents=residents;'
        self.page.route('**/pet/pet.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source));self.reload()
        self.adopt_live('sloth');self.adopt_live('bear')
        self.assertEqual(self.record()['coins'],120)
        self.assertEqual(len(self.record()['pets']),3)
        self.reload();self.wait_images();self.step(.01)
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),3)
        self.assertLessEqual(self.page.evaluate('__maxImageActive'),3)
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_partial_failure_retry_preserves_record_and_loaded_pet(self):
        self.three();self.expose()
        self.page.route('**/assets/pet/sloth/blink.webp*',lambda r:r.abort())
        self.reload();self.wait_images();self.step(.01)
        before=self.record()
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),3)
        self.assertEqual(self.page.evaluate("__residents.get('sloth').images"),None)
        self.assertEqual(self.page.locator('#sprite-sloth').get_attribute('data-frame'),'sleep')
        self.assertIn('blink',self.page.locator('#image-details').text_content())
        self.assertIn('http',self.page.locator('#image-details').text_content())
        self.assertNotIn('止めています',self.page.locator('#save-status').inner_text())
        self.page.select_option('#pet-list','shiba');self.settle()
        self.page.locator('#stroke').evaluate('e=>e.click()');self.settle()
        self.assertEqual(self.record()['pets']['shiba']['points'],5)
        self.assertEqual(self.page.evaluate('__loops()'),1)
        saved=self.record()
        self.page.unroute('**/assets/pet/sloth/blink.webp*')
        pending=[]
        self.page.route('**/assets/pet/sloth/blink.webp*',lambda r:pending.append(r))
        self.page.locator('#image-retry').evaluate('e=>{e.click();e.click()}')
        self.assertEqual(self.page.locator('#loading').text_content(),'なまけものを呼んでいます…')
        self.assertTrue(self.page.locator('#loading').is_hidden())
        self.assertTrue(self.page.locator('#image-retry').is_disabled())
        self.page.unroute('**/assets/pet/sloth/blink.webp*')
        for route in pending:route.continue_()
        self.wait_images();self.step(.01)
        self.assertEqual(self.record(),saved)  # image retry performs zero DB writes
        self.assertEqual(saved['coins'],before['coins'])
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),3)
        self.assertTrue(self.page.locator('#error').is_hidden())
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_corrupt_wrong_dimensions_and_retry_no_extra_charge(self):
        self.expose();self.call('grant');self.reload()
        self.page.route('**/assets/pet/sloth/blink.webp*',lambda r:r.fulfill(body=b'not a webp',content_type='image/webp'))
        self.page.once('dialog',lambda d:d.accept());self.page.locator('[data-adopt="sloth"]').evaluate('e=>e.click()');self.settle();self.page.wait_for_function("__residents.get('sloth')?.imageStatus==='failed'",polling=10);self.wait_images()
        before=self.record();self.assertEqual(before['coins'],120);self.assertIn('sloth',before['pets'])
        self.assertIn('load error',self.page.locator('#image-details').text_content())
        self.page.unroute('**/assets/pet/sloth/blink.webp*')
        # A valid but wrong-size image must also fail. Tiny SVG is a test response only.
        self.page.route('**/assets/pet/sloth/blink.webp*',lambda r:r.fulfill(body='<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>',content_type='image/svg+xml'))
        self.page.locator('#image-retry').evaluate('e=>e.click()');self.wait_images()
        self.assertIn('invalid dimensions 1x1',self.page.locator('#image-details').text_content())
        self.assertEqual(self.record(),before)
        self.page.unroute('**/assets/pet/sloth/blink.webp*')
        self.page.locator('#image-retry').evaluate('e=>e.click()');self.wait_images();self.step(.01)
        self.assertEqual(self.record(),before)
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),2)

    def test_load_timeout_and_finite_manual_retry(self):
        self.three()
        source=(pet.ROOT/'pet/pet.js').read_text().replace('IMAGE_TIMEOUT_MS = 15000','IMAGE_TIMEOUT_MS = 150').replace('IMAGE_ATTEMPT_MS = 45000','IMAGE_ATTEMPT_MS = 5000')
        source+='\nwindow.__careIdle=()=>!saving&&!refreshing;window.__residents=residents;'
        self.page.route('**/pet/pet.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source))
        pending=[];self.page.route('**/assets/pet/bear/blink.webp*',lambda r:pending.append(r))
        self.reload();self.wait_images();self.step(.01)
        self.assertIn('load timeout',self.page.locator('#image-details').text_content())
        before=self.record();self.assertEqual(self.page.locator('.pet:not([hidden])').count(),3)
        self.assertEqual(self.page.evaluate("__residents.get('bear').images"),None)
        self.page.wait_for_timeout(300);self.assertEqual(len(pending),3)
        self.page.unroute('**/assets/pet/bear/blink.webp*')
        for r in pending:r.abort()
        self.page.locator('#image-retry').evaluate('e=>e.click()');self.wait_images();self.step(.01)
        self.assertEqual(self.record(),before)
        self.assertEqual(self.page.locator('.pet:not([hidden])').count(),3)

    def test_interruption_resume_keeps_urls_and_partial_sleep(self):
        self.expose();self.call('grant');self.call('adopt','sloth')
        pending=[];seen=[]
        self.page.route('**/assets/pet/sloth/blink.webp*',lambda r:pending.append(r))
        self.page.on('request',lambda r:seen.append(r.url))
        self.page.reload(wait_until='domcontentloaded')
        self.page.wait_for_function("window.__residents?.get('sloth')?.partialImages.idle",polling=10)
        self.page.wait_for_timeout(100)
        self.assertTrue(pending)
        url=pending[0].request.url
        self.page.evaluate("window.__sleepBefore=__residents.get('sloth').partialImages.sleep;window.dispatchEvent(new Event('pagehide'))")
        self.page.unroute('**/assets/pet/sloth/blink.webp*')
        for r in pending:r.abort()
        seen.clear()
        self.page.evaluate("window.dispatchEvent(new Event('pageshow'))")
        self.settle();self.wait_images();self.step(.01)
        self.assertTrue(self.page.evaluate("__sleepBefore===__residents.get('sloth').images.sleep"))
        self.assertIn(url,seen)
        self.assertFalse(any('imageRetry=' in u for u in seen))
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_reset_and_pagehide_ignore_old_loads(self):
        self.expose();self.reset_live()
        pending=[];self.page.route('**/assets/pet/sloth/blink.webp*',lambda r:pending.append(r))
        self.page.once('dialog',lambda d:d.accept());self.page.locator('[data-adopt="sloth"]').evaluate('e=>e.click()');self.settle()
        self.page.wait_for_function("__residents.has('sloth')",polling=10)
        self.page.wait_for_timeout(100);self.assertGreaterEqual(len(pending),1)
        self.page.evaluate('window.dispatchEvent(new Event("pagehide"))')
        self.reset_live()
        self.page.unroute('**/assets/pet/sloth/blink.webp*')
        for r in pending:r.abort()
        self.page.evaluate('window.dispatchEvent(new Event("pageshow"))');self.settle()
        self.adopt_live('bear');self.wait_images()
        self.assertEqual(list(self.record()['pets']),['bear'])
        self.assertEqual(self.record()['coins'],120)
        self.assertTrue(self.page.locator('#error').is_hidden())
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_legacy_parallel_decode_diagnostic(self):
        # Diagnostic only: deliberately exercise the old 63-way decode pattern.
        # Production never uses this path. Record decode failures without treating
        # them as asset corruption when the browser's load event succeeds.
        import json
        from pathlib import Path
        paths=[f'/assets/pet/{id}/{p.name}?v={pet.APP_VERSION[1:]}' for id in ['shiba','sloth','bear'] for p in sorted((pet.ROOT/'assets/pet'/id).glob('*.webp'))]
        results=self.page.evaluate('''async paths=>Promise.all(paths.map(async url=>{
          const img=new Image();let timer;
          const load=new Promise(ok=>{
            timer=setTimeout(()=>ok('timeout'),10000);
            img.onload=()=>{clearTimeout(timer);ok('load')};img.onerror=()=>{clearTimeout(timer);ok('error')};
          });
          img.src=url;let decodeTimer;
          const decode=await Promise.race([
            img.decode().then(()=>'ok',e=>e.name+': '+e.message),
            new Promise(ok=>decodeTimer=setTimeout(()=>ok('decode timeout'),5000))
          ]);clearTimeout(decodeTimer);
          return {url,load:await load,decode,width:img.naturalWidth,height:img.naturalHeight};
        }))''',paths)
        kind=self.browser.browser_type.name
        Path(f'/tmp/pet-legacy-{kind}.json').write_text(json.dumps(results,indent=2))
        print(f'Legacy decode diagnostic {kind}: {len(results)} loads, {sum(r["decode"]!="ok" for r in results)} decode failures')
        self.assertEqual(len(results),63)
        for row in results:
            self.assertEqual(row['load'],'load',row)
            self.assertEqual([row['width'],row['height']],[512,512],row)

    def test_frame_scheduler_capacity_selection_and_no_duplicates(self):
        self.three(); full=self.record()
        for count in [1,2,3]:
            with self.subTest(count=count):
                ids=['shiba','sloth','bear'][:count]
                self.put({**full,'pets':{id:full['pets'][id] for id in ids},'selectedPetId':ids[0]})
                source=(pet.ROOT/'pet/pet.js').read_text()+"\nwindow.__careIdle=()=>!saving&&!refreshing;window.__residents=residents;window.__queue=()=>({active:imageActive,queued:imageQueue.length});"
                self.page.route('**/pet/pet.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source))
                pending=[];seen=[]
                def hold(route):
                    if any('/'+id+'/' in route.request.url for id in ids):
                        seen.append(route.request.url);pending.append(route)
                    else:route.continue_()
                self.page.route('**/assets/pet/**',hold)
                self.page.reload(wait_until='domcontentloaded')

                try:self.page.wait_for_function('count=>window.__residents?.size===count',arg=count,polling=10)
                except Exception:
                    print('scheduler diagnostic',self.page.evaluate("({states:window.__residents?[...__residents.values()].map(e=>({id:e.id,status:e.imageStatus,error:e.imageError})):null,status:document.querySelector('#save-status').textContent})"),flush=True);raise
                self.page.wait_for_timeout(100)
                self.assertEqual(len(pending),count)
                self.assertTrue(all('/sleep.webp' in r.request.url for r in pending))
                sleeps=list(pending);pending.clear()
                if count>1:
                    # The selected resident must have queued its follow-ups before
                    # the final sleep releases the barrier. Browser completion order
                    # otherwise makes the first dispatch assertion nondeterministic.
                    selected=next(r for r in sleeps if '/shiba/' in r.request.url)
                    selected.continue_();sleeps.remove(selected)
                    self.page.wait_for_function("__residents.get('shiba').sleepSettled && __queue().queued===20",polling=10)
                    self.assertEqual(self.page.evaluate('__queue().active'),count-1)
                    self.assertEqual(len(pending),0)  # Sleep barrier still holds.
                for r in sleeps:r.continue_()

                try:self.page.wait_for_function('__queue().active===3',polling=10)
                except Exception:
                    print('queue diagnostic',self.page.evaluate("({queue:__queue(),states:[...__residents.values()].map(e=>({id:e.id,status:e.imageStatus,keys:Object.keys(e.partialImages),settled:e.sleepSettled}))})"),[r.request.url for r in pending],flush=True);raise
                self.page.wait_for_timeout(100)
                self.assertEqual(len(pending),3)
                self.assertTrue(self.page.evaluate('[...__residents.values()].every(e=>!e.images)'))
                if count==3:
                    self.assertEqual(sum('/shiba/' in r.request.url for r in pending),2)
                    # Selection changes only queued priorities, never active requests.
                    self.page.select_option('#pet-list','bear');self.settle()
                    initial=list(pending);pending.clear()
                    for r in initial:r.continue_()
                    self.page.wait_for_timeout(150)
                    self.assertEqual(len(pending),3)
                    self.assertGreaterEqual(sum('/bear/' in r.request.url for r in pending),1)
                self.page.unroute('**/assets/pet/**')
                for r in pending:r.continue_()
                self.wait_images()
                self.assertEqual(len(seen),len(set(seen)))
                resources=self.page.evaluate("performance.getEntriesByType('resource').filter(r=>r.name.includes('/assets/pet/')).map(r=>r.name)")
                owned=[u for u in resources if any('/'+id+'/' in u for id in ids)]
                self.assertEqual(len(owned),count*21)
                self.assertEqual(len(owned),len(set(owned)))
                self.assertTrue(self.page.evaluate('[...__residents.values()].every(e=>e.images&&Object.keys(e.images).length===21)'))
                self.assertEqual(self.page.evaluate('__queue()'),{'active':0,'queued':0})
                self.page.unroute('**/pet/pet.js?*')
                self.expose()

    def test_attempt_timeout_drains_queue_and_simultaneous_failure_retries_missing_only(self):
        self.three()
        source=(pet.ROOT/'pet/pet.js').read_text().replace('}, IMAGE_ATTEMPT_MS);',"}, entity.id === 'shiba' && !entity.imageRetry ? 400 : IMAGE_ATTEMPT_MS);")
        source+='\nwindow.__careIdle=()=>!saving&&!refreshing;window.__residents=residents;window.__queue=()=>({active:imageActive,queued:imageQueue.length});'
        self.page.route('**/pet/pet.js?*',lambda r:r.fulfill(content_type='text/javascript',body=source))
        pending=[]
        def hold(route):
            if '/sleep.webp' in route.request.url:route.continue_()
            else:pending.append(route)
        self.page.route('**/assets/pet/shiba/**',hold)
        self.page.reload(wait_until='domcontentloaded');self.page.wait_for_function('window.__careIdle?.()&&window.__residents?.size===3',polling=10);self.wait_images()
        self.assertEqual(self.page.evaluate("__residents.get('shiba').imageError.reason"),'attempt timeout')
        self.assertTrue(self.page.evaluate("__residents.get('sloth').images&&__residents.get('bear').images"))
        self.assertEqual(self.page.evaluate('__queue()'),{'active':0,'queued':0})
        self.assertTrue(self.page.evaluate("!!__residents.get('shiba').partialImages.sleep"))
        self.page.unroute('**/assets/pet/shiba/**')
        for r in pending:r.abort()
        self.page.locator('#image-retry').evaluate('e=>e.click()');self.wait_images()
        self.assertTrue(self.page.evaluate("!!__residents.get('shiba').images"))
        # Concurrent failure of all current shiba frames settles once and retains successes.
        pending.clear()
        self.page.route('**/assets/pet/shiba/**',hold)
        self.page.reload(wait_until='domcontentloaded')
        self.page.wait_for_timeout(150)
        failing=list(pending);pending.clear()
        for r in failing:r.abort()
        self.wait_images()
        self.assertEqual(self.page.evaluate('__queue()'),{'active':0,'queued':0})
        self.assertEqual(self.page.evaluate("[...__residents.values()].filter(e=>e.imageError).length"),1)
        self.page.unroute('**/assets/pet/shiba/**')
        for r in pending:r.abort()
