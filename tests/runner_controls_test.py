"""#145 PR-A: 実iframeの局所タッチ抑止と入力・フォーカス。Chromium/CDP・合成DBのみ。"""
import unittest
import runner_layout_test as layout


class RunnerControlsTest(unittest.TestCase):
    setUpClass = classmethod(layout.RunnerLayoutTest.setUpClass.__func__)
    tearDownClass = classmethod(layout.RunnerLayoutTest.tearDownClass.__func__)
    tearDown = layout.RunnerLayoutTest.tearDown
    enter = layout.RunnerLayoutTest.enter
    settle = layout.RunnerLayoutTest.settle

    def setUp(self):
        layout.RunnerLayoutTest.setUp(self)
        self.page.set_viewport_size(dict(width=390, height=844))
        self.enter()
        self.child = self.page.frames[-1]
        self.controls = self.page.frame_locator('iframe')
        self.cdp = self.context.new_cdp_session(self.page)
        self.cdp.send('Emulation.setTouchEmulationEnabled', {'enabled': True})
        # 要求回数を数える。物理側の空中ジャンプ拒否だけで二重入力を隠さない。
        self.page.evaluate('''()=>{
          window.jumpCalls=0;
          const jump=formalRunner.bridge.jump;
          formalRunner.bridge.jump=(...a)=>{jumpCalls++;return jump(...a);};
        }''')

    def start(self):
        self.page.once('dialog', lambda d:d.accept())
        self.native_tap('#runner-toggle')
        self.page.wait_for_function("formalRunner.session?.view.state.mode==='running'")

    def touch(self, kind, x=0, y=0):
        points = [] if kind in ['touchEnd', 'touchCancel'] else [dict(x=x, y=y, id=1)]
        self.cdp.send('Input.dispatchTouchEvent', dict(type=kind, touchPoints=points))

    def native_tap(self, selector):
        b = self.controls.locator(selector).bounding_box()
        self.touch('touchStart', b['x']+b['width']/2, b['y']+b['height']/2)
        self.touch('touchEnd')

    def swipe(self, selector, cancel=False, pause=False, hold=False):
        b = self.controls.locator(selector).bounding_box()
        x, y = b['x'] + b['width']/2, b['y'] + b['height']/2
        before = self.page.evaluate('scrollY')
        self.touch('touchStart', x, y)
        if hold:
            self.page.wait_for_timeout(650)  # 長押し後にも指移動・解放を確認。
        if pause:
            self.page.evaluate("async()=>{await formalRunner.bridge.pause();formalRunner.frame.contentWindow.refreshFormalRunner();}")
        for distance in [8, 24, 48, 80, 120]:
            self.touch('touchMove', x + 8, y - distance)
            self.page.wait_for_timeout(20)
        self.touch('touchCancel' if cancel else 'touchEnd')
        self.page.wait_for_timeout(150)
        return before, self.page.evaluate('scrollY')

    def test_jump_gestures_do_not_scroll_or_repeat_and_recover_after_cancel_pause(self):
        self.start()
        for width, height in [(390,844), (1024,768)]:
            with self.subTest(size=(width,height)):
                self.page.set_viewport_size(dict(width=width,height=height))
                self.settle()
                self.page.evaluate("async()=>{await formalRunner.bridge.resume();formalRunner.frame.contentWindow.refreshFormalRunner();jumpCalls=0;}")
                self.page.evaluate("""()=>{
                  const header=document.querySelector('main > header');
                  const inset=getComputedStyle(header).position==='sticky'?header.getBoundingClientRect().height+8:0;
                  scrollTo(0,scrollY+formalRunner.frame.getBoundingClientRect().top-inset);
                }""")
                styles = self.child.evaluate('''()=>Object.fromEntries(
                  ['#runner-jump','#runner-toggle','.runner-hud','body'].map(s=>
                    [s,getComputedStyle(document.querySelector(s)).touchAction]))''')
                self.assertEqual(styles['#runner-jump'], 'none')
                self.assertEqual(styles['#runner-toggle'], 'manipulation')
                self.assertEqual(styles['body'], 'auto')
                self.assertEqual(styles['.runner-hud'], 'auto')
                for i, options in enumerate([{}, dict(hold=True), dict(cancel=True), dict(pause=True)]):
                    with self.subTest(options=options):
                        before, after = self.swipe('#runner-jump', **options)
                        self.assertAlmostEqual(after, before, delta=1)
                        self.assertEqual(self.page.evaluate('jumpCalls'), i+1)
                        self.assertEqual(self.child.evaluate('document.scrollingElement.scrollTop'), 0)
                self.assertTrue(self.controls.locator('#runner-jump').is_disabled())
                # 停止中は入力せず、再開後は新しいジェスチャーを受け取れる。
                before, after = self.swipe('#runner-jump', cancel=True)
                self.assertAlmostEqual(after, before, delta=1)
                self.assertEqual(self.page.evaluate('jumpCalls'), 4)
                self.native_tap('#runner-toggle')
                self.page.wait_for_function("formalRunner.session.view.state.mode==='running'")
                self.native_tap('#runner-jump')
                self.assertEqual(self.page.evaluate('jumpCalls'), 5)
                self.assertIsNone(self.page.evaluate('formalRunner.session.view.state.supportId'))

    def test_non_jump_touch_scrolls_parent_and_load_resize_restore_keep_position(self):
        # 同じCDPの本物のジェスチャーで抑止の局所性を検証（DOM touchmove合成ではない）。
        before, after = self.swipe('.runner-hud')
        self.assertGreater(after, before + 20)
        self.assertEqual(self.child.evaluate('document.scrollingElement.scrollTop'), 0)
        self.page.locator('#formal-character-cards').scroll_into_view_if_needed()
        before = self.page.evaluate('scrollY')
        self.page.evaluate('''async()=>{
          window.keptFrame=formalRunner.frame;
          for(const w of [window,formalRunner.frame.contentWindow]) {
            w.dispatchEvent(new Event('orientationchange'));
            w.dispatchEvent(new Event('resize'));
            w.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
            for(const hidden of [true,false]) {
              Object.defineProperty(w.document,'hidden',{configurable:true,value:hidden});
              w.document.dispatchEvent(new Event('visibilitychange'));
            }
          }
          await formalRunner.refresh();
        }''')
        self.settle()
        self.assertAlmostEqual(self.page.evaluate('scrollY'), before, delta=1)
        self.assertTrue(self.page.evaluate('keptFrame===formalRunner.frame'))

    def test_mouse_keyboard_click_single_jump_and_focus_matches_layout(self):
        self.start()
        for width, height in [(390,844), (844,390), (1024,768), (820,1180), (507,768)]:
            with self.subTest(size=(width,height)):
                self.page.set_viewport_size(dict(width=width,height=height))
                self.settle()
                self.page.evaluate("async()=>{await formalRunner.bridge.resume();formalRunner.frame.contentWindow.refreshFormalRunner();}")
                toggle = self.controls.locator('#runner-toggle')
                jump = self.controls.locator('#runner-jump')
                toggle.focus()
                self.page.keyboard.press('Tab')
                self.assertTrue(jump.evaluate('e=>document.activeElement===e'))
                order = self.child.evaluate("[...document.querySelector('.runner-controls').children].map(e=>e.id)")
                self.assertEqual(order, ['runner-toggle','runner-jump'])
                a, b = toggle.bounding_box(), jump.bounding_box()
                if self.child.evaluate("matchMedia('(min-width:700px) and (min-height:501px)').matches"):
                    self.assertLessEqual(a['x']+a['width']+48, b['x']+1)
                else:
                    self.assertLessEqual(a['y']+a['height']+20, b['y']+1)
                calls = self.page.evaluate('jumpCalls')
                jump.click()
                self.assertEqual(self.page.evaluate('jumpCalls'), calls+1)
                jump.focus()
                self.page.keyboard.press('Space')
                self.assertEqual(self.page.evaluate('jumpCalls'), calls+2)
                self.page.keyboard.press('Enter')
                self.assertEqual(self.page.evaluate('jumpCalls'), calls+3)
                # VoiceOver等のdetail=0 click経路を維持（実機読み上げの検証ではない）。
                jump.evaluate('e=>e.click()')
                self.assertEqual(self.page.evaluate('jumpCalls'), calls+4)
