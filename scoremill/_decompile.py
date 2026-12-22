"""Decompile a `Song` or `Voice` (including scores imported via
`Song.from_midi()` or `Song.from_musicxml()`) back into compact,
idiomatic, parseable scoremill text notation and standalone Python
scripts."""
from __future__ import annotations

from fractions import Fraction
import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from . import Note, Section, Song, Voice


def _base_role(role: str) -> str:
    return role.split("__", 1)[0]


def _spell_pitch(
    p: int,
    sp: tuple[str, int, int] | None,
    cent: float,
    key: str,
    sticky_oct: list[int],
    force_oct: bool = False,
) -> str:
    """Format one pitch as scoremill notation, updating `sticky_oct[0]`."""
    from . import KEYS, SHARP_ORDER, FLAT_ORDER, _ALTER, _resolve_key, note_name

    cent_s = ""
    if abs(cent) > 1e-4:
        c_fmt = f"{cent:+.2f}".rstrip("0").rstrip(".")
        cent_s = f"{c_fmt}c"

    if sp is not None:
        lt, alt, octv = sp
        sig = _resolve_key(key)
        cnt, kind = KEYS.get(sig, (0, "#"))
        sig_alt = (
            1 if (kind == "#" and lt in SHARP_ORDER[:cnt])
            else -1 if (kind == "b" and lt in FLAT_ORDER[:cnt])
            else 0
        )
        if alt == sig_alt:
            acc_s = ""
        elif alt == 0:
            acc_s = "n"
        else:
            acc_s = _ALTER.get(alt, "")
        oct_s = str(octv) if (force_oct or octv != sticky_oct[0]) else ""
        sticky_oct[0] = octv
        return f"{lt}{acc_s}{oct_s}{cent_s}"

    raw = note_name(p, key)
    m = re.match(r"^([a-g])(##|bb|#|b|n)?(\d+)$", raw)
    if not m:
        return raw + cent_s
    lt, acc_raw, oct_str = m.group(1), m.group(2) or "", m.group(3)
    octv = int(oct_str)
    sig = _resolve_key(key)
    cnt, kind = KEYS.get(sig, (0, "#"))
    sig_alt = (
        1 if (kind == "#" and lt in SHARP_ORDER[:cnt])
        else -1 if (kind == "b" and lt in FLAT_ORDER[:cnt])
        else 0
    )
    alt_map = {"": 0, "n": 0, "#": 1, "##": 2, "b": -1, "bb": -2}
    alt = alt_map[acc_raw]
    if alt == sig_alt:
        acc_s = ""
    elif alt == 0:
        acc_s = "n"
    else:
        acc_s = acc_raw
    oct_s = str(octv) if (force_oct or octv != sticky_oct[0]) else ""
    sticky_oct[0] = octv
    return f"{lt}{acc_s}{oct_s}{cent_s}"


def _drum_name_for(pitch: int) -> str:
    from . import DRUMS

    preferred = (
        "bd", "sn", "hh", "ho", "hp", "lt", "mt", "ht", "cr", "rd",
        "rim", "clap", "cb", "tamb", "rb", "sp", "ch", "cr2", "bd2",
        "esn", "lft", "hft", "clave", "wood", "tri",
    )
    for nm in preferred:
        if DRUMS.get(nm) == pitch:
            return nm
    for nm, pv in DRUMS.items():
        if pv == pitch:
            return nm
    return "sn"


def _decompose_to_tokens(beats: float) -> list[tuple[float, str]] | None:
    """Decompose `beats` into a sum of exact `(piece_beats, dur_token)`
    values from `_DUR_VALUE_TO_TOKEN`, longest first; None if `beats` is
    a non-binary tuplet fraction."""
    from . import _DUR_VALUE_TO_TOKEN

    fb = Fraction(beats).limit_denominator(512)
    if abs(float(fb) - beats) > 1e-5:
        return None
    avail = sorted(
        ((Fraction(val).limit_denominator(512), tok)
         for val, tok in _DUR_VALUE_TO_TOKEN.items()),
        key=lambda x: x[0],
        reverse=True,
    )
    rem = fb
    out: list[tuple[float, str]] = []
    for val_f, tok in avail:
        while rem >= val_f:
            out.append((float(val_f), tok))
            rem -= val_f
    return out if rem == 0 and out else None


def _tuplet_span_for(member_beats: float) -> tuple[int, str, float] | None:
    """If `member_beats` is `span / count` for a clean tuplet (`count` in
    3..12, `span` a standard duration token), return `(count, dur_tok, span)`."""
    from . import _DUR_VALUE_TO_TOKEN

    fb = Fraction(member_beats).limit_denominator(512)
    if abs(float(fb) - member_beats) > 1e-5:
        return None
    # Prefer standard spans: q (1.0), h (2.0), e (0.5), w (4.0), h. (3.0), q. (1.5).
    span_order = [1.0, 0.5, 2.0, 4.0, 1.5, 3.0, 0.25]
    for sp in span_order:
        dtok = _DUR_VALUE_TO_TOKEN.get(round(sp, 6))
        if not dtok:
            continue
        ratio = Fraction(sp).limit_denominator(64) / fb
        if ratio.denominator == 1 and 2 <= ratio.numerator <= 16:
            return (int(ratio.numerator), dtok, sp)
    return None


def _collapse_events(v: "Voice") -> list[dict[str, Any]]:
    """Collapse expanded ornament notes back into single notated events."""
    from . import _ornament

    notes = v.notes
    evs: list[dict[str, Any]] = []
    graces: list["Note"] = []
    i, pos = 0, 0.0
    while i < len(notes):
        n = notes[i]
        if n.grace:
            graces.append(n)
            i += 1
            continue
        if n.trill and n.pitches:
            j, total = i, 0.0
            while j < len(notes):
                total += notes[j].beats
                if _ornament(notes[j].marks) is not None:
                    break
                j += 1
            last_n = notes[min(j, len(notes) - 1)]
            evs.append({
                "at": pos,
                "beats": total,
                "pitches": list(last_n.pitches),
                "spell": last_n.spell,
                "cents": getattr(last_n, "cents", None),
                "gate": last_n.gate,
                "tie": last_n.tie,
                "roll": False,
                "hold": last_n.hold,
                "marks": last_n.marks,
                "tup": last_n.tup,
                "graces": list(graces),
                "dyn": v.dyn_marks.get(i),
                "hairpin": v.hairpins.get(i),
                "slur_start": i in v.slurs,
                "slur_stop": (j in v.slur_ends) or (i in v.slur_ends),
            })
            graces = []
            pos += total
            i = j + 1
            continue
        evs.append({
            "at": pos,
            "beats": n.beats,
            "pitches": list(n.pitches),
            "spell": n.spell,
            "cents": getattr(n, "cents", None),
            "gate": n.gate,
            "tie": n.tie,
            "roll": n.roll,
            "hold": n.hold,
            "marks": n.marks,
            "tup": n.tup,
            "graces": list(graces),
            "dyn": v.dyn_marks.get(i),
            "hairpin": v.hairpins.get(i),
            "slur_start": i in v.slurs,
            "slur_stop": i in v.slur_ends,
        })
        graces = []
        pos += n.beats
        i += 1
    return evs


def _format_marks(ev: dict[str, Any], is_first: bool, is_last: bool,
                  tie_out: bool, in_tuplet: bool = False) -> str:
    from . import _ornament

    if in_tuplet:
        return "~" if tie_out else ""
    if not ev["pitches"]:
        return "^" if (is_last and ev["hold"]) else ""
    s = ""
    raw_m = ev["marks"]
    if is_first:
        if ">" in raw_m:
            s += ">"
        if "'" in raw_m or (ev["gate"] <= 0.55 and "_" not in raw_m and not ev["hold"]):
            s += "'"
        elif "_" in raw_m:
            s += "_"
        if ev["roll"] and len(ev["pitches"]) > 1:
            s += "&"
        orn = _ornament(raw_m)
        if orn is not None:
            okind, tacc = orn
            sub = {"trill": "", "prall": "m", "mordent": "w", "turn": "t"}[okind]
            s += f"%{sub}{tacc}"
    if is_last and ev["hold"]:
        s += "^"
    if tie_out:
        s += "~"
    return s


def _render_bar_events(
    bar_evs: list[tuple[dict[str, Any], float, bool, bool]],
    m_start: float,
    m_end: float,
    key: str,
    drums: bool,
    sticky_oct: list[int],
    sticky_dur: list[str],
    pedals: list[tuple[float, str]],
    controls: list[tuple[float, str, int, int]],
    ottavas: list[tuple[float, int]] | None = None,
    staff_switches: list[tuple[float, str]] | None = None,
) -> list[str]:
    """Render one voice's events inside `[m_start, m_end)` as notation tokens."""
    toks: list[str] = []
    ped_q = [(b, k) for b, k in sorted(pedals) if m_start - 1e-6 <= b < m_end - 1e-6]
    ctrl_q = [(b, ck, ca, cv) for b, ck, ca, cv in sorted(controls)
              if m_start - 1e-6 <= b < m_end - 1e-6]
    ott_q = [(b, ov) for b, ov in sorted(ottavas or [])
             if m_start - 1e-6 <= b < m_end - 1e-6]
    stf_q = [(b, sv) for b, sv in sorted(staff_switches or [])
             if m_start - 1e-6 <= b < m_end - 1e-6]
    ott_names = {1: "8va", -1: "8vb", 0: "loco", 2: "15ma", -2: "15mb"}

    def flush_before(beat_pos: float) -> None:
        while ott_q and ott_q[0][0] <= beat_pos + 1e-5:
            _ob, ov = ott_q.pop(0)
            toks.append(ott_names.get(ov, "loco"))
        while stf_q and stf_q[0][0] <= beat_pos + 1e-5:
            _sb, sv = stf_q.pop(0)
            toks.append(f"staff:{sv}")
        while ped_q and ped_q[0][0] <= beat_pos + 1e-5:
            _pb, pk = ped_q.pop(0)
            toks.append(pk)
        while ctrl_q and ctrl_q[0][0] <= beat_pos + 1e-5:
            _cb, ck, ca, cv = ctrl_q.pop(0)
            if ck == "cc":
                alias = {1: "mod", 11: "expr", 74: "bright"}.get(ca)
                toks.append(f"{alias}:{cv}" if alias else f"cc:{ca}:{cv}")
            elif ck == "bend":
                cents = round(ca / 8192.0 * 200.0, 2)
                c_str = f"{cents:+.2f}".rstrip("0").rstrip(".")
                toks.append(f"bend:{c_str}")
            elif ck == "touch":
                toks.append(f"touch:{ca}")

    def pitch_body(ev: dict[str, Any], in_tup: bool = False) -> str:
        ps = ev["pitches"]
        if not ps:
            return "r"
        if drums:
            dnames = [_drum_name_for(p) for p in sorted(ps)]
            return dnames[0] if len(dnames) == 1 else "[" + " ".join(dnames) + "]"
        sp_list = ev["spell"]
        cents_list = ev["cents"]
        ordered = sorted(range(len(ps)), key=lambda idx_p: ps[idx_p])
        if len(ordered) == 1:
            k0 = ordered[0]
            sp0 = sp_list[k0] if (sp_list and len(sp_list) == len(ps)) else None
            c0 = cents_list[k0] if (cents_list and len(cents_list) == len(ps)) else 0.0
            return _spell_pitch(ps[k0], sp0, c0, key, sticky_oct, force_oct=in_tup)
        parts = []
        for ki in ordered:
            spi = sp_list[ki] if (sp_list and len(sp_list) == len(ps)) else None
            ci = cents_list[ki] if (cents_list and len(cents_list) == len(ps)) else 0.0
            parts.append(_spell_pitch(ps[ki], spi, ci, key, sticky_oct, force_oct=True))
        return "[" + " ".join(parts) + "]"

    idx = 0
    cur_pos = m_start
    while idx < len(bar_evs):
        ev, seg_b, is_first, is_last = bar_evs[idx]
        flush_before(cur_pos)

        if is_first:
            if ev["dyn"]:
                toks.append("!" + ev["dyn"])
            if ev["hairpin"]:
                toks.append("cresc" if ev["hairpin"] == "<" else "dim")
            if ev["slur_start"]:
                toks.append("slur")
            for g in ev["graces"]:
                if g.pitches:
                    gsp = g.spell[0] if (g.spell and len(g.spell) == len(g.pitches)) else None
                    gc = getattr(g, "cents", None)
                    gc0 = gc[0] if (gc and len(gc) == len(g.pitches)) else 0.0
                    toks.append("+" + _spell_pitch(
                        g.pitches[0], gsp, gc0, key, sticky_oct, force_oct=True
                    ))

        atoms = _decompose_to_tokens(seg_b)
        if atoms is not None:
            for ai, (ab, dtok) in enumerate(atoms):
                f_atom = is_first and ai == 0
                l_atom = is_last and ai == len(atoms) - 1
                has_p = bool(ev["pitches"])
                t_out = has_p and (not l_atom or ev["tie"])
                d_str = "" if dtok == sticky_dur[0] else dtok
                sticky_dur[0] = dtok
                m_str = _format_marks(ev, f_atom, l_atom, t_out)
                toks.append(pitch_body(ev) + d_str + m_str)
                cur_pos += ab
            if is_last and ev["slur_stop"]:
                toks.append("endslur")
            idx += 1
            continue

        # Tuplet run: group `count` equal-duration tuplet members filling `span`.
        tup_try = _tuplet_span_for(seg_b)
        if tup_try is not None:
            count, span_tok, span_b = tup_try
            if idx + count <= len(bar_evs) and all(
                abs(bar_evs[idx + k][1] - seg_b) <= 1e-4 for k in range(count)
            ):
                members: list[str] = []
                close_slur_after = False
                for k in range(count):
                    tev, tb, tf, tl = bar_evs[idx + k]
                    t_out = bool(tev["pitches"]) and (not tl or tev["tie"])
                    members.append(
                        pitch_body(tev, in_tup=True)
                        + _format_marks(tev, tf, tl, t_out, in_tuplet=True)
                    )
                    if tl and tev["slur_stop"]:
                        close_slur_after = True
                    cur_pos += tb
                d_str = "" if span_tok == sticky_dur[0] else span_tok
                sticky_dur[0] = span_tok
                toks.append("{" + " ".join(members) + "}" + d_str)
                if close_slur_after:
                    toks.append("endslur")
                idx += count
                continue

        # Fallback for irregular raw-Note fractional durations: snap to nearest
        # 64th grid step within the bar so the output stays valid notation.
        q64 = max(1, round(seg_b * 16)) / 16.0
        atoms_fb = _decompose_to_tokens(q64) or [(0.25, "s")]
        for ai, (ab, dtok) in enumerate(atoms_fb):
            f_atom = is_first and ai == 0
            l_atom = is_last and ai == len(atoms_fb) - 1
            t_out = bool(ev["pitches"]) and (not l_atom or ev["tie"])
            d_str = "" if dtok == sticky_dur[0] else dtok
            sticky_dur[0] = dtok
            toks.append(pitch_body(ev) + d_str + _format_marks(ev, f_atom, l_atom, t_out))
        cur_pos += seg_b
        if is_last and ev["slur_stop"]:
            toks.append("endslur")
        idx += 1

    flush_before(m_end - 1e-7)
    return toks


def _slice_for_bar(
    evs: list[dict[str, Any]], m_start: float, m_end: float
) -> list[tuple[dict[str, Any], float, bool, bool]]:
    out: list[tuple[dict[str, Any], float, bool, bool]] = []
    cursor = m_start
    for ev in evs:
        e0 = ev["at"]
        e1 = e0 + ev["beats"]
        if e1 <= m_start + 1e-6:
            continue
        if e0 >= m_end - 1e-6:
            break
        ov0 = max(m_start, e0)
        ov1 = min(m_end, e1)
        if ov0 > cursor + 1e-5:
            rest_ev: dict[str, Any] = {
                "at": cursor, "beats": ov0 - cursor, "pitches": [],
                "spell": None, "cents": None, "gate": 1.0, "tie": False,
                "roll": False, "hold": False, "marks": "", "tup": (),
                "graces": [], "dyn": None, "hairpin": None,
                "slur_start": False, "slur_stop": False,
            }
            out.append((rest_ev, ov0 - cursor, True, True))
        if ov1 - ov0 > 1e-6:
            out.append((
                ev,
                ov1 - ov0,
                abs(ov0 - e0) <= 1e-5,
                abs(ov1 - e1) <= 1e-5,
            ))
            cursor = ov1
    if m_end > cursor + 1e-5:
        tail_ev: dict[str, Any] = {
            "at": cursor, "beats": m_end - cursor, "pitches": [],
            "spell": None, "cents": None, "gate": 1.0, "tie": False,
            "roll": False, "hold": False, "marks": "", "tup": (),
            "graces": [], "dyn": None, "hairpin": None,
            "slur_start": False, "slur_stop": False,
        }
        out.append((tail_ev, m_end - cursor, True, True))
    return out


def section_to_notation(sec: "Section") -> dict[str, str]:
    """Decompile all voices of `sec` into `{base_role: notation_string}`,
    recombining inline `//` subvoices into split-voice bars."""
    sec_len = sec.length_beats()
    grid = sec.bar_grid(sec_len) or [(0.0, sec.bpb, 1, sec.time_sig)]

    grouped: dict[str, list["Voice"]] = {}
    for v in sec.voices:
        r = _base_role(v.name.split(".", 1)[1])
        grouped.setdefault(r, []).append(v)

    result: dict[str, str] = {}
    first_role = next(iter(grouped), None)

    for role, vs in grouped.items():
        primary = vs[0]
        evs_per_v = [_collapse_events(v) for v in vs]
        oct_per_v = [[4] for _ in vs]
        dur_per_v = [[""] for _ in vs]
        bars_out: list[str] = []
        prev_sig = sec.time_sig
        prev_key = sec._key_at(1)

        for m_start, m_beats, b_num, m_sig in grid:
            m_end = m_start + m_beats
            cur_key = sec._key_at(max(1, b_num))
            header_toks: list[str] = []
            if role == first_role and b_num >= 2:
                if m_sig != prev_sig:
                    header_toks.append(f"M:{m_sig}")
                if not primary.drums and cur_key != prev_key:
                    header_toks.append(f"K:{cur_key}")
            if b_num >= 1:
                prev_sig = m_sig
                prev_key = cur_key

            branches_str: list[str] = []
            for vi, v in enumerate(vs):
                sliced = _slice_for_bar(evs_per_v[vi], m_start, m_end)
                has_sound = any(bool(item[0]["pitches"]) for item in sliced)
                if vi > 0 and not has_sound:
                    continue
                if vi > 0:
                    oct_per_v[vi][0] = -1
                    dur_per_v[vi][0] = ""
                btoks = _render_bar_events(
                    sliced, m_start, m_end, cur_key, v.drums,
                    oct_per_v[vi], dur_per_v[vi],
                    v.pedal_marks if vi == 0 else [],
                    v.controls if vi == 0 else [],
                    getattr(v, "ottavas", []) if vi == 0 else [],
                    getattr(v, "staff_switches", []) if vi == 0 else [],
                )
                if vi == 0 and header_toks:
                    btoks = header_toks + btoks
                branches_str.append(" ".join(btoks))
            bars_out.append(" // ".join(branches_str) + " |")

        result[role] = " ".join(bars_out)
    return result


def voice_to_notation(v: "Voice") -> str:
    """Decompile a single `Voice` (and any inline `//` subvoices attached
    to it) into a parseable scoremill notation string."""
    if v.section is not None:
        role = _base_role(v.name.split(".", 1)[1])
        return section_to_notation(v.section)[role]
    total = v.total_beats()
    bpb = v.bpb
    evs = _collapse_events(v)
    sticky_oct = [4]
    sticky_dur = [""]
    bars_out: list[str] = []
    pos = 0.0
    while pos < total - 1e-6:
        end = min(total, pos + bpb)
        sliced = _slice_for_bar(evs, pos, end)
        btoks = _render_bar_events(
            sliced, pos, end, v.key, v.drums, sticky_oct, sticky_dur,
            v.pedal_marks, v.controls,
            getattr(v, "ottavas", []),
            getattr(v, "staff_switches", []),
        )
        bars_out.append(" ".join(btoks) + " |")
        pos = end
    return " ".join(bars_out)


def song_to_notation(song: "Song") -> dict[str, dict[str, str]]:
    """Decompile every section of `song` into
    `{section_name: {voice_role: notation_string}}`."""
    out: dict[str, dict[str, str]] = {}
    seen: set[str] = set()
    for sname in (song.order or list(song.sections)):
        if sname not in seen:
            seen.add(sname)
            out[sname] = section_to_notation(song.sections[sname])
    for sname, sec in song.sections.items():
        if sname not in out:
            out[sname] = section_to_notation(sec)
    return out


def song_to_script(song: "Song") -> str:
    """Emit a standalone, runnable Python script reconstructing `song`
    through scoremill's public `Song` / `Section` / `Voice.bars()` API."""
    notation = song_to_notation(song)
    lines = [
        "#!/usr/bin/env python3",
        "from scoremill import Song",
        "",
        (f"s = Song(tempo={song.tempo!r}, time={song.time_sig!r}, "
         f"key={song.key!r}, pickup={song.pickup!r}, "
         f"humanize={song.humanize!r}, swing={song.swing!r}, "
         f"expressive={song.expressive!r}, "
         f"pitch_range=({song.pitch_lo}, {song.pitch_hi}), "
         f"title={song.title!r}, composer={song.composer!r})"),
        "",
    ]
    for idx, (sname, roles_map) in enumerate(notation.items()):
        sec = song.sections[sname]
        var = f"sec_{idx}"
        kw = ""
        if sec.key:
            kw += f", key={sec.key!r}"
        if sec.time_sig != song.time_sig:
            kw += f", time={sec.time_sig!r}"
        lines.append(f"{var} = s.section({sname!r}{kw})")
        for role, bar_text in roles_map.items():
            v_orig = next(
                v for v in sec.voices
                if _base_role(v.name.split(".", 1)[1]) == role
            )
            v_init = getattr(v_orig, "init_vel", 70 if v_orig.drums else 50)
            if 0 not in v_orig.dyn_marks:
                first_snd = next(
                    (n for n in v_orig.notes if n.pitches and not n.grace),
                    None,
                )
                if first_snd is not None and v_init == (70 if v_orig.drums else 50):
                    v_init = max(1, first_snd.vel - (12 if ">" in first_snd.marks else 0))
            if v_orig.drums:
                dkw = f", vel={v_init}" if v_init != 70 else ""
                lines.append(f"{var}.drums({role!r}{dkw}).bars({bar_text!r})")
            else:
                vkw = ""
                if v_init != 50:
                    vkw += f", vel={v_init}"
                if v_orig.program:
                    vkw += f", program={v_orig.program}"
                if v_orig.channel:
                    vkw += f", channel={v_orig.channel}"
                t_semi = getattr(v_orig, "written_transpose", 0)
                if t_semi:
                    vkw += f", transpose={t_semi}"
                lyr_text = v_orig._lyrics_text() if hasattr(v_orig, "_lyrics_text") else ""
                lyr_call = f".lyrics({lyr_text!r})" if lyr_text else ""
                lines.append(f"{var}.voice({role!r}{vkw}).bars({bar_text!r}){lyr_call}")
        if sec.pedal_mode is not None:
            lines.append(
                f"{var}.pedal({sec.pedal_mode!r}, depth={sec.pedal_depth})"
            )
        if sec.soft_pedal:
            lines.append(f"{var}.soft()")
        if sec.rubato_depth > 0:
            lines.append(
                f"{var}.rubato({sec.rubato_depth!r}, "
                f"phrase={sec.rubato_phrase!r}, shape={sec.rubato_shape!r})"
            )
        if sec.swing_amount is not None:
            lines.append(
                f"{var}.swing({sec.swing_amount!r}, "
                f"unit={sec.swing_unit or 'eighth'!r})"
            )
        if getattr(sec, "repeat_times", 1) > 1:
            ends_l = list(getattr(sec, "repeat_endings", ()))
            if ends_l:
                lines.append(f"{var}.repeat({sec.repeat_times}, endings={ends_l!r})")
            else:
                lines.append(f"{var}.repeat({sec.repeat_times})")
        lines.append("")

    for gname, groles, gbracket in getattr(song, "_staff_groups", ()):
        lines.append(f"s.staff_group({gname!r}, {groles!r}, bracket={gbracket!r})")
    for (sn, bar_b), bpm in sorted(song._tempo_changes.items()):
        lines.append(f"s.tempo_change({sn!r}, {bar_b!r}, {bpm!r})")
    for sn, bf, bt, bpm in song._ramps:
        lines.append(f"s.ritardando({sn!r}, {bf!r}, {bt!r}, {bpm!r})")
    order_str = " ".join(song.order or list(song.sections))
    lines.append(f"s.arrange({order_str!r})")
    return "\n".join(lines) + "\n"
