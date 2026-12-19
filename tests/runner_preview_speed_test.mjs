import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {test} from 'node:test';
import {
  CHARACTER_X, CHARACTERS, createPreviewRunnerState, createRunnerState, getStage,
  startJump, updateRunner, snapshotRunner, restoreRunner, resumeRunner, fallingRockPosition,
} from '../runner/game.js';
import {PREVIEW_STAGES} from '../runner/preview-stages.js';

const {seconds, routes, windows} = JSON.parse(readFileSync(
  new URL('./fixtures/runner229-preview-inputs.json', import.meta.url)));
const characters = [...CHARACTERS.map(c => c.characterId), 'secret_yuniko'];
const sourceFor = id => PREVIEW_STAGES.find(stage => stage.stageId === id);
const fresh = (id, character) => createPreviewRunnerState(id, sourceFor(id).stageVersion, character);

function replay(id, character, hz, frames, compareOriginal = false, version = 1) {
  const source = getStage(id, version);
  const state = createRunnerState(source, character);
  const comparison = version === 2 ? fresh(id, character) : createRunnerState(state);
  const original = compareOriginal ? createRunnerState({...source}, character) : null;
  const states = original ? [state, comparison, original] : [state, comparison];
  assert.deepEqual(state, comparison);
  const landings = [], takeoffs = [];
  for (const run of states) run.mode = 'running';
  let next = 0;
  for (let frame = 0; state.mode === 'running'; frame++) {
    assert.ok(frame < Math.ceil(state.goalDistance / state.speed * hz) + 2);
    const jumping = frames[next] === frame;
    if (jumping) takeoffs.push(state.supportId);
    const {supportId, landingUntil} = state;
    for (const run of states) {
      if (jumping) assert.ok(startJump(run), `illegal jump at frame ${frame}`);
      updateRunner(run, 1 / hz);
    }
    if (jumping) next++;
    assert.deepEqual(state, comparison);
    if (original) assert.deepEqual(state, original);
    if (state.supportId !== null &&
        (supportId !== state.supportId || landingUntil !== state.landingUntil)) {
      landings.push(state.supportId);
    }
  }
  assert.equal(next, frames.length);
  assert.equal(state.reason, 'clear');
  assert.equal(state.distance, state.goalDistance);
  return {state, landings, takeoffs};
}

const goldfish60 = routes.find(r => r.id === 'S07' && r.character === 'goldfish' && r.hz === 60);
for (const route of [...routes, {...goldfish60, hz: 120, frames: goldfish60.frames.map(f => f * 2)}]) {
  const {id, character, hz, frames} = route;
  test(`${id} ${character} ${hz}Hz`, t => {
    const {state} = replay(id, character, hz, frames);
    const score = id === 'S07' && character === 'salamander' ? 90 : 100;
    const lives = score === 90 || (id === 'S08' && character === 'goldfish') ? 2 : 1;
    assert.deepEqual([state.score, state.lives], [score, lives]);
    t.diagnostic(`${state.score}点 / 残機${state.lives}`);
  });
}

for (const [id, times] of Object.entries(seconds)) {
  for (const character of ['shiba', 'secret_yuniko']) {
    for (const hz of [30, 60, 120]) test(`${id} ${character} ${hz}Hz 従来と等価`, t => {
      const frames = times.map(time => Math.ceil(time * hz - 1e-9));
      assert.equal(frames.length, id === 'S07' ? 30 : 34);
      const {state, landings, takeoffs} = replay(id, character, hz, frames, true);
      assert.equal(state.score, 100);
      assert.equal(state.lives, character === 'shiba' ? 2 : 3);
      assert.equal(new Set(landings.filter(id => id !== 'ground')).size, 18);
      assert.equal(state.lifts.filter(lift => landings.includes(lift.id)).length, id === 'S07' ? 7 : 8);
      if (id === 'S08') for (const chain of ['1,2,5', '24,25,26']) {
        assert.ok(`,${landings.join(',')},`.includes(`,${chain},`));
        assert.ok(`,${takeoffs.join(',')},`.includes(`,${chain},`));
      }
      t.diagnostic(`${state.score}点 / 残機${state.lives}`);
    });
  }
}

for (const {id, character, frames, index, start, end, pre, post} of windows) {
  test(`${id} ${character} 入力猶予 ${end - start}フレーム`, () => {
    for (let offset = start; offset <= end; offset++) {
      const shifted = frames.slice();
      shifted[index - 1] += pre;
      shifted[index] += offset;
      shifted[index + 1] += post;
      replay(id, character, 60, shifted);
    }
  });
}

test('補正値・元定義・別版・リトライ・切替・警告時間', t => {
  const unchanged = structuredClone(PREVIEW_STAGES);
  let shortest = Infinity;
  for (const id of Object.keys(seconds)) {
    const source = getStage(id, 1);
    assert.throws(() => createPreviewRunnerState(id, 99, 'goldfish'), RangeError);
    assert.equal(getStage(id, 99), undefined);
    assert.equal(getStage('S09', 1), undefined);
    assert.throws(() => createPreviewRunnerState('S09', 1), RangeError);
    for (const character of characters) {
      const state = createRunnerState(source, character);
      const raw = createRunnerState({...source}, character);
      const ratio = state.speed / 200;
      const birdRatio = id === 'S07' && character === 'goldfish' ? 1 : ratio;
      assert.deepEqual(state, {
        ...raw,
        lifts: raw.lifts.map(lift => ({...lift, startTime: lift.startTime / ratio, speed: lift.speed * ratio})),
        birds: raw.birds.map(bird => Object.fromEntries(Object.entries(bird).map(([key, value]) =>
          [key, key === 'speed' ? value * birdRatio : key === 'period' ? value / birdRatio : value]))),
        spikes: raw.spikes.map(spike => ({...spike, period: spike.period / ratio})),
        fallingRocks: raw.fallingRocks.map(rock => ({...rock, warningTime: rock.warningTime / ratio,
          fallStartTime: rock.fallStartTime / ratio, fallDuration: rock.fallDuration / ratio})),
      });
      assert.deepEqual(createRunnerState({...source, stageVersion: 2}, character),
        {...raw, stageVersion: 2});
      let retry = state;
      for (let n = 0; n < 3; n++) {
        retry.mode = 'running';
        updateRunner(retry, 1 / 60);
        retry = createRunnerState(retry);
        assert.deepEqual(retry, createRunnerState(source, character));
      }
      for (const next of characters) assert.deepEqual(createRunnerState(retry, next), createRunnerState(source, next));
      for (const rock of state.fallingRocks) {
        const center = CHARACTER_X + rock.x;
        const edge = Math.max(33.5, rock.radius + 1.5);
        const enter = (center + edge - 960) / state.speed;
        const exit = (center - edge) / state.speed;
        shortest = Math.min(shortest,
          Math.min(exit, rock.fallStartTime) - Math.max(0, enter, rock.warningTime));
      }
    }
  }
  for (const source of PREVIEW_STAGES.slice(0, 6)) for (const character of characters) {
    assert.deepEqual(fresh(source.stageId, character), createRunnerState(source, character));
  }
  assert.ok(shortest >= 1.2);
  t.diagnostic(`警告の画面内最短 ${shortest.toFixed(3)}秒`);
  assert.deepEqual(PREVIEW_STAGES, unchanged);
});

test('正式snapshotからリフト・崩れる足場・岩警告・空中・シールドを復元', () => {
  const seen = new Set();
  for (const {id, character, frames, hz} of routes) {
    if (hz !== 60) continue;
    const state = createRunnerState(getStage(id, 1), character);
    state.mode = 'running';
    const dt = 1 / hz;
    const inputs = new Set(frames);
    for (let frame = 0; state.mode === 'running'; frame++) {
      if (inputs.has(frame)) startJump(state);
      const samples = [];
      const lift = state.lifts.find(l => l.id === state.supportId);
      if (lift) {
        samples.push('lift');
        const leg = (lift.maxHeight - lift.minHeight) / lift.speed;
        const phase = (state.elapsed - lift.startTime) / leg;
        if (lift.mode === 'cycle' && phase >= 0) {
          const turn = Math.round(phase);
          if (turn > 0 && Math.abs(phase - turn) <= dt / leg) {
            samples.push(phase < turn ? 'before turn' : 'after turn');
          }
        }
      }
      if (state.crumbling.some(c => c.id === state.supportId)) samples.push('crumbling');
      if (state.airAction === 'jump') samples.push('jump');
      if (state.invincibleRemaining > 0) samples.push('shield');
      if (state.fallingRocks.some(rock =>
        fallingRockPosition(state, rock).phase === 'warning' &&
        state.elapsed + dt >= rock.fallStartTime)) samples.push('falling transition');

      const restored = samples.length && restoreRunner({
        stageId: id, stageVersion: 1, characterId: character,
        score: state.score, snapshot: snapshotRunner(state),
      });
      if (restored) {
        assert.equal(restored.mode, 'paused');
        assert.deepEqual(restored, {...state, mode: 'paused', collisionType: null});
        assert.ok(resumeRunner(restored));
        updateRunner(restored, dt);
        for (const sample of samples) seen.add(sample);
        seen.add(character);
      }

      const crumbling = state.crumbling.find(c => c.id === state.supportId);
      updateRunner(state, dt);
      if (restored) assert.deepEqual(snapshotRunner(restored), snapshotRunner(state));
      if (crumbling && !state.objects.some(object => object.id === crumbling.id)) {
        const collapsed = restoreRunner({stageId: id, stageVersion: 1, characterId: character,
          score: state.score, snapshot: snapshotRunner(state)});
        assert.ok(resumeRunner(collapsed));
        assert.deepEqual(snapshotRunner(collapsed), snapshotRunner(state));
        updateRunner(collapsed, dt);
        const next = structuredClone(state);
        updateRunner(next, dt);
        assert.deepEqual(snapshotRunner(collapsed), snapshotRunner(next));
        seen.add('collapsed');
      }
    }
  }
  for (const sample of ['lift', 'before turn', 'after turn', 'crumbling', 'collapsed',
    'jump', 'shield', 'falling transition', 'sloth', 'salamander', 'goldfish']) {
    assert.ok(seen.has(sample), sample);
  }
});

for (const [id, times] of Object.entries(seconds)) {
  test(`${id} 版2 しば犬 60Hz`, () => {
    const frames = times.map(time => Math.ceil(time * 60 - 1e-9));
    const {state, landings, takeoffs} = replay(id, 'shiba', 60, frames, true, 2);
    const previous = replay(id, 'shiba', 60, frames);
    assert.deepEqual(state, {...previous.state, stageVersion: 2});
    assert.deepEqual([landings, takeoffs], [previous.landings, previous.takeoffs]);
    assert.deepEqual([state.reason, state.score, state.lives], ['clear', 100, 2]);
  });
}

test('版2の補正・保存復元・警告の全体視認時間', t => {
  let shortest = Infinity;
  for (const id of Object.keys(seconds)) {
    const source = getStage(id, 2);
    assert.equal(sourceFor(id), source);
    assert.deepEqual(source, {...getStage(id, 1), stageVersion: 2});
    const original = structuredClone(source);
    for (const character of characters) {
      const state = fresh(id, character);
      const ratio = state.speed / 200;
      assert.deepEqual(state.birds, source.birds);
      assert.deepEqual(state.spikes, source.spikes);
      assert.deepEqual(state.crumbling, source.crumbling);
      assert.deepEqual(state.lifts, source.lifts.map(lift => ({
        ...lift, startTime: lift.startTime / ratio, speed: lift.speed * ratio,
      })));
      if (ratio === 1) assert.deepEqual(state, {...createRunnerState(getStage(id, 1), character), stageVersion: 2});
      for (const [index, rock] of state.fallingRocks.entries()) {
        const raw = source.fallingRocks[index];
        assert.deepEqual(rock, {...raw, fallStartTime: raw.fallStartTime / ratio,
          warningTime: ratio === 1 ? raw.warningTime :
            Math.max(0, raw.fallStartTime / ratio - (raw.fallStartTime - raw.warningTime))});
        assert.ok(Math.abs(rock.fallStartTime * state.speed - raw.fallStartTime * 200) < 1e-8);
        const center = CHARACTER_X + rock.x;
        const edge = Math.max(33.5, rock.radius + 1.5);
        shortest = Math.min(shortest,
          Math.min((center - edge) / state.speed, rock.fallStartTime) -
          Math.max(0, (center + edge - 960) / state.speed, rock.warningTime));
      }

      if (id !== 'S08' || character !== 'shiba') continue;
      state.mode = 'running';
      const dt = 1 / 60;
      const first = state.fallingRocks[0];
      while (state.mode === 'running' && state.elapsed + dt < first.fallStartTime) updateRunner(state, dt);
      assert.equal(fallingRockPosition(state, first).phase, 'warning');
      const play = {stageId: id, stageVersion: 2, characterId: character,
        score: state.score, snapshot: snapshotRunner(state)};
      assert.throws(() => restoreRunner({...play, stageVersion: 99}));
      const restored = restoreRunner(play);
      assert.deepEqual(restored, {...state, mode: 'paused', collisionType: null});
      assert.ok(resumeRunner(restored));
      updateRunner(state, dt);
      updateRunner(restored, dt);
      assert.deepEqual(restored, state);
      if (fallingRockPosition(restored, first).phase === 'warning') {
        updateRunner(state, dt);
        updateRunner(restored, dt);
        assert.deepEqual(restored, state);
      }
      assert.equal(fallingRockPosition(restored, first).phase, 'falling');
      assert.deepEqual(createRunnerState(createRunnerState(restored)), fresh(id, character));
    }
    assert.deepEqual(source, original);
  }
  assert.ok(shortest >= 1.2);
  t.diagnostic(`版2の警告の画面内最短 ${shortest.toFixed(3)}秒`);
});
