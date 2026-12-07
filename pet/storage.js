import { initialCare, elapse, strokeCare, purchase, dayJST } from './care.js?v=1.7.72';

// This database never opens or migrates the main application's database.
export const DB_NAME = 'history-master-pet-trial-v1';
export const DB_VERSION = 1;
const STORE = 'trial', KEY = 'state';
const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const number = (value, max) => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= max;
const integer = (value, max) => number(value, max) && Number.isSafeInteger(value);
const timestamp = value => integer(value, 8640000000000000);

export class TrialDataError extends Error {}
export function validateRecord(record) {
  if (!object(record) || record.schemaVersion !== 1) throw new TrialDataError('保存データのバージョンを読み取れません。');
  if (!object(record.pets) || record.selectedPetId !== 'shiba' || !integer(record.coins, 120) ||
      Object.keys(record.pets).length !== 1 || !object(record.pets.shiba)) throw new TrialDataError('保存データの形式が正しくありません。');
  const s = record.pets.shiba;
  if (s.petId !== 'shiba' || !integer(s.points, 900) || !number(s.fullness, 100) || !number(s.mood, 100) ||
      !timestamp(s.updatedAt) || !integer(s.strokeDay, dayJST(s.updatedAt)) || !integer(s.strokes, 6) ||
      !(s.lastStrokeAt === null || (timestamp(s.lastStrokeAt) && s.lastStrokeAt <= s.updatedAt)) ||
      (s.strokes > 0 && (s.lastStrokeAt === null || dayJST(s.lastStrokeAt) !== s.strokeDay)))
    throw new TrialDataError('保存データの値が正しくありません。');
  return record;
}
export function initialRecord(now) {
  const { coins, ...state } = initialCare(now);
  return { schemaVersion: 1, selectedPetId: 'shiba', coins, pets: { shiba: { petId: 'shiba', ...state } } };
}
export function selectedCare(record) {
  return { ...record.pets[record.selectedPetId], coins: record.coins };
}
function withCare(record, state) {
  const { coins, ...pet } = state;
  return { ...record, coins, pets: { ...record.pets, [record.selectedPetId]: pet } };
}

function openDatabase() {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, DB_VERSION);
    let blocked = false;
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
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
export async function transact(action = 'load', id, now = Date.now(), observedAt = now) {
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
            exists.result === 0 ? initialRecord(now) : validateRecord(read.result);
          const before = selectedCare(record);
          let state = elapse(before, action === 'reset' ? now : Math.max(now, observedAt)), error, item;
          if (action === 'stroke') { if (now >= state.updatedAt) state = strokeCare(state, now); }
          else if (action === 'buy') ({ state, error, item } = purchase(state, id, now));
          else if (!['load', 'reset'].includes(action)) throw new Error('Unknown trial action');
          record = validateRecord(withCare(record, state));
          // Checkpoint on restore/action, never on animation frames. A future
          // selection change must elapse(old, now) and elapse(inactive, now, false).
          if (exists.result === 0 || action === 'reset' || JSON.stringify(record) !== JSON.stringify(read.result)) store.put(record, KEY);
          result = { record, state, error, item, gained: state.points - before.points, oldPoints: before.points };
        } catch (e) { failure = e; tx.abort(); }
      };
    });
  } finally { db.close(); }
}
