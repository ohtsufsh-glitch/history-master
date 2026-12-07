import { CHARACTERS } from './config.js?v=1.7.77';
import { initialCare, elapse, strokeCare, purchase, dayJST, PET_PRICE } from './care.js?v=1.7.77';

// This database never opens or migrates the main application's database.
export const DB_NAME = 'history-master-pet-trial-v1';
export const DB_VERSION = 3;
const PET_IDS = ['shiba', 'sloth', 'bear'];
export { PET_PRICE };
const STORE = 'trial', KEY = 'state';
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const number = (value, max) => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= max;
const integer = (value, max) => number(value, max) && Number.isSafeInteger(value);
const timestamp = value => integer(value, 8640000000000000);

export class TrialDataError extends Error {}
export class TrialTargetError extends TrialDataError {}
export function validateRecord(record, version = 3) {
  if (!object(record) || record.schemaVersion !== version) throw new TrialDataError('保存データのバージョンを読み取れません。');
  if (!object(record.pets) || !integer(record.coins, version === 1 ? 120 : Number.MAX_SAFE_INTEGER) ||
      (!(Object.keys(record.pets).length === 0 && version === 3 && record.selectedPetId === null) && !Object.hasOwn(record.pets, record.selectedPetId)) ||
      Object.keys(record.pets).length > 3 || (version === 1 && (record.selectedPetId !== 'shiba' || Object.keys(record.pets).length !== 1)))
    throw new TrialDataError('保存データの形式が正しくありません。');
  for (const [id, s] of Object.entries(record.pets)) {
    if (!PET_IDS.includes(id) || !object(s) || s.petId !== id || !integer(s.points, 900) || !number(s.fullness, 100) || !number(s.mood, 100) ||
        !timestamp(s.updatedAt) || !integer(s.strokeDay, dayJST(s.updatedAt)) || !integer(s.strokes, 6) ||
        !(s.lastStrokeAt === null || (timestamp(s.lastStrokeAt) && s.lastStrokeAt <= s.updatedAt)) ||
        (s.strokes > 0 && (s.lastStrokeAt === null || dayJST(s.lastStrokeAt) !== s.strokeDay)))
      throw new TrialDataError('保存データの値が正しくありません。');
  }
  return record;
}
export function migrateRecord(record) {
  if ([1, 2].includes(record?.schemaVersion)) return { ...validateRecord(record, record.schemaVersion), schemaVersion: 3 };
  return validateRecord(record);
}
export function initialRecord(now) {
  const { coins } = initialCare(now);
  return { schemaVersion: 3, selectedPetId: null, coins, pets: {} };
}
export function selectedCare(record, targetId = record.selectedPetId) {
  return { ...record.pets[targetId], coins: record.coins };
}
function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    let blocked = false;
    request.onupgradeneeded = () => {
      if (!request.result.objectStoreNames.contains(STORE)) request.result.createObjectStore(STORE);
    };
    request.onerror = () => reject(request.error);
    request.onblocked = () => { blocked = true; reject(new Error('別のタブが保存データを使用しています。')); };
    request.onsuccess = () => {
      const db = request.result;
      if (blocked) { db.close(); return; }
      db.onversionchange = () => db.close();
      resolve(db);
    };
  });
}

// Read + pure calculation + write share one IDB transaction across every tab.
// No awaits inside the transaction; only oncomplete publishes a result.
export async function transact(action = 'load', id, now = Date.now(), observedAt = now, targetId) {
  if (!timestamp(now) || !timestamp(observedAt)) throw new TrialDataError('端末の日時を確認してください。');
  const db = await openDatabase();
  try {
    return await new Promise((resolve, reject) => {
      const tx = db.transaction(STORE, 'readwrite'), store = tx.objectStore(STORE);
      let result, failure;
      tx.oncomplete = () => resolve(result);
      tx.onabort = tx.onerror = () => reject(failure || tx.error || new Error('保存を完了できませんでした。'));
      const exists = store.count(KEY), read = store.get(KEY);
      read.onsuccess = () => {
        try {
          // Only explicit, confirmed reset can replace invalid/unknown records.
          let record = action === 'reset' ? initialRecord(now) :
            exists.result === 0 ? initialRecord(now) : migrateRecord(read.result);
          const target = targetId ?? record.selectedPetId;
          const time = action === 'reset' ? now : Math.max(now, observedAt, ...Object.values(record.pets).map(p => p.updatedAt));
          record = { ...record, pets: Object.fromEntries(Object.entries(record.pets).map(([key, pet]) => [key, elapse(pet, time)])) };
          if (!Object.hasOwn(record.pets, target) && ['stroke', 'buy', 'select'].includes(action)) throw new TrialTargetError('お世話するペットを確認してください。');
          const before = selectedCare(record, action === 'reset' ? record.selectedPetId : target);
          let state = before, error, item;
          if (action === 'stroke') { if (now >= state.updatedAt) state = strokeCare(state, now); }
          else if (action === 'buy') ({ state, error, item } = purchase(state, id, now));
          else if (action === 'select') record.selectedPetId = target;
          else if (action === 'adopt' || action === 'adopt-free') {
            if (!PET_IDS.includes(id) || !CHARACTERS[id]) error = 'このペットは準備中です。';
            else if (action === 'adopt-free' && Object.keys(record.pets).length) error = '初回のお迎えは別のタブで完了しました。';
            else if (action === 'adopt' && !Object.keys(record.pets).length) error = '所有状態が変わったため、追加購入を中止しました。最初のペットを無料で選び直してください。';
            else if (Object.hasOwn(record.pets, id)) error = 'すでにお迎えしています。';
            else if (action === 'adopt' && record.coins < PET_PRICE) error = `コインが足りません（あと${PET_PRICE - record.coins}枚）`;
            else {
              const { coins, ...pet } = initialCare(time);
              if (action === 'adopt') record.coins -= PET_PRICE;
              record.pets[id] = { ...pet, petId: id };
              record.selectedPetId = id;
            }
          }
          else if (action === 'grant') {
            if (record.coins > Number.MAX_SAFE_INTEGER - 1000) error = '試用コインの上限です。';
            else record.coins += 1000;
          }
          else if (!['load', 'reset'].includes(action)) throw new Error('Unknown trial action');
          if (['stroke', 'buy'].includes(action)) {
            record.selectedPetId = target;
            const { coins, ...pet } = state;
            record.coins = coins; record.pets[target] = pet;
          }
          record = validateRecord(record);
          if (exists.result === 0 || action === 'reset' || JSON.stringify(record) !== JSON.stringify(read.result)) store.put(record, KEY);
          result = { record, state: selectedCare(record), error, item, gained: (state.points ?? 0) - (before.points ?? 0), oldPoints: before.points ?? 0 };
        } catch (e) { failure = e; tx.abort(); }
      };
    });
  } finally { db.close(); }
}
