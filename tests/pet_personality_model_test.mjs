// Runs the actual pure model without DOM startup; baseline is pinned to approved main.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
const previous = 'dbf045adbe993aa1fc0e14fbe9864d2b544abef3';
const priorRelease = '0380f54125328e9c18760443b46414bec510c9f0';
const baseline = 'eb4d9cca47ec19186137c5a01740856a8c1dc14a';
const dataURL = s => 'data:text/javascript;base64,' + Buffer.from(s).toString('base64');
async function load(read) {
  const config = await import(dataURL(read('pet/config.js')));
  const source = read('pet/pet.js');
  const model = source.slice(source.indexOf('const STROKE_GRACE'), source.indexOf('const $ ='));
  const { PetModel } = await import(dataURL('const {AUTO_ACTIONS,DEFAULTS,PREVIEW_ACTIONS,TIMING} = await import(' +
    JSON.stringify(dataURL(read('pet/config.js'))) + ');\n' + model));
  return { ...config, PetModel };
}
const current = await load(p => readFileSync(new URL('../' + p, import.meta.url), 'utf8'));
const before = await load(p => execFileSync('git', ['show', baseline + ':' + p], {encoding:'utf8'}));
const v177 = await load(p => execFileSync('git', ['show', previous + ':' + p], {encoding:'utf8'}));
const v179 = await load(p => execFileSync('git', ['show', 'a043e61701b095b433640d36e62395e2f0ce9f8a:' + p], {encoding:'utf8'}));
const v178 = await load(p => execFileSync('git', ['show', priorRelease + ':' + p], {encoding:'utf8'}));
assert.deepEqual(current.CONTROLS, v178.CONTROLS, 'slider ranges unchanged');
const keys = 'walkWeight depthWeight sitWeight sleepWeight speed fps depthFps depthSpeed walkMin walkMax idleMin idleMax sleepMin sleepMax jumpMin jumpMax jumpAir jumpLand'.split(' ');
const expected = {
  shiba:[60,25,10,5,.144,7,7,.336,4,7,1,3,5,10,6,12,.5,.1],
  sloth:[16.5,10.5,8,82.5,.012,1,1,.028,3,9,2,5,7.5,20.5,60,90,.8,.3],
  bear:[40,25,20,15,.102,5,5,.28,3,6,2,5,10,20,15,30,.5,.1]
};
function settings(lib,id) { return {...lib.DEFAULTS,...lib.CHARACTERS[id].settings}; }
for (const id of Object.keys(expected)) {
  const c = settings(current,id), old = settings(before,id);
  assert.deepEqual(keys.map(k=>c[k]),expected[id]);
  for (const k of Object.keys(old).filter(k=>!keys.includes(k))) assert.deepEqual(c[k],old[k],id+':'+k);
  for (const [key,,min,max,step] of current.CONTROLS) {
    assert.ok(c[key]>=min && c[key]<=max, id+':'+key+' range');
    assert.ok(Math.abs((c[key]-min)/step-Math.round((c[key]-min)/step))<1e-8,id+':'+key+' step');
  }
  const prior = settings(v177,id);
  const changed = id === 'sloth' ? 'speed depthSpeed walkWeight depthWeight sitWeight sleepWeight sleepMin sleepMax walkMax jumpAir jumpLand'.split(' ') : [];
  for (const k of Object.keys(prior).filter(k=>!changed.includes(k))) assert.deepEqual(c[k],prior[k],id+':unchanged:'+k);
  const v178Settings = settings(v178,id);
  for (const key of Object.keys(v178Settings)) {
    if (id === 'sloth' && ['walkWeight','depthWeight','sitWeight','sleepWeight','walkMax','sleepMin','sleepMax','jumpAir','jumpLand'].includes(key)) continue;
    assert.deepEqual(c[key],v178Settings[key],id+':v178 unchanged:'+key);
  }
  const m = new current.PetModel(c,()=>.5);
  m.enter('walk');m.update(.1,1000,250);assert.ok(Math.abs(m.x-.5-c.speed*.1)<1e-9);
  m.enter('depth');m.update(.1,1000,250);assert.ok(Math.abs(m.depth-c.depthSpeed*.1)<1e-9);
  m.enter('sleep');assert.equal(m.stroke(),true);assert.equal(m.state,'wake');
  m.update(.1,1000,250);assert.equal(m.state,'pet');
}
// Exercise the normal-motion idle-end path with exactly stratified choices.
{
  const c = settings(current,'sloth');
  assert.equal(['walk','depth','sit','sleep'].reduce((sum,a)=>sum+c[a+'Weight'],0),117.5);
  const m = new current.PetModel(c,()=>.5), counts={walk:0,depth:0,sit:0,sleep:0};
  for(let i=0;i<23500;i++) {
    m.enter('idle');m.remaining=0;m.jumpAt=Infinity;m.nextBlink=Infinity;
    m.random=()=>(i+.5)/23500;
    m.update(.05,1000,250);
    counts[m.state]++;
  }
  assert.deepEqual(counts,{walk:3300,depth:2100,sit:1600,sleep:16500});
}
// Stratified random samples check exact normalized probabilities, including sums != 100.
for (const weights of [[40,25,20,15],[6,2.5,1,.5],[0,0,0,0],[0,0,2,3],[4,1,0,0]]) {
  for (const reduced of [false,true]) {
    const c={...current.DEFAULTS};
    ['walk','depth','sit','sleep'].forEach((a,i)=>c[a+'Weight']=weights[i]);
    const m = new current.PetModel(c,()=>.5), counts={walk:0,depth:0,sit:0,sleep:0,idle:0};
    for(let i=0;i<10000;i++){m.random=()=>(i+.5)/10000;m.autoAction(reduced);counts[m.state]++;assert.ok(Number.isFinite(m.remaining));}
    const total=weights.reduce((s,w,i)=>s+(reduced&&i<2?0:w),0);
    ['walk','depth','sit','sleep'].forEach((a,i)=>assert.ok(Math.abs(counts[a]-(total && !(reduced&&i<2)?weights[i]/total*10000:0))<1.01));
    assert.equal(counts.idle,total?0:10000);
    if(!total){m.jumpAt=Infinity;for(let i=0;i<1000;i++)m.update(.05,1000,250,reduced);assert.ok(Number.isFinite(m.remaining));assert.ok(['idle','blink'].includes(m.state));}
  }
}
function rng(seed) { return ()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/2**32;}; }
function simulate(lib,id) {
  const m=new lib.PetModel(settings(lib,id),rng(170)), dt=.05, seconds=24*3600;
  const times={walk:0,depth:0,sit:0,sleep:0,idle:0,jump:0};
  let jumps=0;
  for(let i=0;i<seconds/dt;i++){
    const state=m.state;
    times[state==='blink'?'idle':state]+=dt;
    m.update(dt,1000,250);
    if(m.state==='jump'&&state!=='jump')jumps++;
  }
  return {percent:Object.fromEntries(Object.entries(times).map(([k,t])=>[k,+(100*t/seconds).toFixed(3)])),jumpsPerMinute:+(jumps/(seconds/60)).toFixed(4)};
}
const results={baseline,previous,priorRelease,seed:170,hours:24,dt:.05,before:{},v177:{},v178:{},v179:{},after:{}};
for(const id of Object.keys(expected)){
  results.v179[id]=simulate(v179,id);results.before[id]=simulate(before,id);results.v177[id]=simulate(v177,id);results.v178[id]=simulate(v178,id);results.after[id]=simulate(current,id);
}
assert.ok(results.after.shiba.percent.walk>results.before.shiba.percent.walk);
assert.ok(results.v177.sloth.percent.sleep>=50); // Preserve the v1.7.76 personality improvement check.
assert.ok(results.v178.sloth.percent.sleep>=93 && results.v178.sloth.percent.sleep<=95);
assert.ok(Math.abs(results.v178.sloth.percent.sleep/results.v177.sloth.percent.sleep-1.2)<.001);
// Current time shares are observations, never acceptance thresholds.
assert.deepEqual(results.after.shiba,results.v178.shiba);
assert.deepEqual(results.after.bear,results.v178.bear);
assert.deepEqual(results.after.shiba,results.v177.shiba);
assert.deepEqual(results.after.bear,results.v177.bear);
for (const action of ['walk','depth']) {
  const models=[v177,current].map(lib=>new lib.PetModel(settings(lib,'sloth'),()=>.5));
  const distance=models.map(m=>{m.enter(action);const start=action==='walk'?m.x:m.depth;m.update(.1,1000,250);return (action==='walk'?m.x:m.depth)-start;});
  assert.ok(Math.abs(distance[1]/distance[0]-.5)<1e-9,action+' half speed');
}
assert.ok(results.after.shiba.jumpsPerMinute>results.after.bear.jumpsPerMinute);
assert.ok(results.after.bear.jumpsPerMinute>results.after.sloth.jumpsPerMinute);
assert.deepEqual(results.after.bear,results.before.bear);

// Overdue deadlines are independent on resume, including across residents
// whose jumps became due in the same frame under the purchase dialog.
const residents = Object.keys(expected).map(id => new current.PetModel(settings(current,id), () => .5));
const update = (m, dt, suppress) => m.update(dt, 1000, 250, false, suppress);
for (const m of residents) {
  m.jumpAt = 0;
  update(m, .05, true);
  assert.equal(m.state, 'idle');
  m.enter('jump');
  assert.equal(m.frame(), 'jump_ready');
  update(m, m.settings.jumpReady, true);
  assert.equal(m.frame(), 'jump_air');
  update(m, m.settings.jumpAir, true);
  assert.equal(m.frame(), 'jump_land');
  m.stroke();
  update(m, m.settings.jumpLand, true);
  assert.equal(m.state, 'pet', 'deferred stroke survives natural landing');
  m.resume(); m.jumpAt = m.clock;
  update(m, 0, false);
  const interval = (m.settings.jumpMin + m.settings.jumpMax) / 2;
  assert.ok(Math.abs(m.jumpAt - m.clock - interval) < 1e-9);
  m.nextBlink = interval + 1; m.remaining = interval + 1;
  update(m, interval + .001, false);
  assert.equal(m.state, 'jump');
}
assert.equal(new Set(residents.map(m => m.clock)).size, 3);

for (const action of ['walk', 'depth', 'sleep', 'sit', 'blink']) {
  const compare = suppress => {
    const m = new current.PetModel(settings(current,'shiba'), () => .5);
    m.enter(action);
    update(m, .05, suppress);
    return [m.state, m.frame(), m.x, m.depth, m.elapsed];
  };
  assert.deepEqual(compare(true), compare(false), action + ' continues while the shop is open');
}
console.log(JSON.stringify(results,null,2));
