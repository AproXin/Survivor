import { describe, it } from 'node:test';
import assert from 'node:assert/strict';
import {
  SYSTEM_VFX_SPECS,
  getSystemVfxSpec,
  isSystemVfxVermilionAllowed,
} from './systemVfxEngine';
import { getActorPixelFxPalette } from './pixelFxEngine';
import { getStageDummyFormation, isVermilionAllowed } from './vfxMath';

describe('Phase 1: 15-Actor Roster Palette Lock & Formation Geometry', () => {
  it('enforces Zero-Vermilion on wisp_caster and white_stranger while allowing elites/punisher', () => {
    assert.equal(isVermilionAllowed('wisp_caster'), false);
    assert.equal(isVermilionAllowed('white_stranger'), false);
    assert.equal(getActorPixelFxPalette('wisp_caster').usesVermilion, false);
    assert.equal(getActorPixelFxPalette('white_stranger').usesVermilion, false);

    assert.equal(isVermilionAllowed('elite_ghost'), true);
    assert.equal(isVermilionAllowed('elite_jiangshi'), true);
    assert.equal(isVermilionAllowed('punisher'), true);
    assert.equal(getActorPixelFxPalette('elite_ghost').usesVermilion, true);
    assert.equal(getActorPixelFxPalette('elite_jiangshi').usesVermilion, true);
    assert.equal(getActorPixelFxPalette('punisher').usesVermilion, true);
  });

  it('assigns straight piercing line to punisher and tight AoE cluster to elite_ghost & elite_jiangshi', () => {
    const punisherDummies = getStageDummyFormation('punisher');
    assert.equal(punisherDummies.length, 3);
    assert.equal(punisherDummies[0].y, punisherDummies[1].y);
    assert.equal(punisherDummies[1].y, punisherDummies[2].y);

    const eliteCluster = getStageDummyFormation('elite_jiangshi');
    assert.equal(eliteCluster.length, 3);
    assert.equal(eliteCluster[1].x, 646);
  });
});

describe('Phase 3: Core Gameplay System PixelFX Registry', () => {
  it('defines all 6 core system PixelFX specs with positive durations and baked asset paths', () => {
    assert.equal(SYSTEM_VFX_SPECS.length, 6);
    for (const spec of SYSTEM_VFX_SPECS) {
      assert.ok(spec.duration > 0.5 && spec.duration < 1.5);
      assert.ok(spec.bakedFile.startsWith('vfx/sys_'));
      assert.equal(getSystemVfxSpec(spec.id).id, spec.id);
    }
  });

  it('restricts vermilion strictly to taboo_warning among system effects', () => {
    assert.equal(isSystemVfxVermilionAllowed('taboo_warning'), true);
    assert.equal(isSystemVfxVermilionAllowed('flip_yang_sheng'), false);
    assert.equal(isSystemVfxVermilionAllowed('flip_yin_dan'), false);
    assert.equal(isSystemVfxVermilionAllowed('realm_shift'), false);
    assert.equal(isSystemVfxVermilionAllowed('lantern_refill'), false);
    assert.equal(isSystemVfxVermilionAllowed('levelup_pickup'), false);
  });
});
