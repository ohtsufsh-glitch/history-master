"""Formal-entry UI checks and before/after captures for Issue #197."""
import json
import os
from pathlib import Path
import re

from playwright.sync_api import expect

import pet_formal_test as formal


BASELINE = os.environ.get('PET_UI_BASE')
CAPTURES = os.environ.get('PET_UI_CAPTURES')


class FormalPetUI(formal.FormalPetTest):
    root = BASELINE or formal.base.ROOT

    def measure(self):
        return self.page.evaluate("""async () => {
          await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
          const iframe = document.querySelector('#pet iframe');
          const rect = selector => iframe.contentDocument.querySelector(selector).getBoundingClientRect();
          return {adoptionsTop: rect('#adoptions').top, statusHeight: rect('#care-status').height,
                  iframeHeight: iframe.getBoundingClientRect().height, scrollY};
        }""")

    def verify_layout(self, phases, reference='before'):
        if not BASELINE:
            for label, measurement in phases.items():
                for key, value in phases[reference].items():
                    self.assertAlmostEqual(measurement[key], value, delta=1, msg=f'{label}: {phases}')

    def capture(self, name, phase):
        if CAPTURES:
            path = Path(CAPTURES) / ('before' if BASELINE else 'after')
            path.mkdir(parents=True, exist_ok=True)
            self.page.screenshot(path=path / f'{name}-{phase}.png', full_page=True)

    def test_growth_slot(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.ui_start('test', 0)
        frame = self.page.frames[1]
        growth = frame.locator('#growth')
        expect(frame.locator('#stroke')).to_be_enabled()
        measurements = {}
        cases = [('ipad-portrait', 820, 1180, 100, 1), ('ipad-landscape', 1180, 820, 100, 1),
                 ('split-large-text', 320, 700, 200, 1), ('iphone-portrait', 390, 844, 100, 2),
                 ('iphone-landscape', 844, 390, 100, 2), ('split-view', 500, 700, 100, 2)]
        for name, width, height, scale, owned in (cases[:1] if BASELINE else cases):
            with self.subTest(name=name):
                self.page.set_viewport_size(dict(width=width, height=height))
                if owned == 2 and frame.locator('[data-adopt="sloth"]').count():
                    frame.locator('[data-adopt="sloth"]').click()
                    expect(frame.locator('#pet-sloth')).to_be_enabled()
                pet_id = 'sloth' if owned == 2 else 'shiba'
                seed_points = """async ([id, points]) => {
                  await runnerTransaction(['petStates'], (tx, data) => {
                    const state = data.petStates.find(row => row.profile === 'test');
                    Object.assign(state.pets[id], {points, lastStrokeAt: null, strokes: 0});
                    tx.objectStore('petStates').put(state);
                  });
                  formalPet.frame.contentWindow.dispatchEvent(new Event('formal-resume'));
                }"""
                self.page.evaluate(seed_points, [pet_id, 895])
                expect(frame.locator('#points')).to_have_text('155 / 160 Pt')
                frame.evaluate('scale => document.documentElement.style.fontSize = scale + "%"', scale)
                if name == 'split-view':
                    self.page.evaluate("""() => {
                      Object.defineProperty(visualViewport, 'height', {value: innerHeight - 55});
                      visualViewport.dispatchEvent(new Event('resize'));
                    }""")
                    expect(frame.locator('html')).to_have_attribute('style', re.compile(r'--formal-vh: 645px'))
                self.page.evaluate('window.scrollTo(0, 75)')
                expect(frame.locator('#stroke')).to_be_enabled()
                if name == 'ipad-portrait':
                    frame.locator('#stroke').evaluate('button => button.focus({preventScroll: true})')
                    expect(frame.locator('#stroke')).to_be_focused()
                self.assertEqual(frame.locator('#adoptions button').count(), 3 - owned)
                phases = {'before': self.measure()}
                self.capture(name, 'before')
                if name == 'ipad-portrait':
                    self.page.keyboard.press('Enter')
                else:
                    frame.locator('#stroke').evaluate('button => button.click()')
                expect(growth).to_have_text('+5 Pt　Lv.10になったよ！')
                phases['during'] = self.measure()
                self.capture(name, 'during')
                if not BASELINE:
                    self.assertEqual(growth.get_attribute('role'), 'status')
                    self.assertEqual(growth.get_attribute('aria-live'), 'polite')
                    self.assertEqual(growth.get_attribute('aria-atomic'), 'true')
                    self.assertEqual(frame.locator('.growth-slot').aria_snapshot().count('Lv.10'), 1)
                    if scale > 100:
                        self.assertTrue(growth.evaluate("""e =>
                          e.getBoundingClientRect().height > 1.65 * parseFloat(getComputedStyle(e).fontSize)
                        """))
                expect(growth).to_have_text('', timeout=4000)
                phases['after'] = self.measure()
                self.capture(name, 'after')
                measurements[name] = phases
                if scale > 100:
                    # MAX replaces the progress fraction and can independently change
                    # the stats height at 200%. Compare the long notice at constant MAX,
                    # and all three phases of a regular notice at this same text size.
                    self.verify_layout({key: phases[key] for key in ('during', 'after')}, 'after')
                    self.page.evaluate(seed_points, [pet_id, 0])
                    expect(frame.locator('#points')).to_have_text('0 / 40 Pt')
                    expect(frame.locator('#stroke')).to_be_enabled()
                    isolated = {'before': self.measure()}
                    frame.locator('#stroke').evaluate('button => button.click()')
                    expect(growth).to_have_text('+5 Pt')
                    isolated['during'] = self.measure()
                    expect(growth).to_have_text('', timeout=4000)
                    isolated['after'] = self.measure()
                    measurements['split-large-text-notice-only'] = isolated
                    self.verify_layout(isolated)
                else:
                    self.verify_layout(phases)
        if not BASELINE:
            # Free test purchases leave the balance and adoption availability fixed.
            # Repeated input replaces the notice while its slot is already occupied.
            self.page.evaluate(seed_points, ['sloth', 20])
            expect(frame.locator('#points')).to_have_text('20 / 40 Pt')
            phases = {'before': self.measure()}
            frame.locator('#stroke').evaluate('button => button.click()')
            expect(growth).to_have_text('+5 Pt')
            phases['stroke'] = self.measure()
            frame.locator('#food').evaluate('button => button.click()')
            expect(frame.locator('#shop-coins')).to_have_text('0枚')
            frame.locator('[data-item="meal"]').evaluate('button => button.click()')
            expect(growth).to_have_text('+3 Pt')
            phases['meal'] = self.measure()
            expect(growth).to_have_text('', timeout=4000)
            phases['afterMeal'] = self.measure()
            expect(frame.locator('#toy')).to_have_attribute('aria-disabled', 'false')
            frame.locator('#toy').evaluate('button => button.click()')
            frame.locator('[data-item="plush"]').evaluate('button => button.click()')
            expect(growth).to_have_text('+8 Pt')
            phases['toy'] = self.measure()
            expect(growth).to_have_text('', timeout=4000)
            phases['afterToy'] = self.measure()
            measurements['stroke-meal-toy'] = phases
            self.verify_layout(phases)
        print(json.dumps(measurements, ensure_ascii=False))
        if CAPTURES:
            path = Path(CAPTURES) / ('before' if BASELINE else 'after')
            (path / 'measurements.json').write_text(json.dumps(measurements, indent=2) + '\n')

    def test_title_and_balance_lifecycle(self):
        self.page.emulate_media(reduced_motion='reduce')
        self.install()
        self.page.evaluate("""async () => {
          await runnerTransaction(['coinEvents', 'coinClaims', 'reviewEvents'], tx => {
            for (const name of ['coinEvents', 'coinClaims', 'reviewEvents']) tx.objectStore(name).clear();
            for (const [profile, amount] of [['student', 1234567890], ['test', 5432]]) {
              tx.objectStore('reviewEvents').put({key: 'review:' + profile + ':synthetic',
                profile, amount, questionId: 'TEST-PLUSH-001', difficulty: 'basic',
                at: '2020-01-01T00:00:00.000Z'});
            }
          });
        }""")
        self.page.set_viewport_size(dict(width=320, height=700))
        held = []
        self.page.route('**/pet/pet.js?*', lambda route: held.append(route))
        with self.page.expect_request('**/pet/pet.js?*'):
            self.page.locator('#open-pet').click()
        self.ui = self.page.frame_locator('#pet iframe')
        frame = self.ui
        coins = frame.locator('#coins')
        expect(coins).to_have_text('確認中…')
        expect(frame.locator('header h1')).to_have_text('わくわくペット')
        expect(frame.locator('header .section-kicker')).to_have_text('WAKUWAKU PET')
        expect(frame.locator('header .badge')).to_have_count(0)
        expect(frame.locator('#care-status #coins')).to_have_count(0)
        expect(frame.locator('header img')).to_have_attribute('src', '../assets/coins/crown-gold.webp')
        self.assertEqual(coins.evaluate('e => e.ownerDocument.title'), 'わくわくペット')
        held.pop().continue_()
        self.page.unroute('**/pet/pet.js?*')
        expect(coins).to_have_text('1,234,567,890枚')
        for width in (320, 1180):
            self.page.set_viewport_size(dict(width=width, height=820))
            geometry = coins.evaluate("""e => {
              const title = e.closest('header').querySelector('h1').parentElement.getBoundingClientRect();
              const balance = e.closest('.arcade-balance').getBoundingClientRect();
              return {wraps: balance.top >= title.bottom, fits: balance.right <= innerWidth,
                      textFits: e.parentElement.scrollWidth <= e.parentElement.clientWidth};
            }""")
            self.assertEqual(geometry, dict(wraps=width == 320, fits=True, textFits=True))
            self.capture(f'student-{width}', 'unowned')
        for pet_id, balance in [('shiba', 1234567890), ('sloth', 1234566890), ('bear', 1234565890)]:
            frame.locator(f'[data-adopt="{pet_id}"]').click()
            expect(coins).to_have_text(f'{balance:,}枚')
            expect(frame.locator('#food')).to_be_enabled()
        # A formal opener can remain natively enabled during paid presentation
        # to retain focus. Wait for its actual accessible availability as well.
        expect(frame.locator('#food')).to_have_attribute('aria-disabled','false')
        frame.locator('#food').scroll_into_view_if_needed()
        self.page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
        frame.locator('#food').click()
        expect(frame.locator('#shop')).to_be_visible()
        expect(frame.locator('#shop-coins')).to_have_text('1,234,565,890枚')
        self.page.evaluate("""() => {
          window.putSpend = IDBObjectStore.prototype.add;
          IDBObjectStore.prototype.add = function(value) {
            if (this.name === 'coinSpends') throw Error('synthetic disk failure');
            return putSpend.call(this, value);
          };
        }""")
        frame.locator('[data-item="meal"]').click()
        expect(coins).to_have_text('確認できません')
        expect(frame.locator('#shop-coins')).to_have_text('確認できません')
        self.assertEqual(self.ledger()['balance'], 1234565890)
        self.page.evaluate('() => { IDBObjectStore.prototype.add = putSpend; }')
        frame.locator('#shop-save-retry').click()
        expect(frame.locator('#shop-coins')).to_have_text('1,234,565,890枚')
        frame.locator('[data-item="meal"]').click()
        expect(coins).to_have_text('1,234,565,840枚')
        self.assertEqual(self.ledger()['balance'], 1234565840)

        self.page.evaluate("""async () => {
          await runnerTransaction(['reviewEvents'], (tx, d) => {
            const row = d.reviewEvents.find(r => r.profile === 'student');
            tx.objectStore('reviewEvents').put({...row, amount: row.amount + 2});
          });
          formalPet.frame.contentWindow.dispatchEvent(new Event('formal-resume'));
        }""")
        expect(coins).to_have_text('1,234,565,842枚')
        self.page.evaluate("navigateHome('test')")
        self.page.locator('#open-pet').click()
        expect(self.page.locator('#pet-host-status')).to_contain_text('無料')
        expect(coins).to_have_text('5,432枚')
        frame.locator('[data-adopt="shiba"]').tap()
        frame.locator('#food').tap()
        expect(frame.locator('#shop-coins')).to_have_text('5,432枚')
        frame.locator('[data-item="meal"]').tap()
        expect(frame.locator('#growth')).to_have_text('+3 Pt')
        expect(coins).to_have_text('5,432枚')
        self.assertEqual(self.ledger()['balance'], 5432)
