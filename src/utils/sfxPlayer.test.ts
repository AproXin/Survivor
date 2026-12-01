import assert from 'node:assert/strict';
import { describe, it } from 'node:test';
import {
  ALL_SFX_KEYS,
  computeSfxPlaybackRate,
  evaluateStrikeSfxEvents,
  getActorSfxKey,
  getActorSfxSchedule,
  getSfxUrl,
  getSystemVfxSfxKey,
} from './sfxPlayer';
import { SYSTEM_VFX_SPECS } from './systemVfxEngine';

describe('Phase 3: Chinese Opera & Ink-Night 16-Pack SFX Registry & Frame-Locked Sync', () => {
  it('maps all 15 characters to valid SFX keys and dual-phase schedules in the 16-pack', () => {
    const actors = [
      'player_mortal',
      'player_sheng',
      'player_dan',
      'wolf',
      'boar',
      'treant',
      'shanxiao',
      'ghost',
      'jiangshi',
      'wisp_caster',
      'elite_ghost',
      'elite_jiangshi',
      'punisher',
      'boss_magistrate',
      'white_stranger',
    ];
    for (const actor of actors) {
      const sfx = getActorSfxKey(actor);
      assert.ok(ALL_SFX_KEYS.includes(sfx), `${actor} mapped to invalid SFX key ${sfx}`);
      assert.match(getSfxUrl(sfx), /^\/assets\/audio\/sfx\/sfx_[a-z_]+\.wav$/);

      const sched = getActorSfxSchedule(actor);
      assert.ok(ALL_SFX_KEYS.includes(sched.hit.key), `${actor} hit SFX invalid`);
      if (sched.cast) {
        assert.ok(ALL_SFX_KEYS.includes(sched.cast.key), `${actor} cast SFX invalid`);
        assert.ok(sched.cast.triggerFrac > 0 && sched.cast.triggerFrac < 0.25);
      }
    }
    assert.equal(getActorSfxKey('punisher'), 'soul_chain');
    assert.equal(getActorSfxKey('boss_magistrate'), 'magistrate_gavel');
    assert.equal(getActorSfxKey('white_stranger'), 'paper_fan');
    assert.equal(getActorSfxSchedule('boss_magistrate').hit.key, 'magistrate_gavel');
    assert.equal(getActorSfxSchedule('player_dan').hit.key, 'opera_xiaoluo');
  });

  it('maps all 6 core system mechanisms to valid distinct SFX cues', () => {
    const mapped = new Set<string>();
    for (const spec of SYSTEM_VFX_SPECS) {
      const sfx = getSystemVfxSfxKey(spec.id);
      assert.ok(ALL_SFX_KEYS.includes(sfx), `${spec.id} mapped to invalid SFX key ${sfx}`);
      mapped.add(sfx);
    }
    assert.equal(mapped.size, SYSTEM_VFX_SPECS.length);
    assert.equal(getSystemVfxSfxKey('flip_yin_dan'), 'opera_xiaoluo');
    assert.equal(getSystemVfxSfxKey('lantern_refill'), 'oil_refill');
  });

  it('frame-locks cast and hit cues strictly to strike elapsed & hitTime without firing prematurely at t=0', () => {
    const sched = getActorSfxSchedule('player_mortal'); // cast at 0.12 * 0.84 = 0.1008s, hit at 0.44s
    const state = { castSfxTriggered: false, hitSfxTriggered: false };

    const t0 = evaluateStrikeSfxEvents(state, sched, 0, 0.84, 0.44);
    assert.equal(t0.fireCast, false, 'must NOT fire cast SFX prematurely at t=0');
    assert.equal(t0.fireHit, false, 'must NOT fire hit SFX prematurely at t=0');

    const tCast = evaluateStrikeSfxEvents(state, sched, 0.11, 0.84, 0.44);
    assert.equal(tCast.fireCast, true, 'must fire cast SFX when visual cast begins');
    assert.equal(tCast.fireHit, false, 'must NOT fire hit SFX before hitTime');
    state.castSfxTriggered = true;

    const tMid = evaluateStrikeSfxEvents(state, sched, 0.35, 0.84, 0.44);
    assert.equal(tMid.fireCast, false, 'cast SFX fires once only');
    assert.equal(tMid.fireHit, false, 'hit SFX waits strictly for hitTime');

    const tHit = evaluateStrikeSfxEvents(state, sched, 0.44, 0.84, 0.44);
    assert.equal(tHit.fireCast, false);
    assert.equal(tHit.fireHit, true, 'hit SFX must fire strictly at hitTime');
  });

  it('adapts playbackRate smoothly across 1x, 0.5x, and 0.25x slow-motion scales', () => {
    assert.equal(computeSfxPlaybackRate(1), 1.0);
    assert.equal(computeSfxPlaybackRate(0.5), 0.82);
    assert.equal(computeSfxPlaybackRate(0.25), 0.68);
  });
});
