import { initialCare, elapse, strokeCare, purchase, ITEMS, PET_PRICE } from './care.js?v=1.7.104';
import { validateRecord, selectedCare, TrialDataError } from './storage.js?v=1.7.104';
export const emptyState = (profile, epoch = crypto.randomUUID()) => ({schemaVersion:1, profile, epoch, selectedPetId:null, pets:{}});
// v1.7.96 and earlier prices are valid only for saved student purchases.
const legacyItemPrices = Object.freeze({meal:50, snack:80, feast:150, ball:80, plush:120});
const profiles = ['student','test'], ids = ['shiba','sloth','bear'];
const fields = (v, keys) => v && typeof v==='object' && !Array.isArray(v) && Object.keys(v).sort().join()===keys.sort().join();
const fail = () => { throw new TrialDataError('正式ペットの保存データ・取引が不正です。'); };
export function validateState(s) {
  if(!fields(s,['schemaVersion','profile','epoch','selectedPetId','pets']) || s.schemaVersion!==1 || !profiles.includes(s.profile) || typeof s.epoch!=='string' || !/^[0-9a-f-]{36}$/.test(s.epoch)) fail();
  validateRecord({...s,schemaVersion:3,coins:0});
  for(const p of Object.values(s.pets)) if(!fields(p,['petId','points','fullness','mood','updatedAt','strokeDay','strokes','lastStrokeAt']))fail();
  return s;
}
export function price(profile, action, itemId) {
  if(!profiles.includes(profile))fail();
  const item = ITEMS.find(i=>i.id===itemId);
  if(action==='buy' && !item)fail();
  return profile==='test'||action==='adopt-free'?0:action==='adopt'?PET_PRICE:item.cost;
}
function validSavedAmount({profile, action, itemId, amount}) {
  return amount===price(profile,action,itemId) ||
    (profile==='student' && action==='buy' && Object.hasOwn(legacyItemPrices,itemId) && amount===legacyItemPrices[itemId]);
}
export function validateData(states, transactions, spends, otherIds) {
  const stateMap=new Map(), txMap=new Map(), owned=new Map();
  for(const s of states) {validateState(s);if(stateMap.has(s.profile))fail();stateMap.set(s.profile,s);}
  for(const t of transactions) {
    if(!fields(t,['id','profile','game','action','petId','itemId','at','amount']) || typeof t.id!=='string' || !t.id.length || t.id.length>100 || txMap.has(t.id) || otherIds.has(t.id) || !profiles.includes(t.profile) || t.game!=='pet' || !ids.includes(t.petId) || !['adopt-free','adopt','buy'].includes(t.action) || typeof t.at!=='string' || !Number.isFinite(Date.parse(t.at)) || new Date(t.at).toISOString()!==t.at || (t.action!=='buy'&&t.itemId!==null) || !validSavedAmount(t))fail();
    if(!stateMap.get(t.profile)?.pets[t.petId])fail();
    txMap.set(t.id,t);
    if(t.action!=='buy') { const key=t.profile+':'+t.petId;if(owned.has(key))fail();owned.set(key,t); }
  }
  for(const s of states) {
    const adoptions=[...owned.values()].filter(t=>t.profile===s.profile);
    if(adoptions.length!==Object.keys(s.pets).length || adoptions.filter(t=>t.action==='adopt-free').length!==(adoptions.length?1:0))fail();
    const first=adoptions.find(t=>t.action==='adopt-free');
    for(const t of transactions.filter(t=>t.profile===s.profile)) {
      const adopt=owned.get(t.profile+':'+t.petId);
      if(!adopt || t.at<adopt.at || first&&t.at<first.at)fail();
    }
  }
  const seen=new Set();
  for(const s of spends.filter(s=>s.game==='pet')) { const t=txMap.get(s.id);if(!t||seen.has(s.id)||s.profile!==t.profile||s.amount!==t.amount||s.at!==t.at)fail();seen.add(s.id); }
  if(seen.size!==txMap.size)fail();
  return txMap;
}
// Caller supplies a single live IDB readwrite transaction's latest records.
export function apply(tx, d, session, request, balance) {
  const {profile, epoch}=session, {action='load', id=null, target=null, transactionId=null}=request;
  if(!['load','select','stroke','buy','adopt','adopt-free'].includes(action))throw new Error('正式画面では利用できません。');
  if(!Number.isSafeInteger(balance)||balance<0)fail();
  validateData(d.petStates,d.petTransactions,d.coinSpends,new Set([...d.arcadePlays,...d.runnerPlays].map(p=>p.id)));
  let record=d.petStates.find(s=>s.profile===profile) || emptyState(profile);
  validateState(record);
  if(epoch!==null && record.epoch!==epoch)throw new Error('保存データが変更されました。ホームから入り直してください。');
  if(epoch===null && action!=='load')throw new Error('連携を開始してください。');
  const beforeRecord=structuredClone(record), now=request.parentTime??Date.now();
  const observedAt=request.observedAt??now;
  if(!Number.isSafeInteger(observedAt)||observedAt<0||observedAt>8640000000000000)fail();
  const time=Math.max(now,observedAt,...Object.values(record.pets).map(p=>p.updatedAt));
  record={...record,pets:Object.fromEntries(Object.entries(record.pets).map(([k,p])=>[k,elapse(p,time)]))};
  const paid=['buy','adopt','adopt-free'].includes(action);
  const petId=action==='buy'?target:id;
  let item, error, gained=0, oldPoints=record.pets[target]?.points||0;
  if(paid) {
    if(typeof transactionId!=='string'||!transactionId.length||transactionId.length>100)fail();
    const old=d.petTransactions.find(t=>t.id===transactionId);
    if(old) {
      if(old.profile!==profile||old.action!==action||old.petId!==petId||old.itemId!==(action==='buy'?id:null))throw new Error('取引IDの内容が異なります。');
      const spend=d.coinSpends.find(s=>s.id===transactionId);
      if(!spend||spend.game!=='pet'||spend.profile!==profile||spend.amount!==old.amount||spend.at!==old.at)fail();
      return {record:{...beforeRecord,coins:balance},state:selectedCare({...beforeRecord,coins:balance}),gained:0,oldPoints,replayed:true};
    }
    if(d.coinSpends.some(s=>s.id===transactionId)||d.arcadePlays.some(s=>s.id===transactionId)||d.runnerPlays.some(s=>s.id===transactionId))throw new Error('取引IDは使用済みです。');
  }
  let amount=0;
  if(['buy','stroke','select'].includes(action)&&!Object.hasOwn(record.pets,target))throw new Error('お世話するペットを確認してください。');
  if(action==='buy') {
    amount=price(profile,action,id);
    if(balance<amount)error='コインが足りません。';
    else {
      const result=purchase({...record.pets[target],coins:ITEMS.find(i=>i.id===id).cost},id,time);
      error=result.error;item=result.item;
      if(!error) { const {coins,...pet}=result.state;record.pets[target]=pet; }
    }
  } else if(action==='adopt'||action==='adopt-free') {
    amount=price(profile,action,id);
    if(!ids.includes(id)||record.pets[id])error='すでにお迎えしているか、対象が不正です。';
    else if((action==='adopt-free')!==(Object.keys(record.pets).length===0))error='所有状態が変わりました。選び直してください。';
    else if(balance<amount)error='コインが足りません。';
    else {const {coins,...pet}=initialCare(time);record.pets[id]={...pet,petId:id};record.selectedPetId=id;}
  } else if(action==='stroke' && now>=record.pets[target].updatedAt) record.pets[target]=strokeCare(record.pets[target],now);
  if(error)return {record:{...beforeRecord,coins:balance},state:selectedCare({...beforeRecord,coins:balance}),error,gained:0,oldPoints};
  if(['buy','stroke','select'].includes(action))record.selectedPetId=target;
  gained=(record.pets[target]?.points||0)-oldPoints;
  validateState(record);
  tx.objectStore('petStates').put(record);
  if(paid) {
    const at=new Date(time).toISOString(), t={id:transactionId,profile,game:'pet',action,petId,itemId:action==='buy'?id:null,at,amount};
    tx.objectStore('petTransactions').add(t);
    tx.objectStore('coinSpends').add({id:transactionId,profile,game:'pet',amount,at});
  }
  return {record:{...record,coins:balance-amount},state:selectedCare({...record,coins:balance-amount}),item,gained,oldPoints};
}
