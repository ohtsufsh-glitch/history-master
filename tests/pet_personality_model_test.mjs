// Runs the actual pure model without DOM startup; baseline is pinned to approved main.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
const previous = 'dbf045adbe993aa1fc0e14fbe9864d2b544abef3';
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
const keys = 'walkWeight depthWeight sitWeight sleepWeight speed fps depthFps depthSpeed walkMin walkMax idleMin idleMax sleepMin sleepMax jumpMin jumpMax'.split(' ');
const expected = {
  shiba:[60,25,10,5,.144,7,7,.336,4,7,1,3,5,10,6,12],
  sloth:[4,2,4,90,.012,1,1,.028,3,6,2,5,80,110,60,90],
  bear:[40,25,20,15,.102,5,5,.28,3,6,2,5,10,20,15,30]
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
  const changed = id === 'sloth' ? 'speed depthSpeed walkWeight depthWeight sitWeight sleepWeight sleepMin sleepMax'.split(' ') : [];
  for (const k of Object.keys(prior).filter(k=>!changed.includes(k))) assert.deepEqual(c[k],prior[k],id+':unchanged:'+k);
  const m = new current.PetModel(c,()=>.5);
  m.enter('walk');m.update(.1,1000,250);assert.ok(Math.abs(m.x-.5-c.speed*.1)<1e-9);
  m.enter('depth');m.update(.1,1000,250);assert.ok(Math.abs(m.depth-c.depthSpeed*.1)<1e-9);
  m.enter('sleep');assert.equal(m.stroke(),true);assert.equal(m.state,'wake');
  m.update(.1,1000,250);assert.equal(m.state,'pet');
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
const results={baseline,previous,seed:170,hours:24,dt:.05,before:{},v177:{},after:{}};
for(const id of Object.keys(expected)){
  results.before[id]=simulate(before,id);results.v177[id]=simulate(v177,id);results.after[id]=simulate(current,id);
}
assert.ok(results.after.shiba.percent.walk>results.before.shiba.percent.walk);
assert.ok(results.v177.sloth.percent.sleep>=50); // Preserve the v1.7.76 personality improvement check.
assert.ok(results.after.sloth.percent.sleep>=93 && results.after.sloth.percent.sleep<=95);
assert.ok(Math.abs(results.after.sloth.percent.sleep/results.v177.sloth.percent.sleep-1.2)<.001);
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
console.log(JSON.stringify(results,null,2));
