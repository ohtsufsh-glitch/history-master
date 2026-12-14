"""Price migration through the deployed parent, iframe, DB and backup UI."""
import json
import mimetypes
import re
from pathlib import Path
import subprocess
import tempfile
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect
import pet_formal_test
from plush_test import ROOT

APP_VERSION = re.search(r'const APP_VERSION = "(v[\d.]+)";', (ROOT / 'index.html').read_text())[1]
BASE = '69025711fd2a18a65499605078120be92540c770'
ITEMS = [
    ('meal', 'food', 50, 30, 3),
    ('snack', 'food', 80, 40, 5),
    ('feast', 'food', 150, 60, 8),
    ('ball', 'toy', 80, 40, 5),
    ('plush', 'toy', 120, 60, 8),
]


class PetPriceHistoryTest(unittest.TestCase):
    setUpClass = classmethod(pet_formal_test.FormalPetTest.setUpClass.__func__)
    tearDownClass = classmethod(pet_formal_test.FormalPetTest.tearDownClass.__func__)
    setUp = pet_formal_test.FormalPetTest.setUp
    tearDown = pet_formal_test.FormalPetTest.tearDown
    ready = pet_formal_test.FormalPetTest.ready
    ledger = pet_formal_test.FormalPetTest.ledger
    ui_start = pet_formal_test.FormalPetTest.ui_start
    ui_buy = pet_formal_test.FormalPetTest.ui_buy
    assert_ui_home_reload = pet_formal_test.FormalPetTest.assert_ui_home_reload

    def enter_pet(self, who):
        self.page.evaluate('who=>navigateHome(who)', who)
        self.page.locator('#open-pet').click()
        self.ui = self.page.frame_locator('#pet iframe')

    def serve_old_code(self, page):
        # Page-scoped routes let both versions use the same origin and IndexedDB.
        # Image content is shared. Serve executable sources and HTML from Git.
        sources = {}

        def legacy(route):
            path = urlsplit(route.request.url).path.lstrip('/')
            if Path(path).suffix not in ('.html', '.js', '.css'):
                route.continue_()
                return
            if path not in sources:
                sources[path] = subprocess.check_output(['git', 'show', f'{BASE}:{path}'], cwd=ROOT)
            route.fulfill(content_type=mimetypes.guess_type(path)[0], body=sources[path])

        page.route('**/*', legacy)

    def export(self, path):
        with self.page.expect_download() as download:
            self.page.evaluate('exportBackup()')
        download.value.save_as(path)
        backup = json.loads(path.read_text())
        self.assertEqual(backup['backupVersion'], 12)
        self.assertEqual(len(backup['data']), 22)
        return backup

    def restore(self, path, expected):
        self.page.evaluate("""async()=>{await navigate('admin');
          document.querySelector('#admin-backup-group').open=true;
          document.querySelector('#backup-panel').classList.remove('hidden');}""")
        self.page.locator('#backup-file').set_input_files(path)
        expect(self.page.locator('#backup-preview')).to_contain_text('検査OK')
        self.page.locator('#backup-restore').click()
        expect(self.page.locator('#backup-preview')).to_contain_text('復元が完了しました')
        self.page.wait_for_function('!backingUp')
        actual = self.page.evaluate('snapshotAllStores()')
        self.assert_preserved(expected['data'], actual)

    def assert_preserved(self, before, after, restored=True):
        self.assertEqual(after['petTransactions'], before['petTransactions'])
        self.assertEqual(after['coinSpends'], before['coinSpends'])
        for key in ('coinEvents', 'reviewEvents'):
            self.assertEqual(after[key], before[key])
        states = after['petStates']
        self.assertEqual(len(states), len(before['petStates']))
        for old, new in zip(before['petStates'], states):
            if restored:
                self.assertNotEqual(new['epoch'], old['epoch'])
            else:
                self.assertEqual(new['epoch'], old['epoch'])
            self.assertEqual(new['profile'], old['profile'])
            self.assertEqual(new['selectedPetId'], old['selectedPetId'])
            self.assertEqual(set(new['pets']), set(old['pets']))
            for pet_id, pet in old['pets'].items():
                updated = new['pets'][pet_id]
                for key in ('petId', 'points', 'strokes', 'strokeDay', 'lastStrokeAt'):
                    self.assertEqual(updated[key], pet[key])
                self.assertGreaterEqual(updated['updatedAt'], pet['updatedAt'])
                hours = (updated['updatedAt'] - pet['updatedAt']) / 3_600_000
                self.assertAlmostEqual(updated['fullness'], max(0, pet['fullness'] - hours))
                self.assertAlmostEqual(updated['mood'], max(0, pet['mood'] - hours * .5))

    def test_legacy_update_replay_old_tab_and_backup_round_trip(self):
        with tempfile.TemporaryDirectory(prefix='pet-price-history-') as temp:
            old_path = Path(temp) / 'old.json'
            mixed_path = Path(temp) / 'mixed.json'
            again_path = Path(temp) / 'restored.json'
            current = self.page
            old = self.context.new_page()
            old.on('dialog', self.dialog_handler)
            self.serve_old_code(old)
            self.page = old
            old.goto(self.url)
            self.ready()
            self.assertEqual(old.evaluate('APP_VERSION'), 'v1.7.96')
            self.ui_start('student', 3000)
            self.ui.locator('[data-adopt=sloth]').click()
            self.page.wait_for_function("async()=>(await readAll('petTransactions')).length===2")
            for item, kind, price, _, points in ITEMS:
                self.ui_buy(item, kind, 'sloth', price, points)
            self.assertEqual(self.ledger()['balance'], 1520)
            self.enter_pet('test')
            self.ui.locator('[data-adopt=bear]').click()
            self.ui.locator('[data-adopt=shiba]').click()
            expect(self.ui.locator('#pet-list')).to_be_enabled()
            self.ui_buy('meal', 'food', 'bear', 0, 3)
            self.assertEqual(self.ledger()['balance'], 0)
            old_backup = self.export(old_path)
            self.enter_pet('student')
            expect(self.ui.locator('#stroke')).to_be_enabled()

            # Re-enter using the new parent and iframe on the same saved DB.
            self.page = current
            current.bring_to_front()
            current.reload()
            self.ready()
            self.assertEqual(current.evaluate('[APP_VERSION,db.version]'), [APP_VERSION, 12])
            self.enter_pet('student')
            expect(self.ui.locator('#stroke')).to_be_enabled()
            self.assert_preserved(old_backup['data'], current.evaluate('snapshotAllStores()'), restored=False)
            self.assertEqual(self.ledger()['balance'], 1520)

            legacy_meal = next(t for t in old_backup['data']['petTransactions']
                               if t['profile'] == 'student' and t['itemId'] == 'meal')
            before = self.ledger()
            replay = current.evaluate("""async id=>connectFormalPet(formalPet.frame.contentWindow)
                .transact('buy','meal',Date.now(),Date.now(),'sloth',id)""", legacy_meal['id'])
            self.assertTrue(replay['replayed'])
            self.assertEqual(replay['gained'], 0)
            self.assertEqual(self.ledger(), before)

            self.ui.locator('#pet-list').select_option('shiba')
            self.page.wait_for_function("""async()=>(await readAll('petStates'))
                .find(s=>s.profile==='student').selectedPetId==='shiba'""")
            self.ui.locator('#stroke').tap()
            self.page.wait_for_function("""async()=>(await readAll('petStates'))
                .find(s=>s.profile==='student').pets.shiba.points===5""")
            self.ui_buy('meal', 'food', 'shiba', 30, 3)
            mixed = self.ledger()
            self.assertEqual(mixed['balance'], 1490)
            for key in ('transactions', 'spends'):
                store = 'petTransactions' if key == 'transactions' else 'coinSpends'
                self.assertEqual(len(mixed[key]), len(old_backup['data'][store]) + 1)
                records = {record['id']: record for record in mixed[key]}
                self.assertEqual([records[row['id']] for row in old_backup['data'][store]], old_backup['data'][store])

            # A tab which already loaded the old code rejects the new price.
            # Switching tabs can independently update the gift heartbeat.
            old.bring_to_front()
            before = self.ledger()
            rejected = old.evaluate("""async()=>{try {
              await connectFormalPet(formalPet.frame.contentWindow)
                .transact('buy','meal',Date.now(),Date.now(),'shiba',crypto.randomUUID());
              return null;
            } catch(error) {return error.message;}}""")
            self.assertIn('保存データ・取引が不正', rejected)
            self.assertEqual(self.ledger(), before)
            old.close()
            current.bring_to_front()
            self.assert_ui_home_reload(1490)
            mixed_backup = self.export(mixed_path)

            self.restore(old_path, old_backup)
            self.enter_pet('student')
            expect(self.ui.locator('#coins')).to_have_text('1,520枚')
            self.restore(mixed_path, mixed_backup)
            self.assert_preserved(mixed_backup['data'], self.export(again_path)['data'])
            self.enter_pet('student')
            expect(self.ui.locator('#coins')).to_have_text('1,490枚')
            self.assert_rejects_invalid_history(mixed_backup)
            self.enter_pet('test')
            expect(self.ui.locator('#coins')).to_have_text('0枚')
            self.page.wait_for_function('petPending===0')
            self.page.locator('#test-pet-reset').click()
            expect(self.page.locator('#test-pet-status')).to_contain_text('初期化しました')
            self.enter_pet('student')
            expect(self.ui.locator('#coins')).to_have_text('1,490枚')
            reset = self.ledger()
            for key in ('transactions', 'spends'):
                self.assertEqual(reset[key], [r for r in mixed[key] if r['profile'] == 'student'])
            self.assertFalse(next(s for s in reset['states'] if s['profile'] == 'test')['pets'])

    def test_old_parent_cannot_charge_for_new_iframe_price(self):
        self.serve_old_code(self.page)
        self.page.reload()
        self.ready()
        self.assertEqual(self.page.evaluate('APP_VERSION'), 'v1.7.96')
        self.ui_start('student', 100)
        self.page.locator('#pet-home').click()
        self.page.unroute('**/*')
        # Cache miss after deployment: the old parent embeds today's files.
        self.page.locator('#open-pet').click()
        self.ui.locator('#food').tap()
        meal = self.ui.locator('[data-item=meal]')
        expect(meal.locator('..').locator('p').first).to_have_text('30枚')
        before = self.ledger()
        meal.tap()
        expect(self.ui.locator('#save-status')).to_contain_text('商品価格を確認できません')
        self.assertEqual(self.ledger(), before)

    def assert_rejects_invalid_history(self, backup):
        accepted = self.page.evaluate("""backup=>{
          const validate=data=>validateBackup({...backup,data});
          validate(backup.data);
          const amount=(d,t,value)=>{
            t.amount=value;
            d.coinSpends.find(s=>s.id===t.id).amount=value;
          };
          const edits={
            arbitrary:(d,t)=>amount(d,t,31),
            otherItemPrice:(d,t)=>amount(d,t,80),
            negative:(d,t)=>amount(d,t,-1),
            fractional:(d,t)=>amount(d,t,30.5),
            numericString:(d,t)=>amount(d,t,'30'),
            paidTest:d=>amount(d,d.petTransactions.find(t=>t.profile==='test'&&t.action==='buy'),30),
            paidFirst:d=>amount(d,d.petTransactions.find(t=>t.action==='adopt-free'),30),
            wrongAdoption:d=>amount(d,d.petTransactions.find(t=>t.action==='adopt'),60),
            mismatchedAmount:(d,t)=>{d.coinSpends.find(s=>s.id===t.id).amount=t.amount===50?30:50;},
            mismatchedAt:(d,t)=>{d.coinSpends.find(s=>s.id===t.id).at='2099-01-01T00:00:00.000Z';},
            mismatchedProfile:(d,t)=>{d.coinSpends.find(s=>s.id===t.id).profile='test';},
            missingSpend:(d,t)=>{d.coinSpends=d.coinSpends.filter(s=>s.id!==t.id);},
            duplicate:(d,t)=>d.petTransactions.push(t),
            invalidTime:(d,t)=>{t.at=d.coinSpends.find(s=>s.id===t.id).at='not a time';},
            invalidProfile:(d,t)=>{t.profile='unknown';},
            invalidPet:(d,t)=>{t.petId='unknown';},
            unownedPet:(d,t)=>{t.petId='bear';},
            invalidItem:(d,t)=>{t.itemId='unknown';},
            invalidAction:(d,t)=>{t.action='unknown';},
          };
          return Object.entries(edits).flatMap(([name,edit])=>{
            const d=structuredClone(backup.data);
            const meal=d.petTransactions.find(t=>t.profile==='student'&&t.itemId==='meal');
            edit(d,meal);
            try{validate(d);return [name];}catch{return [];}
          });
        }""", backup)
        self.assertEqual(accepted, [])
