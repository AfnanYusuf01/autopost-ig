"""
Skill 3a: 100% Zero-API-Key Audio & Timing Engine
- AI Voice: Expressive per-scene `edge-tts` (id-ID-ArdiNeural / id-ID-GadisNeural) with tuned rate & pitch + exact WordBoundary timestamps
- User Voice Note: Converts Telegram .ogg/.wav/.mp3 -> optional local `faster-whisper` word timestamps (proportional fallback if not installed)
- BGM: 3 style-matched dynamic soundtracks (upbeat_tech 116 BPM, brutalist_groove 108 BPM, dark_cyber 122 BPM)
- SFX: Frame-synced bass whooshes, pops, mechanical clicks, and chimes
"""
import asyncio
import math
import re
import subprocess
import wave
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

import numpy as np

from bot.config import Config

FPS = 30
SR = 44100


def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _match_highlights(tokens: list[str], highlights: list[str]) -> list[bool]:
    if not highlights:
        return [False] * len(tokens)
    tok_n = [_norm(t) for t in tokens]
    flags = [False] * len(tokens)
    for phrase in highlights:
        parts = [_norm(p) for p in phrase.split() if _norm(p)]
        if not parts:
            continue
        k = len(parts)
        matched = False
        for i in range(len(tok_n) - k + 1):
            if tok_n[i : i + k] == parts:
                for j in range(k):
                    flags[i + j] = True
                matched = True
        if not matched and len(parts) == 1:
            for i, tn in enumerate(tok_n):
                if tn == parts[0]:
                    flags[i] = True
    return flags


def _write_wav(path: Path, samples: np.ndarray, stereo: bool = False) -> None:
    clipped = np.clip(samples, -1.0, 1.0)
    int16 = (clipped * 32767.0).astype(np.int16)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2 if stereo else 1)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(int16.tobytes())


def _to_mono_44k(src: Path, dst: Path) -> np.ndarray:
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(src), "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(dst)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    with wave.open(str(dst), "rb") as wf:
        raw = wf.readframes(wf.getnframes())
    pcm = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    nz = np.where(np.abs(pcm) > 0.008)[0]
    if len(nz) > 0:
        st = max(0, int(nz[0] - 0.04 * SR))
        en = min(len(pcm), int(nz[-1] + 0.08 * SR))
        pcm = pcm[st:en]
    fade = min(int(0.014 * SR), len(pcm) // 4)
    if fade > 0:
        pcm[:fade] *= np.linspace(0.0, 1.0, fade)
        pcm[-fade:] *= np.linspace(1.0, 0.0, fade)
    return pcm


EMOTION_PROSODY: dict[str, tuple[int, int]] = {
    # (base_rate_pct, base_pitch_hz) — real audible contrast across emotional arc!
    "shock": (18, 7),
    "suspense": (-10, -6),
    "hype": (14, 6),
    "deadpan": (-5, -4),
    "urgent": (19, 4),
    "warm": (4, 1),
}

DEFAULT_EMOTION_ARC = ("shock", "suspense", "hype", "deadpan", "urgent", "hype", "warm")
DEFAULT_TRANSITION_ARC = ("slam_zoom", "glitch_cut", "whip_left", "flip_up", "whip_right", "slam_zoom", "zoom_through")
DEFAULT_LAYOUT_ARC = ("spotlight_impact", "alert_banner", "classic", "kinetic_quote", "classic", "split_screen", "classic")


def _split_clauses(text: str) -> list[str]:
    """Split multi-sentence narration into clauses when >= 2 substantial sentences exist."""
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text.strip()) if p.strip()]
    if len(parts) <= 1:
        return [text.strip()]
    # Merge tiny (<3 words) fragments into neighbors so TTS rhythm never sounds choppy
    merged: list[str] = []
    for p in parts:
        if merged and (len(p.split()) < 3 or len(merged[-1].split()) < 3):
            merged[-1] = f"{merged[-1]} {p}"
        else:
            merged.append(p)
    return merged


def _prosody_for_emotion(emotion: str, clause_text: str, is_first_clause: bool) -> tuple[str, str]:
    base_r, base_p = EMOTION_PROSODY.get(emotion, (6, 1))
    r, p = base_r, base_p
    ct = clause_text.strip()
    if ct.endswith("?"):
        p += 3
        r -= 2
    elif ct.endswith("!"):
        p += 3
        r += 5
    elif is_first_clause and emotion in ("hype", "urgent"):
        r -= 3
    r = max(-18, min(28, r))
    p = max(-10, min(12, p))
    return (f"{r:+d}%", f"{p:+d}Hz")


async def _edge_tts_synth(scenes: list[dict[str, Any]], voice_name: str, tmp_dir: Path) -> tuple[np.ndarray, list[dict[str, Any]]]:
    import edge_tts

    lead_s = 0.22
    cur_s = lead_s
    chunks = [np.zeros(int(lead_s * SR), dtype=np.float32)]
    word_infos: list[dict[str, Any]] = []

    for idx, sc in enumerate(scenes):
        emotion = str(sc.get("emotion") or DEFAULT_EMOTION_ARC[idx % len(DEFAULT_EMOTION_ARC)])
        clauses = _split_clauses(sc["narration"])

        for c_idx, clause in enumerate(clauses):
            rate, pitch = _prosody_for_emotion(emotion, clause, c_idx == 0)
            mp3_p = tmp_dir / f"edge_{sc['id']}_c{c_idx}.mp3"
            wav_p = tmp_dir / f"edge_{sc['id']}_c{c_idx}.wav"

            bnds: list[dict[str, Any]] = []
            last_err: Exception | None = None
            for attempt in range(4):
                use_pitch = attempt < 2
                try:
                    kwargs: dict[str, Any] = {"rate": rate, "boundary": "WordBoundary"}
                    if use_pitch:
                        kwargs["pitch"] = pitch
                    comm = edge_tts.Communicate(clause, voice_name, **kwargs)
                    bnds = []
                    buf = bytearray()

                    async def _stream_once() -> None:
                        async for ch in comm.stream():
                            if ch["type"] == "audio":
                                buf.extend(ch["data"])
                            elif ch["type"] == "WordBoundary":
                                s = ch["offset"] / 10_000_000.0
                                d = max(0.08, ch["duration"] / 10_000_000.0)
                                bnds.append({"text": ch["text"], "startS": cur_s + s, "endS": cur_s + s + d})

                    await asyncio.wait_for(_stream_once(), timeout=25.0)
                    if len(buf) < 1500:
                        raise RuntimeError("Empty edge-tts audio")
                    mp3_p.write_bytes(buf)
                    await asyncio.sleep(0.28)
                    break
                except Exception as exc:
                    last_err = exc
                    await asyncio.sleep(1.1 * (attempt + 1))
            else:
                raise RuntimeError(f"edge-tts gagal pada {sc['id']} c{c_idx}: {last_err}")

            subprocess.run(
                ["ffmpeg", "-y", "-i", str(mp3_p), "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(wav_p)],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            with wave.open(str(wav_p), "rb") as wf:
                pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            nz = np.where(np.abs(pcm) > 0.008)[0]
            if len(nz) > 0:
                pcm = pcm[max(0, int(nz[0] - 0.02 * SR)) : min(len(pcm), int(nz[-1] + 0.07 * SR))]
            chunks.append(pcm)
            word_infos.extend(bnds)

            is_last_clause = c_idx == len(clauses) - 1
            if not is_last_clause:
                gap_s = 0.24 if emotion in ("suspense", "deadpan") else 0.11
            else:
                next_em = str(scenes[idx + 1].get("emotion") or "") if idx + 1 < len(scenes) else ""
                if next_em in ("shock", "deadpan"):
                    gap_s = 0.36  # Dramatic silent beat before boom/scratch!
                elif next_em == "suspense":
                    gap_s = 0.30
                elif emotion == "urgent":
                    gap_s = 0.10
                else:
                    gap_s = 0.20
            chunks.append(np.zeros(int(gap_s * SR), dtype=np.float32))
            cur_s += len(pcm) / SR + gap_s

    chunks.append(np.zeros(int(0.45 * SR), dtype=np.float32))
    return np.concatenate(chunks), word_infos


def _local_whisper_words(cfg: Config, wav_path: Path) -> list[dict[str, Any]]:
    """Optional 100% local word timestamps for user Voice Notes via faster-whisper."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return []
    try:
        model = WhisperModel(cfg.whisper_model, device="cpu", compute_type="int8")
        segments, _ = model.transcribe(str(wav_path), language="id", word_timestamps=True)
        out = []
        for seg in segments:
            for w in seg.words or []:
                out.append({"text": w.word.strip(), "startS": float(w.start), "endS": max(float(w.start) + 0.06, float(w.end))})
        return out
    except Exception:
        return []


def _align_words(disp_entries: list[dict[str, Any]], stt_words: list[dict[str, Any]], start_s: float, end_s: float) -> list[dict[str, Any]]:
    n = len(disp_entries)
    assigned_s: list[float | None] = [None] * n
    assigned_e: list[float | None] = [None] * n

    if stt_words:
        sm = SequenceMatcher(None, [_norm(e["word"]) for e in disp_entries], [_norm(w["text"]) for w in stt_words], autojunk=False)
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == "equal":
                for k in range(i2 - i1):
                    assigned_s[i1 + k] = stt_words[j1 + k]["startS"]
                    assigned_e[i1 + k] = stt_words[j1 + k]["endS"]
            elif tag == "replace" and j2 > j1:
                sp_s, sp_e = stt_words[j1]["startS"], stt_words[j2 - 1]["endS"]
                cnt = max(1, i2 - i1)
                step = (sp_e - sp_s) / cnt
                for k in range(cnt):
                    assigned_s[i1 + k] = sp_s + k * step
                    assigned_e[i1 + k] = sp_s + (k + 0.92) * step

    known = [i for i in range(n) if assigned_s[i] is not None]
    if not known:
        dur = max(0.5, end_s - start_s - 0.1)
        weights = [max(2, len(_norm(e["word"]))) for e in disp_entries]
        tot = sum(weights) or 1
        cur = start_s + 0.04
        for i, w in enumerate(weights):
            d = dur * (w / tot)
            assigned_s[i], assigned_e[i] = cur, cur + d * 0.9
            cur += d
    else:
        fk = known[0]
        if fk > 0:
            t_end = assigned_s[fk] or start_s
            t_beg = max(start_s, min(start_s + 0.04, t_end - 0.12 * fk))
            step = max(0.06, (t_end - t_beg) / fk)
            for i in range(fk):
                assigned_s[i], assigned_e[i] = t_beg + i * step, t_beg + (i + 0.9) * step
        lk = known[-1]
        if lk < n - 1:
            t_beg = assigned_e[lk] or start_s
            rem = n - 1 - lk
            step = max(0.10, (max(t_beg + 0.14 * rem, end_s - 0.06) - t_beg) / rem)
            for off in range(1, rem + 1):
                assigned_s[lk + off], assigned_e[lk + off] = t_beg + (off - 1) * step, t_beg + (off - 0.1) * step
        for a, b in zip(known, known[1:]):
            if b - a > 1:
                t_beg = assigned_e[a] or start_s
                t_end = max(t_beg + 0.08 * (b - a - 1), assigned_s[b] or t_beg)
                cnt = b - a - 1
                step = (t_end - t_beg) / cnt
                for k in range(cnt):
                    assigned_s[a + 1 + k], assigned_e[a + 1 + k] = t_beg + k * step, t_beg + (k + 0.9) * step

    out = []
    prev_f = 0
    for i, e in enumerate(disp_entries):
        sf = max(prev_f, int(round((assigned_s[i] or 0.0) * FPS)))
        ef = max(sf + 2, int(round((assigned_e[i] or 0.08) * FPS)))
        prev_f = sf
        out.append({"word": e["word"], "startFrame": sf, "endFrame": ef, "lineId": e["lineId"], "sceneId": e["sceneId"], "highlight": e["highlight"]})
    return out


def _m2f(m: float) -> float:
    return 440.0 * (2.0 ** ((m - 69.0) / 12.0))


def _synth_bgm_for_style(style: str, duration_s: float) -> np.ndarray:
    n = int(duration_s * SR)
    left = np.zeros(n, dtype=np.float32)
    right = np.zeros(n, dtype=np.float32)
    rng = np.random.default_rng(404)

    if style == "dark_terminal":
        bpm = 122.0
        chords = [[45, 52, 55, 60], [41, 48, 52, 57], [48, 55, 59, 64], [43, 50, 55, 59]]
        roots = [33, 29, 36, 31]
    elif style == "neo_brutalist":
        bpm = 108.0
        chords = [[50, 57, 60, 64], [43, 50, 55, 59], [48, 55, 59, 62], [45, 52, 55, 60]]
        roots = [38, 31, 36, 33]
    else:
        bpm = 116.0
        chords = [[48, 55, 59, 62, 64], [50, 57, 62, 64, 66], [47, 54, 57, 62, 66], [40, 52, 55, 59, 66]]
        roots = [36, 38, 35, 28]

    beat_s = 60.0 / bpm
    bar_s = beat_s * 4.0

    def add(st_s: float, sig: np.ndarray, pan: float = 0.5, gain: float = 1.0):
        st = int(st_s * SR)
        if 0 <= st < n:
            L = min(len(sig), n - st)
            left[st : st + L] += sig[:L] * gain * (1.0 - pan * 0.48)
            right[st : st + L] += sig[:L] * gain * (0.52 + pan * 0.48)

    for bar in range(int(math.ceil(duration_s / bar_s))):
        t0 = bar * bar_s
        chord = chords[bar % 4]
        root = roots[bar % 4]
        for ob, vel, db in [(0.0, 0.22, 1.8), (1.5, 0.16, 1.2), (2.75, 0.17, 1.3)]:
            L = int(db * beat_s * SR)
            t = np.arange(L, dtype=np.float32) / SR
            env = (1.0 - np.exp(-t * 36.0)) * np.exp(-t * 1.6)
            for idx, midi in enumerate(chord):
                f = _m2f(midi)
                if style == "dark_terminal":
                    sig = (np.sin(2 * np.pi * f * t) + 0.35 * np.tanh(2.5 * np.sin(2 * np.pi * f * 2 * t))) * env * vel * 0.38
                else:
                    sig = (0.72 * np.sin(2 * np.pi * f * t) + 0.24 * np.sin(2 * np.pi * f * 2 * t) * np.exp(-t * 3.0)) * env * vel * 0.48
                add(t0 + ob * beat_s, sig, pan=0.25 + 0.5 * idx / max(1, len(chord) - 1))
        for i in range(8):
            L = int(0.24 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            f = _m2f(chord[i % len(chord)] + 12)
            add(t0 + i * 0.5 * beat_s, np.sin(2 * np.pi * f * t) * np.exp(-t * (10.0 if style == "dark_terminal" else 8.0)) * 0.085, pan=0.25 if i % 2 == 0 else 0.75)
        for ob, semi, kv in [(0.0, 0, 0.30), (0.75, 12, 0.16), (1.5, 0, 0.22), (2.5, 0, 0.26), (3.5, 7, 0.18)]:
            L = int(0.45 * beat_s * SR)
            t = np.arange(L, dtype=np.float32) / SR
            fb = _m2f(root + semi)
            add(t0 + ob * beat_s, (0.76 * np.sin(2 * np.pi * fb * t) + 0.24 * np.sin(4 * np.pi * fb * t)) * (1.0 - np.exp(-t * 45.0)) * np.exp(-t * 4.2) * kv, pan=0.5)
        for kb, kv in [(0.0, 0.44), (1.5, 0.28), (2.0, 0.38), (3.5, 0.24)]:
            L = int(0.18 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            fk = 132.0 * np.exp(-t * 28.0) + 48.0
            add(t0 + kb * beat_s, np.sin(2 * np.pi * np.cumsum(fk) / SR) * np.exp(-t * 15.0) * kv, pan=0.5)
        for rb in [1.0, 3.0]:
            L = int(0.095 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            ns = rng.standard_normal(L).astype(np.float32)
            add(t0 + rb * beat_s, (np.diff(ns, prepend=0.0) * np.exp(-t * 68.0) * 0.28 + np.sin(2 * np.pi * 820.0 * t) * np.exp(-t * 88.0) * 0.14), pan=0.52)
        for i in range(16):
            L = int(0.032 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            ns = rng.standard_normal(L).astype(np.float32)
            add(t0 + i * 0.25 * beat_s, np.diff(ns, prepend=0.0) * np.exp(-t * 95.0) * (0.065 if i % 4 == 2 else (0.044 if i % 2 == 0 else 0.025)), pan=0.35 + (i % 2) * 0.3)

    fi, fo = min(int(0.16 * SR), n), min(int(1.4 * SR), n)
    left[:fi] *= np.linspace(0, 1, fi)
    right[:fi] *= np.linspace(0, 1, fi)
    left[-fo:] *= np.linspace(1, 0, fo)
    right[-fo:] *= np.linspace(1, 0, fo)
    st = np.stack([left, right], axis=1)
    return st * (0.85 / (float(np.max(np.abs(st))) or 1.0))


def _synth_sfx(duration_s: float, events: list[dict[str, Any]]) -> np.ndarray:
    n = int(duration_s * SR)
    out = np.zeros((n, 2), dtype=np.float32)
    rng = np.random.default_rng(909)

    def add(st_s: float, sig: np.ndarray, pan: float = 0.5, gain: float = 1.0):
        st = int(st_s * SR)
        if 0 <= st < n:
            L = min(len(sig), n - st)
            out[st : st + L, 0] += sig[:L] * gain * (1.0 - pan * 0.45)
            out[st : st + L, 1] += sig[:L] * gain * (0.55 + pan * 0.45)

    for ev in events:
        ts = ev["frame"] / FPS
        kind = ev["type"]
        if kind == "whoosh":
            L = int(0.36 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            ns = rng.standard_normal(L).astype(np.float32)
            env = np.sin(np.pi * t / 0.36) ** 1.6
            sub = np.sin(2 * np.pi * (145 * np.exp(-t * 8) + 46) * t) * env * 0.4
            add(ts, (np.convolve(ns, np.ones(18) / 18, mode="same") * 0.45 + sub), gain=0.68)
        elif kind == "pop":
            L = int(0.095 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            f = 300 + 420 * np.exp(-t * 42)
            add(ts, np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 34) * 0.52, gain=0.58)
        elif kind == "click":
            L = int(0.075 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            ns = rng.standard_normal(L).astype(np.float32)
            add(ts, (np.diff(ns, prepend=0) * np.exp(-t * 200) * 0.55 + np.sin(2 * np.pi * 2100 * t) * np.exp(-t * 160) * 0.42), gain=0.88)
        elif kind == "boom":
            # Deep Vine-Boom / sub-bass shock impact drop
            L = int(0.95 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            f = 112.0 * np.exp(-t * 9.5) + 34.0
            raw_sig = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 3.1)
            punch = np.tanh(raw_sig * 2.4) * 0.85
            add(ts, punch, gain=0.98)
        elif kind == "riser":
            # Upward tension riser building into a big reveal
            L = int(1.05 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            prog = t / 1.05
            f = 180.0 + 960.0 * (prog ** 2.2)
            ns = rng.standard_normal(L).astype(np.float32)
            sw = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.22
            noise = np.diff(ns, prepend=0.0) * 0.16
            add(ts, (sw + noise) * (prog ** 1.8), gain=0.62)
        elif kind == "scratch":
            # Quick vinyl record-scratch interrupt
            L = int(0.22 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            f = 190.0 + 1080.0 * np.sin(np.pi * t / 0.22)
            ns = rng.standard_normal(L).astype(np.float32)
            sig = (np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.44 + np.diff(ns, prepend=0.0) * 0.22) * np.sin(np.pi * t / 0.22)
            add(ts, sig, gain=0.72)
        elif kind == "alert":
            # 2-tone urgent breaking-news ping
            L = int(0.14 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            p1 = np.sin(2 * np.pi * 880.0 * t) * np.exp(-t * 14.0) * 0.45
            p2 = np.sin(2 * np.pi * 1174.66 * t) * np.exp(-t * 14.0) * 0.45
            add(ts, p1, gain=0.62)
            add(ts + 0.16, p2, gain=0.62)
        elif kind == "rimshot":
            L1 = int(0.08 * SR)
            t1 = np.arange(L1, dtype=np.float32) / SR
            snare = (np.sin(2 * np.pi * 190 * t1) * 0.45 + rng.standard_normal(L1).astype(np.float32) * 0.35) * np.exp(-t1 * 32)
            add(ts, snare, gain=0.55)
            add(ts + 0.12, snare * 0.85, gain=0.55)
            L2 = int(0.32 * SR)
            t2 = np.arange(L2, dtype=np.float32) / SR
            cym = np.diff(rng.standard_normal(L2).astype(np.float32), prepend=0.0) * np.exp(-t2 * 10.0) * 0.28
            add(ts + 0.24, cym, gain=0.55)
        elif kind == "boing":
            L = int(0.28 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            f = 240.0 + 180.0 * np.sin(2 * np.pi * 16.0 * t) * np.exp(-t * 5.0) + 140.0 * t
            add(ts, np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 8.5) * 0.55, gain=0.52)
        elif kind == "chime":
            L = int(0.95 * SR)
            t = np.arange(L, dtype=np.float32) / SR
            sig = np.zeros(L, dtype=np.float32)
            for idx, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
                dt = np.maximum(0.0, t - idx * 0.04)
                sig += np.sin(2 * np.pi * f * dt) * np.exp(-dt * 3.6) * (t >= idx * 0.04) * 0.18
            add(ts, sig, gain=0.68)

    peak = float(np.max(np.abs(out))) or 1.0
    if peak > 0.95:
        out *= 0.92 / peak
    return out


def build_audio_and_render_job(
    cfg: Config,
    director_job: dict[str, Any],
    out_audio_mp3: Path,
    voice_file: Path | None = None,
    voice_name: str | None = None,
) -> tuple[dict[str, Any], str]:
    tmp_dir = out_audio_mp3.parent / "_tmp_studio"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    scenes = director_job["scenes"]

    if voice_file and voice_file.exists():
        wav_in = tmp_dir / "user_voice.wav"
        pcm = _to_mono_44k(voice_file, wav_in)
        voice_full = np.concatenate([np.zeros(int(0.18 * SR), dtype=np.float32), pcm, np.zeros(int(0.8 * SR), dtype=np.float32)])
        stt_words = _local_whisper_words(cfg, wav_in)
        voice_used = f"user_voice:{voice_file.name}" + ("+whisper" if stt_words else "+proportional")
    else:
        chosen_voice = voice_name or cfg.edge_tts_voice
        voice_full, stt_words = asyncio.run(_edge_tts_synth(scenes, chosen_voice, tmp_dir))
        voice_used = f"edge-tts:{chosen_voice}"

    total_frames = int(math.ceil((len(voice_full) / SR) * FPS))
    target_n = int(round((total_frames / FPS) * SR))
    voice_full = np.pad(voice_full, (0, max(0, target_n - len(voice_full))))[:target_n]
    voice_wav = tmp_dir / "voice_full.wav"
    _write_wav(voice_wav, voice_full, stereo=False)

    disp_entries = []
    for sc in scenes:
        tokens = sc["narration"].split()
        hl = _match_highlights(tokens, sc.get("highlights", []))
        for tok, is_hl in zip(tokens, hl):
            disp_entries.append({"word": tok, "lineId": sc["id"], "sceneId": sc["id"], "highlight": bool(is_hl)})

    all_words = _align_words(disp_entries, stt_words, 0.20, max(1.0, len(voice_full) / SR - 0.80))

    click_frames = []
    scenes_out = []
    for s_idx, sc in enumerate(scenes):
        sw = [w for w in all_words if w["sceneId"] == sc["id"]]
        if sc["cardType"] == "click_steps":
            click_frames = [w["startFrame"] for w in sw if _norm(w["word"]) == "klik"][:3]
        if s_idx == 0:
            sf = 0
        else:
            prev_sw = [w for w in all_words if w["sceneId"] == scenes[s_idx - 1]["id"]]
            prev_last = prev_sw[-1]["endFrame"] if prev_sw else 0
            sf = max(prev_last, (prev_last + (sw[0]["startFrame"] if sw else prev_last)) // 2)
        if s_idx == len(scenes) - 1:
            ef = total_frames
        else:
            next_sw = [w for w in all_words if w["sceneId"] == scenes[s_idx + 1]["id"]]
            next_first = next_sw[0]["startFrame"] if next_sw else sf + 30
            last_end = sw[-1]["endFrame"] if sw else sf + 20
            ef = min(next_first, (last_end + next_first) // 2 + 1)
        if ef <= sf:
            ef = sf + 30
        emotion = str(sc.get("emotion") or DEFAULT_EMOTION_ARC[s_idx % len(DEFAULT_EMOTION_ARC)])
        transition = str(sc.get("transition") or DEFAULT_TRANSITION_ARC[s_idx % len(DEFAULT_TRANSITION_ARC)])
        layout = str(sc.get("layout") or ("classic" if sc["cardType"] == "outro_cta" else DEFAULT_LAYOUT_ARC[s_idx % len(DEFAULT_LAYOUT_ARC)]))
        if sc["cardType"] == "outro_cta":
            layout = "classic"
        scenes_out.append({
            "id": sc["id"],
            "mode": sc["mode"],
            "pip": sc["pip"],
            "eyebrow": sc.get("eyebrow"),
            "serifLead": sc.get("serifLead"),
            "headline": sc.get("headline"),
            "subPill": sc.get("subPill"),
            "startFrame": sf,
            "endFrame": ef,
            "cardType": sc["cardType"],
            "cardData": sc.get("cardData", {}),
            "emotion": emotion,
            "transition": transition,
            "layout": layout,
        })

    sfx_events = []
    for i, sc in enumerate(scenes_out):
        em = sc["emotion"]
        sf = sc["startFrame"]
        ef = sc["endFrame"]
        if i > 0:
            if em == "shock":
                sfx_events.append({"frame": max(0, sf - 30), "type": "riser"})
                sfx_events.append({"frame": sf, "type": "boom"})
            elif em == "deadpan":
                sfx_events.append({"frame": max(0, sf - 2), "type": "scratch"})
            elif em in ("suspense", "urgent") or sc["layout"] == "alert_banner":
                sfx_events.append({"frame": sf, "type": "whoosh"})
                sfx_events.append({"frame": sf + 2, "type": "alert"})
            else:
                sfx_events.append({"frame": sf, "type": "whoosh"})
        else:
            # Instant hook impact on frame 0 so viewers never scroll past!
            sfx_events.append({"frame": 0, "type": "boom"})

        if em == "deadpan" and ef - sf > 36:
            sfx_events.append({"frame": max(sf + 12, ef - 22), "type": "rimshot"})
        elif sc["cardType"] in ("big_metric", "outro_cta"):
            sfx_events.append({"frame": sf + 14, "type": "chime"})
        elif em == "hype":
            sfx_events.append({"frame": sf + 8, "type": "boing"})
        else:
            sfx_events.append({"frame": sf + 8, "type": "pop"})

    for cf in click_frames:
        sfx_events.append({"frame": cf, "type": "click"})

    dur_s = total_frames / FPS
    bgm_raw = _synth_bgm_for_style(director_job["style"], dur_s)
    # Dynamic emotional BGM envelope: hard silence cut-outs on shock/deadpan + tension ducks on suspense!
    bgm_env = np.ones(len(bgm_raw), dtype=np.float32)
    for sc in scenes_out:
        s0 = max(0, int((sc["startFrame"] / FPS) * SR))
        s1 = min(len(bgm_raw), int((sc["endFrame"] / FPS) * SR))
        if s1 <= s0:
            continue
        em = sc["emotion"]
        if em == "shock":
            cut_end = min(s1, s0 + int(0.42 * SR))
            bgm_env[s0:cut_end] = 0.0
            ramp_end = min(s1, cut_end + int(0.18 * SR))
            if ramp_end > cut_end:
                bgm_env[cut_end:ramp_end] = np.linspace(0.0, 1.15, ramp_end - cut_end)
            bgm_env[ramp_end:s1] = 1.12
        elif em == "deadpan":
            cut_end = min(s1, s0 + int(0.45 * SR))
            bgm_env[s0:cut_end] = 0.0
            bgm_env[cut_end:s1] = 0.45
        elif em == "suspense":
            bgm_env[s0:s1] = 0.24
        elif em in ("hype", "urgent"):
            bgm_env[s0:s1] = 1.18
        else:
            bgm_env[s0:s1] = 0.92
    bgm_raw[:, 0] *= bgm_env
    bgm_raw[:, 1] *= bgm_env

    bgm_wav = tmp_dir / "bgm.wav"
    sfx_wav = tmp_dir / "sfx.wav"
    _write_wav(bgm_wav, bgm_raw, stereo=True)
    _write_wav(sfx_wav, _synth_sfx(dur_s, sfx_events), stereo=True)

    filter_complex = (
        "[0:a]pan=stereo|c0=c0|c1=c0,highpass=f=75,equalizer=f=3500:t=q:w=1.2:g=2.2,loudnorm=I=-15.0:TP=-1.5:LRA=7[vo];"
        "[vo]asplit=2[vo_sc][vo_main];"
        "[1:a]acompressor=threshold=-20dB:ratio=3:attack=15:release=180:makeup=5dB,volume=0.80[bgm_in];"
        "[bgm_in][vo_sc]sidechaincompress=threshold=0.05:ratio=2.2:attack=40:release=240[bgm_duck];"
        "[2:a]volume=1.12[sfx_in];"
        "[vo_main][bgm_duck][sfx_in]amix=inputs=3:duration=longest:normalize=0,alimiter=limit=0.88[out]"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(voice_wav), "-i", str(bgm_wav), "-i", str(sfx_wav), "-filter_complex", filter_complex, "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "192k", "-ar", str(SR), str(out_audio_mp3)],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    spf = SR // FPS
    env = []
    prev = 0.0
    for f in range(total_frames):
        seg = voice_full[f * spf : (f + 1) * spf]
        rms = float(np.sqrt(np.mean(seg * seg))) if len(seg) else 0.0
        norm = min(1.0, rms / 0.14)
        prev = prev * 0.32 + norm * 0.68 if norm > prev else prev * 0.72 + norm * 0.28
        env.append(round(prev, 4))

    first_scene = director_job.get("scenes", [{}])[0] if director_job.get("scenes") else {}
    cover_spec = {
        "kicker": str(director_job.get("coverKicker") or first_scene.get("serifLead") or "Wajib tahu hari ini").strip(),
        "headline": str(director_job.get("coverHeadline") or first_scene.get("headline") or director_job.get("topic") or "REPO VIRAL").strip()[:36],
        "badge": str(director_job.get("coverBadge") or "").strip()[:20],
        "categoryLabel": str(director_job.get("categoryLabel") or "VIRAL AI & TECH").strip()[:26],
    }

    return {
        "style": director_job["style"],
        "brandHandle": director_job.get("brandHandle", cfg.brand_handle),
        "audioFile": f"audio/{out_audio_mp3.name}",
        "fps": FPS,
        "totalFrames": total_frames,
        "clickFrames": click_frames,
        "audioEnvelope": env,
        "words": all_words,
        "scenes": scenes_out,
        "cover": cover_spec,
    }, voice_used
