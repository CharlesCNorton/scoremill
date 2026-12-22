"""Headless pure-Python WAV synthesizer and acoustic verifier for
scoremill, with optional numpy acceleration and optional FluidSynth SF2
rendering."""
from __future__ import annotations

from array import array
import math
import os
import shutil
import subprocess
import tempfile
from typing import TYPE_CHECKING, Any
import wave

if TYPE_CHECKING:
    from . import Song

_TWO_PI = 2.0 * math.pi

# GM program families that sustain (organ, strings, winds, brass, synth pad/lead).
_SUSTAIN_PROGS = (
    set(range(16, 24))   # organs / accordions
    | set(range(40, 45)) # solo strings
    | set(range(48, 56)) # ensemble strings / choir
    | set(range(56, 80)) # brass, reeds, pipes
    | set(range(80, 96)) # synth leads & pads
)


def _ticks_to_seconds_map(
    events: list[tuple[int, str, int, Any, Any]],
    total_ticks: int,
    base_bpm: float,
    tpb: int,
) -> list[tuple[int, float, float]]:
    """Build piecewise-linear `(start_tick, start_sec, sec_per_tick)` table."""
    tempos = sorted(
        (tk, float(a)) for tk, kind, _ch, a, _b in events if kind == "tempo"
    )
    segs: list[tuple[int, float, float]] = []
    cur_tk = 0
    cur_s = 0.0
    cur_bpm = float(base_bpm)
    for tk, bpm in tempos:
        if tk > cur_tk:
            spt = 60.0 / (max(1.0, cur_bpm) * tpb)
            segs.append((cur_tk, cur_s, spt))
            cur_s += (tk - cur_tk) * spt
            cur_tk = tk
        cur_bpm = max(1.0, bpm)
    spt_last = 60.0 / (max(1.0, cur_bpm) * tpb)
    segs.append((cur_tk, cur_s, spt_last))
    return segs


def _tick_to_sec(tk: int, segs: list[tuple[int, float, float]]) -> float:
    lo, hi = 0, len(segs) - 1
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if segs[mid][0] <= tk:
            lo = mid
        else:
            hi = mid - 1
    t0, s0, spt = segs[lo]
    return s0 + (tk - t0) * spt


def _extract_synth_notes(
    song: "Song",
    only: str | None = None,
) -> tuple[list[dict[str, Any]], float]:
    """Convert `song`'s event stream into concrete timed synthesis voices
    `(on_s, off_s, rel_tail_s, freq_hz, amp, pan, sustain_fam, is_drum, pitch, soft_ped, vibrato)`."""
    from . import TPB

    order = [only] if only else None
    events, total_ticks, _roles = song._events_full(order)
    segs = _ticks_to_seconds_map(events, total_ticks, song.tempo, TPB)
    end_sec = _tick_to_sec(total_ticks, segs)

    # Gather channel programs per section boundary.
    seq = order or song.order or list(song.sections)
    prog_timeline: list[tuple[int, int, int]] = []  # (tick, ch, program)
    cur_tk = 0
    for sname in seq:
        sec = song.sections[sname]
        for v in sec.voices:
            prog_timeline.append((cur_tk, v.channel, v.program))
        cur_tk += round(sec.length_beats() * TPB)
    prog_timeline.sort(key=lambda x: x[0])
    p_idx = 0

    ch_prog: dict[int, int] = {ch: 0 for ch in range(16)}
    ch_vol: dict[int, float] = {ch: 1.0 for ch in range(16)}
    ch_expr: dict[int, float] = {ch: 1.0 for ch in range(16)}
    ch_mod: dict[int, float] = {ch: 0.0 for ch in range(16)}
    ch_bend_semi: dict[int, float] = {ch: 0.0 for ch in range(16)}
    ch_pedal: dict[int, int] = {ch: 0 for ch in range(16)}
    ch_soft: dict[int, bool] = {ch: False for ch in range(16)}

    # Track pedal changes per channel to extend note release under CC64.
    pedal_events: dict[int, list[tuple[int, int]]] = {ch: [] for ch in range(16)}
    for tk, kind, ch, a, b in events:
        if kind == "cc64":
            pedal_events[ch].append((tk, int(a)))
        elif kind == "cc" and int(a) == 64:
            pedal_events[ch].append((tk, int(b)))

    def pedal_extended_off(ch: int, off_tk: int, pval_at_off: int) -> tuple[int, bool]:
        if pval_at_off < 32:
            return off_tk, False
        is_half = pval_at_off <= 80
        for ptk, pv in pedal_events[ch]:
            if ptk > off_tk and pv < 32:
                return ptk, is_half
        return total_ticks, is_half

    active: dict[tuple[int, int], tuple[int, int, float, float, int, bool, float]] = {}
    notes_out: list[dict[str, Any]] = []

    def close_note(ch: int, pitch: int, off_tk: int) -> None:
        key = (ch, pitch)
        if key not in active:
            return
        on_tk, vel, bend_s, amp_scale, prog, soft_p, vib = active.pop(key)
        ext_tk, is_half = pedal_extended_off(ch, off_tk, ch_pedal[ch])
        on_s = _tick_to_sec(on_tk, segs)
        off_s = _tick_to_sec(ext_tk, segs)
        if is_half:
            raw_off_s = _tick_to_sec(off_tk, segs)
            off_s = min(off_s, raw_off_s + 0.45)
        dur_s = max(0.025, off_s - on_s)
        freq = 440.0 * (2.0 ** ((pitch + bend_s - 69.0) / 12.0))
        amp = ((vel / 127.0) ** 1.35) * amp_scale
        pan = max(-0.65, min(0.65, (pitch - 64.0) / 44.0))
        notes_out.append({
            "on_s": on_s,
            "dur_s": dur_s,
            "freq": freq,
            "amp": amp,
            "pan": pan,
            "sustain": (prog in _SUSTAIN_PROGS) and ch != 9,
            "drum": ch == 9,
            "pitch": pitch,
            "soft": soft_p,
            "vib": vib,
        })

    for tk, kind, ch, a, b in events:
        while p_idx < len(prog_timeline) and prog_timeline[p_idx][0] <= tk:
            _ptk, pch, pprog = prog_timeline[p_idx]
            ch_prog[pch] = pprog
            p_idx += 1

        if kind == "cc64":
            ch_pedal[ch] = int(a)
        elif kind == "prog":
            ch_prog[ch] = int(a)
        elif kind == "cc67":
            ch_soft[ch] = int(a) >= 64
        elif kind == "cc":
            ctrl, val = int(a), int(b)
            if ctrl == 7:
                ch_vol[ch] = val / 127.0
            elif ctrl == 11:
                ch_expr[ch] = val / 127.0
            elif ctrl == 1:
                ch_mod[ch] = val / 127.0
            elif ctrl == 64:
                ch_pedal[ch] = val
            elif ctrl == 67:
                ch_soft[ch] = val >= 64
        elif kind == "bend":
            # Standard +-2 semitone pitchwheel sensitivity (-8192..8191 -> -2..+2).
            ch_bend_semi[ch] = (float(a) / 8192.0) * 2.0
        elif kind == "on":
            pitch_i, vel_i = int(a), int(b)
            if (ch, pitch_i) in active:
                close_note(ch, pitch_i, tk)
            scale = ch_vol[ch] * ch_expr[ch]
            active[(ch, pitch_i)] = (
                tk, vel_i, ch_bend_semi[ch], scale, ch_prog[ch],
                ch_soft[ch], ch_mod[ch],
            )
        elif kind == "off":
            close_note(ch, int(a), tk)

    for ch, pitch_i in list(active):
        close_note(ch, pitch_i, total_ticks)

    tail_pad = 0.35
    return notes_out, max(0.1, end_sec + tail_pad)


def synthesize_pcm(
    song: "Song",
    sample_rate: int = 44100,
    only: str | None = None,
    normalize: bool = True,
) -> tuple[array[int], int, dict[str, Any]]:
    """Render `song` to interleaved stereo 16-bit signed PCM `array('h')`,
    returning `(pcm_int16, sample_rate, acoustic_metrics)`."""
    if sample_rate < 8000 or sample_rate > 192000:
        from . import CompositionError
        raise CompositionError("sample_rate must be within 8000..192000 Hz")

    notes, total_s = _extract_synth_notes(song, only=only)
    n_frames = max(1, int(math.ceil(total_s * sample_rate)))

    np: Any = None
    try:
        import numpy as _np  # type: ignore[import-not-found]
        np = _np
        use_np = True
    except ImportError:
        use_np = False

    if use_np and np is not None:
        left_np = np.zeros(n_frames, dtype=np.float64)
        right_np = np.zeros(n_frames, dtype=np.float64)
        nyquist = 0.46 * sample_rate

        for nv in notes:
            i0 = max(0, int(nv["on_s"] * sample_rate))
            if i0 >= n_frames:
                continue
            dur_s = float(nv["dur_s"])
            rel_s = 0.14 if not nv["drum"] else 0.08
            span_s = dur_s + rel_s
            n_samp = min(n_frames - i0, max(1, int(span_s * sample_rate)))
            t = np.arange(n_samp, dtype=np.float64) / sample_rate
            amp = float(nv["amp"]) * 0.11
            pan = float(nv["pan"])
            g_l = amp * math.sqrt(0.5 * (1.0 - pan))
            g_r = amp * math.sqrt(0.5 * (1.0 + pan))

            if nv["drum"]:
                p_num = int(nv["pitch"])
                if p_num in (35, 36):  # Kick: pitch-dropping sine + click
                    phase = _TWO_PI * (52.0 * t + 14.0 * (1.0 - np.exp(-28.0 * t)))
                    sig = np.sin(phase) * np.exp(-9.5 * t)
                elif p_num in (37, 38, 39, 40):  # Snare: body + deterministic noise
                    noise = np.sin(1379.3 * t + np.sin(3119.7 * t) * 2.7)
                    sig = (0.45 * np.sin(_TWO_PI * 185.0 * t) * np.exp(-18.0 * t)
                           + 0.55 * noise * np.exp(-14.0 * t))
                else:  # Hats / cymbals / toms
                    metallic = (np.sin(_TWO_PI * 3410.0 * t)
                                * np.cos(_TWO_PI * 5170.0 * t)
                                + 0.6 * np.sin(_TWO_PI * 7230.0 * t))
                    rate = 30.0 if p_num in (42, 44) else 8.0
                    sig = metallic * np.exp(-rate * t)
            else:
                f0 = float(nv["freq"])
                vib = float(nv["vib"])
                soft = bool(nv["soft"])
                # Register-dependent piano string decay rate.
                tau = max(0.35, 3.2 * (0.5 ** ((nv["pitch"] - 36.0) / 24.0)))
                if nv["sustain"]:
                    attack = np.minimum(1.0, t / 0.035)
                    env = attack * np.where(
                        t <= dur_s, 1.0, np.exp(-(t - dur_s) / 0.08)
                    )
                    partials: tuple[tuple[int, float], ...] = (
                        (1, 1.0), (2, 0.42), (3, 0.24), (4, 0.12)
                    )
                else:
                    attack = np.minimum(1.0, t / 0.004)
                    decay = np.exp(-t / tau)
                    rel_mask = np.where(
                        t <= dur_s, 1.0, np.exp(-(t - dur_s) / 0.075)
                    )
                    env = attack * decay * rel_mask
                    bright = (0.45 if soft else 1.0) * min(1.2, 0.5 + float(nv["amp"]))
                    partials = (
                        (1, 1.0),
                        (2, 0.46 * bright),
                        (3, 0.22 * bright),
                        (4, 0.11 * bright * bright),
                        (5, 0.05 * bright * bright),
                    )
                sig = np.zeros(n_samp, dtype=np.float64)
                inharm = 0.00022
                vib_mod = (0.004 * vib * np.sin(_TWO_PI * 5.6 * t)) if vib > 1e-3 else None
                for k_harm, w_harm in partials:
                    fk = f0 * k_harm * math.sqrt(1.0 + inharm * k_harm * k_harm)
                    if fk >= nyquist or w_harm <= 1e-4:
                        continue
                    if vib_mod is not None:
                        ph = _TWO_PI * fk * (t + vib_mod / (5.6 * _TWO_PI))
                    else:
                        ph = _TWO_PI * fk * t
                    # Higher partials decay slightly faster than the fundamental.
                    p_decay = np.exp(-0.28 * (k_harm - 1) * t) if not nv["sustain"] else 1.0
                    sig += w_harm * np.sin(ph) * p_decay
                sig *= env

            left_np[i0:i0 + n_samp] += g_l * sig
            right_np[i0:i0 + n_samp] += g_r * sig

        mono = 0.5 * (left_np + right_np)
        raw_peak = float(np.max(np.maximum(np.abs(left_np), np.abs(right_np)))) if n_frames else 0.0
        scale_gain = 1.0
        if normalize and raw_peak > 0.92:
            scale_gain = 0.92 / raw_peak
            left_np *= scale_gain
            right_np *= scale_gain
            mono *= scale_gain

        peak = float(np.max(np.maximum(np.abs(left_np), np.abs(right_np)))) if n_frames else 0.0
        rms = float(math.sqrt(float(np.mean(0.5 * (left_np ** 2 + right_np ** 2))))) if n_frames else 0.0
        clipped = int(np.sum(np.abs(left_np) >= 1.0) + np.sum(np.abs(right_np) >= 1.0))

        # Windowed loudness (50 ms frames) for dynamic_range_db and silence_ratio.
        win = max(1, int(0.05 * sample_rate))
        n_win = max(1, n_frames // win)
        trimmed = mono[:n_win * win].reshape(n_win, win)
        win_rms = np.sqrt(np.mean(trimmed * trimmed, axis=1))
        silent_wins = int(np.sum(win_rms < 1e-3))
        active_rms = np.sort(win_rms[win_rms >= 1e-3])
        if len(active_rms) >= 2:
            p10 = float(active_rms[max(0, int(0.10 * (len(active_rms) - 1)))])
            p95 = float(active_rms[min(len(active_rms) - 1, int(0.95 * (len(active_rms) - 1)))])
            dyn_range_db = 20.0 * math.log10(max(p95, 1e-9) / max(p10, 1e-9))
        else:
            dyn_range_db = 0.0

        # Spectral centroid estimate from RMS derivative / RMS signal ratio:
        # For sinusoid A*sin(2*pi*f*t), std(diff)/std(sig) = 2*sin(pi*f/sr).
        if rms > 1e-7 and n_frames > 2:
            diff_rms = float(math.sqrt(float(np.mean(np.diff(mono) ** 2))))
            mono_rms = float(math.sqrt(float(np.mean(mono ** 2))))
            ratio = min(1.999, diff_rms / max(1e-12, mono_rms))
            centroid_hz = (sample_rate / math.pi) * math.asin(ratio / 2.0)
        else:
            centroid_hz = 0.0

        interleaved = np.empty(2 * n_frames, dtype=np.int16)
        interleaved[0::2] = np.clip(np.round(left_np * 32767.0), -32768, 32767).astype(np.int16)
        interleaved[1::2] = np.clip(np.round(right_np * 32767.0), -32768, 32767).astype(np.int16)
        pcm = array("h")
        pcm.frombytes(interleaved.tobytes())
    else:
        # Pure-stdlib fallback (`array('d')` + `math` oscillator recurrence).
        left_a = array("d", [0.0]) * n_frames
        right_a = array("d", [0.0]) * n_frames
        nyquist = 0.46 * sample_rate
        inv_sr = 1.0 / sample_rate

        for nv in notes:
            i0 = max(0, int(nv["on_s"] * sample_rate))
            if i0 >= n_frames:
                continue
            dur_s = float(nv["dur_s"])
            rel_s = 0.12 if not nv["drum"] else 0.07
            n_samp = min(n_frames - i0, max(1, int((dur_s + rel_s) * sample_rate)))
            amp = float(nv["amp"]) * 0.11
            pan = float(nv["pan"])
            g_l = amp * math.sqrt(0.5 * (1.0 - pan))
            g_r = amp * math.sqrt(0.5 * (1.0 + pan))
            dur_idx = int(dur_s * sample_rate)

            if nv["drum"]:
                p_num = int(nv["pitch"])
                f_d = 60.0 if p_num in (35, 36) else (190.0 if p_num in (37, 38, 39, 40) else 3800.0)
                d_step = math.exp(-14.0 * inv_sr)
                w_step = _TWO_PI * f_d * inv_sr
                e_cur = 1.0
                ph_cur = 0.0
                for k_s in range(n_samp):
                    val = math.sin(ph_cur) * e_cur
                    left_a[i0 + k_s] += g_l * val
                    right_a[i0 + k_s] += g_r * val
                    ph_cur += w_step
                    e_cur *= d_step
            else:
                f0 = float(nv["freq"])
                tau = max(0.35, 3.2 * (0.5 ** ((nv["pitch"] - 36.0) / 24.0)))
                dec_mul = 1.0 if nv["sustain"] else math.exp(-inv_sr / tau)
                rel_mul = math.exp(-inv_sr / 0.075)
                bright = (0.45 if nv["soft"] else 1.0) * min(1.2, 0.5 + float(nv["amp"]))
                h_specs = [(1, 1.0), (2, 0.44 * bright), (3, 0.20 * bright)]
                oscs: list[tuple[float, float, float]] = []
                for kh, wh in h_specs:
                    fk = f0 * kh * math.sqrt(1.0 + 0.00022 * kh * kh)
                    if fk < nyquist and wh > 1e-4:
                        oscs.append((wh, _TWO_PI * fk * inv_sr,
                                     math.exp(-0.28 * (kh - 1) * inv_sr)))
                att_n = max(1, int((0.03 if nv["sustain"] else 0.004) * sample_rate))
                e_cur = 1.0
                h_env = [w for w, _ws, _hd in oscs]
                h_ph = [0.0 for _ in oscs]
                for k_s in range(n_samp):
                    att = (k_s / att_n) if k_s < att_n else 1.0
                    s_val = 0.0
                    for oi, (_wh, ws, hd) in enumerate(oscs):
                        s_val += h_env[oi] * math.sin(h_ph[oi])
                        h_ph[oi] += ws
                        if not nv["sustain"]:
                            h_env[oi] *= hd
                    val = s_val * e_cur * att
                    left_a[i0 + k_s] += g_l * val
                    right_a[i0 + k_s] += g_r * val
                    e_cur *= dec_mul if k_s <= dur_idx else rel_mul

        raw_peak = 0.0
        for k_s in range(n_frames):
            al = abs(left_a[k_s])
            ar = abs(right_a[k_s])
            if al > raw_peak:
                raw_peak = al
            if ar > raw_peak:
                raw_peak = ar
        if normalize and raw_peak > 0.92:
            sg = 0.92 / raw_peak
            for k_s in range(n_frames):
                left_a[k_s] *= sg
                right_a[k_s] *= sg

        peak = 0.0
        sum_sq = 0.0
        clipped = 0
        diff_sq = 0.0
        mono_sq = 0.0
        prev_m = 0.0
        pcm = array("h", [0]) * (2 * n_frames)
        win = max(1, int(0.05 * sample_rate))
        win_acc = 0.0
        win_cnt = 0
        win_rms_list: list[float] = []

        for k_s in range(n_frames):
            lv = left_a[k_s]
            rv = right_a[k_s]
            alv, arv = abs(lv), abs(rv)
            if alv > peak:
                peak = alv
            if arv > peak:
                peak = arv
            if alv >= 1.0:
                clipped += 1
            if arv >= 1.0:
                clipped += 1
            sum_sq += 0.5 * (lv * lv + rv * rv)
            mv = 0.5 * (lv + rv)
            mono_sq += mv * mv
            if k_s > 0:
                dm = mv - prev_m
                diff_sq += dm * dm
            prev_m = mv
            win_acc += mv * mv
            win_cnt += 1
            if win_cnt == win:
                win_rms_list.append(math.sqrt(win_acc / win))
                win_acc = 0.0
                win_cnt = 0
            li = int(round(lv * 32767.0))
            ri = int(round(rv * 32767.0))
            pcm[2 * k_s] = -32768 if li < -32768 else (32767 if li > 32767 else li)
            pcm[2 * k_s + 1] = -32768 if ri < -32768 else (32767 if ri > 32767 else ri)

        rms = math.sqrt(sum_sq / max(1, n_frames))
        n_win = max(1, len(win_rms_list))
        silent_wins = sum(1 for wv in win_rms_list if wv < 1e-3)
        act_list = sorted(wv for wv in win_rms_list if wv >= 1e-3)
        if len(act_list) >= 2:
            p10 = act_list[max(0, int(0.10 * (len(act_list) - 1)))]
            p95 = act_list[min(len(act_list) - 1, int(0.95 * (len(act_list) - 1)))]
            dyn_range_db = 20.0 * math.log10(max(p95, 1e-9) / max(p10, 1e-9))
        else:
            dyn_range_db = 0.0
        if rms > 1e-7 and mono_sq > 1e-12 and n_frames > 2:
            ratio = min(1.999, math.sqrt(diff_sq / (n_frames - 1)) / math.sqrt(mono_sq / n_frames))
            centroid_hz = (sample_rate / math.pi) * math.asin(ratio / 2.0)
        else:
            centroid_hz = 0.0

    peak_dbfs = 20.0 * math.log10(max(peak, 1e-6))
    raw_peak_dbfs = 20.0 * math.log10(max(raw_peak, 1e-6))
    rms_dbfs = 20.0 * math.log10(max(rms, 1e-6))
    metrics: dict[str, Any] = {
        "duration_s": round(n_frames / sample_rate, 3),
        "sample_rate": sample_rate,
        "channels": 2,
        "notes_synthesized": len(notes),
        "peak_dbfs": round(peak_dbfs, 2),
        "raw_peak_dbfs": round(raw_peak_dbfs, 2),
        "rms_dbfs": round(rms_dbfs, 2),
        "crest_factor_db": round(peak_dbfs - rms_dbfs, 2),
        "dynamic_range_db": round(dyn_range_db, 2),
        "clipping_samples": clipped,
        "silence_ratio": round(silent_wins / max(1, n_win), 3),
        "spectral_centroid_hz": round(centroid_hz, 1),
    }
    return pcm, sample_rate, metrics


def to_wav(
    song: "Song",
    path: str,
    *,
    sample_rate: int = 44100,
    only: str | None = None,
    normalize: bool = True,
    soundfont: str | None = None,
) -> str:
    """Render `song` to a 16-bit stereo PCM `.wav` file at `path` and
    return `path`. Uses the built-in multi-harmonic synthesizer by
    default (supporting MPE microtonality, half-pedaling, una corda,
    tempo maps, and GM drums with zero external dependencies), or invokes
    `fluidsynth` when `soundfont` names an `.sf2` file."""
    from . import CompositionError

    if soundfont is not None:
        fs_bin = shutil.which("fluidsynth")
        if not fs_bin:
            raise CompositionError(
                "to_wav: soundfont rendering requires 'fluidsynth' on PATH"
            )
        if not os.path.exists(soundfont):
            raise CompositionError(
                f"to_wav: soundfont file not found: {soundfont!r}"
            )
        fd, mid_tmp = tempfile.mkstemp(prefix="scoremill_sf_", suffix=".mid")
        os.close(fd)
        try:
            song.save(mid_tmp, only=only)
            subprocess.run(
                [fs_bin, "-ni", "-F", path, "-r", str(sample_rate),
                 soundfont, mid_tmp],
                check=True, capture_output=True, text=True,
            )
        except subprocess.CalledProcessError as e:
            raise CompositionError(
                f"to_wav: fluidsynth failed: {(e.stderr or e.stdout).strip()}"
            ) from None
        finally:
            if os.path.exists(mid_tmp):
                try:
                    os.remove(mid_tmp)
                except OSError:
                    pass
        return path

    pcm, sr, _metrics = synthesize_pcm(
        song, sample_rate=sample_rate, only=only, normalize=normalize
    )
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def audio_report(
    song: "Song",
    *,
    sample_rate: int = 22050,
    only: str | None = None,
    normalize: bool = True,
) -> dict[str, Any]:
    """Synthesize `song` headlessly and return acoustic verification
    metrics (`peak_dbfs`, `rms_dbfs`, `crest_factor_db`,
    `dynamic_range_db`, `clipping_samples`, `silence_ratio`,
    `spectral_centroid_hz`, `notes_synthesized`, `duration_s`)."""
    _pcm, _sr, metrics = synthesize_pcm(
        song, sample_rate=sample_rate, only=only, normalize=normalize
    )
    return metrics
