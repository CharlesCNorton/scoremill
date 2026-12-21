"""Functional Roman-numeral harmonic analysis, key-center modulation
tracking, and non-tertian sonority detection for scoremill."""
from __future__ import annotations

import re
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from . import Song

_PC_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_PC_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

_ROOT_PC = {
    "C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "Fb": 4,
    "E#": 5, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
    "A#": 10, "Bb": 10, "B": 11, "Cb": 11,
}

_MAJOR_DEG: dict[int, tuple[str, str]] = {
    0: ("", "I"), 1: ("b", "II"), 2: ("", "II"), 3: ("b", "III"),
    4: ("", "III"), 5: ("", "IV"), 6: ("#", "IV"), 7: ("", "V"),
    8: ("b", "VI"), 9: ("", "VI"), 10: ("b", "VII"), 11: ("", "VII"),
}

_MINOR_DEG: dict[int, tuple[str, str]] = {
    0: ("", "I"), 1: ("b", "II"), 2: ("", "II"), 3: ("", "III"),
    4: ("#", "III"), 5: ("", "IV"), 6: ("#", "IV"), 7: ("", "V"),
    8: ("", "VI"), 9: ("#", "VI"), 10: ("", "VII"), 11: ("", "VII"),
}

_CHORD_PARSE_RE = re.compile(
    r"^([A-G](?:#|b)?)"
    r"(quartal|cluster|mmaj7|maj9|maj7|m7b5|dim7|add9|9sus4|7sus4|sus4|sus2"
    r"|m11|m9|m7|m6|7b9|7#9|7b5|7#5|aug|dim|m|13|11|9|7|6)?"
    r"(?:/([A-G](?:#|b)?))?$"
)

# All 24 candidate key centers (12 major, 12 minor) for modulation tracking.
_CANDIDATE_KEYS: list[tuple[str, int, bool]] = [
    ("C", 0, False), ("Db", 1, False), ("D", 2, False), ("Eb", 3, False),
    ("E", 4, False), ("F", 5, False), ("F#", 6, False), ("G", 7, False),
    ("Ab", 8, False), ("A", 9, False), ("Bb", 10, False), ("B", 11, False),
    ("Cm", 0, True), ("C#m", 1, True), ("Dm", 2, True), ("Ebm", 3, True),
    ("Em", 4, True), ("Fm", 5, True), ("F#m", 6, True), ("Gm", 7, True),
    ("G#m", 8, True), ("Am", 9, True), ("Bbm", 10, True), ("Bm", 11, True),
]


def detect_non_tertian(weight: list[float], bass: int | None,
                       flat: bool) -> str | None:
    """Return a non-tertian label ('Cquartal', 'Ccluster') when pitch-class
    weights form a chromatic cluster or 4-note quartal stack that no
    standard tertian triad/seventh explains cleanly; else None."""
    names = _PC_FLAT if flat else _PC_SHARP
    total = sum(weight)
    present = [pc for pc in range(12) if weight[pc] > 1e-9]
    if len(present) < 3 or total <= 1e-9:
        return None
    pset = set(present)
    # Chromatic cluster: >= 3 pitch classes packed into <= 4 semitones
    # with at least two adjacent semitone pairs.
    if len(present) <= 5:
        for start in present:
            span = max((pc - start) % 12 for pc in present)
            if span <= max(3, len(present)):
                adj = sum(1 for pc in present if (pc + 1) % 12 in pset)
                if adj >= 2 and span <= 4:
                    anchor = bass % 12 if bass is not None else start
                    return f"{names[anchor]}cluster"
    # Five-note pure quartal stack (0, 5, 10, 3, 8); a 4-note fourth stack
    # is enharmonic to 7sus4, which _ANALYSIS already names cleanly.
    if len(present) == 5:
        for root in present:
            q4 = {(root + 5 * k) % 12 for k in range(len(present))}
            if pset == q4:
                b_pc = bass % 12 if bass is not None else root
                label = f"{names[root]}quartal"
                if b_pc != root:
                    label += f"/{names[b_pc]}"
                return label
    return None


def _parse_symbol(chord: str) -> tuple[int, str, int] | None:
    if chord in ("N.C.", "?", ""):
        return None
    m = _CHORD_PARSE_RE.match(chord)
    if not m:
        return None
    r_str, qual, b_str = m.group(1), m.group(2) or "", m.group(3)
    rpc = _ROOT_PC.get(r_str)
    if rpc is None:
        return None
    bpc = _ROOT_PC.get(b_str, rpc) if b_str else rpc
    return rpc, qual, bpc


def _is_minor_qual(qual: str) -> bool:
    return qual in ("m", "m6", "m7", "m9", "m11", "mmaj7", "dim", "dim7",
                    "m7b5")


def _is_dom_qual(qual: str) -> bool:
    return qual in ("7", "9", "11", "13", "7b9", "7#9", "7b5", "7#5",
                    "7sus4", "9sus4")


def _inversion_fig(rpc: int, qual: str, bpc: int) -> str:
    iv = (bpc - rpc) % 12
    is_seventh = qual in ("7", "maj7", "m7", "m7b5", "dim7", "mmaj7",
                          "7b9", "7#9", "7b5", "7#5", "7sus4")
    is_ninth = qual in ("9", "maj9", "m9", "9sus4", "11", "m11", "13")
    if is_ninth:
        return "9" if iv == 0 else f"9/{iv}"
    if is_seventh:
        if iv == 0:
            return "7"
        if iv in (3, 4):
            return "65"
        if iv in (6, 7, 8):
            return "43"
        if iv in (9, 10, 11):
            return "42"
        return "7"
    if qual in ("6", "m6"):
        return "6"
    if iv == 0:
        return ""
    if iv in (3, 4):
        return "6"
    if iv in (6, 7, 8):
        return "64"
    return ""


def _key_info(key: str) -> tuple[int, bool]:
    minor = key.endswith("m")
    root = key[:-1] if minor else key
    return _ROOT_PC.get(root, 0), minor


def _roman_in_key(
    parsed: tuple[int, str, int] | None,
    chord: str,
    tonic_pc: int,
    minor: bool,
    next_parsed: tuple[int, str, int] | None = None,
) -> tuple[str, str]:
    """Return (roman_numeral, harmonic_function) for `parsed` in `(tonic_pc, minor)`."""
    if parsed is None:
        return ("N.C.", "none")
    rpc, qual, bpc = parsed
    if qual == "cluster":
        return ("cluster", "color")
    if qual == "quartal":
        return ("quartal", "color")

    deg = (rpc - tonic_pc) % 12

    # Augmented-sixth check on b6 (or iv#4 in bass b6 resolving to V):
    if (bpc - tonic_pc) % 12 == 8 and (
        next_parsed is not None and (next_parsed[0] - tonic_pc) % 12 == 7
    ):
        if rpc == bpc and qual in ("7", "7b5"):
            return ("Ger+6", "PD")

    # Secondary dominant / secondary leading-tone check:
    # A non-diatonic dominant 7th (or major triad not on I, IV, V, bII, bVI, bVII)
    # or dim/dim7 resolving by V->x or vii°->x into a diatonic target degree.
    diatonic_targets_maj = {2: "ii", 4: "iii", 5: "IV", 7: "V", 9: "vi"}
    diatonic_targets_min = {3: "III", 5: "iv", 7: "V", 8: "VI", 10: "VII"}
    targets = diatonic_targets_min if minor else diatonic_targets_maj

    if _is_dom_qual(qual) and deg != 7:
        target_deg = (deg + 5) % 12
        if target_deg in targets:
            fig = _inversion_fig(rpc, qual, bpc) or "7"
            return (f"V{fig}/{targets[target_deg]}", "sec-D")
    if qual in ("", "7") and next_parsed is not None:
        next_deg = (next_parsed[0] - tonic_pc) % 12
        is_chromatic_dom = (
            (not minor and deg in (2, 4, 9, 11))
            or (minor and deg in (2, 0) and qual == "7")
        )
        if is_chromatic_dom and (deg + 5) % 12 == next_deg and next_deg in targets:
            fig = _inversion_fig(rpc, qual, bpc)
            return (f"V{fig}/{targets[next_deg]}", "sec-D")
    if qual in ("dim", "dim7", "m7b5") and deg != 11 and not (minor and deg == 2):
        target_deg = (deg + 1) % 12
        if target_deg in targets:
            sym = "ø" if qual == "m7b5" else "°"
            fig = _inversion_fig(rpc, qual, bpc)
            return (f"vii{sym}{fig}/{targets[target_deg]}", "sec-D")

    acc, num = (_MINOR_DEG if minor else _MAJOR_DEG)[deg]
    # In minor, distinguish subtonic bVII (10) vs leading-tone vii° (11).
    if minor and deg == 10 and qual in ("", "7"):
        acc, num = "b", "VII"
    elif minor and deg == 11:
        acc, num = "", "VII"

    roman_core = num.lower() if _is_minor_qual(qual) else num
    suffix = ""
    if qual == "dim":
        suffix = "°"
    elif qual == "dim7":
        suffix = "°"
    elif qual == "m7b5":
        suffix = "ø"
    elif qual == "aug":
        suffix = "+"
    elif qual in ("maj7", "maj9", "mmaj7"):
        suffix = "M"
    elif "sus4" in qual:
        suffix = "sus4"
    elif "sus2" in qual:
        suffix = "sus2"

    fig = _inversion_fig(rpc, qual, bpc)
    if suffix == "M" and fig == "7":
        suffix, fig = "maj7", ""
    roman = f"{acc}{roman_core}{suffix}{fig}"

    # Harmonic function classification: Tonic (T), Predominant (PD), Dominant (D).
    if deg in (0, 9) and not minor:
        func = "T"
    elif deg == 4 and not minor:
        func = "T"
    elif minor and deg in (0, 3, 8):
        func = "T"
    elif deg in (7, 11) or (minor and deg == 10 and _is_dom_qual(qual)):
        func = "D"
    elif deg in (1, 2, 5, 6) or (not minor and deg == 8):
        func = "PD"
    else:
        func = "color"
    return roman, func


def _emission_cost(parsed: tuple[int, str, int] | None,
                   next_parsed: tuple[int, str, int] | None,
                   tonic_pc: int, minor: bool) -> float:
    """Lower cost when `parsed` fits `(tonic_pc, minor)` diatonically or cadentially."""
    if parsed is None:
        return 0.5
    rpc, qual, _bpc = parsed
    deg = (rpc - tonic_pc) % 12
    is_min_q = _is_minor_qual(qual)
    is_dom_q = _is_dom_qual(qual)

    cost = 3.0
    if not minor:
        if deg == 0 and not is_min_q and not is_dom_q:
            cost = 0.0
        elif deg == 7 and (qual == "" or is_dom_q):
            cost = 0.2
        elif deg == 5 and not is_min_q:
            cost = 0.5
        elif deg in (2, 4, 9) and is_min_q and qual not in ("dim", "dim7", "m7b5"):
            cost = 0.6
        elif deg == 11 and qual in ("dim", "m7b5"):
            cost = 0.8
        elif deg in (1, 8) or (deg == 5 and is_min_q):   # modal mixture / bII
            cost = 1.6
        elif (is_dom_q and next_parsed is not None
              and (deg + 5) % 12 == (next_parsed[0] - tonic_pc) % 12):
            # Resolving into V7 or a diatonic minor triad reinforces the home key;
            # resolving into a pure major triad on V/IV leans toward tonicization.
            cost = (0.9 if (_is_dom_qual(next_parsed[1])
                            or _is_minor_qual(next_parsed[1]))
                    else 1.7)
    else:
        if deg == 0 and is_min_q and qual not in ("dim", "dim7", "m7b5"):
            cost = 0.0
        elif deg == 7 and (qual == "" or is_dom_q):
            cost = 0.2
        elif deg == 5 and is_min_q:
            cost = 0.5
        elif deg in (3, 8, 10) and not is_min_q:
            cost = 0.6
        elif deg == 2 and qual in ("dim", "m7b5"):
            cost = 0.7
        elif deg == 11 and qual in ("dim", "dim7"):
            cost = 0.7
        elif deg == 1 and not is_min_q:                  # Neapolitan bII
            cost = 1.3
        elif (is_dom_q and next_parsed is not None
              and (deg + 5) % 12 == (next_parsed[0] - tonic_pc) % 12):
            # Resolving into V7 or a diatonic minor triad reinforces the home key;
            # resolving into a pure major triad on V/IV leans toward tonicization.
            cost = (0.9 if (_is_dom_qual(next_parsed[1])
                            or _is_minor_qual(next_parsed[1]))
                    else 1.7)

    # Authentic cadence V -> I/i bonus in this candidate key.
    if deg == 7 and (qual == "" or is_dom_q) and next_parsed is not None:
        ndeg = (next_parsed[0] - tonic_pc) % 12
        n_min = _is_minor_qual(next_parsed[1])
        if ndeg == 0 and (n_min == minor):
            cost -= 0.8
    return cost


def analyze_roman(song: "Song", per: str = "bar",
                  modulations: bool = True) -> list[dict[str, Any]]:
    """Analyze sounding harmony functionally: returns dicts with
    `section`, `at`, `beats`, `chord`, `written_key`, `key`, `roman`,
    `function` ('T', 'PD', 'D', 'sec-D', 'color', 'none'), and
    `modulated` (bool). When `modulations=True`, a Viterbi key tracker
    follows tonicizations and multi-bar modulations away from the
    written key signature."""
    raw = song.chords(per=per)
    if not raw:
        return []

    # Resolve the written key in force at each chord window.
    written_keys: list[str] = []
    for row in raw:
        sec = song.sections[row["section"]]
        loc = row["at"]
        bar_num = 1
        m = re.search(r"bar\s+(\d+)", loc)
        if m:
            bar_num = int(m.group(1))
        written_keys.append(sec._key_at(bar_num))

    parsed_list = [_parse_symbol(r["chord"]) for r in raw]
    n = len(raw)

    if not modulations or n < 2:
        chosen_keys = list(written_keys)
    else:
        # Viterbi decoding over the 24 major/minor key centers.
        # Preference for written key prevents spurious single-chord flips,
        # while multi-chord cadential progressions smoothly switch keys.
        switch_penalty = 2.4
        written_bonus = 0.45
        k_count = len(_CANDIDATE_KEYS)
        dp = [[0.0] * k_count for _ in range(n)]
        back = [[0] * k_count for _ in range(n)]

        for i in range(n):
            w_tpc, w_min = _key_info(written_keys[i])
            nxt_p = parsed_list[i + 1] if i + 1 < n else None
            beats_w = max(0.5, min(4.0, float(raw[i]["beats"]) / 2.0))
            for ki, (_kname, tpc, is_min) in enumerate(_CANDIDATE_KEYS):
                em = _emission_cost(parsed_list[i], nxt_p, tpc, is_min) * beats_w
                if tpc == w_tpc and is_min == w_min:
                    em -= written_bonus
                if i == 0:
                    init_pen = 0.0 if (tpc == w_tpc and is_min == w_min) else switch_penalty
                    dp[0][ki] = em + init_pen
                else:
                    best_prev = 0
                    best_val = float("inf")
                    for pki in range(k_count):
                        cand = dp[i - 1][pki] + (0.0 if pki == ki else switch_penalty)
                        if cand < best_val:
                            best_val = cand
                            best_prev = pki
                    dp[i][ki] = best_val + em
                    back[i][ki] = best_prev

        idx = min(range(k_count), key=lambda ki: dp[n - 1][ki])
        path = [0] * n
        for i in range(n - 1, -1, -1):
            path[i] = idx
            idx = back[i][idx]

        chosen_keys = []
        for i, ki in enumerate(path):
            kname, tpc, is_min = _CANDIDATE_KEYS[ki]
            w_tpc, w_min = _key_info(written_keys[i])
            # Keep the written enharmonic spelling when pitch class and mode match.
            if tpc == w_tpc and is_min == w_min:
                chosen_keys.append(written_keys[i])
            else:
                chosen_keys.append(kname)

    out: list[dict[str, Any]] = []
    for i, row in enumerate(raw):
        active_key = chosen_keys[i]
        w_key = written_keys[i]
        tpc, is_min = _key_info(active_key)
        w_tpc, w_min = _key_info(w_key)
        nxt_p = parsed_list[i + 1] if i + 1 < n else None
        roman, func = _roman_in_key(
            parsed_list[i], row["chord"], tpc, is_min, nxt_p
        )
        out.append({
            **row,
            "written_key": w_key,
            "key": active_key,
            "roman": roman,
            "function": func,
            "modulated": (tpc != w_tpc or is_min != w_min),
        })
    return out
