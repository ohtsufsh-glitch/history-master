import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import * as model from '../../runner/game.js';
import {PREVIEW_STAGES} from '../../runner/preview-stages.js';

const inputs = JSON.parse(readFileSync(new URL('./inputs.json', import.meta.url)));
const modes = ['current', 'A2', 'B1', 'B2'];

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
    if (bird.speed !== undefined) bird.speed *= r;
    if (bird.period !== undefined) bird.period /= r;
  }
  for (const spike of stage.spikes) spike.period /= r;
  for (const rock of stage.fallingRocks) {
    rock.warningTime /= r;
    rock.fallStartTime /= r;
    rock.fallDuration /= r;
  }
  if (mode === 'B2') for (const platform of stage.crumbling) platform.seconds /= r;
  return stage;
}

function initial(stage, character) {
  const state = model.createRunnerState(stage, character);
  state.mode = 'running'; // Same ready-to-running transition as the UI start button.
  return state;
}

function outcome(s) {
  return {reason: s.reason, score: s.score, lives: s.lives, distance: s.distance,
    collision: s.collisionType};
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
  return {...outcome(s), missed: missed + frames.length - i, hits, landings, takeoffs, collapses, contactWindows};
}

function search(stage, character, hz) {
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
        if (jump && entry.s.supportId === null && !entry.s.airJumpsRemaining) continue;
        // Copy only the arrays and objects that the engine mutates.
        const s = {...entry.s, objects: entry.s.objects.map(o => ({...o})),
          collectedStarIds: [...entry.s.collectedStarIds]};
        if (jump) assert.ok(model.startJump(s));
        model.updateRunner(s, 1 / hz);
        expanded++;
        const candidate = {s, path: jump ? {frame: f, previous: entry.path} : entry.path};
        if (s.distance > best.s.distance ||
            (s.distance === best.s.distance && s.score > best.s.score)) best = candidate;
        if (s.reason === 'clear') return result(candidate);
        if (s.mode !== 'running') {
          const type = s.collisionType;
          if (s.distance > (terminals.get(type)?.distance ?? -1)) {
            terminals.set(type, {...outcome(s), contacts: hazards(s)});
          }
          continue;
        }
        // Same frame implies identical distance, clocks, spawn and non-crumbling geometry.
        // Score, stars and animation-only fields do not affect reachability.
        const key = [s.feetY, s.velocityY, s.supportId, s.airJumpsRemaining, s.lives,
          s.invincibleRemaining, crumbleIds.has(s.supportId) ? s.landingUntil : 0,
          s.objects.filter(o => crumbleIds.has(o.id)).map(o => o.id).join('/')].join(',');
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
  const row = search(stageFor(id, character, mode), character, hz);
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
        row.mode === mode && row.hz === Number(process.argv[8] ?? 60))
    : saved;
  if (saved) assert.ok(row, 'Saved route was not found');
  const frames = row ? row.frames.map(f => Math.ceil(f * hz / (row.hz ?? hz)))
    : inputs.a2[id][character].map(f => Math.ceil(f * hz / 60));
  console.log(JSON.stringify(replay(stageFor(id, character, mode), character, hz, frames), null, 2));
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
  for (const mode of ['current', 'A2', 'B1']) for (const id of ['S07', 'S08']) {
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
  console.log(JSON.stringify(rows, null, 2));
}
