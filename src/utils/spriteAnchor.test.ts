import test from 'node:test';
import assert from 'node:assert/strict';
import {
  advanceGaitPhase,
  analyzeFramePixelAnchor,
  computeInterpolatedPlacement,
  computeSequenceAlignment,
  sampleGaitInterpolatedFrame,
  type FramePixelAnchor,
} from './spriteAnchor';
import type { AsepriteFrameEntry } from '../types/assets';

function makeRgbaFrame(
  w: number,
  h: number,
  fillRects: Array<{ x0: number; y0: number; x1: number; y1: number }>,
): Uint8ClampedArray {
  const buf = new Uint8ClampedArray(w * h * 4);
  for (const r of fillRects) {
    for (let y = r.y0; y <= r.y1; y += 1) {
      for (let x = r.x0; x <= r.x1; x += 1) {
        if (x < 0 || x >= w || y < 0 || y >= h) continue;
        const off = (y * w + x) * 4;
        buf[off] = 220;
        buf[off + 1] = 210;
        buf[off + 2] = 190;
        buf[off + 3] = 255;
      }
    }
  }
  return buf;
}

test('analyzeFramePixelAnchor locks onto vertical torso/foot spine and ignores protruding lantern', () => {
  const w = 96;
  const h = 96;
  // Character body column centered around x=36..43 (center=40.0), height y=16..89
  // Plus a protruding lantern far to the right at x=64..86, y=42..56
  const eastBuf = makeRgbaFrame(w, h, [
    { x0: 36, y0: 16, x1: 43, y1: 89 }, // body spine + legs
    { x0: 64, y0: 42, x1: 86, y1: 56 }, // protruding lantern on the right
  ]);
  // Exact horizontal mirror for West facing (x -> w - 1 - x)
  const westBuf = makeRgbaFrame(w, h, [
    { x0: w - 1 - 43, y0: 16, x1: w - 1 - 36, y1: 89 },
    { x0: w - 1 - 86, y0: 42, x1: w - 1 - 64, y1: 56 },
  ]);

  const eastAnchor = analyzeFramePixelAnchor(eastBuf, w, { x: 0, y: 0, w, h });
  const westAnchor = analyzeFramePixelAnchor(westBuf, w, { x: 0, y: 0, w, h });

  // Spine/anchor should stay tightly locked near the body column (~40.0) rather than pulled to the lantern
  assert.ok(Math.abs(eastAnchor.anchorX - 40.0) < 2.0, `Expected east anchor near 40, got ${eastAnchor.anchorX}`);
  assert.ok(Math.abs(westAnchor.anchorX - 56.0) < 2.0, `Expected west anchor near 56, got ${westAnchor.anchorX}`);
  // Exact mirror symmetry guarantees zero horizontal drift when turning East <-> West
  assert.ok(
    Math.abs(eastAnchor.anchorX + westAnchor.anchorX - w) < 0.001,
    `Expected exact mirror sum ${w}, got ${eastAnchor.anchorX + westAnchor.anchorX}`,
  );
  assert.equal(eastAnchor.footY, 89.5);
  assert.equal(westAnchor.footY, 89.5);
});

test('computeSequenceAlignment stabilizes horizontal pivot and preserves natural walk foot lift', () => {
  const entries: AsepriteFrameEntry[] = [0, 1, 2, 3].map((i) => ({
    filename: `move_e_0${i + 1}.png`,
    frame: { x: i * 96, y: 0, w: 96, h: 96 },
    duration: 80,
    pivot_x: 48,
    pivot_y: 90,
  }));

  const anchors = new Map<number, FramePixelAnchor>([
    [0, { anchorX: 37.0, footY: 90, spineX: 37, footX: 37, minX: 28, maxX: 86, minY: 16, maxY: 90, offsetFromCenterX: -11, hasPixels: true }],
    [1, { anchorX: 37.5, footY: 88, spineX: 37.5, footX: 37.5, minX: 28, maxX: 86, minY: 14, maxY: 88, offsetFromCenterX: -10.5, hasPixels: true }],
    [2, { anchorX: 36.8, footY: 87, spineX: 36.8, footX: 36.8, minX: 28, maxX: 86, minY: 13, maxY: 87, offsetFromCenterX: -11.2, hasPixels: true }],
    [3, { anchorX: 37.2, footY: 90, spineX: 37.2, footX: 37.2, minX: 28, maxX: 86, minY: 16, maxY: 90, offsetFromCenterX: -10.8, hasPixels: true }],
  ]);

  const seq = computeSequenceAlignment([0, 1, 2, 3], anchors, entries, 'move');
  assert.ok(Math.abs(seq.sequenceAnchorX - 37.1) < 0.15);
  assert.equal(seq.groundBaselineY, 90);
  assert.ok(seq.driftCompensationX < -10.5);
  // Every frame stays tightly locked to the fixed rotation pivot while foot lift is preserved
  for (const fr of seq.frames) {
    assert.ok(Math.abs(fr.alignedAnchorX - seq.sequenceAnchorX) < 0.2);
    assert.equal(fr.alignedAnchorY, 90);
  }
  assert.equal(seq.frames[0].strideLiftPx, 0);
  assert.equal(seq.frames[2].strideLiftPx, 3);
});

test('sampleGaitInterpolatedFrame honors durations, wraps seamlessly, and avoids mid-frame alpha dip', () => {
  const durations = [80, 76, 74, 78, 80, 76, 74, 78];

  // Mid-transition between frame 0 and frame 1
  const mid = sampleGaitInterpolatedFrame(40 / 616, durations, true, true);
  assert.equal(mid.currentIndex, 0);
  assert.equal(mid.nextIndex, 1);
  assert.ok(Math.abs(mid.rawBlend - 0.5) < 0.01);
  assert.ok(Math.abs(mid.easedBlend - 0.5) < 0.01);
  // Combined source-over alpha a1 + a2*(1 - a1) must remain >= 0.88 (vs 0.75 in naive linear fade)
  const combinedAlpha = mid.currentAlpha + mid.nextAlpha * (1 - mid.currentAlpha);
  assert.ok(combinedAlpha >= 0.88, `Expected combined alpha >= 0.88, got ${combinedAlpha}`);

  // Wrap-around from last frame (7) back to frame 0
  const wrap = sampleGaitInterpolatedFrame(600 / 616, durations, true, true);
  assert.equal(wrap.currentIndex, 7);
  assert.equal(wrap.nextIndex, 0);
  assert.ok(wrap.easedBlend > 0.5);

  // Footstep cadence: contact at phase=0 (bob ~ 0, shadowScale ~ 1) vs passing at phase=0.25 (lifted bob < 0, tighter shadow)
  const contact = sampleGaitInterpolatedFrame(0, durations, true, true);
  const passing = sampleGaitInterpolatedFrame(0.25, durations, true, true);
  assert.ok(Math.abs(contact.subPixelBobY) < 0.01);
  assert.ok(passing.subPixelBobY < -0.5);
  assert.ok(passing.shadowScaleX < contact.shadowScaleX);
});

test('advanceGaitPhase preserves continuous stride phase, wraps cleanly, and clamps tab-switch dt spikes', () => {
  const p1 = advanceGaitPhase(0.92, 0.1, 8, 12, true); // +0.15 cycles -> 1.07 -> 0.07
  assert.ok(Math.abs(p1 - 0.07) < 0.001, `Expected 0.07, got ${p1}`);

  // Large dt spike (0.5s) is clamped to 0.1s (+0.15 cycles -> 0.85 + 0.15 = 1.0 -> 0.0)
  const clampedSpike = advanceGaitPhase(0.85, 0.5, 8, 12, true);
  assert.ok(Math.abs(clampedSpike - 0.0) < 0.001, `Expected 0.0 after dt clamp, got ${clampedSpike}`);

  const nonLoop = advanceGaitPhase(0.9, 0.1, 4, 12, false);
  assert.equal(nonLoop, 1);
});

test('computeInterpolatedPlacement blends adjacent frame anchors smoothly', () => {
  const rawBase: FramePixelAnchor = {
    anchorX: 40,
    footY: 90,
    spineX: 40,
    footX: 40,
    minX: 20,
    maxX: 60,
    minY: 10,
    maxY: 90,
    offsetFromCenterX: -8,
    hasPixels: true,
  };
  const a = { frameIndex: 0, alignedAnchorX: 40, alignedAnchorY: 90, strideLiftPx: 0, raw: rawBase };
  const b = { frameIndex: 1, alignedAnchorX: 42, alignedAnchorY: 90, strideLiftPx: 2, raw: rawBase };
  const blended = computeInterpolatedPlacement(a, b, 0.5, true);
  assert.equal(blended.anchorX, 41);
  assert.equal(blended.anchorY, 90);
  assert.equal(blended.strideLiftPx, 1);
});

test('computeSequenceAlignment locks idle frames to exact 0.0px horizontal and vertical anchor variance', () => {
  const entries: AsepriteFrameEntry[] = [0, 1, 2, 3].map((i) => ({
    filename: `idle_e_0${i + 1}.png`,
    frame: { x: i * 96, y: 0, w: 96, h: 96 },
    duration: 180,
    pivot_x: 50,
    pivot_y: 88,
  }));

  const anchors = new Map<number, FramePixelAnchor>([
    [0, { anchorX: 50.0, footY: 88, spineX: 50.0, footX: 50.0, minX: 30, maxX: 70, minY: 8, maxY: 90, offsetFromCenterX: 2, hasPixels: true }],
    [1, { anchorX: 50.6, footY: 88, spineX: 50.6, footX: 50.0, minX: 30, maxX: 70, minY: 7, maxY: 90, offsetFromCenterX: 2.6, hasPixels: true }],
    [2, { anchorX: 49.4, footY: 88, spineX: 49.4, footX: 50.0, minX: 30, maxX: 70, minY: 7, maxY: 90, offsetFromCenterX: 1.4, hasPixels: true }],
    [3, { anchorX: 50.2, footY: 88, spineX: 50.2, footX: 50.0, minX: 30, maxX: 70, minY: 8, maxY: 90, offsetFromCenterX: 2.2, hasPixels: true }],
  ]);

  const seq = computeSequenceAlignment([0, 1, 2, 3], anchors, entries, 'idle');
  for (const fr of seq.frames) {
    assert.equal(fr.alignedAnchorX, seq.sequenceAnchorX);
    assert.equal(fr.alignedAnchorY, seq.groundBaselineY);
  }
});
