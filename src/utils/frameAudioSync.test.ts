import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import type { AsepriteSheetDoc } from '../types/assets';
import {
  ATTACK_INTERPOLATION_PROFILES,
  buildAttackFrameTimeline,
  computeAdaptiveSpeedState,
  computeScheduledAudioDelaySec,
  computeUnifiedAttackFramePlacement,
  detectLeadingSilenceOffset,
  getAttackInterpolationProfile,
  sampleAttackTimelineFrame,
  updateSmoothedFps,
} from './frameAudioSync';

const ALL_15_ACTORS: Array<{ key: string; fileStem: string; duration: number; hitTime: number }> = [
  { key: 'player_mortal', fileStem: 'player_mortal', duration: 0.84, hitTime: 0.44 },
  { key: 'player_sheng', fileStem: 'player_sheng', duration: 0.62, hitTime: 0.17 },
  { key: 'player_dan', fileStem: 'player_dan', duration: 0.86, hitTime: 0.27 },
  { key: 'wolf', fileStem: 'enemy_wolf', duration: 0.64, hitTime: 0.24 },
  { key: 'boar', fileStem: 'enemy_boar', duration: 0.96, hitTime: 0.62 },
  { key: 'treant', fileStem: 'enemy_treant', duration: 0.96, hitTime: 0.44 },
  { key: 'shanxiao', fileStem: 'enemy_shanxiao', duration: 1.02, hitTime: 0.48 },
  { key: 'ghost', fileStem: 'ghost', duration: 0.86, hitTime: 0.44 },
  { key: 'jiangshi', fileStem: 'jiangshi', duration: 0.7, hitTime: 0.28 },
  { key: 'wisp_caster', fileStem: 'wisp_caster', duration: 0.92, hitTime: 0.46 },
  { key: 'elite_ghost', fileStem: 'elite_ghost', duration: 0.88, hitTime: 0.34 },
  { key: 'elite_jiangshi', fileStem: 'elite_jiangshi', duration: 0.96, hitTime: 0.42 },
  { key: 'punisher', fileStem: 'punisher', duration: 0.78, hitTime: 0.24 },
  { key: 'white_stranger', fileStem: 'white_stranger', duration: 0.86, hitTime: 0.28 },
  { key: 'boss_magistrate', fileStem: 'boss_magistrate', duration: 1.15, hitTime: 0.58 },
];

function loadSheet(name: string): AsepriteSheetDoc {
  const raw = readFileSync(resolve(process.cwd(), `assets/sprites/${name}_cel.json`), 'utf-8');
  return JSON.parse(raw) as AsepriteSheetDoc;
}

test('buildAttackFrameTimeline normalizes real Aseprite attack durations and classifies phases for 武生 & 青衣旦', () => {
  const shengSheet = loadSheet('player_sheng');
  const tl = buildAttackFrameTimeline('player_sheng', shengSheet, 'e', 0.62, 0.09, 0.17);

  assert.equal(tl.frames.length, 6, 'player_sheng attack_e has 6 frames');
  assert.equal(tl.frames[0].startSec, 0);
  assert.ok(Math.abs(tl.frames[tl.frames.length - 1].endSec - 0.62) < 1e-9);

  // Verify contiguous monotonic timestamps matching Aseprite relative weights
  for (let i = 1; i < tl.frames.length; i += 1) {
    assert.ok(Math.abs(tl.frames[i].startSec - tl.frames[i - 1].endSec) < 1e-9);
    assert.ok(tl.frames[i].endSec > tl.frames[i].startSec);
  }

  // Redesigned 武生 attack: F0-F1 are arm-raise anticipation; F2 explosive thrust lands directly on hitTime (170ms)
  assert.equal(tl.hitTimestampSec, 0.17);
  assert.equal(tl.hitFrameIndex, 2);
  assert.ok(Math.abs(tl.hitFrameDeltaMs) <= 2, `Expected ~0ms hit frame delta, got ${tl.hitFrameDeltaMs}ms`);
  assert.deepEqual(
    tl.frames.map((f) => f.phase),
    ['anticipation', 'anticipation', 'strike', 'strike', 'recovery', 'recovery'],
  );

  // Redesigned 青衣旦 attack: F0-F1 sleeve-raise anticipation; F2 sweeping arc lands directly on hitTime (270ms)
  const danSheet = loadSheet('player_dan');
  const danTl = buildAttackFrameTimeline('player_dan', danSheet, 'e', 0.86, 0.12, 0.27);
  assert.equal(danTl.hitFrameIndex, 2);
  assert.ok(Math.abs(danTl.hitFrameDeltaMs) <= 2, `Expected ~0ms hit frame delta for dan, got ${danTl.hitFrameDeltaMs}ms`);
  assert.deepEqual(
    danTl.frames.map((f) => f.phase),
    ['anticipation', 'anticipation', 'strike', 'strike', 'recovery', 'recovery'],
  );

  // Cast timestamp snaps cleanly within [0, hitTimestampSec]
  assert.ok(tl.castTimestampSec !== null);
  assert.ok(tl.castTimestampSec >= 0 && tl.castTimestampSec <= tl.hitTimestampSec);
});

test('all 15 characters have explicit 3-phase interpolation profiles and reconstructed zero-drift attack origins', () => {
  assert.equal(Object.keys(ATTACK_INTERPOLATION_PROFILES).length, 15);

  for (const actor of ALL_15_ACTORS) {
    const prof = getAttackInterpolationProfile(actor.key);
    assert.ok(
      prof.anticipationBlendWindow >= 0.35 && prof.anticipationBlendWindow <= 0.7,
      `${actor.key} anticipationBlendWindow out of range`,
    );
    assert.ok(
      prof.strikeBlendWindow >= 0.1 && prof.strikeBlendWindow <= 0.25,
      `${actor.key} strikeBlendWindow out of range`,
    );
    assert.ok(
      prof.recoveryBlendWindow >= 0.45 && prof.recoveryBlendWindow <= 0.7,
      `${actor.key} recoveryBlendWindow out of range`,
    );
    assert.ok(prof.entryBridgeSec >= 0.03 && prof.entryBridgeSec <= 0.07);
    assert.ok(prof.exitBridgeFrac >= 0.25 && prof.exitBridgeFrac <= 0.5);

    const sheet = loadSheet(actor.fileStem);
    const origins = sheet.meta?.attack_origin;
    assert.ok(origins && Object.keys(origins).length >= 4, `${actor.key} missing meta.attack_origin`);

    for (const [dir, entry] of Object.entries(origins)) {
      assert.ok(
        Math.abs(entry.entry_drift_x) <= 0.15,
        `${actor.key}/${dir} entry_drift_x too large: ${entry.entry_drift_x}`,
      );
      assert.ok(
        Math.abs(entry.entry_drift_y) <= 0.15,
        `${actor.key}/${dir} entry_drift_y too large: ${entry.entry_drift_y}`,
      );
    }

    const tl = buildAttackFrameTimeline(actor.key, sheet, 'e', actor.duration, 0.12, actor.hitTime);
    assert.ok(tl.reconstructedOrigin !== null, `${actor.key} timeline missing reconstructedOrigin`);
    assert.ok(Math.abs(tl.reconstructedOrigin.entryDriftX) <= 0.15);
    assert.ok(Math.abs(tl.reconstructedOrigin.entryDriftY) <= 0.15);
  }
});

test('sampleAttackTimelineFrame applies anticipation/strike/recovery interpolation, moving bridge, and sharp strike holds', () => {
  const shengSheet = loadSheet('player_sheng');
  const tl = buildAttackFrameTimeline('player_sheng', shengSheet, 'e', 0.62, 0.09, 0.17);
  const prof = getAttackInterpolationProfile('player_sheng');

  // At t=0: starts on F0 anticipation with smooth idle/move -> attack entry bridge
  const atStart = sampleAttackTimelineFrame(tl, 0);
  assert.equal(atStart.localIndex, 0);
  assert.equal(atStart.phase, 'anticipation');
  assert.equal(atStart.blendAlpha, 0);
  assert.ok(atStart.idleEntryBlend > 0.9, 'F0 opening should smoothly bridge from idle/move');

  // Moving attack snappier entry bridge transitions slightly faster than stationary
  const atEarlyMoving = sampleAttackTimelineFrame(tl, 0.025, { isMoving: true });
  const atEarlyStill = sampleAttackTimelineFrame(tl, 0.025, { isMoving: false });
  assert.ok(atEarlyMoving.idleEntryBlend <= atEarlyStill.idleEntryBlend);

  // Late in anticipation frame F0 (75% progress): anticipation blend is already active & smooth!
  const f0 = tl.frames[0];
  const f0Late = sampleAttackTimelineFrame(tl, f0.startSec + (f0.endSec - f0.startSec) * 0.75);
  assert.equal(f0Late.phase, 'anticipation');
  assert.ok(f0Late.blendAlpha > 0 && f0Late.blendAlpha < 1);
  assert.equal(f0Late.idleEntryBlend, 0);

  // Mid-frame of hit strike frame F2 (50% progress): razor sharp with ZERO blur!
  const hitSlice = tl.frames[tl.hitFrameIndex];
  const atHitMid = sampleAttackTimelineFrame(tl, (hitSlice.startSec + hitSlice.endSec) * 0.5);
  assert.equal(atHitMid.localIndex, tl.hitFrameIndex);
  assert.equal(atHitMid.phase, 'strike');
  assert.equal(atHitMid.sheetFrameIndex, hitSlice.sheetFrameIndex);
  assert.equal(atHitMid.blendAlpha, 0);
  // Strike->strike dynamic window expands slightly (1.25x) for smooth 2-frame impact carry
  assert.ok(atHitMid.activeBlendWindow <= prof.strikeBlendWindow * 1.25 + 1e-6);

  // Tail of hit strike frame F2 (94% progress): dynamic strike->strike blend into F3 active
  const atHitTail = sampleAttackTimelineFrame(
    tl,
    hitSlice.startSec + (hitSlice.endSec - hitSlice.startSec) * 0.94,
  );
  assert.equal(atHitTail.phase, 'strike');
  assert.ok(atHitTail.blendAlpha > 0 && atHitTail.blendAlpha < 1);

  // Mid-late recovery frame F4 (70% progress): generous follow-through cross-blend toward F5
  const f4 = tl.frames[4];
  const f4Rec = sampleAttackTimelineFrame(tl, f4.startSec + (f4.endSec - f4.startSec) * 0.7);
  assert.equal(f4Rec.phase, 'recovery');
  assert.ok(f4Rec.blendAlpha > 0.25 && f4Rec.blendAlpha < 1);

  // Closing portion of final recovery frame F5: smoothly bridges back into idle/move
  const f5 = tl.frames[5];
  const f5Exit = sampleAttackTimelineFrame(tl, f5.startSec + (f5.endSec - f5.startSec) * 0.88);
  assert.equal(f5Exit.localIndex, 5);
  assert.equal(f5Exit.blendAlpha, 0);
  assert.ok(f5Exit.idleExitBlend > 0.3 && f5Exit.idleExitBlend <= 1);

  // Disabling phaseInterpolation yields pure discrete stepping with zero blending
  const discrete = sampleAttackTimelineFrame(tl, f4.startSec + (f4.endSec - f4.startSec) * 0.85, {
    phaseInterpolation: false,
  });
  assert.equal(discrete.blendAlpha, 0);
  assert.equal(discrete.idleEntryBlend, 0);
  assert.equal(discrete.idleExitBlend, 0);
});

test('computeUnifiedAttackFramePlacement enforces strict 1:1 scale lock and unified pivots under moving attacks for all 15 characters', () => {
  for (const actor of ALL_15_ACTORS) {
    const sheet = loadSheet(actor.fileStem);
    const tl = buildAttackFrameTimeline(actor.key, sheet, 'e', actor.duration, 0.12, actor.hitTime);
    const moveTag = sheet.meta?.frameTags?.find((t) => t.name === 'move_e');
    const moveIdx = moveTag?.frames?.[0] ?? moveTag?.from ?? 0;
    const bridgeFrame = sheet.frames[moveIdx];

    const checkpoints = [0.005, tl.hitTimestampSec, actor.duration * 0.95];
    for (const ts of checkpoints) {
      const sample = sampleAttackTimelineFrame(tl, ts, { isMoving: true });
      const f1 = sheet.frames[sample.sheetFrameIndex];
      const f2 = sheet.frames[sample.nextSheetFrameIndex];
      const placement = computeUnifiedAttackFramePlacement(
        sample,
        f1,
        f2,
        bridgeFrame,
        1.45,
        tl.reconstructedOrigin?.pivotX ?? 32,
        tl.reconstructedOrigin?.pivotY ?? 58,
        1,
        true,
      );

      assert.equal(placement.scaleX, 1, `${actor.key} must enforce scaleX === 1`);
      assert.equal(placement.scaleY, 1, `${actor.key} must enforce scaleY === 1`);
      assert.ok(placement.layers.length >= 1 && placement.layers.length <= 2);
      for (const layer of placement.layers) {
        assert.ok(Number.isFinite(layer.dx) && Number.isFinite(layer.dy));
        assert.ok(layer.alpha >= 0 && layer.alpha <= 1);
      }
    }
  }
});

test('updateSmoothedFps and computeAdaptiveSpeedState dynamically adapt to frame rate without tab-switch spikes', () => {
  // Steady 60fps holds optimal 1.00x speed & 1.00x interp boost
  let fps = 60;
  for (let i = 0; i < 10; i += 1) {
    fps = updateSmoothedFps(fps, 1 / 60);
  }
  assert.ok(Math.abs(fps - 60) < 0.1);
  const opt = computeAdaptiveSpeedState(fps, 60);
  assert.equal(opt.tier, 'optimal');
  assert.equal(opt.speedMultiplier, 1);
  assert.equal(opt.interpBoost, 1);

  // Background tab switch (2.5s dt) is ignored rather than crashing FPS
  const afterTabSwitch = updateSmoothedFps(fps, 2.5);
  assert.equal(afterTabSwitch, fps);

  // 120Hz high-refresh display stays locked to authored 1.00x cadence
  const hi = computeAdaptiveSpeedState(120, 60);
  assert.equal(hi.tier, 'high_refresh');
  assert.equal(hi.speedMultiplier, 1);
  assert.equal(hi.interpBoost, 1);

  // Moderate drop to 42fps gently smooths playback speed & widens interpolation window
  const mid = computeAdaptiveSpeedState(42, 60);
  assert.equal(mid.tier, 'adaptive_smooth');
  assert.ok(mid.speedMultiplier >= 0.92 && mid.speedMultiplier < 1.0);
  assert.ok(mid.interpBoost > 1.0 && mid.interpBoost <= 1.18);

  // Low 24fps triggers protective floor so anticipation poses are never skipped
  const low = computeAdaptiveSpeedState(24, 60);
  assert.equal(low.tier, 'low_fps_guard');
  assert.ok(low.speedMultiplier >= 0.85 && low.speedMultiplier <= 0.92);
  assert.ok(low.interpBoost >= 1.18 && low.interpBoost <= 1.28);
});

test('computeScheduledAudioDelaySec compensates output latency and scales cleanly with slow-mo & adaptive speed', () => {
  // Far outside lookahead window (0.44s away, lookahead=0.085s, latency=0.015s) -> wait
  const tooEarly = computeScheduledAudioDelaySec(0.44, 0.0, 1.0, 0.015, 0.085, false);
  assert.equal(tooEarly.shouldSchedule, false);

  // Entering lookahead window (0.06s away, latency=0.015s) -> schedule at exact hardware delay 0.045s
  const inWindow = computeScheduledAudioDelaySec(0.44, 0.38, 1.0, 0.015, 0.085, false);
  assert.equal(inWindow.shouldSchedule, true);
  assert.ok(Math.abs(inWindow.delaySec - 0.045) < 1e-6);
  assert.equal(inWindow.syncErrorMs, 0);

  // Under 0.5x slow-mo: 0.03s sim-time remaining = 0.06s real-time; minus 0.015s latency = 0.045s delay
  const slowMo = computeScheduledAudioDelaySec(0.44, 0.41, 0.5, 0.015, 0.085, false);
  assert.equal(slowMo.shouldSchedule, true);
  assert.ok(Math.abs(slowMo.delaySec - 0.045) < 1e-6);
  assert.equal(slowMo.syncErrorMs, 0);

  // Under 0.25x slow-mo: 0.06s sim-time remaining = 0.24s real-time -> outside 0.10s window, wait!
  const slowMoWait = computeScheduledAudioDelaySec(0.44, 0.38, 0.25, 0.015, 0.085, false);
  assert.equal(slowMoWait.shouldSchedule, false);

  // Hitstop freeze pauses scheduling
  const frozen = computeScheduledAudioDelaySec(0.44, 0.42, 1.0, 0.015, 0.085, true);
  assert.equal(frozen.shouldSchedule, false);

  // Already due -> schedule immediately at delaySec = 0
  const dueNow = computeScheduledAudioDelaySec(0.1, 0.105, 1.0, 0.015, 0.085, false);
  assert.equal(dueNow.shouldSchedule, true);
  assert.equal(dueNow.delaySec, 0);
});

test('detectLeadingSilenceOffset trims quiet WAV prefix while preserving 0.5ms click-free pre-roll', () => {
  const sr = 44100;
  // 20ms of silence followed by a transient impulse
  const silenceSamples = Math.floor(sr * 0.02);
  const pcm = new Float32Array(sr * 0.1);
  pcm[silenceSamples] = 0.42;

  const offset = detectLeadingSilenceOffset(pcm, sr);
  // Expect ~19.5ms (20ms minus 0.5ms pre-roll)
  assert.ok(offset > 0.019 && offset < 0.02, `Expected ~0.0195s trim offset, got ${offset}`);

  // Immediate transient returns 0
  const instant = new Float32Array([0.5, 0.2, 0.1]);
  assert.equal(detectLeadingSilenceOffset(instant, sr), 0);

  // All-silent buffer safely returns 0
  const empty = new Float32Array(2000);
  assert.equal(detectLeadingSilenceOffset(empty, sr), 0);
});
