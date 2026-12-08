import { initialRecord, reduceCare, selectedCare, TrialDataError } from './storage.js?v=1.7.84';
import { levelFromPoints } from './gifts.js?v=1.7.84';
import { advance, observe, settle } from './gift-clock.js?v=1.7.84';
import { LEVELS, initialCare } from './care.js?v=1.7.84';
import { GIFTS } from './gift-config.js?v=1.7.84';

export const DB_NAME = 'history-master-pet-gifts-trial-v1';
export const DB_VERSION = 1;
const tab = crypto.randomUUID();
let epoch, failure = false;
export const injectFailure = value => { failure = value; };
const initial = now => ({ schema: 1, epoch: crypto.randomUUID(), care: initialRecord(now), high: now,
  offlineNotice: 0, offset: 0, days: {}, seen: [], counts: {}, unopened: 0, complete: false, lease: null });
function database() {
  return new Promise((resolve,reject) => {
    const q = indexedDB.open(DB_NAME, DB_VERSION);
    q.onupgradeneeded = () => {
      q.result.createObjectStore('meta');
      const f = q.result.createObjectStore('finds', {keyPath:'id'});
      f.createIndex('opened','opened');
      f.createIndex('queue',['opened','at','id']);
      q.result.createObjectStore('results',{keyPath:'id'});
    };
    q.onerror = () => reject(q.error);
    q.onblocked = () => reject(new Error('別のタブを閉じて、もう一度試してください。'));
    q.onsuccess = () => {q.result.onversionchange=()=>q.result.close();resolve(q.result);};
  });
}
// All reducers run synchronously inside IDB request callbacks. Never publish before oncomplete.
export async function transaction(reducer, now = Date.now(), reset = false, readOnly = false) {
  const db = await database();
  try { return await new Promise((resolve,reject) => {
    const tx=db.transaction(['meta','finds','results'],readOnly?'readonly':'readwrite');
    const meta=tx.objectStore('meta'), finds=tx.objectStore('finds'), results=tx.objectStore('results');
    let result, error, existed=false;
    const abort=e=>{error=e;tx.abort();};
    tx.onabort=()=>reject(error||tx.error||new Error('保存できませんでした。'));
    tx.onerror=()=>{};
    tx.oncomplete=()=>{if(!readOnly||existed)epoch=result.epoch;resolve(result);};
    const q=meta.get('state');q.onsuccess=()=>{try {
      if(!Number.isSafeInteger(now)||now<0)throw new Error('端末の日時を確認してください。');
      existed=!!q.result;const m=q.result || initial(now);
      if(m.schema!==1)throw new TrialDataError('未対応の試作データです。');
      if(epoch && epoch!==m.epoch)throw new Error('別のタブで初期化されました。このページを再読み込みしてください。');
      const current=reset?initial(now):m;
      if(reset){finds.clear();results.clear();}
      const save=extra=>{if(readOnly){result={...extra,meta:current,epoch:current.epoch};return;}if(failure)throw new Error('開発用の保存失敗です。復旧して再試行してください。');meta.put(current,'state');result={...extra,meta:current,epoch:current.epoch};};
      reducer(current,{finds,results,save,abort,tx});
    }catch(e){abort(e);}};
  }); } finally {db.close();}
}
export function addFind(m,store,{giftId,petId,at,mode='forced',level}) {
  if(!GIFTS.some(g=>g.id===giftId)||!m.care.pets[petId])throw new Error('所有ペットとアイテムを選んでください。');
  const f={id:crypto.randomUUID(),giftId,petId,level:level??levelFromPoints(m.care.pets[petId].points),at,mode,opened:0};
  store.put(f);m.unopened++;if(mode==='inactive')m.offlineNotice=(m.offlineNotice||0)+1;if(!m.seen.includes(giftId))m.seen.push(giftId);return f;
}
export const load = () => transaction((m,{save})=>save());
export const reset = () => transaction((m,{save})=>save(),Date.now(),true);
export const force = (petId,giftIds) => transaction((m,{finds,save})=>{
  const added=giftIds.map(giftId=>addFind(m,finds,{giftId,petId,at:Math.max(Date.now(),m.high)}));save({added});
});
export function inbox() {return transaction((m,{finds,save})=>{
  const q=finds.index('queue').getAll(IDBKeyRange.bound([0,0,''],[0,Number.MAX_SAFE_INTEGER,'\uffff']),50);q.onsuccess=()=>save({rows:q.result});
});}
export function snapshot() {return transaction((m,{finds,save})=>{
  const q=finds.index('opened').getAllKeys(IDBKeyRange.only(0));q.onsuccess=()=>save({ids:q.result});
},Date.now(),false,true);}
export function pending() {return transaction((m,{results,save})=>{const q=results.getAll();q.onsuccess=()=>save({rows:q.result});});}
export const acknowledge=id=>transaction((m,{results,save})=>{results.delete(id);save();});
export function openGifts(ids,now=Date.now()) {
  const unique=[...new Set(ids)];
  return transaction((m,{finds,results,save,abort})=>{
    const found=[];let remaining=unique.length;
    const finish=()=>{try {
      const groups={};
      found.sort((a,b)=>a.at-b.at||a.id.localeCompare(b.id));
      for(const f of found){
        const old=m.counts[f.giftId];
        const stats=old||{count:0,firstAt:f.at,firstPet:f.petId,firstId:f.id,pets:{}};
        if(f.at<stats.firstAt||(f.at===stats.firstAt&&f.id<stats.firstId)){stats.firstAt=f.at;stats.firstPet=f.petId;stats.firstId=f.id;}
        const g=groups[f.giftId]??={giftId:f.giftId,count:0,isNew:!old};g.count++;
        stats.count++;stats.pets[f.petId]=(stats.pets[f.petId]||0)+1;m.counts[f.giftId]=stats;
        f.opened=1;f.openedAt=now;finds.put(f);m.unopened--;
      }
      const complete=!m.complete&&Object.keys(m.counts).length===25;
      if(complete)m.complete=true;
      const result=found.length?{id:crypto.randomUUID(),at:now,complete,groups:Object.values(groups).map(g=>({...g,total:m.counts[g.giftId].count}))}:null;
      if(result)results.put(result);save({result});
    }catch(e){abort(e);}};
    if(!remaining){finish();return;}
    for(const id of unique){const q=finds.get(id);q.onsuccess=()=>{if(q.result?.opened===0)found.push(q.result);if(!--remaining)finish();};}
  },now);
}
export function careTransact(action='load',id,now=Date.now(),observedAt=now,target,rng=Math.random) {
  return transaction((m,{finds,save})=>{
    if(action==='reset')throw new Error('プレゼント開発パネルの初期化を使ってください。');
    const time=Math.max(now+(m.offset||0),m.high);
    const added=settle(m,time,rng).map(f=>addFind(m,finds,f));
    const result=reduceCare(m.care,action,id,time,Math.max(observedAt,time),target);m.care=result.record;save({...result,added});
  },now);
}

export const heartbeat = (visible=true,now=Date.now(),owner=tab,rng=Math.random) => transaction((m,{finds,save})=>{
  const added=observe(m,now+(m.offset||0),owner,visible,rng).map(f=>addFind(m,finds,f));save({added});
},now);
export const configure = (count,level,now=Date.now(),rng=Math.random) => transaction((m,{finds,save})=>{
  if(!Number.isInteger(count)||count<0||count>3||!Number.isInteger(level)||level<1||level>10)throw new Error('Invalid configuration');
  const time=Math.max(m.high,now+(m.offset||0));const added=settle(m,time,rng).map(f=>addFind(m,finds,f));
  const ids=['shiba','sloth','bear'].slice(0,count);
  m.care.pets=Object.fromEntries(ids.map(id=>{const {coins,...pet}=m.care.pets[id]||initialCare(time);return [id,{...pet,petId:id,points:LEVELS[level-1],updatedAt:time}];}));
  m.care.selectedPetId=ids[0]||null;save({added});
},now);
// Explicit virtual-clock development action; affects only this isolated database.
export const simulate = (minutes,mode,now=Date.now(),rng=Math.random) => transaction((m,{finds,save})=>{
  if(!Number.isFinite(minutes)||minutes<0||minutes>10080)throw new Error('0〜10080分を指定してください。');
  const time=Math.max(m.high,now+(m.offset||0))+Math.round(minutes*60000);
  const added=advance(m,time,mode,rng).map(f=>addFind(m,finds,f));m.offset=time-now;m.lease=null;save({added});
},now);
export const collectionFixture = complete => transaction((m,{finds,results,save})=>{
  if(Object.keys(m.care.pets).length!==3)throw new Error('先に3匹の所有状態を設定してください。');
  finds.clear();results.clear();m.seen=[];m.counts={};m.unopened=0;m.complete=false;m.celebrated=false;
  const added=GIFTS.slice(0,complete?25:24).map(g=>addFind(m,finds,{giftId:g.id,petId:g.exclusive||'shiba',at:m.high}));save({added});
});

export const claimCelebration = () => transaction((m,{save})=>{const animate=m.complete&&!m.celebrated;if(animate)m.celebrated=true;save({animate});});

export const readOfflineNotice = () => transaction((m,{save})=>{m.offlineNotice=0;save();});
