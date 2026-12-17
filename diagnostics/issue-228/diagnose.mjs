import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as model from '../../runner/game.js';
import {PREVIEW_STAGES} from '../../runner/preview-stages.js';

const inputs = JSON.parse(readFileSync(new URL('./inputs.json', import.meta.url)));
const modes = ['current', 'A2', 'B1', 'C1', 'C2', 'C3'];

function stageFor(id, character, mode) {
  assert.ok(modes.includes(mode));
  assert.ok(['S07', 'S08'].includes(id));
  const stage = structuredClone(PREVIEW_STAGES.find(stage => stage.stageId === id));
  const r = model.getCharacter(character).speed / 200;
  if (mode === 'current') return stage;
  for (const lift of stage.lifts) {
    lift.startTime /= r;
    lift.speed *= r;
  }
  if (mode === 'A2') return stage;
  for (const bird of stage.birds) {
    if (!['C1', 'C2'].includes(mode) && bird.speed !== undefined) bird.speed *= r;
    if (!['C1', 'C3'].includes(mode) && bird.period !== undefined) bird.period /= r;
  }
  for (const spike of stage.spikes) spike.period /= r;
  for (const rock of stage.fallingRocks) {
    rock.warningTime /= r;
    rock.fallStartTime /= r;
    rock.fallDuration /= r;
  }
  return stage;
}

function initial(stage, character) {
  const state = model.createRunnerState(stage, character);
  state.mode = 'running'; // Same ready-to-running transition as the UI start button.
  return state;
}

function outcome(s) {
  return {reason: s.reason, score: s.score, lives: s.lives, distance: s.distance,
    collision: s.collisionType ?? s.collision ?? null};
}

function hazards(s) {
  const groups = [
    ['bird', s.birds, model.touchesBird, model.birdCenter],
    ['spike', s.spikes, model.touchesSpike, model.spikeCenter],
    ['fallingRock', s.fallingRocks, model.touchesFallingRock, model.fallingRockPosition],
  ];
  return groups.flatMap(([type, objects, touches, position]) => objects
    .filter(object => touches(s, object))
    .map(object => ({type, worldX: object.x, ...position(s, object)})));
}

function replay(stage, character, hz, frames) {
  const s = initial(stage, character);
  const hits = [], landings = [], takeoffs = [], collapses = [];
  const contactWindows = [];
  const lastContact = new Map();
  const focus = [];
  const tracked = s.stageId === 'S07' && character === 'goldfish' ? [
    ...s.birds.filter(bird => [8240, 9920].includes(bird.x))
      .map(bird => ({object: bird, position: model.birdCenter, radius: model.BIRD_RADIUS})),
    ...s.spikes.filter(spike => spike.x === 6350)
      .map(spike => ({object: spike, position: model.spikeCenter, radius: model.SPIKE_RADIUS})),
  ] : [];
  let missed = 0, i = 0;
  for (let f = 0; s.mode === 'running'; f++) {
    if (frames[i] === f) {
      takeoffs.push(s.supportId);
      if (!model.startJump(s)) missed++;
      i++;
    }
    const support = s.supportId, landing = s.landingUntil;
    const activeCrumble = s.crumbling.filter(c => s.objects.some(o => o.id === c.id && o.x > 0));
    // At these rates a frame consists of whole 120 Hz engine steps (except the final goal step).
    for (let step = 0; step < 120 / hz && s.mode === 'running'; step++) {
      const lives = s.lives;
      model.updateRunner(s, 1 / 120);
      const contacts = hazards(s);
      if (s.distance >= 4900 && s.distance <= 6600 && tracked.length) {
        const player = model.characterCenter(s);
        for (const [index, target] of tracked.entries()) {
          const position = target.position(s, target.object);
          const gap = Math.hypot(player.x - position.x, player.y - position.y) -
            model.COLLISION.characterRadius - target.radius;
          if (!focus[index] || gap < focus[index].gap) focus[index] = {
            worldX: target.object.x, distance: s.distance, gap, playerY: player.y,
            centerX: position.x, centerY: position.y, support: s.supportId, lives: s.lives,
          };
        }
      }
      for (const c of contacts) {
        const key = c.type + ':' + c.worldX;
        const last = lastContact.get(key);
        if (last && s.elapsed - last.end <= 1 / 120 + 1e-9) {
          last.end = s.elapsed;
          last.endDistance = s.distance;
        } else {
          const window = {type: c.type, worldX: c.worldX,
            start: s.elapsed, end: s.elapsed, startDistance: s.distance, endDistance: s.distance};
          lastContact.set(key, window);
          contactWindows.push(window);
        }
      }
      if (s.lives < lives) hits.push({f, lives: s.lives, distance: s.distance, support: s.supportId,
        feetY: s.feetY, contacts, collision: s.collisionType});
    }
    if (s.supportId !== null && (support !== s.supportId || landing !== s.landingUntil)) {
      landings.push({f, id: s.supportId, distance: s.distance, height: model.GROUND_Y - s.feetY});
    }
    for (const c of activeCrumble) if (!s.objects.some(o => o.id === c.id)) {
      collapses.push({f, id: c.id, distance: s.distance});
    }
  }
  return {...outcome(s), missed: missed + frames.length - i, hits, landings, takeoffs, collapses, contactWindows, focus};
}

function physicsKey(s, crumbleIds) {
  return [s.feetY, s.velocityY, s.supportId, s.airJumpsRemaining, s.lives,
    s.invincibleRemaining, crumbleIds.has(s.supportId) ? s.landingUntil : 0,
    s.objects.filter(o => crumbleIds.has(o.id)).map(o => o.id).join('/')].join(',');
}

function copyState(s) {
  return {...s, objects: s.objects.map(o => ({...o})), collectedStarIds: [...s.collectedStarIds]};
}

function windowSearch(stage, character, frames, target, neighborOffsets) {
  const index = frames.indexOf(target);
  assert.ok(index >= 0, 'Target must be an existing input frame');
  const before = index > 0 ? neighborOffsets : [0];
  const after = index < frames.length - 1 ? neighborOffsets : [0];
  const startFrame = Math.max(0, Math.min(target - 18, (frames[index - 1] ?? target) + Math.min(...before)));
  const crumbleIds = new Set(stage.crumbling.map(p => p.id));
  const baseline = initial(stage, character);
  const keys = [], inputIndices = [];
  let checkpoint, firstInput, i = 0;
  for (let f = 0; baseline.mode === 'running'; f++) {
    if (f === startFrame) {
      checkpoint = copyState(baseline);
      firstInput = i;
    }
    if (f >= startFrame) {
      keys[f] = physicsKey(baseline, crumbleIds);
      inputIndices[f] = i;
    }
    if (f === frames[i]) {
      assert.ok(model.startJump(baseline));
      i++;
    }
    model.updateRunner(baseline, 1 / 60);
  }
  assert.equal(baseline.reason, 'clear');
  assert.equal(i, frames.length);

  let attempts = 0;
  const good = shifted => {
    attempts++;
    if (shifted.some((f, j) => f < 0 || (j && f <= shifted[j - 1]))) return false;
    const lastChanged = Math.max(...shifted.map((f, j) => f === frames[j] ? -1 : Math.max(f, frames[j])));
    const s = copyState(checkpoint);
    let i = firstInput;
    for (let f = startFrame; s.mode === 'running'; f++) {
      if (f > lastChanged && i === inputIndices[f] && physicsKey(s, crumbleIds) === keys[f]) return true;
      if (f === shifted[i]) {
        if (!model.startJump(s)) return false;
        i++;
      }
      model.updateRunner(s, 1 / 60);
    }
    return s.reason === 'clear' && i === shifted.length;
  };

  function longest(options) {
    let best = null, start = null;
    for (let offset = -18; offset <= 18; offset++) {
      if (options.has(offset)) {
        start ??= offset;
        if (!best || offset - start > best.end - best.start ||
            (offset - start === best.end - best.start && start <= 0 && offset >= 0)) {
          best = {start, end: offset};
        }
      } else start = null;
    }
    return best;
  }

  const union = new Map();
  let original, bestFixed;
  for (const pre of before) for (const post of after) {
    const successes = new Map();
    for (let offset = -18; offset <= 18; offset++) {
      const shifted = frames.slice();
      if (index > 0) shifted[index - 1] += pre;
      shifted[index] += offset;
      if (index < frames.length - 1) shifted[index + 1] += post;
      if (!good(shifted)) continue;
      successes.set(offset, {pre, post});
      if (!union.has(offset)) union.set(offset, {pre, post});
    }
    const interval = longest(successes);
    if (pre === 0 && post === 0) {
      assert.ok(successes.has(0));
      let start = 0, end = 0;
      while (successes.has(start - 1)) start--;
      while (successes.has(end + 1)) end++;
      original = {start, end};
    }
    if (interval && (!bestFixed || interval.end - interval.start > bestFixed.end - bestFixed.start)) {
      bestFixed = {...interval, pre, post};
    }
  }
  const joint = longest(union);
  const witnesses = [];
  for (let offset = joint.start; offset <= joint.end; offset++) witnesses.push({offset, ...union.get(offset)});
  return {target, attempts, index, original, bestFixed, joint, witnesses};
}

function search(stage, character, hz, excludedJumpFrames = [], minimumLives = 1) {
  const start = initial(stage, character);
  const crumbleIds = new Set(stage.crumbling.map(p => p.id));
  let layer = [{s: start, path: null}];
  let best = layer[0], expanded = 0, peak = 1;
  const terminals = new Map();
  const result = entry => {
    const frames = [];
    for (let p = entry.path; p; p = p.previous) frames.push(p.frame);
    frames.reverse();
    return {...outcome(entry.s), hz, expanded, peak, frames,
      lastTerminalByType: Object.fromEntries(terminals),
      replay: replay(stage, character, hz, frames)};
  };
  for (let f = 0; layer.length; f++) {
    const next = new Map();
    for (const entry of layer) {
      for (const jump of [false, true]) {
        if (jump && (excludedJumpFrames.some(([start, end]) => f >= start && f <= end) ||
          (entry.s.supportId === null && !entry.s.airJumpsRemaining))) continue;
        // Copy only the arrays and objects that the engine mutates.
        const s = copyState(entry.s);
        if (jump) assert.ok(model.startJump(s));
        model.updateRunner(s, 1 / hz);
        expanded++;
        const candidate = {s, path: jump ? {frame: f, previous: entry.path} : entry.path};
        if (s.reason === 'clear' && s.lives < minimumLives) continue;
        if (s.distance > best.s.distance ||
            (s.distance === best.s.distance && s.score > best.s.score)) best = candidate;
        if (s.reason === 'clear') return result(candidate);
        if (s.mode === 'running' && s.lives < minimumLives) continue;
        if (s.mode !== 'running') {
          const type = s.collisionType;
          if (s.distance > (terminals.get(type)?.distance ?? -1)) {
            terminals.set(type, {...outcome(s), contacts: hazards(s)});
          }
          continue;
        }
        // Same frame implies identical distance, clocks, spawn and non-crumbling geometry.
        // Score, stars and animation-only fields do not affect reachability.
        const key = physicsKey(s, crumbleIds);
        const prior = next.get(key);
        if (!prior || s.score > prior.s.score) next.set(key, candidate);
      }
    }
    layer = [...next.values()];
    peak = Math.max(peak, layer.length);
    if (f % (hz * 10) === 0) console.error(f, layer.length, best.s.distance);
  }
  return result(best);
}

const [command, id, character, mode, rate = '60'] = process.argv.slice(2);
const hz = Number(rate);
if (command === 'search') {
  const excluded = process.argv[7] ? process.argv[7].split(';').map(range => range.split(',').map(Number)) : [];
  const row = search(stageFor(id, character, mode), character, hz, excluded, Number(process.argv[8] ?? 1));
  assert.deepEqual(outcome(row.replay), outcome(row));
  assert.equal(row.replay.missed, 0);
  console.log(JSON.stringify(row, null, 2));
} else if (command === 'known') {
  const rows = [];
  for (const [id, seconds] of Object.entries(inputs.seconds)) {
    for (const character of ['shiba', 'secret_yuniko']) for (const hz of [30, 60, 120]) {
      const frames = seconds.map(t => Math.ceil(t * hz - 1e-9));
      const states = modes.map(mode => initial(stageFor(id, character, mode), character));
      for (let f = 0; states[0].mode === 'running'; f++) {
        for (const s of states) {
          if (frames.includes(f)) assert.ok(model.startJump(s));
          model.updateRunner(s, 1 / hz);
        }
        for (const s of states.slice(1)) assert.deepEqual(s, states[0]);
      }
      const row = replay(stageFor(id, character, 'B1'), character, hz, frames);
      assert.deepEqual([row.reason, row.score, row.lives, row.hits.length, row.missed],
        ['clear', 100, states[0].initialLives, 0, 0]);
      const supports = row.landings.map(l => l.id);
      const lifts = states[0].lifts.filter(l => supports.includes(l.id)).length;
      assert.equal(new Set(supports.filter(s => s !== 'ground')).size, 18);
      assert.equal(lifts, id === 'S07' ? 7 : 8);
      if (id === 'S08') for (const chain of ['1,2,5', '24,25,26']) {
        assert.ok(`,${supports.join(',')},`.includes(`,${chain},`));
        assert.ok(`,${row.takeoffs.join(',')},`.includes(`,${chain},`));
      }
      rows.push({id, character, hz, ...row});
    }
  }
  console.log(JSON.stringify(rows, null, 2));
} else if (command === 'replay') {
  const saved = process.argv[7] ? JSON.parse(readFileSync(process.argv[7])) : null;
  const row = Array.isArray(saved)
    ? saved.find(row => row.id === id && row.character === character &&
        row.mode === (process.argv[9] ?? mode) && row.hz === Number(process.argv[8] ?? 60) &&
        (row.variant ?? 'base') === (process.argv[10] ?? 'base'))
    : saved;
  if (saved) assert.ok(row, 'Saved route was not found');
  const frames = row ? row.frames.map(f => Math.ceil(f * hz / (row.hz ?? hz)))
    : inputs.a2[id][character].map(f => Math.ceil(f * hz / 60));
  console.log(JSON.stringify(replay(stageFor(id, character, mode), character, hz, frames), null, 2));
} else if (command === 'window') {
  const saved = JSON.parse(readFileSync(process.argv[7]));
  const row = Array.isArray(saved) ? saved.find(row => row.id === id &&
    row.character === character && row.mode === mode && row.hz === 60 &&
    (row.variant ?? 'base') === (process.argv[10] ?? 'base')) : saved;
  assert.equal(hz, 60);
  const offsets = process.argv[9]?.split(',').map(Number) ?? [0, -3, 3, -6, 6, -9, 9];
  console.log(JSON.stringify(windowSearch(stageFor(id, character, mode), character,
    row.frames, Number(process.argv[8]), offsets), null, 2));
} else if (command === 'verify') {
  const rows = JSON.parse(readFileSync(id));
  for (const row of rows) {
    const stage = stageFor(row.id, row.character, row.mode);
    const result = replay(stage, row.character, row.hz, row.frames);
    assert.equal(result.missed, 0);
    if (row.outcome) assert.deepEqual(outcome(result), row.outcome);
    else assert.equal(result.reason, 'clear');
    if (row.window) {
      const {index, bestFixed, witnesses} = row.window;
      const variants = [...witnesses];
      for (let offset = bestFixed.start; offset <= bestFixed.end; offset++) {
        variants.push({offset, pre: bestFixed.pre, post: bestFixed.post});
      }
      for (const {offset, pre, post} of variants) {
        const frames = row.frames.slice();
        if (index > 0) frames[index - 1] += pre;
        frames[index] += offset;
        if (index < frames.length - 1) frames[index + 1] += post;
        const shifted = replay(stage, row.character, row.hz, frames);
        assert.equal(shifted.missed, 0);
        assert.equal(shifted.reason, 'clear');
      }
    }
    console.log(row.mode, row.id, row.character, row.hz, row.variant ?? 'base',
      result.reason, result.score, result.lives, result.distance);
  }
} else if (command === 'margin') {
  const saved = JSON.parse(readFileSync(process.argv[7]));
  const {frames} = Array.isArray(saved)
    ? saved.find(row => row.id === id && row.character === character && row.mode === mode && row.hz === hz)
    : saved;
  const stage = stageFor(id, character, mode);
  const rows = frames.map((frame, i) => {
    const good = delta => {
      const shifted = frames.slice();
      shifted[i] += delta;
      if (shifted.some((f, j) => f < 0 || (j && f <= shifted[j - 1]))) return false;
      const state = initial(stage, character);
      let f = 0, i = 0;
      while (state.mode === 'running') {
        if (shifted[i] === f++) {
          if (!model.startJump(state)) return false;
          i++;
        }
        model.updateRunner(state, 1 / hz);
      }
      return state.reason === 'clear' && i === shifted.length;
    };
    assert.ok(good(0));
    let early = 0, late = 0;
    while (early > -36 && good(early - 1)) early--;
    while (late < 36 && good(late + 1)) late++;
    return {frame, distance: frame * model.getCharacter(character).speed / hz, early, late};
  });
  console.log(JSON.stringify(rows, null, 2));
} else if (command === 'warnings') {
  const rows = [];
  for (const mode of ['B1', 'C1', 'C2', 'C3']) for (const id of ['S07', 'S08']) {
    for (const character of [...model.CHARACTERS.map(c => c.characterId), 'secret_yuniko']) {
      const stage = stageFor(id, character, mode);
      const speed = model.getCharacter(character).speed;
      for (const rock of stage.fallingRocks) {
        const center = model.CHARACTER_X + rock.x;
        // Include the 1.5 px stroke beyond the 32 px warning ring.
        const edge = Math.max(33.5, rock.radius + 1.5);
        const enter = Math.max(0, (center + edge - 960) / speed);
        const exit = (center - edge) / speed;
        rows.push({mode, id, character, x: rock.x, start: rock.warningTime,
          fall: rock.fallStartTime, nominal: rock.fallStartTime - rock.warningTime,
          fullVisible: Math.max(0, Math.min(exit, rock.fallStartTime) - Math.max(enter, rock.warningTime)),
          firstX: center - speed * rock.warningTime, finalX: center - speed * rock.fallStartTime,
          y: model.GROUND_Y - rock.height});
      }
    }
  }
  const b1 = rows.filter(row => row.mode === 'B1').map(({mode, ...row}) => row);
  for (const mode of ['C1', 'C2', 'C3']) assert.deepEqual(
    rows.filter(row => row.mode === mode).map(({mode, ...row}) => row), b1);
  assert.ok(Math.min(...rows.map(row => row.fullVisible)) >= 1.2);
  console.log(JSON.stringify(rows, null, 2));
}
