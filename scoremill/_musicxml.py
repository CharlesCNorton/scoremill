"""MusicXML 4.0 export and import (.musicxml, .xml, and compressed .mxl)
for scoremill, built exclusively on the Python standard library."""
from __future__ import annotations

from fractions import Fraction
import os
import re
from typing import TYPE_CHECKING, Any
import xml.etree.ElementTree as ET
import zipfile

if TYPE_CHECKING:
    from . import Note, Section, Song, Voice

_DIVS = 5040

_TYPE_BEATS: list[tuple[Fraction, str]] = [
    (Fraction(4, 1), "whole"),
    (Fraction(2, 1), "half"),
    (Fraction(1, 1), "quarter"),
    (Fraction(1, 2), "eighth"),
    (Fraction(1, 4), "16th"),
    (Fraction(1, 8), "32nd"),
    (Fraction(1, 16), "64th"),
    (Fraction(1, 32), "128th"),
]
_BEATS_TO_TYPE: dict[Fraction, tuple[str, int]] = {}
for _val, _tname in _TYPE_BEATS:
    _BEATS_TO_TYPE[_val] = (_tname, 0)
    _BEATS_TO_TYPE[_val * Fraction(3, 2)] = (_tname, 1)
    _BEATS_TO_TYPE.setdefault(_val * Fraction(7, 4), (_tname, 2))

_TYPE_TO_BEATS: dict[str, float] = {name: float(val) for val, name in _TYPE_BEATS}

_SHARP_SPELL: dict[int, tuple[str, int]] = {
    0: ("C", 0), 1: ("C", 1), 2: ("D", 0), 3: ("D", 1), 4: ("E", 0),
    5: ("F", 0), 6: ("F", 1), 7: ("G", 0), 8: ("G", 1), 9: ("A", 0),
    10: ("A", 1), 11: ("B", 0),
}
_FLAT_SPELL: dict[int, tuple[str, int]] = {
    0: ("C", 0), 1: ("D", -1), 2: ("D", 0), 3: ("E", -1), 4: ("E", 0),
    5: ("F", 0), 6: ("G", -1), 7: ("G", 0), 8: ("A", -1), 9: ("A", 0),
    10: ("B", -1), 11: ("B", 0),
}

_FIFTHS_MAJOR: dict[int, str] = {
    -7: "Cb", -6: "Gb", -5: "Db", -4: "Ab", -3: "Eb", -2: "Bb", -1: "F",
    0: "C", 1: "G", 2: "D", 3: "A", 4: "E", 5: "B", 6: "F#", 7: "C#",
}
_FIFTHS_MINOR: dict[int, str] = {
    -7: "Abm", -6: "Ebm", -5: "Bbm", -4: "Fm", -3: "Cm", -2: "Gm", -1: "Dm",
    0: "Am", 1: "Em", 2: "Bm", 3: "F#m", 4: "C#m", 5: "G#m", 6: "D#m",
    7: "A#m",
}

_UPPER_ROLES = {
    "rh", "right", "treble", "soprano", "sop", "piccolo", "picc",
    "filigree", "fil", "hi", "top", "sparkle", "galop", "bells",
    "bell", "cimbalom", "wave",
}
_LOWER_ROLES = {
    "lh", "left", "bass", "lo", "low", "counter", "trombone",
    "baritone", "aria",
}


def _key_to_fifths(kn: str, keys_table: dict[str, tuple[int, str]],
                   resolve_key: Any) -> tuple[int, str]:
    minor = kn.endswith("m")
    sig = resolve_key(kn)
    count, kind = keys_table.get(sig, (0, "#"))
    fifths = -count if kind == "b" else count
    return fifths, ("minor" if minor else "major")


def _decompose_beats(
    beats: float,
) -> list[tuple[float, str, int, tuple[int, int] | None]]:
    """Break `beats` into [(piece_beats, xml_type, dots, (actual, normal)|None)]."""
    fb = Fraction(beats).limit_denominator(256)
    if fb in _BEATS_TO_TYPE:
        tname, dots = _BEATS_TO_TYPE[fb]
        return [(float(fb), tname, dots, None)]
    # Check single tuplet note (e.g. 1/3 = eighth in 3:2, 1/5 = 16th in 5:4).
    for base_val, tname in _TYPE_BEATS:
        ratio = base_val / fb
        if (1 < ratio < 4 and ratio.numerator <= 16
                and ratio.denominator <= 16):
            if ratio.denominator in (1, 2, 4, 8):
                return [(
                    float(fb),
                    tname,
                    0,
                    (ratio.numerator, ratio.denominator),
                )]
    # Greedy sum of plain/dotted values.
    rem = fb
    pieces: list[tuple[float, str, int, tuple[int, int] | None]] = []
    for val in sorted(_BEATS_TO_TYPE, reverse=True):
        while rem >= val and val >= Fraction(1, 32):
            tn, dt = _BEATS_TO_TYPE[val]
            pieces.append((float(val), tn, dt, None))
            rem -= val
    if rem == 0 and pieces:
        return pieces
    # Fallback: closest quarter/division length with quarter type.
    return [(beats, "quarter", 0, None)]


def _base_role(role: str) -> str:
    return role.split("__", 1)[0]


def _split_piano_hands(sec: "Section") -> tuple[list["Voice"], list["Voice"]]:
    up: list[tuple[int | None, "Voice"]] = []
    lo: list[tuple[int | None, "Voice"]] = []
    for v in sec.voices:
        if v.drums or not any(n.pitches for n in v.notes):
            continue
        role = _base_role(v.name.split(".", 1)[1].lower())
        base = re.sub(r"\d+_*$", "", role)
        ps = sorted(p for n in v.notes for p in n.pitches)
        med = ps[len(ps) // 2] if ps else None
        if base in _UPPER_ROLES:
            up.append((med, v))
        elif base in _LOWER_ROLES:
            lo.append((med, v))
        elif base == "alto":
            (up if med is None or med >= 55 else lo).append((med, v))
        else:
            (up if (med if med is not None else 60) >= 57 else lo).append(
                (med, v)
            )
    if not lo and len(up) >= 2:
        with_p = [(m, v) for m, v in up if m is not None]
        if with_p:
            low_m, low_v = min(with_p, key=lambda x: x[0])
            if low_m < 64:
                up = [(m, v) for m, v in up if v is not low_v]
                lo.append((low_m, low_v))
    elif not up and len(lo) >= 2:
        with_p = [(m, v) for m, v in lo if m is not None]
        if with_p:
            hi_m, hi_v = max(with_p, key=lambda x: x[0])
            if hi_m >= 55:
                lo = [(m, v) for m, v in lo if v is not hi_v]
                up.append((hi_m, hi_v))
    up.sort(key=lambda x: -(x[0] if x[0] is not None else 72))
    lo.sort(key=lambda x: -(x[0] if x[0] is not None else 48))
    return [v for _m, v in up], [v for _m, v in lo]


def _collapse_voice_events(v: "Voice") -> list[dict[str, Any]]:
    """Collapse expanded ornament notes (`Note.trill`) back into single
    notated events carrying their ornament kind, and attach graces,
    dynamics, hairpins, slurs, cents, and lyrics by note offset."""
    from . import _ornament

    slur_starts: dict[int, str] = getattr(v, "slurs", {})
    slur_ends: set[int] = getattr(v, "slur_ends", set())
    notes = v.notes
    events: list[dict[str, Any]] = []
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
            orn_info = _ornament(last_n.marks)
            events.append({
                "at": pos,
                "beats": total,
                "pitches": list(last_n.pitches),
                "spell": last_n.spell,
                "cents": getattr(last_n, "cents", None),
                "vel": last_n.vel,
                "gate": last_n.gate,
                "tie": last_n.tie,
                "roll": False,
                "hold": last_n.hold,
                "marks": last_n.marks,
                "ornament": orn_info[0] if orn_info else "trill",
                "graces": list(graces),
                "dyn": v.dyn_marks.get(i),
                "hairpin": v.hairpins.get(i),
                "slur_start": i in slur_starts,
                "slur_stop": (j in slur_ends) or (i in slur_ends),
                "lyric": None,
            })
            graces = []
            pos += total
            i = j + 1
            continue
        events.append({
            "at": pos,
            "beats": n.beats,
            "pitches": list(n.pitches),
            "spell": n.spell,
            "cents": getattr(n, "cents", None),
            "vel": n.vel,
            "gate": n.gate,
            "tie": n.tie,
            "roll": n.roll,
            "hold": n.hold,
            "marks": n.marks,
            "ornament": None,
            "graces": list(graces),
            "dyn": v.dyn_marks.get(i),
            "hairpin": v.hairpins.get(i),
            "slur_start": i in slur_starts,
            "slur_stop": i in slur_ends,
            "lyric": None,
        })
        graces = []
        pos += n.beats
        i += 1

    lyr_q = list(getattr(v, "lyric_syllables", ()))
    prev_tied = False
    for ev in events:
        has_p = bool(ev["pitches"])
        if has_p and not prev_tied and lyr_q:
            s_txt, s_kind = lyr_q.pop(0)
            if s_kind != "skip":
                ev["lyric"] = (s_txt, s_kind)
        prev_tied = has_p and bool(ev["tie"])
    return events


def _compute_voice_ottavas(v: "Voice", auto_ottava: bool) -> list[tuple[float, int]]:
    ott = list(getattr(v, "ottavas", ()))
    if ott or v.drums or not auto_ottava:
        return ott
    t_semi = getattr(v, "written_transpose", 0)
    cur_o = 0
    pos_b = 0.0
    res: list[tuple[float, int]] = []
    for n in v.notes:
        if n.grace:
            continue
        if n.pitches:
            wps = [p - t_semi for p in n.pitches]
            want = 1 if min(wps) >= 84 else (-1 if max(wps) <= 35 else 0)
            if want != cur_o:
                res.append((round(pos_b, 6), want))
                cur_o = want
        pos_b += n.beats
    if cur_o != 0:
        res.append((round(pos_b, 6), 0))
    return res


def to_musicxml(song: "Song", path: str | None = None, *,
                piano: bool | None = None,
                auto_ottava: bool = False) -> str:
    """Export `song` to MusicXML 4.0 (`<score-partwise version="4.0">`).
    When `path` ends with '.mxl', writes a compressed MusicXML archive
    containing `META-INF/container.xml` and `score.musicxml`; when `path`
    is any other path, writes UTF-8 XML. Always returns the XML string."""
    from . import (
        CompositionError,
        KEYS,
        _SEMI_STEPS,
        _resolve_key,
        _transpose_key,
        _transpose_spelled,
    )

    eng_order = song._engraving_order()
    measure_sections: list[tuple[str, dict[str, Any]]] = []
    all_sec_names: list[str] = []
    for sname in eng_order:
        if sname not in song.sections:
            raise CompositionError(
                f"unknown section '{sname}' — sections are {list(song.sections)}"
            )
        if sname not in all_sec_names:
            all_sec_names.append(sname)
        sec_o = song.sections[sname]
        if sec_o.repeat_times > 1:
            if sec_o.repeat_endings:
                measure_sections.append((sname, {"fwd": True}))
                n_ends = len(sec_o.repeat_endings)
                for ei, ename in enumerate(sec_o.repeat_endings, start=1):
                    if ename not in song.sections:
                        raise CompositionError(
                            f"section '{sname}' repeat ending '{ename}' does not exist"
                        )
                    if ename not in all_sec_names:
                        all_sec_names.append(ename)
                    measure_sections.append((ename, {
                        "ending": str(ei),
                        "end_type": "discontinue" if ei == n_ends else "stop",
                        "bwd": ei < n_ends,
                    }))
            else:
                measure_sections.append((
                    sname,
                    {"fwd": True, "bwd_times": sec_o.repeat_times},
                ))
        else:
            measure_sections.append((sname, {}))

    roles: list[str] = []
    drum_roles: set[str] = set()
    for sname in all_sec_names:
        for v in song.sections[sname].voices:
            r = _base_role(v.name.split(".", 1)[1])
            if r not in roles:
                roles.append(r)
            if v.drums:
                drum_roles.add(r)

    has_orchestral_or_vocal = bool(getattr(song, "_staff_groups", ())) or any(
        getattr(v, "written_transpose", 0) != 0
        or bool(getattr(v, "lyric_syllables", ()))
        for sname in all_sec_names
        for v in song.sections[sname].voices
    )

    pitched_voices = [
        v for sname in all_sec_names
        for v in song.sections[sname].voices if not v.drums
    ]
    fold_piano = False
    if piano is True:
        fold_piano = bool(pitched_voices)
    elif (piano is None and not has_orchestral_or_vocal
          and not drum_roles and len(roles) >= 2
          and pitched_voices
          and all(v.program == 0 and v.channel == 0 for v in pitched_voices)):
        splits = [_split_piano_hands(song.sections[n]) for n in set(all_sec_names)]
        fold_piano = any(lo for _up, lo in splits) or len(roles) == 2

    root = ET.Element("score-partwise", {"version": "4.0"})
    if song.title:
        work = ET.SubElement(root, "work")
        ET.SubElement(work, "work-title").text = song.title
    if song.composer:
        ident = ET.SubElement(root, "identification")
        cr = ET.SubElement(ident, "creator", {"type": "composer"})
        cr.text = song.composer

    part_list = ET.SubElement(root, "part-list")
    part_specs: list[tuple[str, str, bool, int]] = []  # (part_id, label, is_grand, t_semi)
    if fold_piano:
        sp = ET.SubElement(part_list, "score-part", {"id": "P1"})
        ET.SubElement(sp, "part-name").text = "Piano"
        mi = ET.SubElement(sp, "midi-instrument", {"id": "P1-I1"})
        ET.SubElement(mi, "midi-channel").text = "1"
        ET.SubElement(mi, "midi-program").text = "1"
        part_specs.append(("P1", "__piano__", True, 0))
        for idx_d, dr in enumerate(sorted(drum_roles), start=2):
            pid = f"P{idx_d}"
            spd = ET.SubElement(part_list, "score-part", {"id": pid})
            ET.SubElement(spd, "part-name").text = dr
            mid = ET.SubElement(spd, "midi-instrument", {"id": f"{pid}-I1"})
            ET.SubElement(mid, "midi-channel").text = "10"
            part_specs.append((pid, dr, False, 0))
    else:
        starts_at: dict[int, list[tuple[int, str, str]]] = {}
        stops_at: dict[int, list[int]] = {}
        for g_idx, (gname, groles, gbracket) in enumerate(
                getattr(song, "_staff_groups", ()), start=1):
            idxs = [roles.index(r) for r in groles if r in roles]
            if idxs:
                sym = {
                    "choir": "bracket",
                    "grand": "brace",
                    "brace": "brace",
                    "square": "square",
                    "none": "none",
                }.get(gbracket, "bracket")
                starts_at.setdefault(min(idxs), []).append((g_idx, gname, sym))
                stops_at.setdefault(max(idxs), []).append(g_idx)

        for r_i, role in enumerate(roles):
            for g_num, gname, sym in starts_at.get(r_i, ()):
                pg = ET.SubElement(
                    part_list, "part-group",
                    {"number": str(g_num), "type": "start"},
                )
                ET.SubElement(pg, "group-name").text = gname
                ET.SubElement(pg, "group-symbol").text = sym
            pid = f"P{r_i + 1}"
            sp = ET.SubElement(part_list, "score-part", {"id": pid})
            ET.SubElement(sp, "part-name").text = role
            sample_v = next(
                (v for sn in all_sec_names for v in song.sections[sn].voices
                 if _base_role(v.name.split(".", 1)[1]) == role),
                None,
            )
            mi = ET.SubElement(sp, "midi-instrument", {"id": f"{pid}-I1"})
            ch_num = 10 if role in drum_roles else ((sample_v.channel if sample_v else 0) + 1)
            ET.SubElement(mi, "midi-channel").text = str(ch_num)
            t_semi = 0
            if role not in drum_roles:
                prog = (sample_v.program if sample_v else 0) + 1
                ET.SubElement(mi, "midi-program").text = str(prog)
                t_semi = getattr(sample_v, "written_transpose", 0) if sample_v else 0
            part_specs.append((pid, role, False, t_semi))
            for g_num in stops_at.get(r_i, ()):
                ET.SubElement(
                    part_list, "part-group",
                    {"number": str(g_num), "type": "stop"},
                )

    def _fmt_alter(alt_i: int, cent_f: float) -> str | None:
        tot = round(alt_i + cent_f / 100.0, 4)
        if abs(tot) <= 1e-6:
            return None
        if abs(tot - round(tot)) <= 1e-6:
            return str(int(round(tot)))
        return f"{tot:.4f}".rstrip("0").rstrip(".")

    def emit_note_xml(
        meas_el: ET.Element,
        ev: dict[str, Any],
        piece_beats: float,
        xml_type: str,
        dots: int,
        tup: tuple[int, int] | None,
        voice_num: int,
        staff_num: int | None,
        flat: bool,
        drums: bool,
        t_semi: int,
        is_first_seg: bool,
        is_last_seg: bool,
        tie_in: bool,
        tie_out: bool,
    ) -> None:
        if is_first_seg and ev["dyn"]:
            d_el = ET.SubElement(meas_el, "direction", {"placement": "below"})
            dt_el = ET.SubElement(d_el, "direction-type")
            dyn_el = ET.SubElement(dt_el, "dynamics")
            ET.SubElement(dyn_el, ev["dyn"])
            if staff_num is not None:
                ET.SubElement(d_el, "staff").text = str(staff_num)
        if is_first_seg and ev["hairpin"]:
            d_el = ET.SubElement(meas_el, "direction", {"placement": "below"})
            dt_el = ET.SubElement(d_el, "direction-type")
            wtype = "crescendo" if ev["hairpin"] == "<" else "diminuendo"
            ET.SubElement(dt_el, "wedge", {"type": wtype})
            if staff_num is not None:
                ET.SubElement(d_el, "staff").text = str(staff_num)

        if is_first_seg and ev["graces"]:
            for g in ev["graces"]:
                g_cents = getattr(g, "cents", None)
                g_ord = sorted(
                    range(len(g.pitches)),
                    key=lambda gi_k: (
                        g.pitches[gi_k],
                        g_cents[gi_k] if (g_cents and len(g_cents) == len(g.pitches)) else 0.0,
                    ),
                )
                for gi, gk in enumerate(g_ord):
                    gp = g.pitches[gk]
                    gc = g_cents[gk] if (g_cents and len(g_cents) == len(g.pitches)) else 0.0
                    gsp = g.spell[gk] if (g.spell and len(g.spell) == len(g.pitches)) else None
                    wgp, wgsp = _transpose_spelled(gp, gsp, -t_semi)
                    gn = ET.SubElement(meas_el, "note")
                    ET.SubElement(gn, "grace", {"slash": "yes"})
                    if gi > 0:
                        ET.SubElement(gn, "chord")
                    p_el = ET.SubElement(gn, "pitch")
                    if wgsp is not None:
                        step_s, alt_i, oct_i = wgsp[0].upper(), wgsp[1], wgsp[2]
                    else:
                        step_s, alt_i = (_FLAT_SPELL if flat else _SHARP_SPELL)[wgp % 12]
                        oct_i = wgp // 12 - 1
                    ET.SubElement(p_el, "step").text = step_s
                    alt_txt = _fmt_alter(alt_i, gc)
                    if alt_txt is not None:
                        ET.SubElement(p_el, "alter").text = alt_txt
                    ET.SubElement(p_el, "octave").text = str(oct_i)
                    ET.SubElement(gn, "voice").text = str(voice_num)
                    ET.SubElement(gn, "type").text = "eighth"
                    if staff_num is not None:
                        ET.SubElement(gn, "staff").text = str(staff_num)

        dur_int = max(1, round(piece_beats * _DIVS))
        raw_ps = ev["pitches"]
        if not raw_ps:
            n_el = ET.SubElement(meas_el, "note")
            ET.SubElement(n_el, "rest")
            ET.SubElement(n_el, "duration").text = str(dur_int)
            ET.SubElement(n_el, "voice").text = str(voice_num)
            ET.SubElement(n_el, "type").text = xml_type
            for _ in range(dots):
                ET.SubElement(n_el, "dot")
            if tup is not None:
                tm = ET.SubElement(n_el, "time-modification")
                ET.SubElement(tm, "actual-notes").text = str(tup[0])
                ET.SubElement(tm, "normal-notes").text = str(tup[1])
            if staff_num is not None:
                ET.SubElement(n_el, "staff").text = str(staff_num)
            if is_last_seg and ev["hold"]:
                not_el = ET.SubElement(n_el, "notations")
                ET.SubElement(not_el, "fermata")
            return

        ev_cents = ev.get("cents")
        ordered_idxs = sorted(
            range(len(raw_ps)),
            key=lambda idx_p: (
                raw_ps[idx_p],
                ev_cents[idx_p] if (ev_cents and len(ev_cents) == len(raw_ps)) else 0.0,
            ),
        )
        for pi, orig_idx in enumerate(ordered_idxs):
            p = raw_ps[orig_idx]
            c_val = (ev_cents[orig_idx]
                     if (ev_cents and len(ev_cents) == len(raw_ps))
                     else 0.0)
            n_el = ET.SubElement(meas_el, "note")
            if pi > 0:
                ET.SubElement(n_el, "chord")
            if drums:
                unp = ET.SubElement(n_el, "unpitched")
                ET.SubElement(unp, "display-step").text = "C"
                ET.SubElement(unp, "display-octave").text = "5"
            else:
                p_el = ET.SubElement(n_el, "pitch")
                sp_orig = (ev["spell"][orig_idx]
                           if (ev["spell"] and len(ev["spell"]) == len(raw_ps))
                           else None)
                wp, wsp = _transpose_spelled(p, sp_orig, -t_semi)
                if wsp is not None:
                    lt, alt_i, oct_i = wsp
                    step_s = lt.upper()
                else:
                    step_s, alt_i = (_FLAT_SPELL if flat else _SHARP_SPELL)[wp % 12]
                    oct_i = wp // 12 - 1
                ET.SubElement(p_el, "step").text = step_s
                alt_txt = _fmt_alter(alt_i, c_val)
                if alt_txt is not None:
                    ET.SubElement(p_el, "alter").text = alt_txt
                ET.SubElement(p_el, "octave").text = str(oct_i)
            ET.SubElement(n_el, "duration").text = str(dur_int)
            if tie_in:
                ET.SubElement(n_el, "tie", {"type": "stop"})
            if tie_out:
                ET.SubElement(n_el, "tie", {"type": "start"})
            ET.SubElement(n_el, "voice").text = str(voice_num)
            ET.SubElement(n_el, "type").text = xml_type
            for _ in range(dots):
                ET.SubElement(n_el, "dot")
            if tup is not None:
                tm = ET.SubElement(n_el, "time-modification")
                ET.SubElement(tm, "actual-notes").text = str(tup[0])
                ET.SubElement(tm, "normal-notes").text = str(tup[1])
            if staff_num is not None:
                ET.SubElement(n_el, "staff").text = str(staff_num)

            need_notations = (
                tie_in or tie_out
                or (pi == 0 and is_first_seg and (
                    ">" in ev["marks"] or "_" in ev["marks"]
                    or ev["gate"] <= 0.55 or ev["roll"]
                    or ev["ornament"] or ev["slur_start"]))
                or (pi == 0 and is_last_seg and (ev["hold"] or ev["slur_stop"]))
            )
            if need_notations:
                not_el = ET.SubElement(n_el, "notations")
                if tie_in:
                    ET.SubElement(not_el, "tied", {"type": "stop"})
                if tie_out:
                    ET.SubElement(not_el, "tied", {"type": "start"})
                if pi == 0 and is_first_seg:
                    if ev["slur_start"]:
                        ET.SubElement(not_el, "slur", {"type": "start", "number": "1"})
                    if ">" in ev["marks"] or "_" in ev["marks"] or ev["gate"] <= 0.55:
                        art = ET.SubElement(not_el, "articulations")
                        if ">" in ev["marks"]:
                            ET.SubElement(art, "accent")
                        if "_" in ev["marks"]:
                            ET.SubElement(art, "tenuto")
                        if ev["gate"] <= 0.55:
                            ET.SubElement(art, "staccato")
                    if ev["ornament"]:
                        orn_el = ET.SubElement(not_el, "ornaments")
                        if ev["ornament"] == "trill":
                            ET.SubElement(orn_el, "trill-mark")
                        elif ev["ornament"] == "prall":
                            ET.SubElement(orn_el, "inverted-mordent")
                        elif ev["ornament"] == "mordent":
                            ET.SubElement(orn_el, "mordent")
                        elif ev["ornament"] == "turn":
                            ET.SubElement(orn_el, "turn")
                    if ev["roll"] and len(raw_ps) > 1:
                        ET.SubElement(not_el, "arpeggiate")
                if pi == 0 and is_last_seg:
                    if ev["slur_stop"]:
                        ET.SubElement(not_el, "slur", {"type": "stop", "number": "1"})
                    if ev["hold"]:
                        ET.SubElement(not_el, "fermata")
            if pi == 0 and is_first_seg and not tie_in and ev.get("lyric"):
                s_txt, s_kind = ev["lyric"]
                l_el = ET.SubElement(n_el, "lyric", {"number": "1"})
                ET.SubElement(l_el, "syllabic").text = s_kind
                ET.SubElement(l_el, "text").text = s_txt

    def slice_events_for_measure(
        evs: list[dict[str, Any]], m_start: float, m_end: float
    ) -> list[tuple[dict[str, Any], float, bool, bool]]:
        """Return [(ev, dur_in_measure, is_first_part, is_last_part)] covering [m_start, m_end)."""
        sliced: list[tuple[dict[str, Any], float, bool, bool]] = []
        cursor = m_start
        for ev in evs:
            e0 = ev["at"]
            e1 = e0 + ev["beats"]
            if e1 <= m_start + 1e-7:
                continue
            if e0 >= m_end - 1e-7:
                break
            ov0 = max(m_start, e0)
            ov1 = min(m_end, e1)
            if ov0 > cursor + 1e-6:
                rest_ev: dict[str, Any] = {
                    "at": cursor, "beats": ov0 - cursor, "pitches": [],
                    "spell": None, "cents": None, "vel": 0, "gate": 1.0,
                    "tie": False, "roll": False, "hold": False, "marks": "",
                    "ornament": None, "graces": [], "dyn": None,
                    "hairpin": None, "slur_start": False, "slur_stop": False,
                    "lyric": None,
                }
                sliced.append((rest_ev, ov0 - cursor, True, True))
            if ov1 - ov0 > 1e-7:
                sliced.append((
                    ev,
                    ov1 - ov0,
                    abs(ov0 - e0) <= 1e-6,
                    abs(ov1 - e1) <= 1e-6,
                ))
                cursor = ov1
        if m_end > cursor + 1e-6:
            tail_ev: dict[str, Any] = {
                "at": cursor, "beats": m_end - cursor, "pitches": [],
                "spell": None, "cents": None, "vel": 0, "gate": 1.0,
                "tie": False, "roll": False, "hold": False, "marks": "",
                "ornament": None, "graces": [], "dyn": None,
                "hairpin": None, "slur_start": False, "slur_stop": False,
                "lyric": None,
            }
            sliced.append((tail_ev, m_end - cursor, True, True))
        return sliced

    for part_idx, (pid, role_label, is_grand, t_semi) in enumerate(part_specs):
        part_el = ET.SubElement(root, "part", {"id": pid})
        meas_counter = 0
        prev_fifths: int | None = None
        prev_mode: str | None = None
        prev_time: str | None = None
        prev_bpm: float | None = None

        for sec_idx, (sname, rep_info) in enumerate(measure_sections):
            sec = song.sections[sname]
            sec_len = sec.length_beats()
            grid = sec.bar_grid(sec_len) or [(0.0, sec.bpb, 1, sec.time_sig)]
            bpm_at = song._base_bpm_fn(sname, sec._bar_position(sec_len))[0]
            drums = role_label in drum_roles

            if is_grand:
                up_vs, lo_vs = _split_piano_hands(sec)
                voice_streams: list[tuple[
                    int, int | None, list[dict[str, Any]], bool,
                    list[tuple[float, int]], list[tuple[float, str]]
                ]] = []
                for vi, v in enumerate(up_vs[:4]):
                    voice_streams.append((
                        vi + 1, 1, _collapse_voice_events(v), False,
                        _compute_voice_ottavas(v, auto_ottava),
                        list(getattr(v, "staff_switches", ())),
                    ))
                if not up_vs:
                    voice_streams.append((1, 1, [], False, [], []))
                for vi, v in enumerate(lo_vs[:4]):
                    voice_streams.append((
                        5 + vi, 2, _collapse_voice_events(v), False,
                        _compute_voice_ottavas(v, auto_ottava),
                        list(getattr(v, "staff_switches", ())),
                    ))
                if not lo_vs:
                    voice_streams.append((5, 2, [], False, [], []))
            else:
                sec_vs = [
                    v for v in sec.voices
                    if _base_role(v.name.split(".", 1)[1]) == role_label
                    and (any(n.pitches for n in v.notes) or "__" not in v.name)
                ]
                voice_streams = [
                    (
                        vi + 1, None, _collapse_voice_events(v), drums,
                        _compute_voice_ottavas(v, auto_ottava),
                        [],
                    )
                    for vi, v in enumerate(sec_vs[:4])
                ]
                if not voice_streams:
                    voice_streams = [(1, None, [], drums, [], [])]

            single_clef = ("G", "2")
            if not is_grand and not drums:
                all_ps = sorted(
                    p - t_semi for sn in all_sec_names
                    for v in song.sections[sn].voices
                    if _base_role(v.name.split(".", 1)[1]) == role_label
                    for n in v.notes for p in n.pitches
                )
                if all_ps and all_ps[len(all_ps) // 2] < 57:
                    single_clef = ("F", "4")

            active_staff_override: dict[int, int | None] = {
                vs_i: st_n for vs_i, (_vn, st_n, _ev, _dr, _ot, _sw) in enumerate(voice_streams)
            }
            sw_queues: dict[int, list[tuple[float, str]]] = {
                vs_i: sorted(sw) for vs_i, (_vn, _sn, _ev, _dr, _ot, sw) in enumerate(voice_streams)
            }
            ott_queues: dict[int, list[tuple[float, int]]] = {
                vs_i: sorted(ot) for vs_i, (_vn, _sn, _ev, _dr, ot, _sw) in enumerate(voice_streams)
            }
            active_ott_size: dict[int, int] = {vs_i: 8 for vs_i in range(len(voice_streams))}

            for g_idx, (m_start, m_beats, b_num, m_sig) in enumerate(grid):
                meas_counter += 1
                m_attrs: dict[str, str] = {"number": str(meas_counter)}
                if b_num == 0:
                    m_attrs["implicit"] = "yes"
                meas_el = ET.SubElement(part_el, "measure", m_attrs)

                if g_idx == 0 and (rep_info.get("fwd") or rep_info.get("ending")):
                    bl_l = ET.SubElement(meas_el, "barline", {"location": "left"})
                    if rep_info.get("fwd"):
                        ET.SubElement(bl_l, "bar-style").text = "heavy-light"
                    if rep_info.get("ending"):
                        ET.SubElement(bl_l, "ending", {
                            "number": str(rep_info["ending"]),
                            "type": "start",
                        })
                    if rep_info.get("fwd"):
                        ET.SubElement(bl_l, "repeat", {"direction": "forward"})

                kn = sec._key_at(max(1, b_num))
                w_kn = _transpose_key(kn, -t_semi) if t_semi else kn
                fifths, mode_str = _key_to_fifths(w_kn, KEYS, _resolve_key)
                flat = KEYS.get(_resolve_key(w_kn), (0, "#"))[1] == "b"

                need_attr = (
                    meas_counter == 1
                    or (not drums and (fifths != prev_fifths or mode_str != prev_mode))
                    or m_sig != prev_time
                )
                if need_attr:
                    attr_el = ET.SubElement(meas_el, "attributes")
                    if meas_counter == 1:
                        ET.SubElement(attr_el, "divisions").text = str(_DIVS)
                    if not drums and (fifths != prev_fifths or mode_str != prev_mode):
                        k_el = ET.SubElement(attr_el, "key")
                        ET.SubElement(k_el, "fifths").text = str(fifths)
                        ET.SubElement(k_el, "mode").text = mode_str
                        prev_fifths, prev_mode = fifths, mode_str
                    if m_sig != prev_time:
                        num_s, den_s = m_sig.split("/")
                        t_el = ET.SubElement(attr_el, "time")
                        ET.SubElement(t_el, "beats").text = num_s
                        ET.SubElement(t_el, "beat-type").text = den_s
                        prev_time = m_sig
                    if meas_counter == 1:
                        if is_grand:
                            ET.SubElement(attr_el, "staves").text = "2"
                            c1 = ET.SubElement(attr_el, "clef", {"number": "1"})
                            ET.SubElement(c1, "sign").text = "G"
                            ET.SubElement(c1, "line").text = "2"
                            c2 = ET.SubElement(attr_el, "clef", {"number": "2"})
                            ET.SubElement(c2, "sign").text = "F"
                            ET.SubElement(c2, "line").text = "4"
                        elif drums:
                            cd = ET.SubElement(attr_el, "clef")
                            ET.SubElement(cd, "sign").text = "percussion"
                        else:
                            cs = ET.SubElement(attr_el, "clef")
                            ET.SubElement(cs, "sign").text = single_clef[0]
                            ET.SubElement(cs, "line").text = single_clef[1]
                        if t_semi != 0 and not drums:
                            oct_chg = int(t_semi / 12)
                            rem_c = t_semi - 12 * oct_chg
                            diat = (_SEMI_STEPS[abs(rem_c)] if rem_c >= 0
                                    else -_SEMI_STEPS[abs(rem_c)])
                            tr_el = ET.SubElement(attr_el, "transpose")
                            ET.SubElement(tr_el, "diatonic").text = str(diat)
                            ET.SubElement(tr_el, "chromatic").text = str(rem_c)
                            if oct_chg != 0:
                                ET.SubElement(tr_el, "octave-change").text = str(oct_chg)

                if part_idx == 0 and g_idx == 0 and not rep_info.get("ending"):
                    rd = ET.SubElement(meas_el, "direction", {"placement": "above"})
                    rdt = ET.SubElement(rd, "direction-type")
                    ET.SubElement(rdt, "rehearsal").text = sname

                if part_idx == 0:
                    cur_bpm = round(bpm_at(round(m_start * _DIVS)), 2)
                    if prev_bpm is None or abs(cur_bpm - prev_bpm) > 1e-3:
                        td = ET.SubElement(meas_el, "direction", {"placement": "above"})
                        tdt = ET.SubElement(td, "direction-type")
                        met = ET.SubElement(tdt, "metronome")
                        ET.SubElement(met, "beat-unit").text = "quarter"
                        ET.SubElement(met, "per-minute").text = f"{cur_bpm:g}"
                        ET.SubElement(td, "sound", {"tempo": f"{cur_bpm:g}"})
                        prev_bpm = cur_bpm

                m_end = m_start + m_beats
                m_dur_int = max(1, round(m_beats * _DIVS))

                for vs_i, (v_num, _st_init, evs, is_dr, _ot_l, _sw_l) in enumerate(voice_streams):
                    if vs_i > 0:
                        bk = ET.SubElement(meas_el, "backup")
                        ET.SubElement(bk, "duration").text = str(m_dur_int)
                    sliced = slice_events_for_measure(evs, m_start, m_end)
                    cur_beat = m_start
                    sw_q = sw_queues[vs_i]
                    ot_q = ott_queues[vs_i]
                    for ev, seg_beats, is_first_s, is_last_s in sliced:
                        while is_grand and sw_q and sw_q[0][0] <= cur_beat + 1e-6:
                            _sb, sv_dir = sw_q.pop(0)
                            active_staff_override[vs_i] = 1 if sv_dir == "up" else 2
                        while ot_q and ot_q[0][0] <= cur_beat + 1e-6:
                            _ob, ov = ot_q.pop(0)
                            od = ET.SubElement(meas_el, "direction", {"placement": "above"})
                            odt = ET.SubElement(od, "direction-type")
                            if ov == 0:
                                ET.SubElement(odt, "octave-shift", {
                                    "type": "stop",
                                    "size": str(active_ott_size[vs_i]),
                                })
                            else:
                                sz = 15 if abs(ov) >= 2 else 8
                                active_ott_size[vs_i] = sz
                                ET.SubElement(odt, "octave-shift", {
                                    "type": "down" if ov > 0 else "up",
                                    "size": str(sz),
                                })
                            st_cur = active_staff_override[vs_i]
                            if st_cur is not None:
                                ET.SubElement(od, "staff").text = str(st_cur)
                        pieces = _decompose_beats(seg_beats)
                        for p_i, (pb, xtype, pdots, ptup) in enumerate(pieces):
                            first_atom = is_first_s and p_i == 0
                            last_atom = is_last_s and p_i == len(pieces) - 1
                            has_p = bool(ev["pitches"])
                            t_in = has_p and (not first_atom or ev.get("_tied_in", False))
                            t_out = has_p and (not last_atom or ev["tie"])
                            if last_atom and ev["tie"]:
                                idx_ev = evs.index(ev) if ev in evs else -1
                                if 0 <= idx_ev + 1 < len(evs):
                                    evs[idx_ev + 1]["_tied_in"] = True
                            emit_note_xml(
                                meas_el, ev, pb, xtype, pdots, ptup,
                                v_num, active_staff_override[vs_i], flat,
                                is_dr, t_semi, first_atom, last_atom,
                                t_in, t_out,
                            )
                            cur_beat += pb

                if g_idx == len(grid) - 1 and (
                        rep_info.get("bwd_times") or rep_info.get("bwd")
                        or rep_info.get("ending")):
                    bl_r = ET.SubElement(meas_el, "barline", {"location": "right"})
                    if rep_info.get("bwd_times") or rep_info.get("bwd"):
                        ET.SubElement(bl_r, "bar-style").text = "light-heavy"
                    if rep_info.get("ending"):
                        ET.SubElement(bl_r, "ending", {
                            "number": str(rep_info["ending"]),
                            "type": str(rep_info.get("end_type", "stop")),
                        })
                    if rep_info.get("bwd_times"):
                        ET.SubElement(bl_r, "repeat", {
                            "direction": "backward",
                            "times": str(rep_info["bwd_times"]),
                        })
                    elif rep_info.get("bwd"):
                        ET.SubElement(bl_r, "repeat", {"direction": "backward"})

    ET.indent(root, space="  ")
    xml_body = ET.tostring(root, encoding="unicode")
    xml_full = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE score-partwise PUBLIC "-//Recordare//DTD MusicXML 4.0 Partwise//EN"'
        ' "http://www.musicxml.org/dtds/partwise.dtd">\n'
        + xml_body + "\n"
    )
    if path:
        if path.lower().endswith(".mxl"):
            container_xml = (
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<container>\n'
                '  <rootfiles>\n'
                '    <rootfile full-path="score.musicxml"'
                ' media-type="application/vnd.recordare.musicxml+xml"/>\n'
                '  </rootfiles>\n'
                '</container>\n'
            )
            with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
                zf.writestr("META-INF/container.xml", container_xml)
                zf.writestr("score.musicxml", xml_full.encode("utf-8"))
        else:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(xml_full)
    return xml_full


def _read_musicxml_source(path_or_xml: str) -> str:
    from . import CompositionError

    s = path_or_xml.lstrip()
    if s.startswith("<"):
        return path_or_xml
    if not os.path.exists(path_or_xml):
        raise CompositionError(f"from_musicxml: file not found: {path_or_xml!r}")
    if path_or_xml.lower().endswith(".mxl") or zipfile.is_zipfile(path_or_xml):
        with zipfile.ZipFile(path_or_xml, "r") as zf:
            names = zf.namelist()
            target = None
            if "META-INF/container.xml" in names:
                c_root = ET.fromstring(zf.read("META-INF/container.xml"))
                rf = c_root.find(".//rootfile")
                if rf is not None and rf.attrib.get("full-path") in names:
                    target = rf.attrib["full-path"]
            if target is None:
                target = next(
                    (n for n in names
                     if not n.startswith("META-INF/")
                     and n.lower().endswith((".musicxml", ".xml"))),
                    None,
                )
            if target is None:
                raise CompositionError(
                    f"from_musicxml: no MusicXML rootfile inside {path_or_xml!r}"
                )
            info = zf.getinfo(target)
            if info.file_size > 50 * 1024 * 1024:
                raise CompositionError("from_musicxml: archive member exceeds 50 MB")
            return zf.read(target).decode("utf-8", errors="replace")
    with open(path_or_xml, "r", encoding="utf-8") as fh:
        return fh.read()


def _strip_ns(root: ET.Element) -> None:
    for el in root.iter():
        if "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]


def from_musicxml(cls: type["Song"], path_or_xml: str,
                  section: str = "MusicXML") -> "Song":
    """Read a MusicXML 3.x/4.0 file (`.musicxml`, `.xml`, compressed `.mxl`,
    or raw XML text) into a `Song`, preserving written pitch spellings,
    chords, tuplets, ties, grace notes, articulations, dynamics, fermatas,
    rolls, key changes, meter changes, and tempos."""
    from . import CompositionError, DYN, Note, STEP, _transpose_key, _transpose_spelled

    raw_xml = _read_musicxml_source(path_or_xml)
    try:
        root = ET.fromstring(raw_xml)
    except ET.ParseError as e:
        raise CompositionError(f"from_musicxml: invalid XML: {e}") from None
    _strip_ns(root)
    if root.tag != "score-partwise":
        raise CompositionError(
            f"from_musicxml: expected <score-partwise>, got <{root.tag}>"
        )

    title_el = root.find("./work/work-title")
    if title_el is None or not (title_el.text and title_el.text.strip()):
        title_el = root.find("./movement-title")
    title = title_el.text.strip() if title_el is not None and title_el.text else None

    comp_el = None
    for cr in root.findall("./identification/creator"):
        if cr.attrib.get("type") == "composer" and cr.text and cr.text.strip():
            comp_el = cr
            break
    composer = comp_el.text.strip() if comp_el is not None and comp_el.text else None

    part_meta: dict[str, tuple[str, int, int, bool]] = {}
    for sp in root.findall("./part-list/score-part"):
        pid = sp.attrib.get("id", "")
        pname_el = sp.find("part-name")
        pname = (pname_el.text.strip() if pname_el is not None and pname_el.text
                 else pid) or pid
        ch_el = sp.find("./midi-instrument/midi-channel")
        pr_el = sp.find("./midi-instrument/midi-program")
        ch = max(0, min(15, int(ch_el.text) - 1)) if ch_el is not None and ch_el.text else 0
        prog = max(0, min(127, int(pr_el.text) - 1)) if pr_el is not None and pr_el.text else 0
        part_meta[pid] = (pname, ch, prog, ch == 9)

    # First pass across part 1: gather opening tempo, key, meter, and measure timeline.
    parts = root.findall("./part")
    if not parts:
        raise CompositionError("from_musicxml: score contains no <part> elements")

    divs0 = 1
    time0 = "4/4"
    key0 = "C"
    bpm0: float | None = None
    p0_transpose = 0
    meter_changes: dict[int, str] = {}
    key_changes: dict[int, str] = {}
    tempo_changes: list[tuple[int, float]] = []

    bar_num = 0
    for m_idx, meas in enumerate(parts[0].findall("./measure")):
        implicit = meas.attrib.get("implicit") == "yes"
        if not implicit:
            bar_num += 1
        attr = meas.find("./attributes")
        if attr is not None:
            tr_el = attr.find("transpose")
            if tr_el is not None:
                c_txt = tr_el.findtext("chromatic")
                o_txt = tr_el.findtext("octave-change")
                p0_transpose = (int(c_txt) if c_txt else 0) + 12 * (
                    int(o_txt) if o_txt else 0
                )
            dv = attr.find("divisions")
            if dv is not None and dv.text:
                divs0 = max(1, int(float(dv.text)))
            k_el = attr.find("key")
            if k_el is not None:
                f_el = k_el.find("fifths")
                m_el = k_el.find("mode")
                fifths = max(-7, min(7, int(f_el.text))) if f_el is not None and f_el.text else 0
                minor = (m_el.text.strip().lower() == "minor") if m_el is not None and m_el.text else False
                kn = (_FIFTHS_MINOR if minor else _FIFTHS_MAJOR)[fifths]
                if p0_transpose:
                    kn = _transpose_key(kn, p0_transpose)
                if m_idx == 0 or bar_num <= 1:
                    key0 = kn
                else:
                    key_changes[bar_num] = kn
            t_el = attr.find("time")
            if t_el is not None:
                b_el = t_el.find("beats")
                bt_el = t_el.find("beat-type")
                if b_el is not None and b_el.text and bt_el is not None and bt_el.text:
                    ts = f"{int(b_el.text)}/{int(bt_el.text)}"
                    if m_idx == 0 or bar_num <= 1:
                        time0 = ts
                    else:
                        meter_changes[bar_num] = ts
        for snd in meas.findall(".//sound"):
            if "tempo" in snd.attrib:
                tbpm = float(snd.attrib["tempo"])
                if bpm0 is None and m_idx == 0:
                    bpm0 = tbpm
                else:
                    tempo_changes.append((max(1, bar_num), tbpm))

    song = cls(
        tempo=round(bpm0 if bpm0 is not None else 120.0, 3),
        time=time0,
        key=key0,
        expressive=False,
        pitch_range=(0, 127),
        title=title,
        composer=composer,
    )
    sec = song.section(section)
    for b_n, ts in sorted(meter_changes.items()):
        if ts != sec._meter_at(b_n)[1]:
            sec.time_change(b_n, ts)
    for b_n, kn in sorted(key_changes.items()):
        if kn != sec._key_at(b_n):
            sec.key_change(b_n, kn)
    for b_n, tbpm in tempo_changes:
        song.tempo_change(section, b_n, round(tbpm, 3))

    used_names: set[str] = set()
    voice_end_beats: dict[str, float] = {}
    max_beat = 0.0

    for p_idx, part_el in enumerate(parts):
        pid = part_el.attrib.get("id", f"P{p_idx + 1}")
        raw_name, ch, prog, is_drums = part_meta.get(pid, (pid, 0, 0, False))
        clean_base = re.sub(r"[^0-9A-Za-z]+", "_", raw_name).strip("_").lower() or f"p{p_idx + 1}"

        divs = 1
        staves_count = 1
        part_transpose = 0
        first_attr = part_el.find("./measure/attributes")
        if first_attr is not None:
            st_el = first_attr.find("staves")
            if st_el is not None and st_el.text:
                staves_count = max(1, int(st_el.text))

        streams: dict[tuple[int, str], list[dict[str, Any]]] = {}
        pedals: list[tuple[float, str]] = []
        ottavas_in: list[tuple[float, int]] = []
        m_offset = 0.0
        cur_vel = 58
        cur_bpb = sec.bpb

        for meas in part_el.findall("./measure"):
            pos = 0.0
            meas_max = 0.0
            pending_dyn: str | None = None
            pending_hair: str | None = None
            last_note_rec: dict[str, Any] | None = None
            last_onset = 0.0

            for child in meas:
                tag = child.tag
                if tag == "attributes":
                    dv = child.find("divisions")
                    if dv is not None and dv.text:
                        divs = max(1, int(float(dv.text)))
                    st_el = child.find("staves")
                    if st_el is not None and st_el.text:
                        staves_count = max(1, int(st_el.text))
                    tr_el = child.find("transpose")
                    if tr_el is not None:
                        c_txt = tr_el.findtext("chromatic")
                        o_txt = tr_el.findtext("octave-change")
                        part_transpose = (int(c_txt) if c_txt else 0) + 12 * (
                            int(o_txt) if o_txt else 0
                        )
                    tm_el = child.find("time")
                    if tm_el is not None:
                        be = tm_el.find("beats")
                        bte = tm_el.find("beat-type")
                        if be is not None and be.text and bte is not None and bte.text:
                            cur_bpb = int(be.text) * 4.0 / int(bte.text)
                elif tag == "backup":
                    d_el = child.find("duration")
                    if d_el is not None and d_el.text:
                        pos = max(0.0, pos - float(d_el.text) / divs)
                elif tag == "forward":
                    d_el = child.find("duration")
                    if d_el is not None and d_el.text:
                        pos += float(d_el.text) / divs
                        meas_max = max(meas_max, pos)
                elif tag == "direction":
                    dyn_parent = child.find(".//dynamics")
                    if dyn_parent is not None and len(dyn_parent):
                        dtag = dyn_parent[0].tag
                        if dtag in DYN:
                            cur_vel = DYN[dtag]
                            pending_dyn = dtag
                    w_el = child.find(".//wedge")
                    if w_el is not None:
                        wt = w_el.attrib.get("type", "")
                        if wt == "crescendo":
                            pending_hair = "<"
                        elif wt == "diminuendo":
                            pending_hair = ">"
                    ped_el = child.find(".//pedal")
                    if ped_el is not None:
                        pt = ped_el.attrib.get("type", "")
                        if pt in ("start", "change"):
                            pedals.append((m_offset + pos, "ped"))
                        elif pt == "stop":
                            pedals.append((m_offset + pos, "lift"))
                    os_el = child.find(".//octave-shift")
                    if os_el is not None:
                        ost = os_el.attrib.get("type", "")
                        osz = int(os_el.attrib.get("size", "8"))
                        mag_o = 2 if osz >= 15 else 1
                        if ost == "down":
                            ottavas_in.append((m_offset + pos, mag_o))
                        elif ost == "up":
                            ottavas_in.append((m_offset + pos, -mag_o))
                        elif ost == "stop":
                            ottavas_in.append((m_offset + pos, 0))
                elif tag == "note":
                    is_grace = child.find("grace") is not None
                    is_chord = child.find("chord") is not None
                    is_rest = child.find("rest") is not None
                    v_el = child.find("voice")
                    v_str = v_el.text.strip() if v_el is not None and v_el.text else "1"
                    st_el = child.find("staff")
                    st_num = int(st_el.text) if st_el is not None and st_el.text else 1

                    dur_el = child.find("duration")
                    if dur_el is not None and dur_el.text:
                        beats = float(dur_el.text) / divs
                    elif is_grace:
                        beats = 0.0
                    else:
                        tp_el = child.find("type")
                        t_b = _TYPE_TO_BEATS.get(tp_el.text.strip() if tp_el is not None and tp_el.text else "quarter", 1.0)
                        n_dots = len(child.findall("dot"))
                        beats = t_b * (2.0 - 0.5 ** n_dots)

                    pitch_val: int | None = None
                    sp_tuple: tuple[str, int, int] | None = None
                    cent_val = 0.0
                    if not is_rest:
                        p_el = child.find("pitch")
                        if p_el is not None:
                            step_el = p_el.find("step")
                            alt_el = p_el.find("alter")
                            oct_el = p_el.find("octave")
                            lt = (step_el.text.strip().lower()
                                  if step_el is not None and step_el.text else "c")
                            alt_f = float(alt_el.text) if alt_el is not None and alt_el.text else 0.0
                            alt = int(round(alt_f))
                            cent_val = round((alt_f - alt) * 100.0, 2)
                            octv = int(oct_el.text) if oct_el is not None and oct_el.text else 4
                            w_pitch = 12 * (octv + 1) + STEP[lt] + alt
                            w_sp = (lt, alt, octv)
                            pitch_val, sp_tuple = _transpose_spelled(
                                w_pitch, w_sp, part_transpose
                            )
                        else:
                            pitch_val = 38 if is_drums else 60

                    if is_chord and last_note_rec is not None and pitch_val is not None:
                        last_note_rec["pitches"].append(pitch_val)
                        if sp_tuple is not None and last_note_rec["spell"] is not None:
                            last_note_rec["spell"].append(sp_tuple)
                        else:
                            last_note_rec["spell"] = None
                        last_note_rec["cents"].append(cent_val)
                        continue

                    tie_in_xml = any(
                        t.attrib.get("type") == "stop" for t in child.findall("tie")
                    ) or any(
                        t.attrib.get("type") == "stop" for t in child.findall(".//tied")
                    )
                    tie_out = any(
                        t.attrib.get("type") == "start" for t in child.findall("tie")
                    ) or any(
                        t.attrib.get("type") == "start" for t in child.findall(".//tied")
                    )
                    gate = 0.92
                    marks = ""
                    if child.find(".//staccato") is not None:
                        gate = 0.45
                        marks += "'"
                    if child.find(".//tenuto") is not None:
                        gate = 1.04
                        marks += "_"
                    if child.find(".//accent") is not None:
                        marks += ">"
                    hold = child.find(".//fermata") is not None
                    if hold:
                        gate = 1.0
                        marks += "^"
                    roll = child.find(".//arpeggiate") is not None
                    if roll:
                        marks += "&"
                    if tie_out:
                        marks += "~"

                    lyr_el = child.find("lyric")
                    lyr_item: tuple[str, str] | None = None
                    if lyr_el is not None:
                        l_txt = lyr_el.findtext("text")
                        l_syl = lyr_el.findtext("syllabic") or "single"
                        if l_txt is not None:
                            lyr_item = (
                                l_txt.strip(),
                                l_syl.strip()
                                if l_syl.strip() in ("single", "begin", "middle", "end")
                                else "single",
                            )

                    onset = m_offset + (last_onset if is_chord else pos)
                    rec: dict[str, Any] = {
                        "at": onset,
                        "beats": beats,
                        "pitches": [] if is_rest or pitch_val is None else [pitch_val],
                        "spell": [sp_tuple] if sp_tuple is not None else None,
                        "cents": [] if is_rest or pitch_val is None else [cent_val],
                        "vel": 0 if is_rest else (cur_vel + (12 if ">" in marks else 0)),
                        "gate": gate,
                        "tie_in": tie_in_xml,
                        "tie": tie_out,
                        "grace": is_grace,
                        "roll": roll,
                        "hold": hold,
                        "marks": marks,
                        "dyn": pending_dyn,
                        "hairpin": pending_hair,
                        "lyric": lyr_item,
                    }
                    pending_dyn = None
                    pending_hair = None
                    streams.setdefault((st_num, v_str), []).append(rec)
                    if not is_grace:
                        last_note_rec = rec
                        last_onset = pos
                        pos += beats
                        meas_max = max(meas_max, pos)

            m_offset += meas_max if meas_max > 1e-6 else cur_bpb
            max_beat = max(max_beat, m_offset)

        staff_counts: dict[int, int] = {}
        for (st_num, v_str), recs in sorted(streams.items()):
            if not any(r["pitches"] for r in recs) and len(streams) > 1:
                continue
            staff_counts[st_num] = staff_counts.get(st_num, 0) + 1
            idx_in_staff = staff_counts[st_num]
            if staves_count == 2 and len(parts) == 1 and clean_base in ("piano", "p1", "grand_piano"):
                role_base = "rh" if st_num == 1 else "lh"
            elif staves_count == 2:
                role_base = f"{clean_base}_{'rh' if st_num == 1 else 'lh'}"
            else:
                role_base = clean_base
            vname = role_base if idx_in_staff == 1 else f"{role_base}{idx_in_staff}"
            while vname in used_names:
                vname += "_"
            used_names.add(vname)

            v_obj = (sec.drums(vname) if is_drums
                     else sec.voice(vname, program=prog, channel=ch,
                                    transpose=part_transpose))
            has_rec_lyrics = any(r.get("lyric") is not None for r in recs)
            cursor_b = 0.0
            for r in recs:
                r_ps = r["pitches"]
                r_sp = r["spell"]
                r_cs = r["cents"]
                ord_k = sorted(
                    range(len(r_ps)),
                    key=lambda ki: (
                        r_ps[ki],
                        r_cs[ki] if ki < len(r_cs) else 0.0,
                    ),
                )
                ps = [r_ps[ki] for ki in ord_k]
                sp_sorted = (
                    [r_sp[ki] for ki in ord_k]
                    if (r_sp and len(r_sp) == len(r_ps))
                    else None
                )
                cs_sorted = [r_cs[ki] if ki < len(r_cs) else 0.0 for ki in ord_k]
                cents_arg = (
                    cs_sorted if any(abs(cv) > 1e-4 for cv in cs_sorted) else None
                )
                if r["grace"]:
                    v_obj.notes.append(Note(
                        ps, 0.0, max(20, r["vel"] - 8),
                        grace=True, spell=sp_sorted, cents=cents_arg,
                    ))
                    continue
                if r["at"] > cursor_b + 1e-6:
                    v_obj.notes.append(Note([], round(r["at"] - cursor_b, 6), 0))
                    cursor_b = r["at"]
                n_idx = len(v_obj.notes)
                if r["dyn"]:
                    v_obj.dyn_marks[n_idx] = r["dyn"]
                if r["hairpin"]:
                    v_obj.hairpins[n_idx] = r["hairpin"]
                if has_rec_lyrics and ps and not r.get("tie_in"):
                    if r["lyric"] is not None:
                        v_obj.lyric_syllables.append(r["lyric"])
                    else:
                        v_obj.lyric_syllables.append(("_", "skip"))
                v_obj.notes.append(Note(
                    ps, r["beats"], min(127, r["vel"]),
                    gate=r["gate"], tie=r["tie"], roll=r["roll"],
                    hold=r["hold"], marks=r["marks"], spell=sp_sorted,
                    cents=cents_arg,
                ))
                cursor_b += r["beats"]
            while (v_obj.lyric_syllables
                   and v_obj.lyric_syllables[-1] == ("_", "skip")):
                v_obj.lyric_syllables.pop()
            voice_end_beats[v_obj.name] = v_obj.total_beats()
            if pedals:
                v_obj.pedal_marks.extend(pedals)
                pedals = []
            if ottavas_in:
                v_obj.ottavas.extend(ottavas_in)
                ottavas_in = []

    if not sec.voices:
        v_empty = sec.voice("rh")
        v_empty.notes.append(Note([], sec.bpb, 0))
        voice_end_beats[v_empty.name] = sec.bpb
        max_beat = sec.bpb

    total_len = max([max_beat] + [v_o.total_beats() for v_o in sec.voices])
    for v_obj in sec.voices:
        rem = total_len - v_obj.total_beats()
        if rem > 1e-7:
            v_obj.notes.append(Note([], rem, 0))

    song.arrange(section)
    return song
