#!/usr/bin/env python3
"""
Phase 3: Synthesize 16 bespoke Chinese Opera & Ink-Night 16-bit 44.1kHz mono WAV sound effects
in assets/audio/sfx/ + assets/audio/sfx_manifest.json with precomputed 24-bar peak waveforms.

Zero external dependencies — uses pure-Python modal synthesis (gongs, yunluo, chimes),
FM woodblock/gavel transients, metallic chain harmonics, and filtered pink/bandpass noise.
"""
import json
import math
import os
import random
import struct
import wave

SAMPLE_RATE = 44100
OUT_DIR = "assets/audio/sfx"


def _clamp(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return lo if v < lo else (hi if v > hi else v)


def _normalize(samples: list[float], peak_target: float = 0.88) -> list[float]:
    mx = max((abs(s) for s in samples), default=1e-6)
    if mx < 1e-6:
        return samples
    gain = peak_target / mx
    return [_clamp(s * gain) for s in samples]


def _write_wav_16bit(path: str, samples: list[float]) -> None:
    buf = bytearray(len(samples) * 2)
    for i, s in enumerate(samples):
        iv = int(round(_clamp(s) * 32767.0))
        struct.pack_into("<h", buf, i * 2, iv)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(buf))


def _waveform_bars(samples: list[float], bars: int = 24) -> list[float]:
    n = len(samples)
    if n == 0:
        return [0.0] * bars
    chunk = max(1, n // bars)
    out = []
    for b in range(bars):
        seg = samples[b * chunk : min(n, (b + 1) * chunk)]
        pk = max((abs(x) for x in seg), default=0.0)
        out.append(round(min(1.0, pk), 3))
    return out


def synth_sfx(key: str) -> tuple[list[float], float]:
    rng = random.Random(hash(key) & 0xFFFFFFFF)

    def make_buf(dur: float) -> tuple[int, list[float]]:
        n = int(SAMPLE_RATE * dur)
        return n, [0.0] * n

    if key == "lantern":
        # 提灯焚火：热油嗤燃 + 暖金火球呼啸
        dur = 0.34
        n, out = make_buf(dur)
        lp1 = lp2 = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            u = t / dur
            nz = rng.uniform(-1.0, 1.0)
            lp1 += 0.14 * (nz - lp1)
            lp2 += 0.04 * (nz - lp2)
            crackle = (nz - lp1) * math.exp(-t * 28.0) * 0.45
            whoosh_env = math.sin(min(1.0, u * 1.8) * math.pi) * math.exp(-t * 5.2)
            f = 180.0 + 340.0 * math.sin(u * math.pi * 0.9)
            body = (math.sin(math.tau * f * t) * 0.42 + math.sin(math.tau * f * 1.5 * t) * 0.18) * math.exp(-t * 9.5)
            out[i] = body + lp2 * 1.9 * whoosh_env + crackle
        return _normalize(out, 0.85), dur

    if key == "sword":
        # 武生三穿：寒刃出鞘金属清鸣 + 破空锐斩
        dur = 0.32
        n, out = make_buf(dur)
        lp = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            u = t / dur
            nz = rng.uniform(-1.0, 1.0)
            lp += 0.22 * (nz - lp)
            hp = nz - lp
            slash_env = math.sin(min(1.0, u * 3.0) * math.pi * 0.5) * math.exp(-t * 14.0)
            f_sweep = 1650.0 * math.exp(-t * 7.5) + 280.0
            steel = (
                math.sin(math.tau * 2380.0 * t + 0.8 * math.sin(math.tau * 180.0 * t)) * 0.28 * math.exp(-t * 11.0)
                + math.sin(math.tau * 3590.0 * t) * 0.16 * math.exp(-t * 16.0)
                + math.sin(math.tau * f_sweep * t) * 0.42 * math.exp(-t * 12.0)
            )
            out[i] = steel + hp * 0.65 * slash_env
        return _normalize(out, 0.88), dur

    if key == "sleeve":
        # 青衣水袖：丝绸翻风涟漪 + 云锣泛音清韵
        dur = 0.46
        n, out = make_buf(dur)
        lp1 = lp2 = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            u = t / dur
            nz = rng.uniform(-1.0, 1.0)
            lp1 += 0.16 * (nz - lp1)
            lp2 += 0.05 * (nz - lp2)
            bp = lp1 - lp2
            silk_env = math.sin(math.pi * u) * (0.7 + 0.3 * math.sin(t * 26.0))
            # Delicate yunluo (cloud-gong) chime overtones at 0.05s
            chime = 0.0
            if t >= 0.04:
                ct = t - 0.04
                chime = (
                    math.sin(math.tau * 784.0 * ct) * 0.34 * math.exp(-ct * 6.5)
                    + math.sin(math.tau * 1568.0 * ct) * 0.18 * math.exp(-ct * 9.0)
                    + math.sin(math.tau * 2135.0 * ct) * 0.11 * math.exp(-ct * 12.0)
                )
            out[i] = bp * 2.1 * silk_env + chime
        return _normalize(out, 0.84), dur

    if key == "hit":
        # 重击顿帧：沉浑鼓皮顿击 + 墨气碎裂
        dur = 0.24
        n, out = make_buf(dur)
        lp = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            nz = rng.uniform(-1.0, 1.0)
            lp += 0.18 * (nz - lp)
            f = 195.0 * math.exp(-t * 18.0) + 52.0
            thud = math.sin(math.tau * f * t) * math.exp(-t * 15.0) * 0.85
            crack = (nz - lp) * math.exp(-t * 38.0) * 0.55
            out[i] = thud + crack + lp * math.exp(-t * 20.0) * 0.3
        return _normalize(out, 0.90), dur

    if key == "flip":
        # 双界翻面：阴阳大锣共振 + 水墨撕卷呼啸
        dur = 0.72
        n, out = make_buf(dur)
        lp = 0.0
        # Authentic inharmonic opera gong modal ratios
        modes = [(146.8, 0.48, 2.8), (218.0, 0.32, 3.4), (311.5, 0.24, 4.1), (456.0, 0.18, 5.2), (618.0, 0.12, 6.8)]
        for i in range(n):
            t = i / SAMPLE_RATE
            u = t / dur
            nz = rng.uniform(-1.0, 1.0)
            lp += 0.10 * (nz - lp)
            gong = 0.0
            for mf, amp, dec in modes:
                # Subtle opera gong pitch-bend bloom
                bend = 1.0 - 0.035 * math.exp(-t * 6.0)
                gong += math.sin(math.tau * mf * bend * t) * amp * math.exp(-t * dec)
            veil = lp * 1.4 * math.sin(min(1.0, u * 1.5) * math.pi) * math.exp(-t * 3.0)
            out[i] = gong + veil
        return _normalize(out, 0.88), dur

    if key == "level":
        # 渡魂升阶：五声宫商角徵羽编钟攀升（C5-D5-E5-G5-C6）
        dur = 0.78
        n, out = make_buf(dur)
        notes = [(0.00, 523.25), (0.10, 587.33), (0.20, 659.25), (0.31, 783.99), (0.43, 1046.5)]
        for i in range(n):
            t = i / SAMPLE_RATE
            val = 0.0
            for t0, freq in notes:
                if t >= t0:
                    dt = t - t0
                    env = (1.0 - math.exp(-dt * 120.0)) * math.exp(-dt * 5.2)
                    val += (
                        math.sin(math.tau * freq * dt) * 0.50
                        + math.sin(math.tau * freq * 2.0 * dt) * 0.22 * math.exp(-dt * 4.0)
                        + math.sin(math.tau * freq * 2.98 * dt) * 0.12 * math.exp(-dt * 8.0)
                    ) * env
            out[i] = val
        return _normalize(out, 0.86), dur

    if key == "violation":
        # 禁忌警报：惊堂木脆拍 + 低沉丧钟/煞锣震响
        dur = 0.68
        n, out = make_buf(dur)
        lp = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            nz = rng.uniform(-1.0, 1.0)
            lp += 0.28 * (nz - lp)
            # Crisp wooden clapper (bangzi / jingtangmu) hit at t=0
            clack = (
                math.sin(math.tau * 890.0 * t) * 0.55
                + math.sin(math.tau * 1420.0 * t) * 0.35
                + (nz - lp) * 0.45
            ) * math.exp(-t * 42.0)
            # Deep ominous bronze gong rumble
            gong = (
                math.sin(math.tau * 92.5 * t) * 0.55 * math.exp(-t * 3.1)
                + math.sin(math.tau * 134.0 * t) * 0.36 * math.exp(-t * 3.8)
                + math.sin(math.tau * 197.0 * t) * 0.22 * math.exp(-t * 4.9)
            )
            out[i] = clack + gong
        return _normalize(out, 0.90), dur

    if key == "xp":
        # 墨魄拾取：清脆青玉珠落玉盘
        dur = 0.18
        n, out = make_buf(dur)
        for i in range(n):
            t = i / SAMPLE_RATE
            env = (1.0 - math.exp(-t * 240.0)) * math.exp(-t * 22.0)
            val = (
                math.sin(math.tau * 1046.5 * t) * 0.55
                + math.sin(math.tau * 1568.0 * t) * 0.30 * math.exp(-t * 10.0)
                + math.sin(math.tau * 2637.0 * t) * 0.15 * math.exp(-t * 18.0)
            ) * env
            out[i] = val
        return _normalize(out, 0.80), dur

    if key == "opera_xiaoluo":
        # 京剧小锣：典型向上滑音（tai-yi）清脆戏曲点睛
        dur = 0.54
        n, out = make_buf(dur)
        phase1 = phase2 = phase3 = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            # Classic Peking opera xiaoluo upward pitch-glide (+18% rise!)
            glide = 1.0 + 0.18 * (1.0 - math.exp(-t * 11.0))
            f1 = 560.0 * glide
            f2 = 845.0 * glide
            f3 = 1290.0 * glide
            phase1 += math.tau * f1 / SAMPLE_RATE
            phase2 += math.tau * f2 / SAMPLE_RATE
            phase3 += math.tau * f3 / SAMPLE_RATE
            atk = 1.0 - math.exp(-t * 180.0)
            val = (
                math.sin(phase1) * 0.52 * math.exp(-t * 4.5)
                + math.sin(phase2) * 0.30 * math.exp(-t * 5.8)
                + math.sin(phase3) * 0.18 * math.exp(-t * 8.0)
            ) * atk
            out[i] = val
        return _normalize(out, 0.86), dur

    if key == "magistrate_gavel":
        # 判官惊堂敕令：厚重惊堂木双拍 + 敕令天柱轰鸣
        dur = 0.82
        n, out = make_buf(dur)
        lp = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            nz = rng.uniform(-1.0, 1.0)
            lp += 0.16 * (nz - lp)
            # Heavy mahogany gavel strike at t=0.0
            gavel = (
                math.sin(math.tau * 420.0 * t) * 0.55
                + math.sin(math.tau * 1160.0 * t) * 0.35
                + (nz - lp) * 0.55
            ) * math.exp(-t * 34.0)
            # Sky-judgment crimson seal boom at t=0.14s
            boom = 0.0
            if t >= 0.14:
                bt = t - 0.14
                f_sub = 110.0 * math.exp(-bt * 4.5) + 46.0
                boom = (
                    math.sin(math.tau * f_sub * bt) * 0.65 * math.exp(-bt * 3.4)
                    + math.sin(math.tau * 224.0 * bt) * 0.25 * math.exp(-bt * 4.5)
                    + lp * 0.85 * math.exp(-bt * 5.5)
                )
            out[i] = gavel + boom
        return _normalize(out, 0.90), dur

    if key == "soul_chain":
        # 白无常勾魂赤链：玄铁链环连续甩动铿锵 + 锁魂铁环收紧
        dur = 0.56
        n, out = make_buf(dur)
        link_times = [0.00, 0.045, 0.09, 0.14, 0.20, 0.28, 0.37]
        for i in range(n):
            t = i / SAMPLE_RATE
            val = 0.0
            for idx, t0 in enumerate(link_times):
                if t >= t0:
                    dt = t - t0
                    base_f = 1350.0 + (idx % 3) * 320.0
                    env = math.exp(-dt * 28.0)
                    val += (
                        math.sin(math.tau * base_f * dt) * 0.42
                        + math.sin(math.tau * base_f * 1.47 * dt) * 0.32
                        + math.sin(math.tau * base_f * 2.31 * dt) * 0.20
                    ) * env * (0.7 + 0.3 * (idx / len(link_times)))
            out[i] = val
        return _normalize(out, 0.86), dur

    if key == "oil_refill":
        # 添油续火：热油滴入铜盏嗤啦 + 暖灯蓬然燃起
        dur = 0.52
        n, out = make_buf(dur)
        lp1 = lp2 = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            u = t / dur
            nz = rng.uniform(-1.0, 1.0)
            lp1 += 0.24 * (nz - lp1)
            lp2 += 0.06 * (nz - lp2)
            sizzle = (nz - lp1) * math.exp(-t * 9.0) * 0.55
            # Warm ascending harmonic glow chord (D4-A4-F#5)
            bloom_env = math.sin(min(1.0, u * 1.35) * math.pi) * math.exp(-t * 3.0)
            warm = (
                math.sin(math.tau * 293.66 * t) * 0.38
                + math.sin(math.tau * 440.0 * t) * 0.30
                + math.sin(math.tau * 587.33 * t) * 0.22
            ) * bloom_env
            out[i] = sizzle + lp2 * 0.9 * bloom_env + warm
        return _normalize(out, 0.84), dur

    if key == "ghost_wail":
        # 煞鬼裂魂啸：空灵阴风共振啸鸣 + 幽冥颤音
        dur = 0.62
        n, out = make_buf(dur)
        lp1 = lp2 = 0.0
        ph = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            u = t / dur
            nz = rng.uniform(-1.0, 1.0)
            lp1 += 0.14 * (nz - lp1)
            lp2 += 0.04 * (nz - lp2)
            env = math.sin(math.pi * u) * (1.0 - 0.35 * u)
            freq = (540.0 - 210.0 * u) * (1.0 + 0.045 * math.sin(math.tau * 11.0 * t))
            ph += math.tau * freq / SAMPLE_RATE
            wail = (math.sin(ph) * 0.55 + math.sin(ph * 1.98) * 0.22) * env
            wind = (lp1 - lp2) * 1.6 * env
            out[i] = wail + wind
        return _normalize(out, 0.85), dur

    if key == "jiangshi_stomp":
        # 铜甲僵重跃：沉重石地闷响 + 铜甲护心镜铿锵
        dur = 0.42
        n, out = make_buf(dur)
        lp = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            nz = rng.uniform(-1.0, 1.0)
            lp += 0.12 * (nz - lp)
            f_sub = 135.0 * math.exp(-t * 14.0) + 42.0
            stomp = math.sin(math.tau * f_sub * t) * math.exp(-t * 9.5) * 0.85
            armor = (
                math.sin(math.tau * 710.0 * t) * 0.25
                + math.sin(math.tau * 1120.0 * t) * 0.18
            ) * math.exp(-t * 18.0)
            out[i] = stomp + armor + lp * 0.7 * math.exp(-t * 12.0)
        return _normalize(out, 0.90), dur

    if key == "paper_fan":
        # 白衣异客墨扇：纸扇唰然开合 + 寒风微铃
        dur = 0.36
        n, out = make_buf(dur)
        lp1 = lp2 = 0.0
        for i in range(n):
            t = i / SAMPLE_RATE
            u = t / dur
            nz = rng.uniform(-1.0, 1.0)
            lp1 += 0.28 * (nz - lp1)
            lp2 += 0.08 * (nz - lp2)
            snap = (nz - lp1) * math.exp(-t * 26.0) * 0.72
            flutter = (lp1 - lp2) * 1.6 * math.sin(math.pi * u) * (0.65 + 0.35 * math.sin(t * 44.0))
            bell = math.sin(math.tau * 1760.0 * t) * 0.18 * math.exp(-t * 12.0)
            out[i] = snap + flutter + bell
        return _normalize(out, 0.84), dur

    # night_bell: 更夫惊魂铎：清冷铜铃三摇预警
    dur = 0.64
    n, out = make_buf(dur)
    strikes = [0.00, 0.16, 0.32]
    for i in range(n):
        t = i / SAMPLE_RATE
        val = 0.0
        for idx, t0 in enumerate(strikes):
            if t >= t0:
                dt = t - t0
                amp = 0.85 if idx < 2 else 1.0
                env = (1.0 - math.exp(-dt * 200.0)) * math.exp(-dt * 9.5)
                val += (
                    math.sin(math.tau * 987.77 * dt) * 0.48
                    + math.sin(math.tau * 1975.5 * dt) * 0.26 * math.exp(-dt * 6.0)
                    + math.sin(math.tau * 2793.8 * dt) * 0.16 * math.exp(-dt * 12.0)
                ) * env * amp
        out[i] = val
    return _normalize(out, 0.86), dur


SFX_CATALOG = [
    {"key": "lantern", "name": "提灯焚火", "category": "combat", "desc": "热油嗤燃与暖金火球呼啸（提灯少年普攻）"},
    {"key": "sword", "name": "武生寒刃", "category": "combat", "desc": "长枪/断妄刃出鞘清鸣与破空锐斩（武生三穿）"},
    {"key": "sleeve", "name": "青衣水袖", "category": "combat", "desc": "绸缎翻风涟漪与云锣泛音清韵（青衣旦月斩）"},
    {"key": "hit", "name": "重击顿帧", "category": "combat", "desc": "沉浑鼓皮顿击与墨气受击碎裂"},
    {"key": "flip", "name": "双界翻面", "category": "system", "desc": "阴阳大锣共振与水墨撕卷帷幕"},
    {"key": "level", "name": "渡魂升阶", "category": "system", "desc": "五声宫商角徵羽编钟清音攀升"},
    {"key": "violation", "name": "禁忌警报", "category": "system", "desc": "惊堂木脆拍与低沉煞锣警示"},
    {"key": "xp", "name": "墨魄拾取", "category": "system", "desc": "清脆青玉珠落玉盘（局内自动五声升调）"},
    {"key": "opera_xiaoluo", "name": "京剧小锣", "category": "system", "desc": "戏曲上滑音小锣点睛（青衣旦翻面/连段收招）"},
    {"key": "magistrate_gavel", "name": "判官惊堂敕令", "category": "elite", "desc": "厚重惊堂木拍案与敕令天柱轰鸣（Boss 判官）"},
    {"key": "soul_chain", "name": "白无常勾魂链", "category": "elite", "desc": "玄铁链环连续甩动铿锵与赤印锁魂"},
    {"key": "oil_refill", "name": "添油续火", "category": "system", "desc": "热油入盏嗤啦与祖火庇护暖光升腾"},
    {"key": "ghost_wail", "name": "煞鬼裂魂啸", "category": "elite", "desc": "空灵阴风共振啸鸣（游魂/噬魂煞鬼/幽灯咒师）"},
    {"key": "jiangshi_stomp", "name": "铜甲僵重跃", "category": "elite", "desc": "沉重震地闷响与青铜甲片铿锵（行尸/铜甲僵/山魈）"},
    {"key": "paper_fan", "name": "素衣墨扇", "category": "combat", "desc": "折扇唰然开合与寒风纸蝶微铃（白衣异客）"},
    {"key": "night_bell", "name": "更夫惊魂铎", "category": "system", "desc": "清冷铜铃三摇破戒预警"},
]


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    manifest_items = []
    for item in SFX_CATALOG:
        key = item["key"]
        samples, dur = synth_sfx(key)
        fname = f"sfx_{key}.wav"
        fpath = os.path.join(OUT_DIR, fname)
        _write_wav_16bit(fpath, samples)
        bars = _waveform_bars(samples, 24)
        manifest_items.append({
            "key": key,
            "id": f"sfx_{key}",
            "name": item["name"],
            "category": item["category"],
            "file": f"audio/sfx/{fname}",
            "res_path": f"res://assets/audio/sfx/{fname}",
            "duration_ms": int(round(dur * 1000)),
            "sample_rate": SAMPLE_RATE,
            "waveform": bars,
            "desc": item["desc"],
        })
        print(f"[SFX] {fname:26s} {int(round(dur*1000)):3d}ms  {os.path.getsize(fpath)//1024:2d}KB  {item['name']}")

    out_manifest = "assets/audio/sfx_manifest.json"
    with open(out_manifest, "w", encoding="utf-8") as mf:
        json.dump({
            "version": "1.0",
            "format": "PCM 16-bit 44100Hz Mono WAV",
            "items": manifest_items,
        }, mf, indent=2, ensure_ascii=False)
    print(f"[DONE] Generated {len(manifest_items)} WAV SFX -> {out_manifest}")


if __name__ == "__main__":
    main()
