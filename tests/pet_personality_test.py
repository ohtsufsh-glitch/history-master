"""Per-resident tuning, exact range values and sleeping care on both browsers."""
import json
import unittest
import pet_phase4b_test as phase

class PersonalityTest(unittest.TestCase):
    for_name = phase.Phase4BTest
    setUpClass = classmethod(for_name.setUpClass.__func__)
    tearDownClass = classmethod(for_name.tearDownClass.__func__)
    setUp = for_name.setUp
    tearDown = for_name.tearDown
    settle = for_name.settle
    step = for_name.step
    record = for_name.record
    put = for_name.put
    reload = for_name.reload
    call = for_name.call
    three = for_name.three
    expose = for_name.expose

    def test_exact_controls_json_switch_retention_and_reset(self):
        self.three()
        defaults = {}
        for id in ['shiba','sloth','bear']:
            self.page.select_option('#pet-list',id);self.settle()
            c=json.loads(self.page.locator('#json').input_value());defaults[id]=c
            controls=self.page.locator('#controls input').evaluate_all(
                'es=>es.map(e=>({key:e.id,value:Number(e.value),output:Number(e.nextElementSibling.value)}))')
            for e in controls:
                self.assertEqual(e['value'],c[e['key']],(id,e))
                self.assertEqual(e['output'],c[e['key']],(id,e))
            for key in ['sleepMin','sleepMax']:
                self.assertEqual(self.page.locator('#'+key).get_attribute('max'),'120')
            if id=='sloth':
                self.assertEqual([c[k] for k in ['sleepWeight','walkWeight','depthWeight','sitWeight']], [82.5,16.5,10.5,8])
                self.assertEqual((c['walkMin'],c['walkMax'],c['jumpMin'],c['jumpMax']),(3,9,60,90))
                self.assertEqual((c['sleepMin'],c['sleepMax']),(7.5,20.5))
            for key in ['walkWeight','depthWeight','sitWeight','sleepWeight','walkMin','walkMax','idleMin','idleMax','speed','depthSpeed','sleepMin','sleepMax']:
                self.page.locator('#'+key).evaluate('e=>{e.value=e.min;e.dispatchEvent(new Event("input"))}')
        for id in ['shiba','sloth','bear']:
            self.page.select_option('#pet-list',id);self.settle()
            self.assertEqual(json.loads(self.page.locator('#json').input_value())['walkWeight'],0)
            self.page.locator('#reset').evaluate('e=>e.click()')
            self.assertEqual(json.loads(self.page.locator('#json').input_value()),defaults[id])
        self.assertEqual(self.page.evaluate('__loops()'),1)

    def test_sleeping_stroke_food_and_toys_for_all_residents(self):
        self.three();self.expose()
        self.call('grant');self.call('grant');self.reload()
        for id in ['shiba','sloth','bear']:
            self.page.select_option('#pet-list',id);self.settle()
            self.page.evaluate("(id)=>__residents.get(id).model.enter('sleep')",id);self.step(.01)
            self.assertFalse(self.page.locator('#stroke').is_disabled())
            self.page.locator('#stroke').evaluate('e=>e.click()');self.settle()
            self.assertEqual(self.page.evaluate("(id)=>__residents.get(id).model.state",id),'wake')
            self.step(.1)
            self.assertEqual(self.page.evaluate("(id)=>__residents.get(id).model.state",id),'pet')
            self.step(4)
            for kind,state,cost in [('food','eat',50),('toy','play',80)]:
                self.page.evaluate("(id)=>__residents.get(id).model.enter('sleep')",id);self.step(.01)
                before=self.record()
                self.assertFalse(self.page.locator('#'+kind).is_disabled())
                self.page.locator('#'+kind).evaluate('e=>e.click()')
                self.page.locator('#items button').first.evaluate('e=>e.click()');self.settle()
                self.assertEqual(self.page.evaluate("(id)=>__residents.get(id).model.state",id),state)
                self.assertEqual(self.record()['coins'],before['coins']-cost)
                self.step(3)
        self.assertEqual(self.page.evaluate('__loops()'),1)
