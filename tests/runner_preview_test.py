"""試遊URLのステージ選択から実際の入力・描画・リトライまでを検証する。

実行: python3 -m unittest discover -s tests -p 'runner_preview_test.py' -v
HISTORY_MASTER_ENGINE=webkit でも実行できる。実機Safariの確認は別途必要。
"""

import subprocess
import unittest
from typing import NamedTuple

import runner_canvas_test as canvas
from runner_density_test import LATEST_INPUTS


class PreviewStage(NamedTuple):
    name: str
    difficulty: int
    goal_distance: int
    rocks: int
    platforms: int
    walls: int


# 現行試遊版の独立した期待値。過去版の互換性検証用データは別に保持する。
EXPECTED = {
    'S01': PreviewStage('はじめての草原', 1, 4000, 6, 0, 0),
    'S02': PreviewStage('トゲ岩の道', 2, 5000, 14, 2, 4),
    'S03': PreviewStage('スターへの挑戦', 3, 6000, 6, 4, 2),
    'S04': PreviewStage('空中の足場', 4, 7000, 11, 6, 2),
    'S05': PreviewStage('トゲ岩と足場', 5, 8000, 4, 21, 1),
    'S06': PreviewStage('マスターコース', 6, 9000, 5, 24, 1),
    'S07': PreviewStage('天空の大冒険', 7, 9000, 0, 18, 0),
    'S08': PreviewStage('伝説のマスターコース', 8, 10000, 3, 18, 2),
}


class RunnerPreviewTest(unittest.TestCase):
    setUpClass = classmethod(canvas.RunnerCanvasTest.setUpClass.__func__)
    tearDownClass = classmethod(canvas.RunnerCanvasTest.tearDownClass.__func__)
    assert_isolated = canvas.RunnerCanvasTest.assert_isolated
    snapshot = canvas.RunnerCanvasTest.snapshot
    toggle = canvas.RunnerCanvasTest.toggle
    tap = canvas.RunnerCanvasTest.tap

    def preview_runner(self, suffix='?stagePreview=1', width=390, height=844,
                       preview_disabled=False, legacy_catalog=False):
        context = self.browser.new_context(viewport={'width': width, 'height': height},
            device_scale_factor=2, has_touch=True, is_mobile=True)
        self.addCleanup(context.close)
        context.add_init_script(f'({canvas.ISOLATION_GUARD})();')
        context.add_init_script(canvas.MANUAL_FRAMES)
        page = context.new_page()
        page.set_default_timeout(5000)
        errors, requests = [], []
        page.on('pageerror', lambda error: errors.append(str(error)))
        page.on('request', lambda request: requests.append(request.url))
        # 本番の状態公開APIを増やさず、描画時に状態を読み取るだけの計測。
        script = (canvas.ROOT / 'runner/game.js').read_text(encoding='utf-8')
        signature = 'function updateControls() {'
        self.assertIn(signature, script)
        script = script.replace(signature,
            signature + ' window.runnerPreviewState = state;', 1)
        if legacy_catalog:
            script = script.replace('{ STAGES, getStage }', '{ LEGACY_STAGES as STAGES, getStage }', 1)
        if preview_disabled:
            flag = 'const STAGE_PREVIEW_ENABLED = true;'
            self.assertIn(flag, script)
            script = script.replace(flag, 'const STAGE_PREVIEW_ENABLED = false;', 1)
        page.route('**/runner/game.js*', lambda route: route.fulfill(
            status=200, content_type='text/javascript', body=script))
        response = page.goto(self.url + suffix)
        self.assertEqual(response.status, 200)
        page.wait_for_function('window.runnerPreviewState && runnerImages.length > 0 && '
                               'runnerImages.every(image=>image.complete)')
        self.settle(page)
        return page, errors, requests

    def settle(self, page):
        page.evaluate('runnerClock.settle()')
        page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
        page.evaluate('runnerClock.settle()')
        page.evaluate('runnerClock.step(runnerClock.snapshot().now)')

    def state(self, page):
        return page.evaluate('runnerPreviewState')

    def select_stage(self, page, stage_id):
        page.locator(f'#runner-stage-cards [data-choice="{stage_id}"]').click()
        self.settle(page)

    def assert_fresh(self, page, stage_id):
        state = self.state(page)
        self.assertEqual(state['stageId'], stage_id)
        self.assertEqual(state['goalDistance'], EXPECTED[stage_id].goal_distance)
        self.assertEqual(state['mode'], 'ready')
        self.assertEqual((state['lives'], state['invincibleRemaining']), (2, 0))
        self.assert_hearts(page, 2)
        for field in ('distance', 'elapsed', 'animationTime', 'score',
                      'landingUntil', 'velocityY', 'hitFeedbackRemaining'):
            self.assertEqual(state[field], 0, field)
        self.assertEqual(state['nextSpawn'], sum(e['at']<=0 for e in state['course']))
        self.assertEqual(len(state['objects']),state['nextSpawn'])
        self.assertIsNone(state['hitPoint'])
        self.assertIsNone(state['reason'])
        self.assertIsNone(state['airAction'])
        self.assertEqual(state['supportId'], 'ground')
        self.assertEqual((state['feetY'], state['jumpOriginY']), (470, 470))
        self.assertEqual(page.locator('#runner-score').inner_text(), '0')
        self.assertEqual(page.locator('#runner-progress').inner_text(), '0')
        self.assertTrue(page.locator('#runner-result').is_hidden())
        self.assertEqual(page.locator('#runner-result-title').inner_text(), '')
        self.assertEqual(page.locator('#runner-result-message').inner_text(), '')
        self.assertEqual(page.locator('#runner-result-score').inner_text(), '0')
        self.assertEqual(page.locator('#runner-result-progress').inner_text(), '0')
        self.assertEqual(self.snapshot(page)['sprite']['pose'], 'idle')
        self.assertEqual(self.snapshot(page)['pending'], 0)

    def assert_hearts(self, page, lives, initial=2):
        hud = page.locator('#runner-lives')
        self.assertEqual(hud.get_attribute('role'), 'status')
        self.assertEqual(hud.get_attribute('aria-live'), 'polite')
        self.assertEqual(hud.get_attribute('aria-label'), f'ハートはあと{lives}個（全部で{initial}個）')
        self.assertEqual(page.locator('#runner-hearts').get_attribute('aria-hidden'), 'true')
        hearts = ''.join(page.locator('#runner-hearts').inner_text().split())
        self.assertEqual(hearts, '♥' * lives + '♡' * (initial - lives))
        self.assertEqual(page.locator('#runner-continue, #runner-protection').count(), 0)
        self.assertNotIn('つづける', page.locator('body').inner_text())
        self.assertNotIn('シールド・無敵中', page.locator('body').inner_text())
        self.assertNotRegex(page.locator('#runner-viewport').inner_text(), r'残り\s*\d+\s*機')
        if lives:
            self.assertNotIn('ぶつかった', page.locator('#runner-viewport').inner_text())
        self.assertEqual(page.locator('.runner-hud #runner-lives').count(), 0)

    def advance_to_collision(self, page, hz=60):
        before = self.state(page)
        self.assertEqual(before['mode'], 'running')
        page.evaluate("""hz => {
          const lives=runnerPreviewState.lives;
          for(let i=0;i<60*hz && runnerPreviewState.mode==='running' &&
              runnerPreviewState.lives===lives;i++) runnerClock.advance(1000/hz,hz);
        }""", hz)
        after = self.state(page)
        self.assertEqual(after['lives'], before['lives'] - 1)
        return after

    def continue_to_gameover(self, page, hz=60):
        # 自動継続中ならボタン操作なしで次の衝突を待つ。終了済みでも使える。
        while self.state(page)['mode'] == 'running':
            self.advance_to_collision(page, hz)
        self.assertEqual((self.state(page)['mode'], self.state(page)['lives']), ('finished', 0))
        self.assert_hearts(page, 0)

    def test_normal_and_non_preview_queries_keep_legacy_course(self):
        for suffix in ('', '?stagePreview=0', '?stagePreview=true', '?other=1'):
            with self.subTest(suffix=suffix):
                page, errors, requests = self.preview_runner(suffix)
                self.assertTrue(page.locator('#runner-preview').is_hidden())
                self.assertNotIn('試遊モード・無料・記録されません', page.locator('body').inner_text())
                state = self.state(page)
                self.assertIsNone(state['stageId'])
                self.assertEqual(state['goalDistance'], 6400)
                self.assertEqual(sum(e['type'] == 'obstacle' for e in state['course']), 8)
                self.assertEqual((state['lives'], state['invincibleRemaining']), (2, 0))
                self.toggle(page)
                page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
                page.evaluate('runnerClock.advance(6000,60)')
                self.assertEqual((self.state(page)['mode'], self.state(page)['lives']), ('running', 1))
                self.continue_to_gameover(page)
                self.assertEqual(page.locator('#runner-result-title').inner_text(), 'ゲームオーバー')
                self.assert_isolated(page, errors, requests)

    def test_preview_options_show_metadata_and_select_actual_courses(self):
        page, errors, requests = self.preview_runner()
        self.assertTrue(page.locator('#runner-preview').is_visible())
        self.assertIn('試遊モード・無料・記録されません', page.locator('body').inner_text())
        select = page.locator('#runner-stage-select')
        self.assertEqual(select.input_value(), 'S01')
        self.assertFalse(select.is_disabled())
        self.assert_fresh(page, 'S01')
        options = select.locator('option')
        self.assertEqual(options.count(), len(EXPECTED))
        for index, (stage_id, expected) in enumerate(EXPECTED.items()):
            with self.subTest(stage=stage_id):
                seconds = expected.goal_distance // 200
                text = options.nth(index).inner_text()
                self.assertIn(stage_id, text)
                self.assertIn(expected.name, text)
                self.assertRegex(text, rf'難易度\s*{expected.difficulty}')
                self.assertIn(f'{seconds}秒', text)
                self.assertRegex(text, rf'トゲ岩\s*{expected.rocks}個')
                self.assertRegex(text, rf'足場\s*{expected.platforms}個')
                self.assertRegex(text, rf'壁\s*{expected.walls}個')
                self.select_stage(page, stage_id)
                self.assert_fresh(page, stage_id)
                details = page.locator('#runner-stage-details').inner_text()
                self.assertIn(expected.name, details)
                self.assertIn(f'{seconds}秒', details)
                definition = page.evaluate("""async ({id, version}) =>
                    (await import('./preview-stages.js?v=' + version)).PREVIEW_STAGES.find(s=>s.stageId===id)
                """, dict(id=stage_id, version=canvas.APP_ASSET_VERSION))
                self.assertEqual(self.state(page)['course'], definition['course'])
        self.assert_isolated(page, errors, requests)

    def test_disabling_preview_entry_falls_back_to_legacy_course(self):
        page, errors, requests = self.preview_runner(preview_disabled=True)
        self.assertTrue(page.locator('#runner-preview').is_hidden())
        self.assertIsNone(self.state(page)['stageId'])
        self.assertEqual(self.state(page)['goalDistance'], 6400)
        self.toggle(page)
        page.evaluate('runnerClock.step(0)')
        page.evaluate('runnerClock.advance(1000,120)')
        self.assertEqual(self.state(page)['mode'], 'running')
        self.assertAlmostEqual(self.state(page)['distance'], 200, delta=1e-6)
        self.assert_isolated(page, errors, requests)

    def test_finish_switch_resets_results_objects_score_and_animation(self):
        page, errors, requests = self.preview_runner()
        self.toggle(page)
        page.evaluate('runnerClock.step(0)')
        page.evaluate('runnerClock.advance(10000,60)')
        self.continue_to_gameover(page)
        finished = self.state(page)
        self.assertEqual((finished['mode'], finished['reason'], finished['lives']),
                         ('finished', 'collision', 0))
        self.assertGreater(finished['score'], 0)
        self.assertGreater(finished['distance'], 0)
        self.assertGreater(finished['animationTime'], 0)
        self.assertGreater(len(finished['objects']), 0)
        self.assertFalse(page.locator('#runner-stage-select').is_disabled())
        self.select_stage(page, 'S04')
        self.assert_fresh(page, 'S04')
        self.assertEqual(page.locator('#runner-toggle').inner_text(), 'ゲーム開始')
        fresh = self.state(page)
        page.evaluate('runnerClock.advance(10000,120)')
        self.assertEqual(self.state(page), fresh)
        self.toggle(page)
        page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
        page.evaluate('runnerClock.advance(1000,120)')
        self.assertAlmostEqual(self.state(page)['distance'], 200, delta=1e-6)
        self.assert_isolated(page, errors, requests)

    def test_running_and_paused_reject_changes_and_retry_keeps_stage(self):
        page, errors, requests = self.preview_runner()
        self.select_stage(page, 'S05')
        initial = self.state(page)
        select = page.locator('#runner-stage-select')
        self.toggle(page)
        page.evaluate('runnerClock.step(0)')
        # 現行S05の先頭のトゲ岩に当たる前に、走行中の変更拒否を検証する。
        page.evaluate('runnerClock.advance(1000,60)')
        self.assertEqual(self.state(page)['mode'], 'running')
        self.assertTrue(select.is_disabled())
        # disabled属性だけでなく、遅延したchangeイベントも走行中は拒否する。
        select.evaluate("s=>{s.value='S02';s.dispatchEvent(new Event('change',{bubbles:true}));}")
        self.assertEqual(self.state(page)['stageId'], 'S05')
        self.assertEqual(select.input_value(), 'S05')
        self.toggle(page)
        self.assertTrue(select.is_disabled())
        paused = self.state(page)
        select.evaluate("s=>{s.value='S03';s.dispatchEvent(new Event('change',{bubbles:true}));}")
        self.assertEqual(self.state(page), paused)
        self.assertEqual(select.input_value(), 'S05')
        page.evaluate('runnerClock.advance(10000,120)')
        self.assertEqual(self.state(page), paused)
        self.toggle(page)
        page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
        self.continue_to_gameover(page, 120)
        self.assertFalse(select.is_disabled())
        self.toggle(page)
        page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
        retried = self.state(page)
        self.assertEqual((retried['stageId'], retried['mode']), ('S05', 'running'))
        self.assertEqual(retried['goalDistance'], EXPECTED['S05'].goal_distance)
        self.assertEqual((retried['distance'], retried['elapsed'], retried['score'],
                          retried['animationTime']), (0, 0, 0, 0))
        self.assertEqual(retried['objects'], initial['objects'])
        self.assertEqual(retried['nextSpawn'], initial['nextSpawn'])
        self.assertIsNone(retried['reason'])
        self.assertEqual((retried['lives'], retried['invincibleRemaining']), (2, 0))
        self.assertTrue(page.locator('#runner-result').is_hidden())
        self.assertTrue(select.is_disabled())
        self.assert_isolated(page, errors, requests)

    def test_two_lives_auto_continue_and_immunity_freeze_at_60_and_120_hz(self):
        for suffix in ('', '?stagePreview=1'):
            for hz in (60, 120):
                with self.subTest(suffix=suffix, hz=hz):
                    page, errors, requests = self.preview_runner(suffix)
                    initial = self.state(page)
                    self.assert_hearts(page, 2)
                    self.toggle(page)
                    page.evaluate('runnerClock.step(0)')
                    hit = self.advance_to_collision(page, hz)
                    self.assertEqual((hit['mode'], hit['reason'], hit['lives']), ('running', None, 1))
                    self.assertGreater(hit['score'], 0)
                    self.assertAlmostEqual(hit['invincibleRemaining'], 1, delta=1/hz + 1e-6)
                    self.assert_hearts(page, 1)
                    self.assertTrue(page.locator('#runner-result').is_hidden())
                    self.assertEqual(page.locator('#runner-toggle').inner_text(), '一時停止')
                    self.assertFalse(page.locator('#runner-jump').is_disabled())
                    self.assertGreater(self.snapshot(page)['pending'], 0)
                    self.assertIsNotNone(self.snapshot(page)['shield'])
                    if suffix:
                        select = page.locator('#runner-stage-select')
                        self.assertTrue(select.is_disabled())
                        select.evaluate("s=>{s.value='S06';s.dispatchEvent(new Event('change',{bubbles:true}));}")
                        self.assertEqual(select.input_value(), 'S01')
                    # 無敵中も実タッチでジャンプでき、距離・得点・スターを保持する。
                    self.tap(page)
                    jumped = self.state(page)
                    self.assertEqual((jumped['distance'], jumped['score'], jumped['objects']),
                                     (hit['distance'], hit['score'], hit['objects']))
                    page.evaluate('hz=>runnerClock.advance(250,hz)', hz)
                    protected = self.state(page)
                    self.assertEqual((protected['mode'], protected['lives']), ('running', 1))
                    self.assertLess(protected['feetY'], 470)
                    self.assertAlmostEqual(protected['invincibleRemaining'], hit['invincibleRemaining']-.25, delta=1e-6)
                    self.assertAlmostEqual(protected['distance'], hit['distance']+50, delta=1e-6)
                    self.assertGreaterEqual(protected['score'], hit['score'])
                    self.assert_hearts(page, 1)
                    # ユーザーによる一時停止は手動再開を維持し、無敵時間も止める。
                    self.toggle(page)
                    paused = self.state(page)
                    self.assertEqual(paused['mode'], 'paused')
                    self.assertEqual(page.evaluate('runnerClock.advance(300000)'), 0)
                    self.assertEqual(self.state(page), paused)
                    self.assertEqual(page.locator('#runner-toggle').inner_text(), '再開')
                    # 回転、非表示、BFCacheのそれぞれで時間・足場・ジャンプを凍結。
                    for interruption in ('rotation', 'visibility', 'pagehide'):
                        self.toggle(page)
                        page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
                        if interruption == 'rotation':
                            page.set_viewport_size({'width':844,'height':390})
                            page.evaluate("window.dispatchEvent(new Event('orientationchange'))")
                        elif interruption == 'visibility':
                            page.evaluate("""() => {
                              Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});
                              document.dispatchEvent(new Event('visibilitychange'));
                            }""")
                        else:
                            page.evaluate("window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}))")
                        self.settle(page)
                        self.assertEqual(self.state(page), paused, interruption)
                        page.evaluate('runnerClock.advance(300000)')
                        self.assertEqual(self.state(page), paused, interruption)
                        if interruption == 'visibility':
                            page.evaluate("""() => {
                              delete document.hidden;
                              document.dispatchEvent(new Event('visibilitychange'));
                            }""")
                        elif interruption == 'pagehide':
                            page.evaluate("window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}))")
                        self.settle(page)
                        self.assertEqual(self.state(page), paused, interruption)
                        self.assertEqual(page.locator('#runner-toggle').inner_text(), '再開')
                    self.toggle(page)
                    page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
                    self.assertEqual(self.state(page)['distance'], paused['distance'])
                    self.assertEqual(self.state(page)['invincibleRemaining'], paused['invincibleRemaining'])
                    page.evaluate('hz=>runnerClock.advance(600,hz)', hz)
                    self.assertAlmostEqual(self.state(page)['invincibleRemaining'], protected['invincibleRemaining']-.6, delta=1e-6)
                    self.assertEqual(self.state(page)['lives'], 1)
                    page.evaluate('hz=>runnerClock.advance(200,hz)', hz)
                    self.assertEqual(self.state(page)['invincibleRemaining'], 0)
                    self.assertIsNone(self.snapshot(page)['shield'])
                    self.assertEqual(self.state(page)['lives'], 1)
                    # 二重の一時停止/再開入力もプレイ状態を壊さない。
                    before = self.state(page)
                    self.toggle(page)
                    self.toggle(page)
                    self.assertEqual(self.state(page), before)
                    page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
                    ended = self.advance_to_collision(page, hz)
                    self.assertEqual((ended['mode'], ended['reason'], ended['lives']), ('finished', 'collision', 0))
                    self.assertGreater(ended['distance'], hit['distance']+200)
                    self.assertGreaterEqual(ended['score'], hit['score'])
                    self.assertEqual(page.locator('#runner-result-title').inner_text(), 'ゲームオーバー')
                    self.assert_hearts(page, 0)
                    self.assertEqual(page.evaluate('runnerClock.advance(10000)'), 0)
                    self.assertEqual(self.state(page), ended)
                    self.toggle(page)
                    page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
                    retried = self.state(page)
                    self.assertEqual((retried['mode'], retried['lives'], retried['invincibleRemaining']), ('running', 2, 0))
                    self.assertEqual(retried['hitFeedbackRemaining'], 0)
                    self.assertIsNone(retried['hitPoint'])
                    self.assertEqual((retried['distance'], retried['elapsed'], retried['score']), (0, 0, 0))
                    self.assertEqual(retried['objects'], initial['objects'] if suffix else [])
                    self.assertEqual(retried['nextSpawn'], initial['nextSpawn'])
                    self.assertEqual(retried['stageId'], hit['stageId'])
                    self.assert_hearts(page, 2)
                    self.assert_isolated(page, errors, requests)
                    page.context.close()

    def test_clear_with_one_life_retries_same_course_with_two_lives(self):
        for suffix in ('', '?stagePreview=1'):
            with self.subTest(suffix=suffix):
                page, errors, requests = self.preview_runner(suffix)
                initial = self.state(page)
                self.toggle(page)
                page.evaluate('runnerClock.step(0)')
                # ゴール判定の直前を作り、実際のRAFとボタンによる終了・再挑戦を検証する。
                page.evaluate("""() => {
                  runnerPreviewState.distance=runnerPreviewState.goalDistance-1;
                  runnerPreviewState.lives=1;
                }""")
                page.evaluate('runnerClock.advance(10,120)')
                cleared = self.state(page)
                self.assertEqual((cleared['mode'], cleared['reason'], cleared['lives']),
                                 ('finished', 'clear', 1))
                self.assertEqual(page.locator('#runner-result-title').inner_text(), 'クリア！')
                self.assert_hearts(page, 1)
                self.toggle(page)
                page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
                retried = self.state(page)
                self.assertEqual((retried['mode'], retried['lives'], retried['invincibleRemaining']),
                                 ('running', 2, 0))
                self.assertEqual((retried['distance'], retried['score']), (0, 0))
                self.assertEqual(retried['objects'], initial['objects'] if suffix else [])
                self.assertEqual(retried['nextSpawn'], initial['nextSpawn'])
                self.assertEqual(retried['stageId'], cleared['stageId'])
                self.assert_hearts(page, 2)
                self.assert_isolated(page, errors, requests)

    def test_s01_to_s06_score_100_without_damage_at_60_and_120_hz(self):
        for stage_id in ('S01', 'S02', 'S03', 'S04', 'S05', 'S06'):
            goal_distance = EXPECTED[stage_id].goal_distance
            goal_seconds = goal_distance / 200
            for hz in (60, 120):
                with self.subTest(stage=stage_id, hz=hz):
                    page, errors, requests = self.preview_runner()
                    self.select_stage(page, stage_id)
                    self.toggle(page)
                    page.evaluate('runnerClock.step(0)')
                    now = 0
                    for seconds in LATEST_INPUTS[stage_id]:
                        target = seconds * 1000
                        page.evaluate('args=>runnerClock.advance(...args)', [target - now, hz])
                        self.tap(page)
                        now = target
                    page.evaluate('args=>runnerClock.advance(...args)',
                                  [goal_seconds * 1000 - now, hz])
                    state = self.state(page)
                    self.assertEqual((state['stageId'], state['mode'], state['reason'], state['score']),
                                     (stage_id, 'finished', 'clear', 100))
                    self.assertAlmostEqual(state['distance'], goal_distance, delta=1e-6)
                    self.assertAlmostEqual(state['elapsed'], goal_seconds, delta=1e-6)
                    self.assertEqual((state['lives'], state['invincibleRemaining']), (2, 0))
                    self.assertEqual(page.locator('#runner-result-title').inner_text(), 'クリア！')
                    self.assertEqual(page.locator('#runner-result-score').inner_text(), '100')
                    self.assertEqual(page.locator('#runner-progress').inner_text(), '100')
                    self.assert_hearts(page, 2)
                    self.assertFalse(page.locator('#runner-stage-select').is_disabled())
                    self.assertEqual(self.snapshot(page)['pending'], 0)
                    self.select_stage(page, 'S02' if stage_id == 'S01' else 'S01')
                    self.assert_fresh(page, 'S02' if stage_id == 'S01' else 'S01')
                    self.assert_isolated(page, errors, requests)
                    page.context.close()

    def test_phone_tablet_portrait_landscape_select_and_touch_controls(self):
        for width, height in ((375, 667), (390, 844), (667, 375), (844, 390),
                              (768, 1024), (1024, 768)):
            with self.subTest(width=width, height=height):
                page, errors, requests = self.preview_runner(width=width, height=height)
                select = page.locator('#runner-stage-cards button').first
                self.assertGreaterEqual(select.bounding_box()['height'], 44)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                content_height = page.evaluate('document.documentElement.scrollHeight')
                self.assertGreater(content_height, 0)
                # 縦画面はスクロールを許可。横画面でも説明・HUD・操作欄が重ならず、全ボタンが画面内に収まる。
                boxes = [page.locator(selector).bounding_box() for selector in
                         ('#runner-preview', '.runner-hud', '#runner-viewport', '.runner-footer')]
                for i, box in enumerate(boxes):
                    self.assertLessEqual(box['y'] + box['height'], content_height + 1)
                    for other in boxes[i + 1:]:
                        overlap_x = min(box['x'] + box['width'], other['x'] + other['width']) - max(box['x'], other['x'])
                        overlap_y = min(box['y'] + box['height'], other['y'] + other['height']) - max(box['y'], other['y'])
                        self.assertTrue(overlap_x <= 0 or overlap_y <= 0)
                self.assertTrue(page.get_by_label('ステージ', exact=False).count() > 0)
                for stage_id in EXPECTED:
                    self.select_stage(page, stage_id)
                    self.assert_fresh(page, stage_id)
                    box = select.bounding_box()
                    self.assertGreaterEqual(box['x'], 0)
                    self.assertLessEqual(box['x'] + box['width'], width)
                self.select_stage(page, 'S06')
                # 実タッチ入力で開始・ジャンプ・停止。RAFは決定的な時刻で進める。
                def touch_button(selector):
                    button = page.locator(selector)
                    button.scroll_into_view_if_needed()
                    box = button.bounding_box()
                    self.assertGreaterEqual(box['height'], 44)
                    page.touchscreen.tap(box['x'] + box['width']/2, box['y'] + box['height']/2)
                touch_button('#runner-toggle')
                page.evaluate('runnerClock.step(0)')
                touch_button('#runner-jump')
                page.evaluate('runnerClock.advance(225,60)')
                self.assertLess(self.state(page)['feetY'], 470)
                touch_button('#runner-toggle')
                self.assertEqual(self.state(page)['mode'], 'paused')
                self.assertTrue(select.is_disabled())
                self.assert_isolated(page, errors, requests)

    def test_formal_and_preview_speed_routes_and_snapshot_replay(self):
        subprocess.run(["node", "--test", "tests/runner_preview_speed_test.mjs"],
                       cwd=canvas.ROOT, check=True, timeout=120)

    def test_preview_speed_correction_survives_retry_and_selection(self):
        page, errors, requests = self.preview_runner()
        self.select_stage(page, 'S07')
        original = self.state(page)
        for expected in ('goldfish', 'salamander', 'goldfish'):
            page.locator(f'#runner-character-cards [data-choice="{expected}"]').click()
            self.settle(page)
            current = self.state(page)
            self.assertEqual(current['characterId'], expected)
            ratio = current['speed'] / 200
            self.assertEqual(current['lifts'][0]['speed'], original['lifts'][0]['speed'] * ratio)
            self.assertEqual(current['stageVersion'], 2)
            self.assertEqual(current['birds'], original['birds'])
            self.assertEqual(current['spikes'], original['spikes'])

        initial = self.state(page)
        self.toggle(page)
        for attempt in range(3):
            page.evaluate("""() => {
                for (let i = 0; i < 1200 && runnerPreviewState.mode === 'running'; i++)
                    runnerClock.advance(1000/60, 60);
            }""")
            self.assertEqual(self.state(page)['mode'], 'finished')
            if attempt < 2:
                self.toggle(page)
                self.assertEqual(self.state(page), {**initial, 'mode': 'running'})

        self.select_stage(page, 'S08')
        s08 = self.state(page)
        self.assertEqual(s08['characterId'], 'goldfish')
        page.locator('#runner-character-cards [data-choice="sloth"]').click()
        self.settle(page)
        self.toggle(page)
        page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
        motion = page.evaluate("""async () => {
            const {getStage, birdCenter, spikeCenter, fallingRockPosition} =
                await import(document.querySelector('script[type="module"]').src);
            const raw = getStage('S08', 2);
            const first = structuredClone(runnerPreviewState);
            const rock = first.fallingRocks[0];
            runnerClock.advance((rock.warningTime + 0.1) * 1000, 60);
            const state = runnerPreviewState;
            const bird = state.birds[0], spike = state.spikes[0];
            const birdTravel = birdCenter(first, bird).x - birdCenter(state, bird).x - state.distance;
            const rawRock = raw.fallingRocks[0];
            const midFall = (definition) => fallingRockPosition({
                ...state, elapsed: definition.fallStartTime + rawRock.fallDuration / 2,
            }, definition);
            const rockPosition = midFall(rock);
            const rawPosition = midFall(rawRock);
            return {
                version: state.stageVersion, speed: state.speed,
                warning: fallingRockPosition(state, rock).phase,
                birdSpeed: birdTravel / state.elapsed, expectedBirdSpeed: raw.birds[0].speed,
                birdY: birdCenter(state, bird).y, expectedBirdY: birdCenter(state, raw.birds[0]).y,
                spikeY: spikeCenter(state, spike).y, expectedSpikeY: spikeCenter(state, raw.spikes[0]).y,
                phase: rockPosition.phase, rockY: rockPosition.y, expectedRockY: rawPosition.y,
                liftSpeed: state.lifts[0].speed, expectedLiftSpeed: raw.lifts[0].speed * 0.17,
            };
        }""")
        self.assertEqual((motion['version'], motion['speed'], motion['warning'], motion['phase']),
                         (2, 34, 'warning', 'falling'))
        for field in ('birdSpeed', 'birdY', 'spikeY', 'rockY', 'liftSpeed'):
            self.assertAlmostEqual(motion[field], motion['expected' + field[0].upper() + field[1:]])
        page.evaluate('runnerClock.advance(60000,60)')
        self.assertEqual(self.state(page)['mode'], 'finished')
        page.locator('#runner-character-cards [data-choice="goldfish"]').click()
        self.settle(page)
        self.select_stage(page, 'S07')
        self.assertEqual(self.state(page), initial)
        self.assert_isolated(page, errors, requests)

    def test_s08_early_warning_touch_and_high_route(self):
        for width, height in ((390, 844), (844, 390), (1024, 768)):
            with self.subTest(width=width, height=height):
                page, errors, requests = self.preview_runner(width=width, height=height)
                self.select_stage(page, 'S08')
                self.assertEqual(self.state(page)['stageVersion'], 2)
                for character in ('goldfish', 'shiba'):
                    page.locator(f'#runner-character-cards [data-choice="{character}"]').click()
                    self.settle(page)
                    self.assertEqual(self.state(page)['characterId'], character)

                def touch(selector):
                    box = page.locator(selector).bounding_box()
                    self.assertGreaterEqual(box['width'], 44)
                    self.assertGreaterEqual(box['height'], 44)
                    page.touchscreen.tap(box['x'] + box['width']/2, box['y'] + box['height']/2)

                page.locator('#runner-toggle').scroll_into_view_if_needed()
                touch('#runner-toggle')
                page.evaluate('runnerClock.step(0); runnerClock.advance(100, 120)')
                # 最初の警告の黄色の円を、実際に出力されたCanvasの画素で確認。
                warning = """() => {
                  const canvas = document.querySelector('#runner-canvas');
                  const context = canvas.getContext('2d');
                  const {fallingRocks: [rock], distance} = runnerPreviewState;
                  const point = context.getTransform().transformPoint({
                    x: 186 + rock.x - distance + 15, y: 470 - rock.height
                  });
                  const pixel = context.getImageData(Math.round(point.x), Math.round(point.y), 1, 1).data;
                  const box = canvas.getBoundingClientRect();
                  const x = box.left + point.x * box.width / canvas.width;
                  const y = box.top + point.y * box.height / canvas.height;
                  return {rgb: [...pixel].slice(0, 3), visible: document.elementFromPoint(x, y) === canvas};
                }"""
                self.assertNotEqual(page.evaluate(warning)['rgb'], [255, 243, 189])
                page.evaluate('runnerClock.advance(25, 120)')
                self.assertEqual(page.evaluate(warning), {'rgb': [255, 243, 189], 'visible': True})
                now = 125
                for target in (3050, 4250, 5450, 6550, 8080, 9450, 10750):
                    page.evaluate('ms => runnerClock.advance(ms, 120)', target - now)
                    # ゲーム内時刻を進めず、連続描画後のブラウザの描画を待つ。
                    page.evaluate('runnerClock.settle()')
                    touch('#runner-jump')
                    self.assertIsNone(self.state(page)['supportId'])
                    now = target
                page.evaluate('runnerClock.advance(300, 120)')
                state = self.state(page)
                self.assertLess(state['feetY'], 180)
                sprite = self.snapshot(page)['sprite']
                self.assertGreaterEqual(sprite['y'], 0)
                self.assertLess(sprite['y'] + sprite['height'], 540)
                touch('#runner-toggle')
                paused = self.state(page)
                self.assertEqual(paused['mode'], 'paused')
                page.evaluate('runnerClock.advance(1000, 120)')
                self.assertEqual(self.state(page), paused)
                touch('#runner-toggle')
                page.evaluate('runnerClock.advance(150, 120)')
                self.assertGreater(self.state(page)['distance'], paused['distance'])
                self.assert_isolated(page, errors, requests)

    def test_rotation_app_switch_and_bfcache_keep_stage_and_wait_for_resume(self):
        for stage_id, jump_ms in (('S06', 2000), ('S08', 3050)):
            with self.subTest(stage=stage_id):
                page, errors, requests = self.preview_runner()
                self.select_stage(page, stage_id)
                self.toggle(page)
                page.evaluate('runnerClock.step(0)')
                page.evaluate('ms => runnerClock.advance(ms, 120)', jump_ms)
                self.tap(page)
                page.evaluate('runnerClock.advance(225,120)')
                before = self.state(page)
                page.set_viewport_size({'width': 844, 'height': 390})
                page.evaluate("window.dispatchEvent(new Event('orientationchange'))")
                self.settle(page)
                before['mode'] = 'paused'
                self.assertEqual(self.state(page), before)
                page.evaluate("""() => {
                  Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});
                  document.dispatchEvent(new Event('visibilitychange'));
                  window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}));
                }""")
                paused = self.state(page)
                self.assertEqual(paused['mode'], 'paused')
                self.assertEqual(paused['stageId'], stage_id)
                page.evaluate('runnerClock.advance(10000,120)')
                self.assertEqual(self.state(page), paused)
                page.evaluate("""() => {
                  delete document.hidden;
                  document.dispatchEvent(new Event('visibilitychange'));
                  window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
                }""")
                self.settle(page)
                self.assertEqual(self.state(page), paused)
                self.assertTrue(page.locator('#runner-stage-select').is_disabled())
                self.assertEqual(page.locator('#runner-toggle').inner_text(), '再開')
                self.toggle(page)
                page.evaluate('runnerClock.step(runnerClock.snapshot().now)')
                self.assertEqual(self.state(page)['distance'], paused['distance'])
                page.evaluate('runnerClock.advance(100,120)')
                self.assertAlmostEqual(self.state(page)['distance'], paused['distance'] + 20, delta=1e-6)
                self.assert_isolated(page, errors, requests)

    def test_ready_and_finished_restore_stage_selection_after_app_switch(self):
        for finished in (False, True):
            with self.subTest(finished=finished):
                page, errors, requests = self.preview_runner()
                if finished:
                    self.toggle(page)
                    page.evaluate('runnerClock.step(0)')
                    page.evaluate('runnerClock.advance(10000,60)')
                    self.continue_to_gameover(page)
                    self.assertEqual(self.state(page)['mode'], 'finished')
                before = self.state(page)
                page.evaluate("""() => {
                  Object.defineProperty(document,'hidden',{configurable:true,get:()=>true});
                  document.dispatchEvent(new Event('visibilitychange'));
                  window.dispatchEvent(new PageTransitionEvent('pagehide',{persisted:true}));
                }""")
                self.assertTrue(page.locator('#runner-stage-select').is_disabled())
                page.evaluate('runnerClock.advance(10000,60)')
                self.assertEqual(self.state(page), before)
                page.evaluate("""() => {
                  delete document.hidden;
                  document.dispatchEvent(new Event('visibilitychange'));
                  window.dispatchEvent(new PageTransitionEvent('pageshow',{persisted:true}));
                }""")
                self.settle(page)
                self.assertEqual(self.state(page), before)
                self.assertFalse(page.locator('#runner-stage-select').is_disabled())
                self.select_stage(page, 'S06')
                self.assert_fresh(page, 'S06')
                self.assert_isolated(page, errors, requests)


if __name__ == '__main__':
    unittest.main()
