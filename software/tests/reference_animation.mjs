import assert from 'node:assert/strict';
import {copyFile, mkdtemp, rm, writeFile} from 'node:fs/promises';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import test from 'node:test';
import {pathToFileURL} from 'node:url';

// ReferenceView serves these modules under adjacent URL aliases. Recreate that
// layout outside the checkout so Node imports the same sources with ESM semantics.
const scratch = await mkdtemp(join(tmpdir(), 'pocket-reference-animation-'));
const sourceFiles = new URL('../pocket_pi/three_d_web/', import.meta.url);
let createChoreography;
try {
  await Promise.all([
    writeFile(join(scratch, 'package.json'), '{"type":"module"}'),
    copyFile(new URL('reference_runtime.js', sourceFiles), join(scratch, 'pocket-pi-reference-runtime.js')),
    copyFile(new URL('reference_bridge.js', sourceFiles), join(scratch, 'pocket-pi-bridge.js')),
  ]);
  ({createChoreography} = await import(pathToFileURL(join(scratch, 'pocket-pi-reference-runtime.js'))));
} finally {
  await rm(scratch, {recursive: true, force: true});
}

const state = (mood, extra = {}) => ({mood, animation:true, presentation:'companion', ...extra});
const source = () => ({yaw:.1, squash:1, height:0, tilt:0, mouth:0, cut:2.4, hops:0,
  eyes:[1,1], handL:[-.69,.55], handR:[.69,.55], light:[-.3,.4,.87]});
const make = (character='chiikawa',seed=55) => createChoreography(character,source,seed);

test('idle → think → reply → idle, touch → idle, sleep → wake inherit last painted pose', () => {
  for (const character of ['chiikawa','hachiware','usagi']) {
    const player = make(character);
    let now = 0;
    for (const mood of ['idle','think','reply','idle','touch','idle','surprise','listen','sleep','idle']) {
      const before = player.sample(now);
      player.update(state(mood),now);
      const entry = player.sample(now);
      assert.deepEqual(entry.pose,before.pose);
      assert.equal(entry.mode, before.mode === 'sleep' ? 'wake' : mood);
      now += .37;
      const during = player.sample(now);
      assert.notDeepEqual(during.pose,entry.pose);
      if (mood === 'reply' || mood === 'surprise') assert.ok(during.pose.mouth > .07);
      now += 1;
    }
    assert.equal(player.sample(now+1).mode,'idle');
  }
});

test('hand contact plays the authored emotion and returns to the current display setting', () => {
  for (const character of ['chiikawa','hachiware','usagi']) {
    for (const settings of [{animation:false}, {presentation:'demo'}, {animation:true}]) {
      const player = make(character);
      for (const [i,mood] of ['affectionate','surprised'].entries()) {
        const at = i*3;
        player.update(state(mood,{...settings,handEmotionId:i+1}),at);
        const first = player.sample(at);
        const later = player.sample(at+.45);
        assert.equal(later.mode,mood);
        assert.notDeepEqual(later.pose,first.pose);
        player.update(state('idle',settings),at+2.5);
        assert.equal(player.sample(at+2.6).mode, settings.animation === false ? 'still' : settings.presentation || 'idle');
      }
    }
  }
});

test('identical polls and viewport/epoch changes preserve the trajectory', () => {
  const a = make(), b = make();
  for (let i=0; i<500; i++) {
    const t = i/12;
    const mood = i < 390 ? 'idle' : i < 420 ? 'think' : 'talk';
    a.update(state(mood,{inputEpoch:i,width:i%2 ? 320 : 640}),t);
    if ([0,390,420].includes(i)) b.update(state(mood),t);
    assert.deepEqual(a.sample(t),b.sample(t));
  }
});

test('seeded choice occurs at gesture boundaries and excludes the two recent gestures', () => {
  function history(seed) {
    const player = make('usagi',seed), moves = [];
    for (let i=0; i<1800; i++) {
      const {gesture,frame} = player.sample(i/12);
      assert.equal(frame,72);
      if (gesture && moves.at(-1) !== gesture) {
        assert.ok(!moves.slice(-2).includes(gesture));
        moves.push(gesture);
      }
    }
    return moves;
  }
  const moves = history(808);
  assert.deepEqual(moves,history(808));
  assert.notDeepEqual(moves,history(809));
  assert.equal(new Set(moves).size,4);
  assert.ok(moves.length > 15 && moves.length < 60);
});

test('favorites play exact source ranges once, cancel and busy moods consume stale ids', () => {
  const player = make();
  let t = 0;
  for (const [action,first,last] of [['blink',84,105],['turn',132,216],['hop',224,249]]) {
    const event = state('idle',{action,actionId:t});
    player.update(event,t);
    for (let i=0; i<=last-first; i++) {
      const at = t+(i+.001)/30;
      player.update(event,at);
      assert.equal(player.sample(at).frame,first+i);
    }
    t += (last-first+2)/30;
    assert.equal(player.sample(t).mode,'idle');
    player.update(event,t+.1);
    assert.equal(player.sample(t+.1).frame,72);
    t += 1;
  }
  const event = state('idle',{action:'hop',actionId:42});
  player.update(event,t);
  assert.equal(player.sample(t+.2).mode,'favorite');
  player.update({...event,mood:'think'},t+.2);
  assert.equal(player.sample(t+.2).mode,'think');
  player.update(event,t+.4);
  assert.equal(player.sample(t+.5).mode,'idle');
  player.update({...event,actionId:43},t+.6);
  player.update(state('idle'),t+.7);
  assert.equal(player.sample(t+.75).mode,'idle');
});

test('sleep breathes with closed eyes, talk uses character-specific timing, disabled holds original', () => {
  const faces = [];
  for (const character of ['chiikawa','hachiware','usagi']) {
    const player = make(character);
    player.update(state('sleep'),0);
    const asleep = player.sample(2).pose;
    assert.deepEqual(asleep.eyes,[.22,.22]);
    assert.notEqual(asleep.squash,player.sample(2.5).pose.squash);
    player.update(state('talk'),3);
    const speaking = player.sample(4.12).pose;
    faces.push([speaking.mouth,speaking.handL,speaking.handR]);
    assert.deepEqual(speaking.eyes,[1,1]);
    player.update(state('talk',{animation:false}),5);
    assert.deepEqual(player.sample(6),{frame:72,pose:null,mode:'still',hz:0});
    player.update(state('idle',{presentation:'demo'}),7);
    assert.equal(player.sample(7+10).frame,300);
  }
  assert.equal(new Set(faces.map(JSON.stringify)).size,3);
});

test('listening and thinking hold opposite silhouettes and raise opposite paws', () => {
  for (const character of ['chiikawa','hachiware','usagi']) {
    const poses = {};
    for (const mood of ['listen','think']) {
      const track = make(character);
      track.update(state(mood),0);
      poses[mood] = [.66,.81,.96].map(t => track.sample(t).pose);
    }
    for (let n=0; n<3; n++) {
      const listen = poses.listen[n], think = poses.think[n];
      assert.ok(Math.abs(listen.yaw-think.yaw) > .90);
      assert.ok(Math.abs(listen.tilt-think.tilt) > .32);
      assert.ok(listen.handR[1]-listen.handL[1] > .22);
      assert.ok(think.handL[1]-think.handR[1] > .22);
    }
  }
});

test('a touch and a startle gather, lift, land, and settle with different heights', () => {
  for (const character of ['chiikawa','hachiware','usagi']) {
    const peaks = {};
    for (const mood of ['touch','surprise']) {
      const track = make(character);
      track.update(state(mood),0);
      const poses = Array.from({length:61},(_,n) => track.sample(n/30).pose);
      const peak = Math.max(...poses.map(p => p.height));
      const apex = poses.findIndex(p => p.height === peak);
      assert.ok(poses.slice(0,apex).some(p => p.squash < .90 && p.height < .01));
      assert.ok(poses.slice(apex+1).some(p => p.squash < .92 && p.height < .01));
      assert.ok(poses.filter(p => p.height > peak*.65).length >= 7);
      assert.ok(poses.at(-1).height < .001);
      peaks[mood] = peak;
    }
    assert.ok(peaks.surprise > .25 && peaks.surprise > 1.8*peaks.touch);
  }
});

test('the sleep silhouette uncurls into a sustained two-paw stretch before idle', () => {
  const track = make('usagi');
  track.update(state('sleep'),0);
  assert.ok(track.sample(2).pose.squash < .86);
  track.update(state('idle'),2);
  for (const t of [.65,.85,1.05]) {
    const {mode,pose} = track.sample(2+t);
    assert.equal(mode,'wake');
    assert.ok(pose.squash > 1 && pose.handL[1] > .86 && pose.handR[1] > .86);
  }
  assert.equal(track.sample(4).mode,'idle');
});

test('idle accents hold long enough for sparse draws and return to breathing', () => {
  for (const character of ['chiikawa','hachiware','usagi']) {
    const track = make(character,55), observed = new Set();
    const pace = {chiikawa:.85,hachiware:1,usagi:1.22}[character];
    const duration = {look:1.55,nod:.96,stretch:1.2,blink:.38};
    let last = null, start = 0, held = 0, rested = 0;
    for (let n=0; n<1200; n++) {
      const {gesture,pose} = track.sample(n/12);
      if (gesture !== last) {
        if (last && last !== 'blink') {
          assert.ok(held >= 3 && rested >= 6,character+' '+last);
          observed.add(last);
        }
        last = gesture;
        held = rested = 0;
        start = n;
      }
      if (gesture && (n-start)/12*pace >= duration[gesture]) {
        assert.equal(pose.yaw,source().yaw);
        assert.ok(pose.tilt === 0);
        assert.equal(pose.squash,1+.015*(1-Math.cos(2*Math.PI*(n/12)*pace/3.8))/2);
      }
      if (gesture === 'look' && Math.abs(pose.yaw-.1) > .48) held++;
      if (gesture === 'nod' && pose.squash < .94 && Math.abs(pose.tilt) > .085) held++;
      if (gesture === 'stretch' && pose.handL[1] > .8 && pose.handR[1] > .7) held++;
      if (n-start > 12 && Math.abs(pose.yaw-.1) < .001 && Math.abs(pose.tilt) < .001
          && pose.squash >= 1 && pose.squash <= 1.016) rested++;
    }
    assert.equal(observed.size,3);
  }
});
