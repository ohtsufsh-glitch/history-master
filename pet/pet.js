import { LEVELS, ITEMS as TRIAL_ITEMS, PET_PRICE as TRIAL_PET_PRICE, initialCare, progress, elapse, strokeCare, purchase as trialPurchase } from './care.js?v=1.7.100';
import { transact as trialTransact, initialRecord as trialInitialRecord, TrialDataError, TrialTargetError } from './storage.js?v=1.7.100';
import { PET_IMAGE_HASHES, AUTO_ACTIONS, CHARACTER, CHARACTERS, CONTROLS, DEFAULTS, PREVIEW_ACTIONS, TIMING } from './config.js?v=1.7.100';

// Formal entry never calls the trial database. URL selects the locked UI only;
// the live parent closure supplies all authority and the fixed profile.
const giftTrial = location.pathname.endsWith('/gift-trial.html');
const giftStorage = giftTrial ? await import('./gift-storage.js?v=1.7.100') : null;
const formal = location.pathname.endsWith('/formal.html');
let bridge;
if(formal) {try {bridge=parent!==window?parent.connectFormalPet(window):null;}catch {bridge=null;}}
const ITEMS = formal && bridge?.free ? TRIAL_ITEMS.map(i=>({...i,cost:0})) : TRIAL_ITEMS;
const PET_PRICE = formal && bridge?.free ? 0 : TRIAL_PET_PRICE;
const purchase = (state,id,now) => trialPurchase(formal && bridge?.free ? {...state,coins:TRIAL_ITEMS.find(i=>i.id===id)?.cost??0}:state,id,now);
const initialRecord = now => formal ? {schemaVersion:3,selectedPetId:null,pets:{},coins:0} : trialInitialRecord(now);
const transact = (action,id,now,observedAt,target) => {
  if(giftTrial)return giftStorage.careTransact(action,id,now,observedAt,target).then(result => { window.dispatchEvent(new CustomEvent('gift-saved',{detail:result})); return result; });
  if(!formal)return trialTransact(action,id,now,observedAt,target);
  if(!bridge)return Promise.reject(new Error('学習ホームからペットを開いてください。'));
  if(!['load','stroke','select','buy','adopt','adopt-free'].includes(action))return Promise.reject(new Error('正式画面では利用できません。'));
  // An open older parent can fetch newer iframe code after a deployment.
  if(action==='buy' && bridge.itemPrice?.(id)!==ITEMS.find(item=>item.id===id)?.cost)
    return Promise.reject(new TrialDataError('商品価格を確認できません。古いタブを閉じ、最新版を開き直してください。'));
  return bridge.transact(action,id,now,observedAt,target,crypto.randomUUID()).then(r=>{void bridge.gift('load').then(g=>window.dispatchEvent(new CustomEvent('gift-saved',{detail:{...g,added:r.added}}))).catch(()=>{});return r;});
};

const STROKE_GRACE = .4; // Seconds: tolerate short gaps in small pointer movements.
const PLAY_DURATION = 3; // Purchased toys only; happy previews keep their configured duration.
const EPSILON = 1e-9; // Keep exact frame boundaries stable under fractional steps.

// Pure elapsed-time state machine, also used by deterministic tests.
export class PetModel {
  constructor(settings = { ...DEFAULTS }, random = Math.random) {
    this.settings = settings; this.random = random; this.x = .5; this.direction = 1;
    this.depth = 0; this.depthDirection = 1; this.pendingJumpStroke = false;
    this.clock = 0; this.walkPhase = 0; this.mode = settings.mode;
    this.clearStroke(); this.enter('idle'); this.nextBlink = this.range('blink');
    this.scheduleJump();
  }
  range(kind) {
    const a = this.settings[`${kind}Min`], b = this.settings[`${kind}Max`];
    return Math.min(a, b) + this.random() * Math.abs(b - a);
  }
  enter(state) {
    this.state = state; this.elapsed = 0;
    if (['idle', 'walk', 'sit', 'sleep'].includes(state)) this.remaining = this.range(state);
    if (state === 'walk' || state === 'depth') this.walkPhase = 0;
    if (state === 'depth') this.depthLegs = this.mode === 'depth' ? 2 : 1;
    if (state === 'sit') {
      this.sitBlinkAt = this.range('blink');
      this.sitBlinkUntil = 0;
    }
    if (state === 'jump') {
      this.pendingJumpStroke = false;
      this.scheduleJump();
    }
  }
  scheduleJump() { this.jumpAt = this.clock + this.range('jump'); }
  stroke() {
    if (this.state === 'jump') {
      this.pendingJumpStroke = true;
      return false;
    }
    if (this.state === 'pet' || this.state === 'afterglow' || this.state === 'wake') return false;
    this.enter(this.state === 'sleep' ? 'wake' : 'pet');
    return true;
  }
  moveStroke() {
    if (this.state !== 'jump') this.lastStrokeMove = this.clock;
    return this.stroke();
  }
  clearStroke() { this.lastStrokeMove = -Infinity; }
  clearDeferredStroke() {
    this.clearStroke();
    this.pendingJumpStroke = false;
    if (this.state === 'wake') this.resume();
  }
  resume() {
    this.enter(this.mode === 'walk' ? 'walk' : 'idle');
    this.nextBlink = this.range('blink');
  }
  setMode() {
    this.clearDeferredStroke();
    this.mode = this.settings.mode;
    this.resume();
    this.scheduleJump();
    this.preview();
  }
  preview() {
    if (PREVIEW_ACTIONS.includes(this.mode) && this.canPreview()) this.enter(this.mode);
  }
  canPreview() {
    return this.state === 'idle' || (this.state === this.mode && this.mode !== 'jump');
  }
  scale() { return 1 - this.depth * (1 - this.settings.farScale); }
  airProgress() {
    return Math.max(0, Math.min(1, (this.elapsed - this.settings.jumpReady) / this.settings.jumpAir));
  }
  airHeight() {
    if (this.state !== 'jump') return 0;
    const progress = this.airProgress();
    return this.settings.jumpHeight * 4 * progress * (1 - progress);
  }
  autoAction(reduced) {
    const actions = AUTO_ACTIONS.map(([action, fallback]) => {
      const weight = this.settings[`${action}Weight`] ?? fallback;
      return [action, Number.isFinite(weight) ? Math.max(0, weight) : 0];
    });
    const choices = reduced ? actions.filter(([action]) => action === 'sleep' || action === 'sit') : actions;
    const total = choices.reduce((sum, [, weight]) => sum + weight, 0);
    // Renew idle instead of retrying an empty selection on every animation frame.
    if (total === 0) { this.enter('idle'); return; }
    let choice = this.random() * total;
    for (const [action, weight] of choices) {
      choice -= weight;
      if (choice < 0) { this.enter(action); return; }
    }
  }
  update(dt, width, size, reduced = false, suppressAutoJump = false) {
    const c = this.settings;
    if (this.mode !== c.mode) this.setMode();
    this.clock += dt; this.elapsed += dt;
    // When the shop closes, spread overdue jumps using the normal interval
    // for each resident. Deadlines that have not passed still apply.
    if (this.autoJumpSuppressed && !suppressAutoJump && this.clock >= this.jumpAt) this.scheduleJump();
    this.autoJumpSuppressed = suppressAutoJump;
    // Update depth before constraining x so drawing and input use the same size.
    let depthEdge = false;
    if (this.state === 'depth' && !(reduced && this.mode === 'auto')) {
      const next = this.depth + this.depthDirection * c.depthSpeed * dt;
      this.depth = Math.max(0, Math.min(1, next));
      depthEdge = dt > 0 && (next <= 0 || next >= 1);
    }
    const half = Math.min(.5, size * this.scale() / (2 * Math.max(1, width)));
    this.x = Math.max(half, Math.min(1 - half, this.x));
    if (this.state === 'jump') {
      if (this.elapsed + EPSILON >= this.settings.jumpReady + c.jumpAir + this.settings.jumpLand) {
        const react = this.pendingJumpStroke;
        this.pendingJumpStroke = false;
        if (react) this.enter('pet');
        else this.resume();
      }
      return;
    }
    if (this.state === 'wake') {
      if (this.elapsed + EPSILON >= TIMING.wake) this.enter('pet');
      return;
    }
    if (this.state === 'pet') {
      if (this.elapsed >= c.pet1 + c.pet2 + (c.returnViaPet1 ? c.pet1 : 0)) this.enter('afterglow');
      return;
    }
    if (this.state === 'afterglow') {
      if (this.elapsed >= c.afterglow) {
        if (this.clock - this.lastStrokeMove <= STROKE_GRACE) this.enter('pet');
        else this.resume();
      }
      return;
    }
    if (this.state === 'sit') {
      if (this.elapsed + EPSILON >= this.remaining) this.resume();
      else if (this.elapsed + EPSILON >= this.sitBlinkAt && this.sitBlinkAt + TIMING.sitBlink <= this.remaining) {
        this.sitBlinkUntil = this.sitBlinkAt + TIMING.sitBlink;
        this.sitBlinkAt = this.sitBlinkUntil + this.range('blink');
      }
      return;
    }
    if (this.state === 'play') {
      if (this.elapsed + EPSILON >= PLAY_DURATION) this.resume();
      return;
    }
    if (this.state === 'sleep' || this.state === 'eat' || this.state === 'happy') {
      const duration = this.state === 'sleep' ? this.remaining : c[`${this.state}Duration`];
      if (this.elapsed + EPSILON >= duration) this.resume();
      return;
    }
    if (c.mode === 'still' || c.mode === 'pet' || (this.state === 'idle' && PREVIEW_ACTIONS.includes(c.mode))) return;
    if (this.state === 'blink') {
      if (this.elapsed >= c.blinkDuration) { this.state = 'idle'; this.elapsed = 0; this.nextBlink = this.range('blink'); }
      return;
    }
    if (this.state === 'walk' || this.state === 'depth') {
      if (reduced && c.mode === 'auto') { this.resume(); return; }
      const depthWalk = this.state === 'depth';
      this.walkPhase += dt * (depthWalk ? c.depthFps : c.fps);
      this.x += this.direction * c.speed * dt;
      if (this.x >= 1 - half) { this.x = 1 - half; this.direction = -1; }
      if (this.x <= half) { this.x = half; this.direction = 1; }
      if (depthWalk) {
        if (depthEdge) {
          this.depthDirection *= -1;
          this.depthLegs -= 1;
          if (this.depthLegs === 0) this.resume();
        }
      } else {
        this.remaining -= dt;
        if (c.mode === 'auto' && this.remaining <= 0) this.enter('idle');
      }
    } else {
      this.remaining -= dt; this.nextBlink -= dt;
      if (c.mode === 'auto' && !reduced && !suppressAutoJump && this.clock >= this.jumpAt) this.enter('jump');
      else if (c.mode === 'auto' && this.remaining <= 0) this.autoAction(reduced);
      else if (c.mode === 'walk') this.enter('walk');
      else if (this.nextBlink <= 0) this.enter('blink');
    }
  }
  frame() {
    const c = this.settings;
    if (this.state === 'pet') return this.elapsed < c.pet1 ? 'pet_1' : this.elapsed < c.pet1 + c.pet2 ? 'pet_2' : 'pet_1';
    if (this.state === 'afterglow') return 'idle';
    if (c.mode === 'still') return c.frame;
    if (this.state === 'sit') return this.elapsed + EPSILON < this.sitBlinkUntil ? 'sit_blink' : 'sit';
    if (this.state === 'sleep' || this.state === 'happy') return this.state;
    if (this.state === 'play') return this.elapsed < c.happyDuration ? 'happy' : 'idle';
    if (this.state === 'eat') return `eat_${Math.floor(this.elapsed * c.eatFps + EPSILON) % 2 + 1}`;
    if (this.state === 'jump') {
      if (this.elapsed + EPSILON < this.settings.jumpReady) return 'jump_ready';
      return this.elapsed + EPSILON < this.settings.jumpReady + c.jumpAir ? 'jump_air' : 'jump_land';
    }
    if (this.state === 'walk' || this.state === 'depth') {
      const prefix = this.state === 'depth' && this.depthDirection > 0 ? 'walk_back' : 'walk';
      return `${prefix}_${Math.floor(this.walkPhase + EPSILON) % 4 + 1}`;
    }
    return this.state === 'blink' ? 'blink' : 'idle';
  }
}

const $ = id => document.getElementById(id);
let settings = { ...DEFAULTS }, model = new PetModel(settings);
const room = $('room');
let pet = $('pet'), sprite = $('sprite'), heart = $('heart'), shadow = $('shadow');
const residents = new Map();
let selectedId = 'shiba', record;
const template = Object.fromEntries(['pet','sprite','shadow','heart','item-prop','prop-content'].map(id => [id, $(id).cloneNode(true)]));
const motion = matchMedia('(prefers-reduced-motion: reduce)');
let images, ready = false, raf = null, last = null, pageActive = true, activePointer = null, previousPointer = null, pointerDistance = 0;
let care = initialCare(Date.now()), purchaseBusy = false, pendingCare = false;
let shopKind = 'food', formalShopFocus = null;
let shopSession = 0, pendingPurchase = null;
// Safety bound if rendering stalls. The longest formal jump normally takes 1.25s.
const PURCHASE_WAIT_LIMIT = 4000;
let growthUntil = 0, panelBusy = null, activeProp = null, shopTargetId = null;
const SHOP_TARGET_GONE = 'お世話するペットの所有状態が変わったため、購入を中止しました。ペットを選び直してください。';
let careReady = false, saving = false, refreshing = false, refreshPending = false;
let generation = 0, lifecycle = 0, pointerGeneration = 0;
// Only the formal and gift-trial pages opt into error-only recovery controls.
// The legacy pet trial keeps its existing controls and behavior.
let careStorageFailed = false;
function storageRecovery(failed) {
  if (!formal && !giftTrial) return;
  const restoreFocus = ['save-retry','shop-save-retry'].includes(document.activeElement?.id);
  if (!failed && careStorageFailed && $('shop').open) $('shop-message').textContent = '';
  careStorageFailed = failed;
  for (const id of ['save-retry','shop-save-retry']) $(id).hidden = !failed;
  if (!failed && restoreFocus) queueMicrotask(() => {
    if (!document.hidden) ($('shop').open ? $('shop-cancel') : $('food')).focus({preventScroll:true});
  });
}
function storageFailure(error) {
  careReady = false;
  $('save-status').textContent = error instanceof TrialDataError ?
    `${error.message} データはそのまま残しています。${formal ? "学習ホームから入り直してください。" : "再読み込みしても直らない場合は「試用データを初期化」でやり直せます。"}` :
    '育成データを読み込み・保存できませんでした。育成とコインの使用を止めています。別のタブやブラウザの保存設定を確認し、「保存を読み直す」を押してください。';
  if ($('shop').open) $('shop-message').textContent = $('save-status').textContent;
  storageRecovery(true);
}
function storageSuccess() {
  careReady = true;
  $('save-status').textContent = formal ? '' : '育成データは、このブラウザ・端末に保存されます。';
  storageRecovery(false);
}
async function refreshCare() {
  if (saving) { refreshPending = true; return; }
  const ticket = ++generation;
  refreshing = true; renderCare();
  try {
    const result = await transact('load', undefined, Date.now(), care.updatedAt);
    if (ticket !== generation) return;
    const shopTargetGone = shopTargetId !== null && !Object.hasOwn(result.record.pets, shopTargetId);
    if (shopTargetGone) closeShop();
    if (!result.record.pets[selectedId]) { clearProp(); clearPointer(); purchaseBusy = false; }
    const target = shopTargetId ?? (purchaseBusy ? selectedId : null);
    const next = target !== null && result.record.pets[target] ? { ...result.record, selectedPetId: target } : result.record;
    ownershipKnown = true;
    acceptRecord(next); storageSuccess();
    if (shopTargetGone) $('save-status').textContent = SHOP_TARGET_GONE;
  } catch (error) { if (ticket === generation) storageFailure(error); }
  finally {
    if (ticket === generation) { refreshing = false; renderCare(); }
  }
}
async function commitCare(action, id, target = selectedId) {
  saving = true; ++generation;
  const activeLifecycle = lifecycle;
  renderCare();
  try {
    const result = await transact(action, id, Date.now(), care.updatedAt, target);
    storageSuccess();
    // Reward notifications describe this transaction only, not another tab's gain.
    acceptRecord(result.record, ['adopt', 'adopt-free'].includes(action) ? 'adoption' : 'entry');
    applyCare(result.state, result.gained, result.oldPoints);
    return { ...result, animate: activeLifecycle === lifecycle && pageActive && !document.hidden };
  } catch (error) {
    if (action === 'buy' && error instanceof TrialTargetError) {
      closeShop();
      return { invalidTarget: true };
    }
    storageFailure(error);
  }
  finally {
    saving = false; renderCare();
  }
}
let prop = $('item-prop');
function acceptRecord(next, imageOrigin = 'entry') {
  record = next;
  for (const id of residents.keys()) if (!next.pets[id]) {
    const entity = residents.get(id);
    if (id === selectedId) clearPointer();
    if (entity.input.gesture) entity.input.gesture.cancelled = true;
    entity.input.down = null; entity.model.clearDeferredStroke();
    entity.imageController?.abort();
    entity.activeProp = null; entity.images = null; entity.partialImages = {};
    for (const node of [entity.pet, entity.shadow, entity.heart, entity.prop]) node.remove();
    entity.choice.remove(); residents.delete(id);
  }
  for (const id of Object.keys(next.pets)) {
    if (residents.has(id)) continue;
    const character = CHARACTERS[id];
    if (!character) throw new TrialDataError('このペットの画像はまだ利用できません。');
    const first = id === 'shiba' && residents.size === 0 && $('pet');
    const nodes = {};
    for (const key of ['pet','shadow','heart','item-prop']) {
      nodes[key] = first ? $(key) : template[key].cloneNode(true);
      if (!first) { nodes[key].id = `${key}-${id}`; room.append(nodes[key]); }
    }
    const image = nodes.pet.querySelector('img'), content = nodes['item-prop'].firstElementChild;
    if (!first) { image.id = `sprite-${id}`; content.id = `prop-content-${id}`; }
    // DOM reuse never carries another resident's model or tuning into a new pet.
    const c = { ...DEFAULTS, ...character.settings }, m = new PetModel(c);
    const index = residents.size;
    m.x = Object.keys(next.pets).length === 1 ? .5 : [.25, .75, .5][index];
    m.depth = [0, .65, .3][index];
    const choice = document.createElement('option'); choice.textContent = character.name;
    choice.dataset.petId = id; choice.value = id;
    $('pet-list').append(choice);
    const entity = { id, character, settings:c, model:m, pet:nodes.pet, sprite:image,
      shadow:nodes.shadow, heart:nodes.heart, prop:nodes['item-prop'], content, choice,
      geometry: measure(room.clientWidth, room.clientHeight, c, character), imageOrigin, images:null, partialImages:{}, imageStatus:'paused', imageError:null, activeProp:null };
    nodes.pet.classList.add('pet'); image.classList.add('sprite');
    nodes.shadow.classList.add('shadow'); nodes.heart.classList.add('heart');
    entity.prop.classList.add('item-prop'); content.classList.add('prop-content');
    nodes.pet.setAttribute('aria-label', `${character.name}を撫でる`);
    bindPet(entity); residents.set(id, entity);
    if (residents.size > 1) [...residents.values()].forEach((resident, index) => {
      resident.model.x = [.25, .75, .5][index];
    });
    void loadImages(entity);
  }
  for (const entity of residents.values()) if (entity.imageStatus === 'paused') void loadImages(entity);
  updateImageStatus();
  if (selectedId !== next.selectedPetId) clearPointer();
  selectedId = next.selectedPetId;
  const entity = residents.get(selectedId);
  if (!entity) {
    clearPointer();
    settings = { ...DEFAULTS }; model = new PetModel(settings);
    images = null; activeProp = null; pendingCare = false; purchaseBusy = false;
    pet = $('pet') ?? template.pet; sprite = pet.querySelector('img');
    shadow = $('shadow') ?? template.shadow; heart = $('heart') ?? template.heart;
    prop = $('item-prop') ?? template['item-prop'];
    care = { ...initialCare(Date.now()), points: 0, fullness: 0, mood: 0, coins: next.coins };
    ready = true; $('loading').hidden = true;
    for (const node of ['pet','shadow','heart','item-prop']) if ($(node)) $(node).hidden = true;
    if (raf !== null) cancelAnimationFrame(raf); raf = null; last = null;
    sync(); renderAdoptions(); renderCare(); return;
  }
  ({ settings, model, pet, sprite, shadow, heart, prop } = entity);
  geometry = entity.geometry; images = entity.images;
  activeProp = entity.activeProp;
  care = { ...next.pets[selectedId], coins: next.coins };
  sync(); layout(); renderAdoptions();
}
$('pet-list').addEventListener('change', () => void selectPet($('pet-list').value));
function selectionLocked() {
  return !careReady || saving || refreshing || purchaseBusy || $('shop').open || activePointer !== null;
}
async function selectPet(id) {
  if (selectionLocked() || !residents.has(id)) return false;
  clearPointer(); model.clearDeferredStroke();
  // The target is explicit, even if another tab changes its selected ID.
  const previous = selectedId; selectedId = id;
  const result = await commitCare('select');
  if (!result) selectedId = previous;
  return !!result;
}

// Transparent vector silhouettes avoid emoji bounds plus rectangular CSS plates.
const FOOD_ART = {
  meal: '<path fill="#668e94" d="M3 23Q5 40 24 40T45 23Z"/><ellipse cx="24" cy="23" rx="21" ry="6" fill="#d9edef"/><path fill="#fff9e7" d="M7 23Q6 16 12 15Q13 8 20 10Q26 4 31 11Q39 10 40 17Q45 20 41 24Z"/>',
  snack: '<circle cx="24" cy="24" r="16" fill="#ce9956"/><path fill="#825238" d="M17 14h4v4h-4zm12 4h4v4h-4zm-8 8h4v4h-4zm-7 2h3v3h-3zm14 5h3v3h-3z"/>',
  feast: '<path fill="#b88439" d="M3 21Q4 40 24 40T45 21Z"/><ellipse cx="24" cy="21" rx="21" ry="7" fill="#f8e4b9"/><path fill="#e5a34c" d="M8 20Q9 11 17 13Q20 6 27 12Q37 8 40 20Z"/><path fill="#79a460" d="m12 20 4-8 5 10zm18 1 4-9 5 8Z"/><circle cx="25" cy="18" r="4" fill="#bc6449"/>'
};
function showProp(item) {
  activeProp = item; residents.get(selectedId).activeProp = item; prop.dataset.item = item.id;
  if (item.kind === 'food') residents.get(selectedId).content.innerHTML = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 40" aria-hidden="true">${FOOD_ART[item.id]}</svg>`;
  else residents.get(selectedId).content.textContent = item.id === 'ball' ? '⚽' : '🧸';
}
function clearProp() {
  activeProp = null;
  for (const entity of residents.values()) { entity.activeProp = null; entity.prop.hidden = true; entity.prop.removeAttribute('data-item'); }
}
let geometry = { width: 1, height: 1, size: 1, floor: 1, depthRange: 0 };
export function measure(width, height, c, character = CHARACTER) {
  const margin = 12, ratio = character.feetRatio;
  const lift = Math.max(c.jumpHeight, c.bob, ratio * c.breathStrength, ratio * c.sleepBreathStrength);
  const size = Math.max(1, Math.min(width * c.size, width - margin * 2, (height - margin * 2) / (1 + lift)));
  const floor = height - margin - size * (1 - ratio);
  // Both scale and floor vary linearly with depth. Fitting both endpoints
  // keeps the whole canvas inside the room throughout the path.
  const depthRange = Math.max(0, Math.min(height * c.depthRange, floor - height * .64,
    floor - margin - size * c.farScale * (ratio + lift)));
  return { width, height, size, floor, depthRange };
}
function layout() {
  const suppressAutoJump = formal && $('shop').open;
  for (const entity of residents.values()) {
    entity.geometry = measure(room.clientWidth, room.clientHeight, entity.settings, entity.character);
    entity.model.update(0, entity.geometry.width, entity.geometry.size, motion.matches, suppressAutoJump);
  }
  geometry = residents.get(selectedId)?.geometry ?? measure(room.clientWidth, room.clientHeight, settings);
  render();
}
function render() {
  if (!ready) return;
  for (const entity of residents.values()) renderEntity(entity);
}
function renderEntity(entity) {
  const { model, settings, pet, sprite, shadow, heart, geometry, images, prop } = entity;
  const provisional = !images;
  const displayImages = images ?? entity.partialImages;
  if (!displayImages.sleep && provisional) return;
  const ratio = entity.character.feetRatio;
  const size = geometry.size * model.scale();
  const x = model.x * geometry.width, floor = geometry.floor - model.depth * geometry.depthRange;
  const walking = !provisional && (model.state === 'walk' || model.state === 'depth');
  const idle = !provisional && (model.state === 'idle' || model.state === 'blink');
  const sleeping = provisional || model.state === 'sleep';
  const breathing = !motion.matches && (sleeping || (idle && !['still', 'pet'].includes(settings.mode)));
  const breathPeriod = sleeping ? settings.sleepBreathPeriod : settings.breathPeriod;
  const breathStrength = sleeping ? settings.sleepBreathStrength : settings.breathStrength;
  const breath = breathing ? breathStrength * (.5 + .5 * Math.sin((provisional ? entity.loadingClock ?? 0 : model.clock) * 2 * Math.PI / breathPeriod)) : 0;
  // Upward only; feet never deliberately sink below the common floor.
  const bob = !motion.matches && walking ? size * settings.bob * Math.abs(Math.sin(model.walkPhase * Math.PI / 2)) : 0;
  const air = provisional ? 0 : model.airHeight();
  const lift = size * air + bob;
  const flipped = walking ? model.direction < 0 : settings.flip !== (model.direction < 0);
  pet.style.width = pet.style.height = `${size}px`;
  pet.style.transform = `translate(${x - size / 2}px, ${floor - size * ratio - lift}px) scaleY(${1 + breath})`;
  sprite.style.transform = `scaleX(${flipped ? -1 : 1})`;
  shadow.style.left = `${x}px`;
  shadow.style.top = `${floor}px`;
  shadow.style.width = `${size * (.52 - air * .6)}px`;
  shadow.style.height = `${size * .07}px`;
  shadow.style.opacity = .22 - air * .35;
  const frame = provisional ? 'sleep' : model.frame();
  if (sprite.dataset.frame !== frame) { sprite.src = displayImages[frame].src; sprite.dataset.frame = frame; }
  const order = 10 + Math.round(floor * 10);
  shadow.style.zIndex = order; pet.style.zIndex = order + 1;
  prop.style.zIndex = order + 2; heart.style.zIndex = order + 3;
  pet.dataset.selected = String(entity.id === selectedId);
  pet.hidden = shadow.hidden = false;
  if (provisional) { prop.hidden = heart.hidden = true; }
  else renderProp(entity, size, x, floor, flipped, frame);
  heart.hidden = provisional || !(model.state === 'pet' || model.state === 'afterglow');
  // Reuse one heart, with a fresh pulse at each accepted reaction.
  const pulse = model.state === 'pet' ? Math.min(1, model.elapsed / .2) : 1;
  heart.style.transform = `translate(-50%, ${-8 * pulse}px) scale(${.7 + .3 * pulse})`;
  heart.style.opacity = model.state === 'afterglow' ? Math.max(0, 1 - model.elapsed / settings.afterglow) : 1;
  heart.style.left = `${Math.min(geometry.width - 18, Math.max(18, x + size * .2))}px`;
  heart.style.top = `${Math.max(12, floor - lift - size * .8 * (1 + breath))}px`;
  const labels = {
    idle: 'のんびり', blink: 'まばたき', walk: 'おさんぽ', depth: 'お部屋をおさんぽ',
    sit: 'おすわり', sleep: 'すやすや', wake: 'お目覚め', eat: 'もぐもぐ',
    play: 'あそんでいるよ', happy: 'やった！', jump: 'ジャンプ', pet: 'うれしい！', afterglow: 'ほっこり'
  };
  if (entity.id !== selectedId) return;
  if (provisional) { $('status').textContent = 'すやすや'; room.dataset.state = 'loading-sleep'; return; }
  const label = settings.mode === 'still' ? `静止：${frame}` : labels[model.state];
  if ($('status').textContent !== label) $('status').textContent = label;
  updateCare('replay', 'disabled', !model.canPreview());
  room.dataset.state = model.state;
}
// A single decorative node follows the same canvas and floor as the pet.
// No timers: the existing animation state owns its complete lifetime.
function renderProp(entity, size, x, floor, flipped, frame) {
  const { activeProp, prop, model, geometry } = entity;
  if (!activeProp) return;
  const food = activeProp.kind === 'food';
  if (model.state !== (food ? 'eat' : 'play')) { entity.activeProp = null; prop.hidden = true; prop.removeAttribute('data-item'); return; }
  const chew = !motion.matches && food && frame === 'eat_2';
  const phase = model.elapsed * Math.PI * 3;
  const ball = activeProp.id === 'ball';
  const bounce = !motion.matches && !food && ball ? Math.abs(Math.sin(phase)) * size * .035 : 0;
  const roll = !motion.matches && !food && ball ? Math.sin(phase * .5) * size * .025 : 0;
  const angle = !motion.matches && !food ? Math.sin(phase) * (ball ? 12 : 7) : 0;
  const width = size * (activeProp.id === 'snack' ? .19 : food ? .32 : .25);
  const height = width * (food ? 40 / 48 : 1);
  const side = flipped ? -1 : 1;
  // Share the feet's floor at every depth/resize. Food scales around its bottom.
  const left = Math.max(4, Math.min(geometry.width - width - 4,
    x + (food && entity.character.mouth?.[frame] ?
      ((flipped ? 511 - entity.character.mouth[frame].x : entity.character.mouth[frame].x) / 512 - .5) * size : side * size * .32) - width / 2 + roll));
  prop.style.width = `${width}px`; prop.style.height = `${height}px`;
  prop.style.left = `${left}px`; prop.style.top = `${floor - height - bounce}px`;
  prop.style.fontSize = `${height}px`;
  prop.style.transform = `scale(${chew ? .96 : 1}) rotate(${angle}deg)`;
  prop.hidden = false;
}
// Compare the displayed properties before writing: keep live regions, output
// nodes and focused controls intact while the real-time model keeps ticking.
function updateCare(id, property, value) {
  const element = $(id);
  if (element[property] !== value) element[property] = value;
}
function shopBlocked() {
  return !residents.size || !careReady || saving || refreshing || purchaseBusy || !pageActive || document.hidden;
}
function shopTargetReason(id) {
  const target = residents.get(id);
  if (!target) return 'お世話するペットを選び直してください。';
  if (!target.images) return target.imageError ? '画像の再読み込みを試してね。購入済みのペットはそのままです。' : `${target.character.name}を呼んでいます…少し待ってね。`;
  if (target.settings.mode !== 'auto') return '開発用確認中です。自動行動に戻してね。';
  if (!formal && target.model.state === 'jump') return 'ジャンプが終わるまで待ってね。';
  return '';
}
function renderCare() {
  updateCare('pet-name', 'textContent', CHARACTERS[selectedId]?.name ?? 'お迎えするペットを選んでね');
  $('care-status').setAttribute('aria-label', `${CHARACTERS[selectedId]?.name ?? 'お迎えするペットを選んでね'}の育成状態`);
  for (const entity of residents.values()) {
    if (entity.choice.disabled !== selectionLocked()) entity.choice.disabled = selectionLocked();
    entity.choice.setAttribute('aria-pressed', String(entity.id === selectedId));
    entity.pet.disabled = !entity.images || !careReady || refreshing || purchaseBusy || saving || $('shop').open;
  }
  $('pet-list').hidden = residents.size < 2; $('pet-list').value = selectedId ?? '';
  updateCare('pet-list', 'disabled', selectionLocked());
  updateCare('panel-target', 'textContent', CHARACTERS[selectedId]?.name ?? '未所有（お迎え後に調整できます）');
  for (const button of $('adoptions').querySelectorAll('button')) {
    const shortage = Object.keys(record.pets).length ? Math.max(0, PET_PRICE - record.coins) : 0;
    const unavailable = !careReady || refreshing || purchaseBusy || $('shop').open || !!record.pets[button.dataset.adopt] || shortage > 0;
    if (formal) button.classList.toggle('temporary-lock', !unavailable && (saving || activePointer !== null));
    button.disabled = selectionLocked() || !!record.pets[button.dataset.adopt] || shortage > 0;
    const reason = document.getElementById(button.getAttribute('aria-describedby'));
    const text = shortage ? `コインが足りません（あと${shortage}枚）` : '';
    if (reason.textContent !== text) reason.textContent = text;
  }
  const p = progress(care.points), start = LEVELS[p.level - 1];
  updateCare('level', 'textContent', `Lv.${p.level}${p.level === 10 ? ' MAX' : ''}`);
  updateCare('points', 'textContent', p.next === undefined ? 'MAX' : `${care.points - start} / ${p.next - start} Pt`);
  updateCare('friendship', 'value', p.value);
  for (const key of ['fullness', 'mood']) {
    const displayed = Math.round(care[key]);
    updateCare(key, 'value', displayed);
    updateCare(`${key}-value`, 'value', String(displayed));
  }
  let coinText = `${care.coins}枚`;
  if (formal) {
    if (refreshing) coinText = '確認中…';
    else if (careReady) coinText = `${care.coins.toLocaleString('ja-JP')}枚`;
    else coinText = careStorageFailed ? '確認できません' : '確認中…';
  }
  updateCare('coins', 'textContent', coinText);
  if (!formal) updateCare('care-message', 'textContent', settings.mode !== 'auto' ? '開発用確認中（育成・消費なし）' :
    care.fullness < 30 ? 'ごはんも、いっしょに楽しもう。' : care.mood < 30 ? 'ゆっくり遊ぶのもいいね。' : 'いっしょに、のんびりしよう。');
  const blocked = shopBlocked();
  for (const id of ['food', 'toy']) {
    // Keep the formal opener focused during its paid animation. WebKit may
    // scroll the parent when refocusing a button that was natively disabled.
    const holdFocus=formal && purchaseBusy && careReady && !saving && !refreshing;
    updateCare(id, 'disabled', blocked && !holdFocus);
    if(formal) $(id).setAttribute('aria-disabled',String(blocked));
  }
  if ($('shop').open) {
    updateCare('shop-coins', 'textContent', coinText);
    const showBusyReason = blocked && !(formal && (saving || pendingPurchase));
    for (const button of $('items').querySelectorAll('button')) {
      const targetCare = { ...record.pets[shopTargetId], coins: record.coins };
      const result = purchase(targetCare, button.dataset.item, Date.now());
      const reason = shopTargetReason(shopTargetId);
      const disabled = blocked || pendingPurchase !== null || !!reason || !!result.error;
      const label = '購入する';
      const item = ITEMS.find(item => item.id === button.dataset.item);
      button.setAttribute('aria-label', `${CHARACTERS[shopTargetId]?.name}に${item.name}を購入する`);
      button.parentElement.querySelector('.item-reason').textContent = reason || (formal ? result.error?.replace('試用コイン','コイン') : result.error) || (showBusyReason ? '操作が終わるまで待ってね。' : '');
      if (button.disabled !== disabled) button.disabled = disabled;
      if (button.textContent !== label) button.textContent = label;
    }
  }
  updateCare('stroke', 'disabled', !residents.get(selectedId)?.images || !careReady || refreshing || purchaseBusy);
  if ($('stroke').getAttribute('aria-disabled') !== String(saving)) $('stroke').setAttribute('aria-disabled', String(saving));

  updateCare('care-reset', 'disabled', saving || refreshing || purchaseBusy);
  updateCare('shop-cancel', 'disabled', saving);
  updateCare('shop-target', 'disabled', saving || refreshing || pendingPurchase !== null);
  updateCare('image-retry', 'disabled', saving || refreshing || ![...residents.values()].some(e => e.imageStatus === 'failed'));
  updateCare('grant-coins', 'disabled', !careReady || saving || refreshing || purchaseBusy);
  const panelLocked = saving || purchaseBusy || !residents.get(selectedId)?.images;
  if (panelBusy !== panelLocked) {
    for (const control of $('panel').querySelectorAll('input,select,button')) {
      if (control.id === 'grant-coins') continue;
      if (control.disabled !== panelLocked) control.disabled = panelLocked;
    }
    panelBusy = panelLocked;
  }
  if (Date.now() >= growthUntil) updateCare('growth', 'textContent', '');
  if(formalShopFocus && !saving && !refreshing && !purchaseBusy && !$('shop').open) {
    const opener=$(formalShopFocus);
    if(!opener.disabled) {
      if(document.activeElement===document.body)opener.focus({preventScroll:true});
      formalShopFocus=null;
    }
  }
}
function applyCare(next, gained, oldPoints) {
  const oldLevel = progress(oldPoints).level;
  care = residents.size ? next : { ...initialCare(Date.now()), points: 0, fullness: 0, mood: 0, coins: next.coins };
  if (gained > 0) {
    const level = progress(care.points).level;
    $('growth').textContent = `+${gained} Pt${level > oldLevel ? `　Lv.${level}になったよ！` : ''}`;
    growthUntil = Date.now() + 2500;
  }
  renderCare();
}
function tick(now) {
  raf = null;
  if (!residents.size || !ready || document.hidden || !pageActive) { last = null; return; }
  const dt = last === null ? 0 : Math.min((now - last) / 1000, .25); last = now;
  const wasJump = model.state === 'jump';
  const suppressAutoJump = formal && $('shop').open;
  for (const entity of residents.values()) {
    if (entity.images) entity.model.update(dt, entity.geometry.width, entity.geometry.size, motion.matches, suppressAutoJump);
    else if (entity.partialImages.sleep) entity.loadingClock = (entity.loadingClock ?? 0) + dt;
    if (record) record.pets[entity.id] = elapse(record.pets[entity.id], Date.now());
  }
  if (wasJump && model.state === 'pet' && pendingCare && settings.mode === 'auto') {
    // Delay the reaction until the queued award is durably committed.
    model.resume(); void stroke();
  }
  if (model.state !== 'jump') pendingCare = false;
  if (purchaseBusy && !['eat', 'play'].includes(model.state)) {
    purchaseBusy = false;
    if (refreshPending) { refreshPending = false; void refreshCare(); }
  }
  if (refreshPending && !saving && !refreshing && !purchaseBusy && !$('shop').open) { refreshPending = false; void refreshCare(); }
  completePendingPurchase();
  care = elapse(care, Date.now()); renderCare(); render(); schedule();
}
function schedule() { if (residents.size && ready && !document.hidden && pageActive && raf === null) raf = requestAnimationFrame(tick); }
function clearPointer() {
  ++pointerGeneration;
  if (activePointer !== null && pet.hasPointerCapture(activePointer)) pet.releasePointerCapture(activePointer);
  activePointer = null; previousPointer = null; pointerDistance = 0; pendingCare = false; model.clearStroke();
}
function stop() {
  formalShopFocus=null; ++lifecycle;
  clearPendingPurchase();
  for (const entity of residents.values()) if (entity.imageStatus === 'loading') {
    entity.imageStatus = 'paused'; entity.imageController.abort();
  }
  updateImageStatus(); clearProp(); if (raf !== null) cancelAnimationFrame(raf); raf = null; last = null; clearPointer(); model.clearDeferredStroke(); }
async function stroke(moving = false) {
  if (!residents.get(selectedId)?.images || !careReady || refreshing || !pageActive || document.hidden || purchaseBusy || $('shop').open) return;
  // Keep continuous movement timestamps without queuing more database work.
  if (saving) { if (moving && ['pet', 'afterglow'].includes(model.state)) model.moveStroke(); return; }
  if (settings.mode === 'auto') {
    if (model.state === 'jump') { pendingCare = true; model.stroke(); return; }
    if (strokeCare(care, Date.now()).lastStrokeAt !== care.lastStrokeAt) {
      const pointerTicket = pointerGeneration;
      const result = await commitCare('stroke');
      if (!result?.animate || (moving && pointerTicket !== pointerGeneration)) return;
    }
  }
  if (moving) model.moveStroke(); else model.stroke();
  render();
}
// Pointer activation is handled on down; ignore its later synthesized click,
// including after a long hold. detail=0 retains keyboard/VoiceOver activation.
function bindPet(entity) {
  const pet = entity.pet;
  entity.input = { down: null };
  async function activate(moving = false) {
    const activeLifecycle = lifecycle;
    if (!entity.images) return;
    if (entity.id !== selectedId) {
      if (!await selectPet(entity.id)) return;
    }
    if (activeLifecycle !== lifecycle || selectedId !== entity.id || residents.get(entity.id) !== entity) return;
    return stroke(moving);
  }
  pet.addEventListener('click', e => { if (e.detail === 0) void activate(); });
  pet.addEventListener('pointerdown', async e => {
    if (residents.get(entity.id) !== entity || !entity.images) return;
    if (!ready || !pageActive || document.hidden || !e.isPrimary || activePointer !== null || (e.pointerType === 'mouse' && e.button !== 0)) return;
    if (selectionLocked()) return;
    const activeLifecycle = lifecycle;
    const gesture = { id: e.pointerId, released: false, cancelled: false };
    entity.input.down = e.pointerId; entity.input.gesture = gesture;
    // Capture synchronously while the pointer is active, before saving selection.
    // A very short tap may have ended by the time the selection is committed.
    try {
      pet.setPointerCapture(e.pointerId);
      gesture.released = !pet.hasPointerCapture(e.pointerId);
    } catch { gesture.released = true; } // A lost/inactive pointer needs no capture.
    if (entity.id !== selectedId && !await selectPet(entity.id)) return;
    if (activeLifecycle !== lifecycle || gesture.cancelled || entity.input.gesture !== gesture ||
        !pageActive || document.hidden || selectedId !== entity.id || residents.get(entity.id) !== entity) return;
    if (!gesture.released && pet.hasPointerCapture(e.pointerId)) {
      activePointer = e.pointerId; pointerDistance = 0; previousPointer = { x: e.clientX, y: e.clientY };
    }
    void stroke();
  });
  pet.addEventListener('pointermove', e => {
    if (residents.get(entity.id) !== entity || !entity.images) return;
    if (entity.id !== selectedId) { if (e.pointerType === 'mouse' && !selectionLocked()) void activate(true); return; }
    if (!ready || !pageActive || document.hidden) return;
    if (activePointer !== null && e.pointerId !== activePointer) return;
    const rect = pet.getBoundingClientRect();
    const inside = e.clientX >= rect.left && e.clientX <= rect.right && e.clientY >= rect.top && e.clientY <= rect.bottom;
    if (!inside) { clearPointer(); return; }
    if (e.pointerType !== 'mouse' && e.pointerId !== activePointer) return;
    if (previousPointer) {
      pointerDistance += Math.hypot(e.clientX - previousPointer.x, e.clientY - previousPointer.y);
      if (pointerDistance >= 6) {
        pointerDistance %= 6; // One recent movement timestamp, never an input queue.
        stroke(true);
      }
    }
    previousPointer = { x: e.clientX, y: e.clientY };
  });
  for (const event of ['pointerup', 'pointercancel', 'lostpointercapture', 'pointerleave']) pet.addEventListener(event, e => {
    if (residents.get(entity.id) !== entity) return;
    const gesture = entity.input.gesture;
    if (gesture?.id === e.pointerId) {
      if (event === 'pointerup') gesture.released = true;
      else if (event === 'pointercancel' || !gesture.released) gesture.cancelled = true;
      entity.input.down = null;
    }
    if (entity.id === selectedId) clearPointer();
  });
}
$('stroke').addEventListener('click', () => stroke());
function resumePage() {
  pageActive = true; ++lifecycle; clearPendingPurchase(); clearProp();
  care = elapse(care, Date.now()); renderCare(); last = null; schedule();
  void refreshCare();
}
document.addEventListener('visibilitychange', () => { if (document.hidden) stop(); else resumePage(); });
window.addEventListener('pagehide', () => { pageActive = false; stop(); });
window.addEventListener('pageshow', resumePage);
window.addEventListener('focus', () => { if (!formal && !document.hidden) resumePage(); });
window.addEventListener('formal-resume', () => {if(formal && !document.hidden) resumePage();});
$('save-retry').addEventListener('click', () => void refreshCare());
$('shop-save-retry')?.addEventListener('click', () => void refreshCare());
new ResizeObserver(layout).observe(room);
window.visualViewport?.addEventListener('resize', layout);
motion.addEventListener('change', () => { $('motion-note').hidden = !motion.matches; layout(); });
$('motion-note').hidden = !motion.matches;

for (const frame of CHARACTER.frames) $('frame').add(new Option(frame, frame));
for (const [key, label, min, max, step] of CONTROLS) {
  const wrapper = document.createElement('label'), text = document.createElement('span'), input = document.createElement('input');
  text.textContent = label; input.type = 'range'; input.id = key; input.min = min; input.max = max; input.step = step;
  const value = document.createElement('output'); value.htmlFor = key;
  wrapper.append(text, input, value); $('controls').append(wrapper);
  input.addEventListener('input', () => {
    if(formal)return;
    settings[key] = Number(input.value);
    if (key === 'jumpMin' || key === 'jumpMax') model.scheduleJump();
    sync(); layout();
  });
}
function sync() {
  for (const [key] of CONTROLS) { $(key).value = settings[key]; $(key).nextElementSibling.value = settings[key]; }
  for (const key of ['mode', 'frame']) $(key).value = settings[key];
  for (const key of ['flip', 'returnViaPet1']) $(key).checked = settings[key];
  $('replay').hidden = !PREVIEW_ACTIONS.includes(settings.mode);
  $('json').value = JSON.stringify({ character: selectedId, feetRatio: CHARACTERS[selectedId]?.feetRatio ?? CHARACTER.feetRatio, ...settings }, null, 2);
}
for (const key of ['mode', 'frame', 'flip', 'returnViaPet1']) $(key).addEventListener('change', () => {
  if(formal)return;
  settings[key] = $(key).type === 'checkbox' ? $(key).checked : $(key).value;
  if (key === 'mode') { clearProp(); clearPointer(); model.setMode(); }
  sync(); layout();
});
$('reset').addEventListener('click', () => { if(formal)return; Object.assign(settings, DEFAULTS, CHARACTERS[selectedId]?.settings); clearProp(); clearPointer(); model.setMode(); model.nextBlink = model.range('blink'); sync(); layout(); });
$('replay').addEventListener('click', () => { if(formal)return;
  if (residents.get(selectedId)?.images && pageActive && !document.hidden) { model.preview(); render(); }
});
$('copy').addEventListener('click', async () => { if(formal)return;
  sync();
  try { await navigator.clipboard.writeText($('json').value); $('copy-status').textContent = 'コピーしました。'; }
  catch { $('copy-status').textContent = '下のJSONを選択してコピーしてください。'; $('json').focus({ preventScroll: true }); $('json').select(); }
});
function closeShop() {
  if(formal && $('shop').open)formalShopFocus=shopKind;
  clearPendingPurchase();
  shopTargetId = null;
  $('shop-message').textContent = '';
  if ($('shop').open) $('shop').close();
}
function openShop(kind) {
  if ($('shop').open || shopBlocked()) return;
  clearPendingPurchase();
  ++shopSession;
  clearPointer(); model.clearDeferredStroke();
  shopTargetId = selectedId;
  shopKind = kind;
  $('shop-target').replaceChildren(...Object.keys(record.pets).map(id => new Option(CHARACTERS[id].name, id)));
  $('shop-target').value = shopTargetId;
  $('shop-target-label').hidden = residents.size < 2;
  buildShop();
  if(formal) {
    $(kind).focus({preventScroll:true});
    window.dispatchEvent(new Event('formal-layout'));
  }
  $('shop').showModal(); renderCare();
}
function buildShop() {
  $('items').replaceChildren(); $('shop-message').textContent = '';
  $('shop-title').textContent = `${CHARACTERS[shopTargetId].name}の${shopKind === 'food' ? 'ごはん' : 'おもちゃ'}を購入する`;
  for (const item of ITEMS.filter(item => item.kind === shopKind)) {
    const section = document.createElement('section'), info = document.createElement('div'), name = document.createElement('h3');
    name.textContent = item.name;
    const price = document.createElement('p'); price.textContent = `${item.cost}枚`;
    const reason = document.createElement('p'); reason.className = 'item-reason';
    const button = document.createElement('button'); button.dataset.item = item.id;
    button.textContent = '購入する';
    button.addEventListener('click', () => buyItem(item.id));
    info.append(name, price, reason); section.append(info, button); $('items').append(section);
  }
}
$('shop-target').addEventListener('change', () => {
  if (saving || refreshing || pendingPurchase) { $('shop-target').value = shopTargetId; return; }
  if (!record.pets[$('shop-target').value]) { closeShop(); $('save-status').textContent = SHOP_TARGET_GONE; return; }
  shopTargetId = $('shop-target').value; buildShop(); renderCare();
});
$('food').addEventListener('click', () => openShop('food'));
$('toy').addEventListener('click', () => openShop('toy'));
$('shop-cancel').addEventListener('click', closeShop);
$('shop').addEventListener('close', () => {
  if ($('shop').open) return; // A deferred close event can follow a reopen.
  clearPendingPurchase();
  shopTargetId = null;
});
$('shop').addEventListener('cancel', event => { event.preventDefault(); if (!saving) closeShop(); });
function clearPendingPurchase() {
  if (!pendingPurchase) return;
  clearTimeout(pendingPurchase.timer);
  pendingPurchase = null;
}
function completePendingPurchase() {
  const request = pendingPurchase;
  if (!request) return;
  if (!$('shop').open || request.session !== shopSession || request.lifecycle !== lifecycle ||
      request.target !== shopTargetId || residents.get(request.target) !== request.entity ||
      performance.now() >= request.deadline || !pageActive || document.hidden) {
    clearPendingPurchase();
    return;
  }
  if (request.entity.model.state === 'jump' || refreshing) return;
  clearPendingPurchase();
  // Recheck local eligibility, then let the transaction validate the current
  // profile, epoch, ownership, balance and effects against IndexedDB.
  buyItem(request.id);
}
function buyItem(id) {
  if (!$('shop').open || pendingPurchase || shopBlocked()) return;
  const target = shopTargetId;
  if (target === null) return;
  const entity = residents.get(target);
  if (entity && shopTargetReason(target)) { renderCare(); return; }
  if (formal && entity) {
    if (purchase({ ...record.pets[target], coins: record.coins }, id, Date.now()).error) { renderCare(); return; }
    if (entity.model.state === 'jump') {
      const request = { id, target, entity, session: shopSession, lifecycle, deadline: performance.now() + PURCHASE_WAIT_LIMIT };
      request.timer = setTimeout(() => {
        if (pendingPurchase !== request) return;
        clearPendingPurchase();
        renderCare();
      }, PURCHASE_WAIT_LIMIT);
      pendingPurchase = request;
      renderCare();
      return;
    }
  }
  void savePurchase(id, target);
}
async function savePurchase(id, target) {
  clearPointer(); residents.get(target)?.model.clearDeferredStroke();
  const result = await commitCare('buy', id, target);
  if (!result) return;
  if (result.invalidTarget) {
    await refreshCare();
    if (careReady) $('save-status').textContent = SHOP_TARGET_GONE;
    return;
  }
  if (result.error) { $('shop-message').textContent = result.error; renderCare(); return; }
  closeShop();
  if (result.animate) {
    purchaseBusy = true; showProp(result.item);
    model.enter(result.item.kind === 'food' ? 'eat' : 'play');
  }
  render(); renderCare();
}
$('care-reset').addEventListener('click', async () => { if(formal)return;
  if (saving || refreshing || purchaseBusy || !confirm('ペットの所有・育成・動きの調整を初期化し、未所有・試用コイン120枚に戻しますか？ このブラウザのペット試用データだけを初期化します。')) return;
  const result = await commitCare('reset');
  if (!result) return;
  closeShop(); clearProp(); clearPointer(); model.clearDeferredStroke();
  $('growth').textContent = ''; growthUntil = 0; renderCare();
});
// A shared queue caps load/decode work across all residents, not just each pet.
const IMAGE_CONCURRENCY = 3, IMAGE_TIMEOUT_MS = 15000, IMAGE_ATTEMPT_MS = 45000;
let imageActive = 0, imageTurn = 0, imageLastOther = null;
const imageQueue = [];
const IMAGE_RETRY_DELAYS = [200, 500], IMAGE_DIAGNOSTIC_LIMIT = 60;
const imageDiagnostics = [];
function imageDiagnostic(detail) {
  imageDiagnostics.push(detail);
  if (imageDiagnostics.length > IMAGE_DIAGNOSTIC_LIMIT) imageDiagnostics.shift();
}
// Waiting retries own no scheduler slot; abort always removes their timer/listener.
function imageDelay(ms, signal) {
  return new Promise((resolve, reject) => {
    const finish = cancelled => {
      clearTimeout(timer); signal.removeEventListener('abort', abort);
      if (cancelled) reject(new Error('cancelled retry')); else resolve();
    };
    const abort = () => finish(true);
    const timer = setTimeout(() => finish(false), ms);
    signal.addEventListener('abort', abort, { once:true });
    if (signal.aborted) abort();
  });
}
function imageSlot(task, entity, controller, frame) {
  return new Promise((resolve, reject) => {
    const signal = controller.signal;
    const cancel = () => {
      const index = imageQueue.indexOf(job);
      if (index < 0) return; // Running jobs own their release in finally.
      imageQueue.splice(index, 1);
      signal.removeEventListener('abort', cancel);
      reject(new Error('cancelled queued image'));
      queueMicrotask(pumpImages);
    };
    const run = async () => {
      signal.removeEventListener('abort', cancel);
      try { resolve(await task()); } catch (error) { reject(error); }
      finally { --imageActive; pumpImages(); }
    };
    const job = { run, entity, controller, frame, priority:frame === 'sleep' };
    imageQueue.push(job);
    signal.addEventListener('abort', cancel, { once:true });
    if (signal.aborted) cancel();
    else pumpImages();
  });
}
function pumpImages() {
  while (imageActive < IMAGE_CONCURRENCY && imageQueue.length) {
    // All initial sleep requests settle before background work; retries keep
    // priority without blocking healthy residents from using the other slots.
    let priority = imageQueue.findIndex(job => job.priority);
    if (priority < 0) {
      if ([...residents.values()].some(e => e.imageStatus === 'loading' && !e.partialImages.sleep && !e.sleepInitialSettled)) return;
      // Two selected dispatches, then one round-robin non-selected dispatch.
      // Priority is read at dispatch time; selection never aborts an active job.
      const selected = imageQueue.findIndex(job => job.entity.id === selectedId);
      const others = [...new Set(imageQueue.filter(job => job.entity.id !== selectedId).map(job => job.entity.id))];
      const next = others[(others.indexOf(imageLastOther) + 1) % others.length];
      const other = imageQueue.findIndex(job => job.entity.id === next);
      priority = selected >= 0 && (imageTurn < 2 || other < 0) ? selected : other;
      if (priority === selected) imageTurn = (imageTurn + 1) % 3;
      else { imageTurn = 0; imageLastOther = next; }
    }
    ++imageActive; void imageQueue.splice(priority < 0 ? 0 : priority, 1)[0].run();
  }
}
function characterImageURL(character, frame, retry = 0) {
  const key = PET_IMAGE_HASHES[`${character.id}/${frame}.webp`];
  if (!key) {
    const error = new Error('Unregistered character frame');
    error.diagnostic = { character:character.id, frame, reason:'unregistered frame' };
    throw error;
  }
  return new URL(character.base + frame + '.webp?asset=' + key + (retry ? '&imageRetry=' + retry : ''), location.href).href;
}
function frameImage(character, frame, signal, attempt) {
  const url = characterImageURL(character, frame, attempt);
  return new Promise((resolve, reject) => {
    const img = new Image();
    let finished = false;
    const finish = (reason) => {
      if (finished) return;
      finished = true; clearTimeout(timer);
      signal.removeEventListener('abort', abort);
      img.onload = img.onerror = null;
      if (reason) {
        img.removeAttribute('src');
        const error = new Error(`${character.id}/${frame}: ${reason} (${url})`);
        error.diagnostic = { character: character.id, frame, url, reason };
        // onerror cannot distinguish network failure from corrupt image bytes.
        error.retryable = reason === 'load timeout' || reason === 'load error (network or invalid image)';
        reject(error);
      } else resolve(img);
    };
    const abort = () => finish('cancelled');
    const timer = setTimeout(() => finish('load timeout'), IMAGE_TIMEOUT_MS);
    signal.addEventListener('abort', abort, { once:true });
    if (signal.aborted) { abort(); return; }
    img.onload = () => {
      if (!img.complete || img.naturalWidth !== character.canvas || img.naturalHeight !== character.canvas)
        finish(`invalid dimensions ${img.naturalWidth}x${img.naturalHeight}`);
      else finish();
    };
    img.onerror = () => finish('load error (network or invalid image)');
    // load already verifies a usable image; decode() is not a second success gate.
    img.src = url;
  });
}
function updateImageStatus() {
  const entities = [...residents.values()];
  ready = !entities.length || entities.some(entity => entity.images || entity.partialImages.sleep);
  const loading = entities.filter(entity => entity.imageStatus === 'loading');
  const failed = entities.filter(entity => entity.imageError);
  // Keep loading state and accessible care reasons; hide the overlay once a pet can render.
  $('loading').hidden = !loading.length || ready;
  if (loading.length) $('loading').textContent = `${loading.map(e => e.character.name).join('・')}を呼んでいます…`;
  const imageNotice = loading.length && ready ? `${loading.map(e => e.character.name).join('・')}の画像を準備しています。` : '';
  if ($('image-loading-status').textContent !== imageNotice) $('image-loading-status').textContent = imageNotice;
  $('error').hidden = !failed.length;
  $('error').textContent = failed.length ? `${failed.map(e => e.character.name).join('・')}の画像を読み込めませんでした。所有・育成データ・残高は保存されています。「画像を再読み込み」を試してください。` : '';
  $('image-retry').hidden = !failed.length;
  $('image-retry').disabled = !failed.length || saving || refreshing;
  $('image-diagnostics').hidden = !imageDiagnostics.length;
  $('image-details').textContent = imageDiagnostics.map(d => JSON.stringify(d, null, 2)).join('\n');
}
async function loadImages(entity) {
  if (entity.images || entity.imageStatus === 'loading') return;
  if (!pageActive || document.hidden) { entity.imageStatus = 'paused'; return; }
  const controller = new AbortController();
  const attempt = entity.imageRetry ?? 0;
  const started = performance.now(), deadline = started + IMAGE_ATTEMPT_MS;
  entity.sleepInitialSettled = entity.sleepSettled = !!entity.partialImages.sleep;
  entity.imageController = controller; entity.imageStatus = 'loading'; entity.imageError = null;
  let timedOut = false, failure = null;
  const current = () => residents.get(entity.id) === entity && entity.imageController === controller;
  const expire = () => { timedOut = true; controller.abort(); };
  const timer = setTimeout(() => { expire(); }, IMAGE_ATTEMPT_MS);
  const check = () => {
    if (performance.now() >= deadline && !controller.signal.aborted) expire();
    if (!current() || controller.signal.aborted) throw new Error(timedOut ? 'attempt timeout' : 'cancelled');
  };
  const detail = (error, frame, count, outcome) => ({
    character:entity.id, frame, ...error?.diagnostic, attempts:count,
    elapsedMs:Math.round(performance.now() - started), origin:entity.imageOrigin, outcome
  });
  updateImageStatus();
  const loadFrame = async frame => {
    if (entity.partialImages[frame]) return;
    let count = 0, lastError;
    try {
      for (;;) {
        check();
        try {
          // Count actual fetches, excluding queue waits that are cancelled.
          const img = await imageSlot(() => {
            check(); ++count;
            const retry = count > 1 ? `${attempt || 'auto'}-${crypto.randomUUID()}-${count}` : attempt;
            return frameImage(entity.character, frame, controller.signal, retry);
          }, entity, controller, frame);
          check();
          entity.partialImages[frame] = img;
          if (lastError) imageDiagnostic(detail(lastError, frame, count, 'recovered'));
          return;
        } catch (error) {
          // Only the first sleep result is a shared barrier. Release it before
          // retry backoff; a long retry must leave slots for healthy residents.
          if (current() && frame === 'sleep' && count === 1) {
            entity.sleepInitialSettled = true; pumpImages();
          }
          check();
          lastError = error;
          const retry = error.retryable && count <= IMAGE_RETRY_DELAYS.length;
          imageDiagnostic({...detail(error, frame, count, retry ? 'retrying' : 'failed'),
            retryDelayMs:retry ? IMAGE_RETRY_DELAYS[count - 1] : undefined});
          if (!retry) { failure ??= error; return; }
          const delay = IMAGE_RETRY_DELAYS[count - 1];
          // Never register another fetch past the resident's overall deadline.
          await imageDelay(Math.min(delay, Math.max(0, deadline - performance.now())), controller.signal);
        }
      }
    } catch (error) {
      if (current() && timedOut) {
        const diagnostic = {...detail(lastError, frame, count, 'failed'), reason:'attempt timeout'};
        imageDiagnostic(diagnostic);
        failure ??= Object.assign(error, {diagnostic});
      }
    } finally {
      if (current() && frame === 'sleep') {
        entity.sleepInitialSettled = entity.sleepSettled = true;
        updateImageStatus(); layout(); renderCare(); schedule(); pumpImages();
      }
    }
  };
  try {
    await loadFrame('sleep');
    if (current() && !controller.signal.aborted) {
      // A failed frame never cancels healthy frames in the same resident.
      await Promise.allSettled(entity.character.frames.filter(frame => frame !== 'sleep').map(loadFrame));
    }
    if (!current()) return;
    if (controller.signal.aborted && !timedOut) { entity.imageStatus = 'paused'; return; }
    // Also check the clock when completion races the timeout callback.
    if (performance.now() >= deadline) timedOut = true;
    if (timedOut || failure) {
      entity.imageStatus = 'failed';
      entity.imageError = failure?.diagnostic ?? {character:entity.id, frame:'pending frames', reason:'attempt timeout'};
      if (timedOut) entity.imageError = {...entity.imageError, reason:'attempt timeout'};
      console.warn('Pet image load failed', entity.imageError);
    } else {
      entity.images = { ...entity.partialImages }; entity.imageStatus = 'ready';
      if (entity.id === selectedId) images = entity.images;
    }
  } finally {
    clearTimeout(timer);
    // A previous attempt must never settle or repaint a replacement attempt.
    if (current()) {
      entity.sleepInitialSettled = entity.sleepSettled = true;
      updateImageStatus(); layout(); renderCare(); schedule();
    }
    pumpImages();
  }
}
$('image-retry').addEventListener('click', () => {
  if (saving || refreshing) return;
  for (const entity of residents.values()) if (entity.imageStatus === 'failed') { entity.imageRetry = crypto.randomUUID(); void loadImages(entity); }
});
// Future approved characters use the same atomic purchase path; no fixture is
// registered here and unavailable characters never reach a confirmation dialog.
export async function adoptPet(id) {
  if (selectionLocked() || !CHARACTERS[id] || record.pets[id]) return;
  const price = Object.keys(record.pets).length ? PET_PRICE : 0;
  if (!confirm(`${CHARACTERS[id].name}を${price ? `${formal?'コイン':'試用コイン'}${PET_PRICE}枚` : '無料'}でお迎えしますか？（残高：${record.coins}枚）`)) return;
  $('adoption-message').textContent = '';
  const result = await commitCare(Object.keys(record.pets).length ? 'adopt' : 'adopt-free', id);
  $('adoption-message').textContent = !result ?
    `${CHARACTERS[id].name}のお迎えを保存できませんでした。${$('save-status').textContent}` :
    result.error ? `${CHARACTERS[id].name}：${result.error}` : `${CHARACTERS[id].name}をお迎えしました。`;
}
let adoptionKey, ownershipKnown = false;
function renderAdoptions() {
  // Do not start owned idle thumbnails before the persisted ownership is known.
  // Ownership determines the available characters and the first-pet price.
  // Balance and lock state are updated in place by renderCare.
  const key = JSON.stringify(Object.keys(record.pets).sort());
  if (formal && adoptionKey === key) return;
  adoptionKey = ownershipKnown ? key : null;
  $('adoptions').replaceChildren();
  const free = !Object.keys(record.pets).length;
  for (const [id, character] of Object.entries(CHARACTERS)) {
    if (record.pets[id]) continue;
    const button = document.createElement('button'), img = document.createElement('img'), label = document.createElement('span');
    button.dataset.adopt = id;
    if (ownershipKnown) img.src = characterImageURL(character, 'idle');
    img.alt = ''; img.width = img.height = 96;
    label.textContent = `${character.name}をお迎え（${free ? '初回無料' : `${PET_PRICE}枚`}）`;
    const card = document.createElement('section'), reason = document.createElement('p');
    reason.id = `adoption-reason-${id}`; reason.className = 'adoption-reason';
    button.setAttribute('aria-describedby', reason.id);
    button.append(img, label); button.addEventListener('click', () => void adoptPet(id));
    card.append(button, reason); $('adoptions').append(card);
  }
}
$('grant-coins').addEventListener('click', async () => { if(formal)return;
  if (!careReady || saving || refreshing || purchaseBusy) return;
  const result = await commitCare('grant');
  if (result?.error) $('save-status').textContent = result.error;
});
acceptRecord(initialRecord(Date.now()));
renderCare();
void refreshCare();

if(formal) {
  for(const id of ['panel','care-reset','replay']) $(id).hidden=true;
  const viewport=()=>{
    const v=bridge?.viewport();if(!v)return;
    const root=document.documentElement;
    root.style.setProperty('--formal-vh',`${v.height}px`);
    root.toggleAttribute('data-formal-landscape',v.width>v.height);
    root.style.setProperty('--formal-shop-top',`${v.top+8}px`);
    root.style.setProperty('--formal-shop-height',`${Math.max(44,v.visibleHeight-16)}px`);
  };
  window.addEventListener('formal-layout',viewport);viewport();
  // Include a trailing paragraph's collapsed margin when recovery is hidden.
  const resize=()=>bridge?.resize(document.body.getBoundingClientRect().height);
  new ResizeObserver(resize).observe(document.querySelector('main'));
  resize();
}

if (giftTrial || formal && bridge) {
  const { mount } = await import('./gift-ui.js?v=1.7.100');
  const store=giftTrial?giftStorage:{load:()=>bridge.gift('load'),heartbeat:v=>bridge.gift(v?'heartbeat':'release'),inbox:()=>bridge.gift('inbox'),snapshot:()=>bridge.gift('snapshot'),pending:()=>bridge.gift('pending'),openGifts:ids=>bridge.gift('open',ids),acknowledge:id=>bridge.gift('ack',id),claimCelebration:()=>bridge.gift('celebrate'),readOfflineNotice:()=>bridge.gift('notice')};
  mount({ store, refresh: refreshCare, residents, busy: () => saving || refreshing || purchaseBusy || activePointer !== null });
}
