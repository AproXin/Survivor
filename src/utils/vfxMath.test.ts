import test from 'node:test';
import assert from 'node:assert/strict';
import {
  DIRECTION_SPECS,
  computeAimFrame,
  computeAttackBodyMotion,
  computeDirectionalWeaponOrigin,
  computeShengVfxPhases,
  computeStageActorTrajectory,
  getStageDummyFormation,
  isVermilionAllowed,
  projectAlongAim,
  sampleInterpolatedFrame,
} from './vfxMath';

test('computeAttackBodyMotion yields zero motion when inactive', () => {
  const m = computeAttackBodyMotion(0, 0.36, { x: 1, y: 0 }, 'sheng');
  assert.deepEqual(m.offset, { x: 0, y: 0 });
  assert.deepEqual(m.scale, { x: 1, y: 1 });
});

test('computeAttackBodyMotion enforces strict uniform 1:1 scale and damps offset while moving', () => {
  const styles = ['sheng', 'dan', 'lantern_fireball', 'enemy'] as const;
  for (const style of styles) {
    for (const frac of [0.08, 0.28, 0.5, 0.82]) {
      const dur = 0.4;
      const rem = dur * (1 - frac);
      const still = computeAttackBodyMotion(rem, dur, { x: 1, y: 0 }, style, false);
      const moving = computeAttackBodyMotion(rem, dur, { x: 1, y: 0 }, style, true);
      assert.deepEqual(still.scale, { x: 1, y: 1 }, `${style} still must keep strict 1:1 scale`);
      assert.deepEqual(moving.scale, { x: 1, y: 1 }, `${style} moving must keep strict 1:1 scale`);
      assert.ok(
        Math.hypot(moving.offset.x, moving.offset.y) <= 1.75,
        `${style} moving offset must stay tightly grounded (<=1.75px)`,
      );
      assert.ok(
        Math.hypot(moving.offset.x, moving.offset.y) <= Math.hypot(still.offset.x, still.offset.y) + 1e-6,
        `${style} moving offset must be damped vs still`,
      );
    }
  }
});

test('computeAttackBodyMotion lunges forward crisply during sheng & lantern_fireball strikes', () => {
  const shengWindup = computeAttackBodyMotion(0.33, 0.36, { x: 1, y: 0 }, 'sheng');
  const shengStrike = computeAttackBodyMotion(0.22, 0.36, { x: 1, y: 0 }, 'sheng');
  assert.ok(shengWindup.offset.x < 0, 'sheng windup should pull back slightly');
  assert.ok(shengStrike.offset.x > 2.5 && shengStrike.offset.x <= 5, 'sheng strike should nudge forward cleanly');

  const lanternWindup = computeAttackBodyMotion(0.38, 0.42, { x: 1, y: 0 }, 'lantern_fireball');
  const lanternRelease = computeAttackBodyMotion(0.18, 0.42, { x: 1, y: 0 }, 'lantern_fireball');
  assert.ok(lanternWindup.offset.x < 0, 'fireball cast windup should pull back');
  assert.ok(lanternRelease.offset.x > 2 && lanternRelease.offset.x <= 4, 'fireball release should thrust forward');
});

test('computeShengVfxPhases guarantees zero-gap overlap between hilt glint and sword-hand lance', () => {
  const early = computeShengVfxPhases(0.05);
  assert.ok(early.hiltAlpha > 0.5, 'Phase 1 hilt glint must illuminate early');
  assert.equal(early.thrustAlpha, 0, 'Phase 2 beam waits until 8%');

  // Overlap window (8%..22%): both hilt glint AND thrust beam must be visible together
  const handoff = computeShengVfxPhases(0.14);
  assert.ok(handoff.hiltAlpha > 0.6, 'Hilt glint must remain visible during handoff');
  assert.ok(handoff.thrustAlpha > 0.5, 'Thrust beam must emerge during handoff (zero dark frame)');
  assert.equal(handoff.tailDetachFrac, 0, 'Beam root must stay locked to sword hand during thrust');
  assert.ok(handoff.collarAlpha > 0.5, 'Sword-hilt collar must bridge hand into beam');

  // Full thrust (38%): beam fully extended and still rooted at hilt
  const peak = computeShengVfxPhases(0.38);
  assert.ok(peak.thrustReachFrac > 0.92, 'Beam must reach full piercing extension');
  assert.equal(peak.tailDetachFrac, 0, 'Beam root must not float away before 50%');

  // Dissipate (82% -> 100%): smooth tail sweep & fade to zero
  const fade = computeShengVfxPhases(0.82);
  assert.ok(fade.tailDetachFrac > 0.25 && fade.tailDetachFrac < 0.58);
  assert.ok(fade.thrustAlpha > 0.1 && fade.thrustAlpha < 0.6);
  const done = computeShengVfxPhases(1.0);
  assert.equal(done.thrustAlpha, 0);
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

test('getStageDummyFormation aligns player_sheng dummies into a straight piercing line', () => {
  const sheng = getStageDummyFormation('player_sheng');
  assert.equal(sheng.length, 3);
  assert.equal(sheng[0].y, sheng[1].y);
  assert.equal(sheng[1].y, sheng[2].y);
  assert.ok(sheng[0].x < sheng[1].x && sheng[1].x < sheng[2].x);

  const boss = getStageDummyFormation('boss_magistrate');
  assert.equal(boss.length, 3);
  assert.ok(Math.hypot(boss[1].x - boss[0].x, boss[1].y - boss[0].y) < 90, 'boss AoE cluster must sit tightly inside seal');
});

test('computeStageActorTrajectory moves wolf, jiangshi, and boar into melee contact before returning', () => {
  for (const key of ['wolf', 'jiangshi', 'boar'] as const) {
    const start = computeStageActorTrajectory(key, 0, 265, 232, 590);
    const contactP = key === 'boar' ? 0.66 : 0.42;
    const contact = computeStageActorTrajectory(key, contactP, 265, 232, 590);
    const end = computeStageActorTrajectory(key, 1, 265, 232, 590);
    assert.ok(contact.x > 490, `${key} must lunge close to target at impact (${contact.x})`);
    assert.ok(Math.abs(start.x - 265) < 1 && Math.abs(end.x - 265) < 1, `${key} must start and finish at origin`);
  }
});

test('computeAimFrame maps all 8 directions and opposite monster facings accurately', () => {
  for (const spec of DIRECTION_SPECS) {
    const tx = 460 + Math.cos(spec.angle) * 200;
    const ty = 224 + Math.sin(spec.angle) * 200;
    const frame = computeAimFrame(460, 224, tx, ty);
    assert.equal(frame.spriteDir, spec.dir, `Expected ${spec.dir} for angle ${spec.angle}`);
    assert.equal(frame.oppositeDir, spec.oppositeDir, `Expected opposite ${spec.oppositeDir}`);
    assert.ok(Math.abs(Math.hypot(frame.ux, frame.uy) - 1) < 1e-6);
    assert.ok(Math.abs(frame.ux * frame.nx + frame.uy * frame.ny) < 1e-6, 'normal must be orthogonal');
  }
});

test('projectAlongAim and computeDirectionalWeaponOrigin orient cleanly along arbitrary angles', () => {
  const frame = computeAimFrame(460, 224, 300, 120);
  const pt = projectAlongAim(460, 224, frame.ux, frame.uy, frame.nx, frame.ny, 100, 20);
  assert.ok(pt.x < 460 && pt.y < 224, 'NW projection should move up-left');
  const swordOrigin = computeDirectionalWeaponOrigin('player_sheng', 460, 224, -1, 0);
  assert.ok(swordOrigin.x < 460, 'West thrust sword origin must sit to the left of attacker');
});

test('getStageDummyFormation keeps 3 piercing targets strictly collinear and inside arena across all 8 directions', () => {
  for (const spec of DIRECTION_SPECS) {
    const sheng = getStageDummyFormation('player_sheng', 460, 250, spec.angle);
    assert.equal(sheng.length, 3);
    const ux = Math.cos(spec.angle);
    const uy = Math.sin(spec.angle);
    for (const p of sheng) {
      assert.ok(p.x >= 68 && p.x <= 852, `${spec.dir} dummy x=${p.x} must fit inside arena`);
      assert.ok(p.y >= 114 && p.y <= 374, `${spec.dir} dummy y=${p.y} must fit inside arena with head clearance`);
      // Perpendicular distance from ray must be ~0 (strictly collinear!)
      const perp = Math.abs((p.x - 460) * -uy + (p.y - 250) * ux);
      assert.ok(perp < 1e-4, `${spec.dir} piercing target must lie strictly on aim ray (perp=${perp})`);
    }
  }
});

test('computeStageActorTrajectory lunges along 2D diagonal and North/West vectors accurately', () => {
  const wolfNW = computeStageActorTrajectory('wolf', 0.42, 460, 250, 280, 120);
  assert.ok(wolfNW.x < 420 && wolfNW.y < 210, `wolf must pounce NW toward target (${wolfNW.x}, ${wolfNW.y})`);
  const boarN = computeStageActorTrajectory('boar', 0.66, 460, 250, 460, 118);
  assert.ok(Math.abs(boarN.x - 460) < 1 && boarN.y < 200, `boar must rush straight North (${boarN.x}, ${boarN.y})`);
});


