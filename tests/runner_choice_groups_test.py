"""Issue #145 PR-B: 選択領域の折返し・順序と変更前後の比較。合成DBのみ。"""
import os
from pathlib import Path
import subprocess
import unittest
from runner_results_test import RunnerResultsTest


class RunnerChoiceGroupsTest(unittest.TestCase):
    setUpClass = classmethod(RunnerResultsTest.setUpClass.__func__)
    tearDownClass = classmethod(RunnerResultsTest.tearDownClass.__func__)
    setUp = RunnerResultsTest.setUp
    tearDown = RunnerResultsTest.tearDown
    enter = RunnerResultsTest.enter

    def test_groups_reflow_and_focus_order(self):
        self.enter()
        for width, height in [(375,667),(390,844),(844,390),(820,1180),(1024,768),(320,768),(507,768)]:
            for scale in [1,2]:
                with self.subTest(width=width,height=height,text_scale=scale):
                    self.page.set_viewport_size(dict(width=width,height=height))
                    self.page.evaluate('(s)=>document.documentElement.style.fontSize=(s*100)+"%"',scale)
                    self.assertTrue(self.page.evaluate('''()=>{
                      const groups=[...document.querySelectorAll('.runner-choice-section')];
                      const box=e=>e.getBoundingClientRect();
                      if(document.documentElement.scrollWidth>innerWidth)return false;
                      for(const [i,g] of groups.entries()){
                        if(g.getAttribute('aria-labelledby')!==['formal-stage-heading','formal-character-heading'][i])return false;
                        const r=box(g), children=[...g.children].filter(e=>!e.hidden);
                        if(children.some(e=>box(e).left<r.left||box(e).right>r.right||box(e).bottom>r.bottom))return false;
                        for(let j=1;j<children.length;j++)if(box(children[j]).top<box(children[j-1]).bottom)return false;
                      }
                      const gap=box(groups[1]).top-box(groups[0]).bottom;
                      return gap===12 && box(document.querySelector('.runner-records')).top>=box(groups[1]).bottom;
                    }'''))
                    stage=self.page.locator('#formal-stage-cards button').first
                    stage.focus();stage.press('Tab')
                    self.assertEqual(self.page.locator(':focus').get_attribute('data-choice'),'shiba')
                    self.page.locator(':focus').press('Space')
                    self.assertEqual(self.page.locator('#formal-character-cards [aria-pressed="true"]').get_attribute('data-choice'),'shiba')

    @unittest.skipUnless(os.environ.get('RUNNER_GROUP_CAPTURES'), '比較画像は明示実行時のみ生成')
    def test_capture_comparison(self):
        out=Path(os.environ['RUNNER_GROUP_CAPTURES']);out.mkdir(parents=True,exist_ok=True)
        baseline=subprocess.check_output(['git','show','origin/main:index.html']).decode()
        for state in ['before','after']:
            if state=='before':self.page.route('**/index.html',lambda route:route.fulfill(body=baseline,content_type='text/html'))
            else:self.page.unroute('**/index.html')
            self.page.goto(self.url);self.page.wait_for_function('appReady')
            self.page.evaluate("async()=>{await navigate('home','student');}");self.enter()
            for w,h,scale in [(375,667,1),(390,844,1),(844,390,1),(820,1180,1),(1024,768,1),(320,768,1),(390,844,2)]:
                self.page.set_viewport_size(dict(width=w,height=h))
                self.page.evaluate('(s)=>document.documentElement.style.fontSize=(s*100)+"%"',scale)
                self.page.locator('#runner-choices').screenshot(path=str(out/f'{state}-{w}x{h}-{scale*100}.png'), style='main > header { visibility:hidden !important; }')


del RunnerResultsTest
