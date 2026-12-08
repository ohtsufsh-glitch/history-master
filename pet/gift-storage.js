import { initialRecord, reduceCare, selectedCare, TrialDataError } from './storage.js?v=1.7.84';
import { levelFromPoints } from './gifts.js?v=1.7.84';
import { GIFTS } from './gift-config.js?v=1.7.84';

export const DB_NAME = 'history-master-pet-gifts-trial-v1';
export const DB_VERSION = 1;
const tab = crypto.randomUUID();
let epoch, failure = false;
export const injectFailure = value => { failure = value; };
const initial = now => ({ schema: 1, epoch: crypto.randomUUID(), care: initialRecord(now), high: now,
  days: {}, seen: [], counts: {}, unopened: 0, complete: false, lease: null });
function database() {
  return new Promise((resolve,reject) => {
    const q = indexedDB.open(DB_NAME, DB_VERSION);
    q.onupgradeneeded = () => {
      q.result.createObjectStore('meta');
      const f = q.result.createObjectStore('finds', {keyPath:'id'});
      f.createIndex('opened','opened');
      q.result.createObjectStore('results',{keyPath:'id'});
    };
    q.onerror = () => reject(q.error);
    q.onblocked = () => reject(new Error('別のタブを閉じて、もう一度試してください。'));
    q.onsuccess = () => {q.result.onversionchange=()=>q.result.close();resolve(q.result);};
  });
}
// All reducers run synchronously inside IDB request callbacks. Never publish before oncomplete.
export async function transaction(reducer, now = Date.now(), reset = false) {
  const db = await database();
  try { return await new Promise((resolve,reject) => {
    const tx=db.transaction(['meta','finds','results'],'readwrite');
    const meta=tx.objectStore('meta'), finds=tx.objectStore('finds'), results=tx.objectStore('results');
    let result, error;
    const abort=e=>{error=e;tx.abort();};
    tx.onabort=()=>reject(error||tx.error||new Error('保存できませんでした。'));
    tx.onerror=()=>{};
    tx.oncomplete=()=>{epoch=result.epoch;resolve(result);};
    const q=meta.get('state');q.onsuccess=()=>{try {
      if(!Number.isSafeInteger(now)||now<0)throw new Error('端末の日時を確認してください。');
      const m=q.result || initial(now);
      if(m.schema!==1)throw new TrialDataError('未対応の試作データです。');
      if(epoch && epoch!==m.epoch)throw new Error('別のタブで初期化されました。このページを再読み込みしてください。');
      const current=reset?initial(Math.max(now,m.high)):m;
      if(reset){finds.clear();results.clear();}
      const save=extra=>{if(failure)throw new Error('開発用の保存失敗です。復旧して再試行してください。');meta.put(current,'state');result={...extra,meta:current,epoch:current.epoch};};
      reducer(current,{finds,results,save,abort,tx});
    }catch(e){abort(e);}};
  }); } finally {db.close();}
}
export function addFind(m,store,{giftId,petId,at,mode='forced',level}) {
  if(!GIFTS.some(g=>g.id===giftId)||!m.care.pets[petId])throw new Error('所有ペットとアイテムを選んでください。');
  const f={id:crypto.randomUUID(),giftId,petId,level:level??levelFromPoints(m.care.pets[petId].points),at,mode,opened:0};
  store.put(f);m.unopened++;if(!m.seen.includes(giftId))m.seen.push(giftId);return f;
}
export const load = () => transaction((m,{save})=>save());
export const reset = () => transaction((m,{save})=>save(),Date.now(),true);
export const force = (petId,giftIds) => transaction((m,{finds,save})=>{
  const added=giftIds.map(giftId=>addFind(m,finds,{giftId,petId,at:Math.max(Date.now(),m.high)}));save({added});
});
export function inbox() {return transaction((m,{finds,save})=>{
  const q=finds.index('opened').getAll(IDBKeyRange.only(0),50);q.onsuccess=()=>save({rows:q.result});
});}
export function snapshot() {return transaction((m,{finds,save})=>{
  const q=finds.index('opened').getAllKeys(IDBKeyRange.only(0));q.onsuccess=()=>save({ids:q.result});
});}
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
export function careTransact(action='load',id,now=Date.now(),observedAt=now,target) {
  return transaction((m,{save})=>{
    if(action==='reset')throw new Error('プレゼント開発パネルの初期化を使ってください。');
    const result=reduceCare(m.care,action,id,now,observedAt,target);m.care=result.record;save(result);
  },now);
}
