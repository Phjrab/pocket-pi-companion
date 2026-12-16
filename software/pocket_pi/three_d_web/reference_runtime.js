// Companion pose choreography v4 for the three reviewed miya__dev exports.
import {createReferenceBridge} from './pocket-pi-bridge.js';

const FPS = 30, REST = 72, TAU = Math.PI * 2;
const RANGES = {blink:[84,105], hop:[224,249], turn:[132,216]};
const PROFILES = {
  chiikawa: {energy:.58, pace:.85, side:-1, weights:[5,3,2,1]},
  hachiware:{energy:.9, pace:1, side:1, weights:[3,4,2,3]},
  usagi:    {energy:1.25, pace:1.22, side:1, weights:[2,3,4,4]},
};
const WAKE_SECONDS = 1.85;
const ERROR_SECONDS = 1.85;
const quietGestures = ['blink', 'look', 'nod', 'stretch'];
const clamp = n => Math.max(0, Math.min(1, n));
const smooth = n => { const u = clamp(n); return u*u*(3-2*u); };
const pulse = n => Math.sin(Math.PI * clamp(n)) ** 2;
// A held accent stays legible over several draws on the slower native renderer.
const accent = (t,rise,hold,release) => smooth(t/rise)*smooth((rise+hold+release-t)/release);
const mix = (a,b,u) => a + (b-a)*u;
const turnDelta = (a,b) => Math.atan2(Math.sin(b-a), Math.cos(b-a));

// Pose channels are in the creator's model space. The original face, shoulder
// pivots, lighting and glyph rasterizer are shared by all of these gestures.
function recoil(t, side, startled) {
  const gather = accent(t,.13,.10,.18);
  const rise = pulse((t-.24)/.79);
  const land = accent(t-1.00,.14,.06,.35);
  const reach = accent(t-.17,.29,.53,.55);
  return {squash:-.14*gather+(startled ? -.012 : .032)*rise-.12*land,
    height:(startled ? .30 : .15)*rise, tilt:side*((startled ? -.135 : .17)*reach+.055*land),
    yaw:side*(startled ? -.30 : .45)*reach, left:(startled ? 2.14 : 1.78)*reach,
    right:(startled ? 2.14 : .82)*reach, mouth:(startled ? .96 : .52)*reach,
    eye:1-(startled ? .40 : .78)*gather};
}

const emotionGestures = {
  happy(t,side) {
    const sway = Math.sin(TAU*t/1.8), bounce = sway*sway;
    return {tilt:side*.16*sway, yaw:side*.34*sway, height:.075*bounce,
      left:1.35+.65*sway, right:1.35-.65*sway, mouth:.45+.3*bounce, eye:.78};
  },
  excited(t) {
    const phase = t%2.25;
    const first = pulse((phase-.14)/.66), second = pulse((phase-.82)/.82);
    const gather = accent(phase,.1,.07,.16)+accent(phase-.67,.12,.06,.16);
    return {height:.16*first+.255*second, squash:-.12*gather-.013*second,
      tilt:.11*(first-second), left:.60+1.65*first, right:.6+1.65*second,
      mouth:.35+.58*(first+second)};
  },
  proud(t,side) {
    const salute = accent(t%3.1,.28,1.22,.60);
    return {yaw:-side*(.33+.40*salute), tilt:-side*(.07+.075*salute),
      squash:.025*salute, left:2.15*salute, right:.80, eye:.83, mouth:.16};
  },
  grateful(t) {
    const bow = accent(t%2.9,.65,.65,.83);
    return {squash:-.174*bow, yaw:.12*(1-bow), left:1.9*bow, right:1.9*bow,
      eye:1-.76*bow, mouth:.27*(1-bow)};
  },
  affectionate(t,side) {
    const embrace = accent(t%2.5,.47,.83,.69), squeeze = pulse((t%2.5-.55)/.53);
    return {tilt:side*(.10+.065*embrace), yaw:-side*(.20+.30*embrace),
      squash:-.07*embrace, left:.8+1.45*embrace, right:.6+1.25*embrace,
      eye:.84-.50*squeeze, mouth:.34};
  },
  curious(t,side) {
    const peer = accent(t%2.85,.49,.64,.58), reverse = accent(t%2.85-1.51,.29,.25,.45);
    return {yaw:side*(.26+.48*peer-.78*reverse), tilt:side*(.04+.15*peer-.16*reverse),
      left:.25+.9*reverse, right:.44+1.67*peer, mouth:.25+.27*reverse};
  },
  playful(t,side) {
    const phase = t%2.32, feint = accent(phase,.21,.20,.30);
    const skip = pulse((phase-.62)/.9), wink = accent(phase-.65,.20,.46,.30);
    return {tilt:side*(-.16*feint+.17*skip), yaw:side*(-.44*feint+.47*skip),
      height:.20*skip, left:.30+1.95*skip, right:.3+1.65*feint,
      eyes:[1,1-.78*wink], mouth:.28+.52*skip};
  },
  shy(t,side) {
    const hide = accent(t%3.0,.39,.78,.84), peek = accent(t%3.0-1.52,.32,.35,.31);
    return {tilt:-side*(.065+.08*hide), yaw:side*(.34+.34*hide-.51*peek),
      squash:-.09*hide, left:1.05+1.31*hide, right:.48,
      eyes:[.71-.43*hide+.23*peek,.72-.33*hide], mouth:.16};
  },
  surprised(t,side) { return recoil(t,side,true); },
  worried(t,side) {
    const check = Math.sin(TAU*t/1.48);
    return {yaw:side*.56*check, tilt:-side*.125*check, squash:-.085,
      left:1.65+.34*check, right:1.65-.34*check, eye:.71, mouth:.36};
  },
  sad(t,side) {
    const droop = accent(t%3.85,.88,1.28,.91);
    return {squash:-.08-.067*droop, tilt:side*(.075+.073*droop),
      yaw:side*.33*droop, left:.08, right:.16, eye:.53-.22*droop, mouth:.12};
  },
  disappointed(t,side) {
    const phase = t%3.24, hope = accent(phase,.24,.24,.33);
    const slump = accent(phase-.58,.29,1.06,.74);
    return {squash:.027*hope-.134*slump, yaw:side*(-.44*hope+.48*slump),
      tilt:side*(-.13*hope+.085*slump), left:1.74*hope, right:.8*hope,
      eye:1-.57*slump, mouth:.56*hope};
  },
  frustrated(t,side) {
    const phase = t%1.82, stamp = accent(phase,.17,.13,.20);
    const answer = accent(phase-.60,.16,.19,.28);
    return {squash:-.055-.096*(stamp+answer), tilt:side*(.15*stamp-.13*answer),
      yaw:side*(.30*stamp-.44*answer), left:.65+1.65*stamp, right:.65+1.65*answer,
      eye:.59, mouth:.25+.46*(stamp+answer)};
  },
  relieved(t,side) {
    const phase = t%3.46, inhale = accent(phase,.34,.20,.42);
    const exhale = accent(phase-.46,.80,.72,.83);
    return {squash:.032*inhale-.108*exhale, tilt:-side*(.14*inhale+.06*exhale),
      yaw:-side*(.19+.36*inhale), right:.38+1.76*inhale, left:.62+.5*exhale,
      eye:.91-.65*exhale, mouth:.12+.67*exhale};
  },
  calm(t,side) {
    const drift = Math.cos(TAU*t/4.65), settle = (1-drift)/2;
    return {tilt:side*.12*drift, yaw:side*.22*drift, squash:-.025-.032*settle,
      left:1.31+.33*settle, right:1.31+.33*settle, eye:.65-.23*settle};
  },
  sleepy(t,side) {
    const phase = t%3.6, nod = accent(phase,.83,.70,.33);
    const catchUp = accent(phase-1.73,.20,.16,.42);
    return {tilt:-side*(.04+.10*nod-.12*catchUp), yaw:side*(.12+.28*nod),
      squash:-.043-.094*nod+.045*catchUp, left:.26, right:.54+1.08*catchUp,
      eye:.72-.50*nod+.24*catchUp, mouth:.14+.67*pulse((phase-.32)/1.07)};
  },
};
export const REFERENCE_EMOTIONS = Object.freeze(Object.keys(emotionGestures));

function blendPose(from, to, u) {
  if (u <= 0) return from;
  if (u >= 1) return to;
  const pose = {...to, yaw:from.yaw + turnDelta(from.yaw, to.yaw)*u};
  for (const key of ['squash','height','tilt','mouth','cut']) pose[key] = mix(from[key],to[key],u);
  for (const key of ['handL','handR','eyes','light']) {
    pose[key] = from[key].map((v,i) => mix(v,to[key][i],u));
  }
  return pose;
}

// Offsets rotate the creator's own hand about its shoulder, preserving limb length.
function handAt(hand, side, lift) {
  const x = side * hand[0] - .685, y = hand[1] - .77;
  return [side*(.685 + x*Math.cos(lift) - y*Math.sin(lift)), .77 + x*Math.sin(lift) + y*Math.cos(lift)];
}

export function createChoreography(character, poseAt, seed) {
  const {energy, pace, side, weights} = PROFILES[character];
  const rest = poseAt(REST);
  let randomState = seed >>> 0;
  function random() {
    randomState = (Math.imul(randomState,1664525) + 1013904223) >>> 0;
    return randomState / 4294967296;
  }

  let mode = 'idle', entered = 0, previousPose = rest, current = rest;
  let actionId = null, handEmotionId = null, clip = null, desired = 'idle';
  let gesture = null, gestureAt = 0, nextGesture = 2, recent = [];
  function chooseGesture(now) {
    const candidates = quietGestures.filter(name => !recent.includes(name));
    let roll = random() * candidates.reduce((sum,name) => sum + weights[quietGestures.indexOf(name)], 0);
    gesture = candidates.find(name => (roll -= weights[quietGestures.indexOf(name)]) < 0) ?? candidates.at(-1);
    recent = [...recent.slice(-1), gesture];
    gestureAt = now;
    nextGesture = now + (3.2 + random()*3.8)/pace;
  }
  function enter(next, now, restart = false) {
    if (mode === next && !restart) return;
    previousPose = current;
    mode = next;
    entered = now;
    gesture = null;
    if (mode === 'idle') nextGesture = now + 1.6 + random()*2;
  }
  function update(state, now) {
    desired = state.mood;
    const occurrence = state.actionId == null ? null : state.action + ':' + state.actionId;
    const fresh = occurrence !== null && occurrence !== actionId;
    // Keep the last accepted/ignored occurrence through cancellation or busy polls.
    if (occurrence !== null) actionId = occurrence;
    if (state.handEmotionId != null && (desired === 'affectionate' || desired === 'surprised')) {
      clip = null;
      enter(desired, now, handEmotionId !== state.handEmotionId);
      handEmotionId = state.handEmotionId;
      return;
    }
    handEmotionId = null;
    if (!state.animation) { clip = null; enter('still', now); return; }
    if (state.presentation === 'demo') { clip = null; enter('demo', now); return; }
    if (desired !== 'idle' && desired !== 'touch' && !Object.hasOwn(emotionGestures,desired)) {
      clip = null;
      enter(desired, now);
      return;
    }
    if (fresh && Object.hasOwn(RANGES, state.action)) {
      clip = state.action;
      enter('favorite', now, true);
    } else if (clip && !fresh && occurrence !== null) {
      return;
    } else {
      clip = null;
      if (mode === 'sleep' && desired === 'idle') enter('wake', now);
      else if (mode !== 'wake' || desired !== 'idle') enter(desired, now);
    }
  }

  function sample(now) {
    let age = Math.max(0, now-entered);
    let frame = REST, target = rest;
    if (mode === 'still') {
      current = rest;
      return {frame, pose:null, mode, hz:0};
    }
    if (mode === 'demo') {
      frame = Math.floor(age*FPS) % 420;
      current = poseAt(frame);
      return {frame, pose:null, mode, hz:FPS};
    }
    if (clip) {
      const [first,last] = RANGES[clip];
      frame = first + Math.floor(age*FPS);
      if (frame <= last) target = poseAt(frame);
      else {
        clip = null;
        enter(desired, now);
        age = 0;
        frame = REST;
      }
    }
    if (mode === 'wake' && age >= WAKE_SECONDS) { enter(desired, now); age = 0; }

    if (!clip) {
      const breath = (1 - Math.cos(TAU*now*pace/3.8)) / 2;
      let squash = 1 + .015*breath, yaw = 0, tilt = 0, height = 0, eye = 1, mouth = 0;
      let left = 0, right = 0, eyes, expression;
      switch (mode) {
        case 'idle': {
          if (now >= nextGesture) chooseGesture(now);
          const t = (now-gestureAt)*pace;
          // Preserve each original gesture window and the entire quiet interval.
          if (gesture === 'blink') eye -= .78*pulse(t/.38);
          if (gesture === 'look') {
            const glance = accent(t,.35,.52,.68);
            yaw = side*.58*glance;
            tilt = side*.09*glance;
          }
          if (gesture === 'nod') {
            const dip = accent(t,.20,.40,.36);
            tilt = side*.115*dip;
            squash -= .10*dip;
          }
          if (gesture === 'stretch') {
            const reach = accent(t,.32,.48,.40);
            left = 1.95*reach;
            right = 1.47*reach;
            tilt = -side*.085*reach;
            squash += .025*reach;
          }
          break;
        }
        case 'listen': {
          // Lean toward the speaker, hold the offered ear, then ease back partway.
          const lean = accent((age*pace)%2.85, .50, .76, .82);
          yaw = side*(.27+.32*lean);
          tilt = side*(.105+.105*lean);
          right = 1.05+1.13*lean;
          left = .24;
          break;
        }
        case 'think': {
          const ponder = accent((age*pace+.28)%3.15, .85, .80, .85);
          yaw = -side*(.24+.43*ponder);
          tilt = -side*(.08+.12*ponder);
          squash -= .06*ponder;
          eye = .83-.28*ponder;
          left = 1.15+1.22*ponder;
          right = .30*(1-ponder);
          break;
        }
        case 'talk':
        case 'reply': {
          const reply = mode === 'reply';
          const voice = reply ? smooth((1.15-age)/.26) : 1;
          const gesture = reply ? accent(age, .26, .48, .40)
            : accent((age*pace)%1.72, .31, .36, .60);
          const syllable = pulse((age*pace*2.15)%1);
          mouth = voice*(.28+.68*syllable);
          if (character === 'chiikawa') {
            // Gather both paws, give a distinct short bow, then look up.
            squash -= .13*gesture;
            tilt = side*.185*gesture;
            yaw = -side*.35*gesture;
            left = 1.45*gesture;
            right = 1.75*gesture;
          } else if (character === 'hachiware') {
            // Open one arm toward the listener and carry the torso with it.
            right = voice*(.40+2.10*gesture);
            left = voice*(.85-.55*gesture);
            yaw = voice*(-.23+.82*gesture);
            tilt = voice*(-.07+.24*gesture);
          } else {
            const other = reply ? 0 : accent((age*pace+.86)%1.72, .31, .36, .60);
            right = 1.95*gesture;
            left = 1.95*other+.48*gesture;
            yaw = .42*(gesture-other);
            tilt = .155*(gesture-other);
            squash -= .065*(gesture+other);
          }
          break;
        }
        case 'touch':
        case 'surprise':
          expression = recoil(age*pace,side,mode === 'surprise');
          break;
        case 'sleep':
          eye = .22;
          tilt = -.10*side;
          squash = .83+.022*breath;
          left = .55;
          right = .45;
          break;
        case 'wake': {
          // Uncurl first, then hold both arms out before lowering them.
          const stretch = accent(age-.18,.42,.51,.67);
          const uncurl = smooth(age/.65);
          eye = .22+.78*uncurl;
          squash = 1-.17*(1-uncurl)+.035*stretch;
          tilt = side*(-.10*(1-uncurl)+.085*stretch);
          yaw = .25*side*stretch;
          left = 2.12*stretch;
          right = 2.03*stretch;
          break;
        }
        case 'error': {
          // Freeze at the last painted pose, recoil, then look back once and hold.
          const stop = accent(age-.14,.20,.16,.32);
          const check = accent(age-.64,.32,.34,.45);
          const hold = smooth((age-1.36)/.49);
          yaw = side*(-.42*stop+.48*check+.15*hold);
          tilt = side*(.13*stop-.15*check-.04*hold);
          squash = 1-.085*stop-.024*check;
          left = .45*stop+1.75*check+.72*hold;
          right = .68*stop+.22*hold;
          eye = 1-.36*stop-.20*hold;
          mouth = .25*stop;
          break;
        }
        default:
          if (Object.hasOwn(emotionGestures,mode)) expression = emotionGestures[mode](age*pace,side);
      }
      if (expression) {
        ({yaw=0,tilt=0,height=0,eye=1,eyes,mouth=0,left=0,right=0} = expression);
        squash += expression.squash ?? 0;
      }
      // Choose enough reach for Chiikawa while keeping Usagi's ears in the source grid.
      // The independent breathing cycle stays small between gestures.
      const scale = .80+.23*energy;
      yaw *= scale;
      const [lx,ly,lz] = rest.light;
      target = {...rest, yaw:rest.yaw + yaw, tilt:tilt*scale, squash, height:height*scale,
        mouth, eyes:eyes ?? [eye,eye], handL:handAt(rest.handL,-1,left*scale),
        handR:handAt(rest.handR,1,right*scale),
        light:[lx*Math.cos(yaw)-lz*Math.sin(yaw), ly, lx*Math.sin(yaw)+lz*Math.cos(yaw)]};
    }
    const entryTime = mode === 'sleep' ? .8 : clip || mode === 'touch' || mode === 'surprise' || mode === 'surprised' ? .16 : .44;
    // A half-finished spin can be facing backwards when conversation interrupts it.
    const transition = Math.max(entryTime, Math.abs(turnDelta(previousPose.yaw,rest.yaw))*.30);
    const movingAge = mode === 'error' ? Math.max(0,age-.14) : age;
    current = blendPose(previousPose,target,smooth(movingAge/transition));
    const hz = mode === 'error' && age >= ERROR_SECONDS ? 0 :
      clip ? FPS : mode === 'idle' || mode === 'sleep' ? 12 : 20;
    return {frame, pose:clip && age >= transition ? null : current, mode, gesture, hz};
  }
  return {update, sample};
}

function initialize() {
  const canvas = document.getElementById('reference-art');
  const stage = window.pocketReferenceStage;
  const character = document.body.dataset.character;
  const listeners = new AbortController();
  const bridge = createReferenceBridge(canvas, {character, onState:apply, onClose:stop});
  let choreography, state, timer = null, frame = null, elapsed = 0, runningSince = null;
  let lastDraw = -Infinity, lastOriginal = null, hz = FPS, closed = false;

  function seconds(now) {
    return elapsed + (runningSince === null ? 0 : Math.max(0,now-runningSince)/1000);
  }
  function paint(at) {
    const sample = choreography.sample(at);
    hz = sample.hz;
    lastDraw = at;
    const sourceTrack = ['demo','favorite','still'].includes(sample.mode);
    const original = sourceTrack && sample.pose === null ? sample.mode + ':' + sample.frame : null;
    if (original !== null && original === lastOriginal && bridge.visible) return;
    stage.renderFrame(sample.frame, sample.pose);
    lastOriginal = original;
    bridge.rendered({animationTime:sourceTrack ? sample.frame/FPS : at});
  }
  function schedule() {
    if (closed || runningSince === null || timer !== null || frame !== null) return;
    const delay = hz ? Math.max(0, (lastDraw + 1/hz - seconds(performance.now()))*1000 - 6) : 0;
    timer = setTimeout(() => {
      timer = null;
      frame = requestAnimationFrame(tick);
    }, delay);
  }
  function tick(now) {
    frame = null;
    if (runningSince === null || closed) return;
    try {
      const at = seconds(now);
      if (!hz || at-lastDraw >= 1/hz - .002) paint(at);
      if (hz) schedule();
    } catch {
      stop();
      bridge.fail();
    }
  }
  function pause() {
    stage.setTreePlayback(false,false);
    elapsed = seconds(performance.now());
    runningSince = null;
    clearTimeout(timer);
    if (frame !== null) cancelAnimationFrame(frame);
    timer = frame = null;
  }
  function resume() {
    if (closed || !state?.active || document.hidden) return;
    stage.setTreePlayback(true,state.animation);
    runningSince ??= performance.now();
    schedule();
  }
  function stop() {
    closed = true;
    pause();
    listeners.abort();
  }
  async function apply(next) {
    await stage.ready;
    if (closed) return;
    const first = !choreography;
    if (first) {
      if (stage.diagnostics().character !== character) throw Error('Unexpected original character');
      const seed = crypto.getRandomValues(new Uint32Array(1))[0];
      choreography = createChoreography(character, stage.poseAt, seed);
    }
    const at = seconds(performance.now());
    choreography.update(next, at);
    state = next;
    stage.setTheme(next.presentation === 'demo' ? 'classic' : next.theme, () => {
      lastOriginal = null; // A held frame needs one new composite when the image is ready.
      resume();
    });
    if (first) paint(at); // Readiness while the native host is still unmapped.
    if (next.active) resume();
    else pause();
  }

  document.addEventListener('visibilitychange', () => document.hidden ? pause() : resume(),
    {signal:listeners.signal});
  window.addEventListener('resize', () => {
    stage.setTreePlayback(Boolean(state?.active) && !document.hidden,Boolean(state?.animation));
  }, {signal:listeners.signal});
  bridge.start().catch(stop);
}

if (typeof document !== 'undefined') {
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', initialize, {once:true});
  else initialize();
}
