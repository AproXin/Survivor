import test from 'node:test';
import assert from 'node:assert/strict';
import {
  computeAttackBodyMotion,
  isVermilionAllowed,
  sampleInterpolatedFrame,
} from './vfxMath';

test('computeAttackBodyMotion yields zero motion when inactive', () => {
  const m = computeAttackBodyMotion(0, 0.36, { x: 1, y: 0 }, 'sheng');
  assert.deepEqual(m.offset, { x: 0, y: 0 });
  assert.deepEqual(m.scale, { x: 1, y: 1 });
});

test('computeAttackBodyMotion lunges forward during sheng strike phase', () => {
  const windup = computeAttackBodyMotion(0.33, 0.36, { x: 1, y: 0 }, 'sheng');
  const strike = computeAttackBodyMotion(0.22, 0.36, { x: 1, y: 0 }, 'sheng');
  assert.ok(windup.offset.x < 0, 'windup should pull back slightly');
  assert.ok(strike.offset.x > 6, 'strike phase should lunge forward');
  assert.ok(strike.scale.x > 1, 'strike phase should stretch horizontally');
});

test('computeAttackBodyMotion casts lantern_fireball with windup then forward thrust', () => {
  const windup = computeAttackBodyMotion(0.38, 0.42, { x: 1, y: 0 }, 'lantern_fireball');
  const release = computeAttackBodyMotion(0.18, 0.42, { x: 1, y: 0 }, 'lantern_fireball');
  assert.ok(windup.offset.x < 0, 'fireball cast windup should pull back');
  assert.ok(release.offset.x > 5, 'fireball release should thrust forward');
});

test('sampleInterpolatedFrame smoothly wraps and computes blend alpha', () => {
  const mid = sampleInterpolatedFrame(0.25, 6, 10, true);
  assert.equal(mid.currentIndex, 2);
  assert.equal(mid.nextIndex, 3);
  assert.ok(Math.abs(mid.blendAlpha - 0.5) < 1e-6);

  const wrap = sampleInterpolatedFrame(0.575, 6, 10, true);
  assert.equal(wrap.currentIndex, 5);
  assert.equal(wrap.nextIndex, 0);
  assert.ok(wrap.blendAlpha > 0.7 && wrap.blendAlpha < 0.8);
});

test('isVermilionAllowed enforces Ink Night palette discipline', () => {
  assert.equal(isVermilionAllowed('player_mortal'), false);
  assert.equal(isVermilionAllowed('player_sheng'), false);
  assert.equal(isVermilionAllowed('player_dan'), false);
  assert.equal(isVermilionAllowed('wolf'), false);
  assert.equal(isVermilionAllowed('boar'), false);
  assert.equal(isVermilionAllowed('treant'), false);
  assert.equal(isVermilionAllowed('ghost'), false);
  assert.equal(isVermilionAllowed('jiangshi'), false);
  assert.equal(isVermilionAllowed('shanxiao'), true);
  assert.equal(isVermilionAllowed('boss_magistrate'), true);
});
