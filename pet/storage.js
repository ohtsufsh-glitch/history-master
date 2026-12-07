import { CHARACTERS } from './config.js?v=1.7.73';
import { initialCare, elapse, strokeCare, purchase, dayJST } from './care.js?v=1.7.73';

// This database never opens or migrates the main application's database.
export const DB_NAME = 'history-master-pet-trial-v1';
export const DB_VERSION = 2;
const PET_IDS = ['shiba', 'sloth', 'bear'];
export const PET_PRICE = 1000;
const STORE = 'trial', KEY = 'state';
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const number = (value, max) => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= max;
const integer = (value, max) => number(value, max) && Number.isSafeInteger(value);
const timestamp = value => integer(value, 8640000000000000);

export class TrialDataError extends Error {}
export class TrialTargetError extends TrialDataError {}
export function validateRecord(record, version = 2) {
  if (!object(record) || record.schemaVersion !== version) throw new TrialDataError('保存データのバージョンを読み取れません。');
  if (!object(record.pets) || !integer(record.coins, version === 1 ? 120 : Number.MAX_SAFE_INTEGER) ||
      !Object.hasOwn(record.pets, record.selectedPetId) || Object.keys(record.pets).length < 1 ||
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
  if (record?.schemaVersion === 1) return { ...validateRecord(record, 1), schemaVersion: 2 };
  return validateRecord(record);
}
export function initialRecord(now) {
  const { coins, ...state } = initialCare(now);
  return { schemaVersion: 2, selectedPetId: 'shiba', coins, pets: { shiba: { petId: 'shiba', ...state } } };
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
          if (!Object.hasOwn(record.pets, target) && action !== 'reset') throw new TrialTargetError('お世話するペットを確認してください。');
          const before = selectedCare(record, action === 'reset' ? record.selectedPetId : target);
          let state = before, error, item;
          if (action === 'stroke') { if (now >= state.updatedAt) state = strokeCare(state, now); }
          else if (action === 'buy') ({ state, error, item } = purchase(state, id, now));
          else if (action === 'select') record.selectedPetId = target;
          else if (action === 'adopt') {
            if (!PET_IDS.includes(id) || !CHARACTERS[id]) error = 'このペットは準備中です。';
            else if (Object.hasOwn(record.pets, id)) error = 'すでにお迎えしています。';
            else if (record.coins < PET_PRICE) error = '試用コインが足りません。';
            else {
              const { coins, ...pet } = initialCare(time);
              record.coins -= PET_PRICE;
              record.pets[id] = { ...pet, petId: id };
            }
          }
          else if (!['load', 'reset'].includes(action)) throw new Error('Unknown trial action');
          if (['stroke', 'buy'].includes(action)) {
            record.selectedPetId = target;
            const { coins, ...pet } = state;
            record.coins = coins; record.pets[target] = pet;
          }
          record = validateRecord(record);
          if (exists.result === 0 || action === 'reset' || JSON.stringify(record) !== JSON.stringify(read.result)) store.put(record, KEY);
          result = { record, state: selectedCare(record), error, item, gained: state.points - before.points, oldPoints: before.points };
        } catch (e) { failure = e; tx.abort(); }
      };
    });
  } finally { db.close(); }
}
