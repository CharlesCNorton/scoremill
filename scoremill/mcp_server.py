#!/usr/bin/env python3
"""scoremill MCP server.

Exposes scoremill to an MCP client (Claude Desktop, Claude Code, ...):
build a song from a JSON spec and get its MIDI, report, lint, rubs,
motif statements, chord analysis, or engraved LilyPond; read an
existing MIDI file for the same analysis; plus the motif transforms
and the chord/scale query helpers.

Register with Claude Code:

    claude mcp add --scope user scoremill -- \\
        python /path/to/scoremill/mcp_server.py

Requires `pip install "mcp[cli]" scoremill` (or run from a clone).

SONG SPEC (the shape every build tool takes)

    {
      "title": "Evening", "composer": "An Agent",
      "tempo": 96, "time": "4/4", "key": "Am", "pickup": 0,
      "humanize": 1, "swing": 0.5, "swing_unit": "eighth",
      "expressive": true, "fermata": 1.55, "trill_rate": 0.125,
      "dynamics": {"p": 45},
      "sections": [
        {"name": "A", "key": "Am", "time": "6/8",
         "time_changes": [{"bar": 9, "time": "9/8"}],
         "key_changes": [{"bar": 13, "key": "A"}],
         "pedal": "bar", "soft": false,
         "rubato": {"depth": 0.05, "phrase": 2, "shape": "arch"},
         "swing": {"amount": 0.62, "unit": "eighth"},
         "voices": [
           {"name": "rh", "vel": 52, "octave": 4, "absolute": false,
            "bars": "!mf a4e c5e e5q. | ...",
            "dynamics": {"1": "!mf"}},
           {"name": "lh", "vel": 40, "channel": 0,
            "harmony": {"symbols": "Am G Am E7", "style": "broken",
                        "voicing": "smooth", "avoid": "rh"}},
           {"name": "arp", "harmony": {"symbols": "Am*2 E7*2",
                                       "slots": "half", "octave": 2,
                                       "pattern": "0 2 3 4 3 2",
                                       "unit": 0.3333333333333333}},
           {"name": "kit", "drums": true, "bars": "bde hh sn hh ... |"}
         ]},
        {"name": "A2", "variant_of": "A", "vel_scale": 0.85}
      ],
      "tempo_changes": [{"section": "A", "bar": 5, "bpm": 80}],
      "ritardando": [{"section": "A", "from": 7, "to": 8, "bpm": 60}],
      "arrange": "A A2",
      "transpose": 0
    }
"""
from __future__ import annotations

import os
import sys
import tempfile
from typing import Any

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:                                   # mcp 2
    from mcp.server.mcpserver import MCPServer as FastMCP
except ImportError:
    try:                               # mcp 1
        from mcp.server.fastmcp import FastMCP
    except ImportError:                # no mcp: the tools below stay plain
        FastMCP = None                 # functions, importable without it

import scoremill
from scoremill import (CompositionError, Song, chord_pitches, double,
                       harmonize, invert, rebar, retro, scale_pitches, shift,
                       stretch, transpose, transpose_chords)


class _NoServer:
    """Stands in for the server when the mcp package is not installed."""

    def tool(self):
        return lambda fn: fn

    def run(self):
        raise SystemExit('the MCP server needs the mcp package — '
                         'pip install "scoremill[mcp]"')


mcp = FastMCP("scoremill") if FastMCP else _NoServer()


def _need(entry, key: str, where: str):
    """A required entry of the spec, or an error that names it."""
    if not isinstance(entry, dict) or key not in entry:
        raise CompositionError(f'spec: {where} needs "{key}"')
    return entry[key]


def build_song(spec: dict) -> Song:
    """Construct a Song from a JSON spec (see the module docstring). A
    spec of the wrong shape raises a CompositionError that says where."""
    if not isinstance(spec, dict):
        raise CompositionError(
            "spec: the song is a JSON object (see the cheatsheet tool's "
            "notation and this server's docstring for its shape)")
    try:
        return _build(spec)
    except CompositionError:
        raise
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        raise CompositionError(
            f"spec: {type(e).__name__}: {e} — sections and voices are "
            f"lists of objects; see this server's docstring for the "
            f"shape") from None


def _build(spec: dict) -> Song:
    s = Song(tempo=spec.get("tempo", 100), time=spec.get("time", "4/4"),
             key=spec.get("key", "C"), pickup=spec.get("pickup", 0.0),
             humanize=spec.get("humanize", 0), swing=spec.get("swing", 0.5),
             swing_unit=spec.get("swing_unit", "eighth"),
             expressive=spec.get("expressive", True),
             fermata=spec.get("fermata", 1.55),
             trill_rate=spec.get("trill_rate", 0.125),
             pitch_range=tuple(spec.get("pitch_range", (21, 108))),
             title=spec.get("title"), composer=spec.get("composer"),
             dynamics=spec.get("dynamics"))
    for sd in spec.get("sections", []):
        sec_name = _need(sd, "name", "each section")
        if sd.get("variant_of"):
            src = sd["variant_of"]
            if src not in s.sections:
                raise CompositionError(
                    f"spec: section '{sec_name}' is a variant of '{src}', "
                    f"which has not been defined yet")
            sec = s.sections[src].variant(sec_name,
                                          vel_scale=sd.get("vel_scale", 1.0))
            if sd.get("key"):
                new_key = sd["key"]
                scoremill._resolve_key(new_key)
                old_key = sec._key_at(1)
                old_root = old_key[:-1] if old_key.endswith("m") else old_key
                new_root = new_key[:-1] if new_key.endswith("m") else new_key
                semi = (scoremill._KEY_PC[new_root]
                        - scoremill._KEY_PC[old_root]) % 12
                if semi > 6:
                    semi -= 12
                if semi:
                    mag = abs(semi)
                    steps = (scoremill._SEMI_STEPS[mag % 12]
                             + 7 * (mag // 12)) * (1 if semi >= 0 else -1)
                    for v in sec.voices:
                        if v.drums:
                            continue
                        for n in v.notes:
                            for p in n.pitches:
                                if not s.pitch_lo <= p + semi <= s.pitch_hi:
                                    raise CompositionError(
                                        f"spec: variant '{sec_name}' in key "
                                        f"'{new_key}' moves MIDI {p} outside "
                                        f"{s.pitch_lo}-{s.pitch_hi}")
                    for v in sec.voices:
                        if v.drums:
                            continue
                        for n in v.notes:
                            n.pitches = [p + semi for p in n.pitches]
                            if n.spell:
                                sp_new = []
                                for (lt, _al, oc), p in zip(n.spell,
                                                            n.pitches):
                                    idx = (oc * 7
                                           + scoremill.LETTERS.index(lt)
                                           + steps)
                                    nl = scoremill.LETTERS[idx % 7]
                                    no = idx // 7
                                    al = p - (12 * (no + 1)
                                              + scoremill.STEP[nl])
                                    sp_new.append((nl, al, no)
                                                  if -2 <= al <= 2 else None)
                                n.spell = sp_new if all(sp_new) else None
                sec.key = new_key
                if sec.keys:
                    sec.keys = {b: scoremill._transpose_key(k, semi)
                                for b, k in sec.keys.items()}
                for v in sec.voices:
                    if not v.drums:
                        v.key = scoremill._resolve_key(new_key)
            if sd.get("time"):
                sec.bpb = scoremill._meter_beats(sd["time"])
                sec.time_sig = sd["time"]
        else:
            sec = s.section(sec_name, key=sd.get("key"), time=sd.get("time"))
        for tc in sd.get("time_changes", []):
            sec.time_change(_need(tc, "bar", "a time change"),
                            _need(tc, "time", "a time change"))
        for kc in sd.get("key_changes", []):
            sec.key_change(_need(kc, "bar", "a key change"),
                           _need(kc, "key", "a key change"))
        for vd in sd.get("voices", []):
            vname = vd.get("name", "kit" if vd.get("drums") else "v")
            existing = next((x for x in sec.voices
                             if x.name == f"{sec.name}.{vname}"), None)
            if existing is not None and sd.get("variant_of"):
                v = existing
            elif vd.get("drums"):
                v = sec.drums(vname, vel=vd.get("vel", 70))
                v.absolute_onsets(vd.get("absolute", False))
            else:
                v = sec.voice(vname, vel=vd.get("vel", 50),
                              octave=vd.get("octave", 4),
                              program=vd.get("program", 0),
                              channel=vd.get("channel", 0),
                              absolute=vd.get("absolute", False),
                              transpose=vd.get("transpose", 0))
            if vd.get("bars"):
                dyns = vd.get("dynamics")
                if isinstance(dyns, dict):
                    dyns = {int(k): val for k, val in dyns.items()}
                v.bars(vd["bars"], dynamics=dyns)
            if vd.get("lyrics"):
                v.lyrics(vd["lyrics"])
            h = vd.get("harmony")
            if h:
                avoid = None
                if h.get("avoid"):
                    avoid = next((x for x in sec.voices if x is not v
                                  and x.name.split(".", 1)[1] == h["avoid"]),
                                 None)
                    if avoid is None:
                        raise CompositionError(
                            f"spec: harmony avoids voice '{h['avoid']}', "
                            f"which section '{sec.name}' has not written "
                            f"yet — list that voice before this one")
                v.harmony(_need(h, "symbols", "a harmony"),
                          style=h.get("style", "block"),
                          slots=h.get("slots", "bar"),
                          octave=h.get("octave", 3),
                          voicing=h.get("voicing", "plain"), avoid=avoid,
                          pattern=h.get("pattern"), unit=h.get("unit", 0.5))
            for ctrl in vd.get("controls", []):
                ck = ctrl.get("kind", "cc")
                if ck == "cc":
                    v.cc(_need(ctrl, "control", "a cc control"),
                         ctrl.get("beat", 0.0),
                         _need(ctrl, "value", "a cc control"))
                elif ck == "cc_ramp":
                    v.cc_ramp(_need(ctrl, "control", "a cc_ramp"),
                              _need(ctrl, "from", "a cc_ramp"),
                              _need(ctrl, "to", "a cc_ramp"),
                              _need(ctrl, "val_from", "a cc_ramp"),
                              _need(ctrl, "val_to", "a cc_ramp"),
                              ctrl.get("steps", 16))
                elif ck == "bend":
                    v.pitch_bend(ctrl.get("beat", 0.0),
                                 _need(ctrl, "cents", "a pitch bend"))
                elif ck == "bend_ramp":
                    v.bend_ramp(_need(ctrl, "from", "a bend_ramp"),
                                _need(ctrl, "to", "a bend_ramp"),
                                _need(ctrl, "cents_from", "a bend_ramp"),
                                _need(ctrl, "cents_to", "a bend_ramp"),
                                ctrl.get("steps", 16))
                elif ck == "touch":
                    v.aftertouch(ctrl.get("beat", 0.0),
                                 _need(ctrl, "value", "an aftertouch"))
                else:
                    raise CompositionError(
                        f"spec: unknown control kind '{ck}'")
        if sd.get("pedal") is not None:
            sec.pedal(sd["pedal"], depth=sd.get("pedal_depth", 127))
        if sd.get("soft"):
            sec.soft()
        if sd.get("rubato"):
            r = sd["rubato"]
            sec.rubato(r.get("depth", 0.05), r.get("phrase", 2),
                       r.get("shape", "arch"))
        if sd.get("swing"):
            sw = sd["swing"]
            sec.swing(sw.get("amount", 0.62), sw.get("unit", "eighth"))
        if sd.get("repeat") is not None:
            rep = sd["repeat"]
            if isinstance(rep, dict):
                sec.repeat(rep.get("times", 2), endings=rep.get("endings"))
            else:
                sec.repeat(rep)
    for sg in spec.get("staff_groups", []):
        s.staff_group(
            _need(sg, "name", "a staff_group"),
            _need(sg, "roles", "a staff_group"),
            bracket=sg.get("bracket", "bracket"),
        )
    for tc in spec.get("tempo_changes", []):
        s.tempo_change(*(_need(tc, k, "a tempo change")
                         for k in ("section", "bar", "bpm")))
    for r in spec.get("ritardando", []):
        s.ritardando(*(_need(r, k, "a ritardando")
                       for k in ("section", "from", "to", "bpm")))
    if spec.get("arrange"):
        s.arrange(spec["arrange"])
    if spec.get("transpose"):
        s.transpose(spec["transpose"])
    return s


def _guard(fn):
    """Wrap a tool so a CompositionError comes back as data, not a crash."""
    try:
        return fn()
    except CompositionError as e:
        return {"error": str(e)}


@mcp.tool()
def report(spec: dict) -> dict:
    """Build the song from `spec` and return report(): sections (with
    per-section duration_s), voices, ranges, tempo-integrated density_nps,
    total duration_s, per-voice pitch metrics (pitch-class histogram,
    out-of-key rate, interval distribution, self-similarity, grace count),
    lint findings, and pedal-aware rubs."""
    return _guard(lambda: build_song(spec).report())


@mcp.tool()
def lint(spec: dict, mode: str = "full", only: str = "") -> dict:
    """Build the song and return its counterpoint findings. mode is
    "full" (collisions + parallels), "homophonic" (collisions only), or
    "strict" (adds voice crossings, unresolved leading tones, unprepared
    dissonances, tessitura warnings, and chords too wide for one hand).
    `only` names one section to check alone."""
    return _guard(lambda: {"findings": build_song(spec).lint(
        quiet=True, mode=mode, only=only or None)})


@mcp.tool()
def rubs(spec: dict, only: str = "", min_beats: float = 0.5) -> dict:
    """Build the song and return the notes of two voices a minor second,
    major seventh, or minor ninth apart that ring together for at least
    `min_beats`, following the pedaling (a note held by the pedal rings
    until the pedal changes). `only` names one section."""
    return _guard(lambda: {"findings": build_song(spec).rubs(
        quiet=True, only=only or None, min_beats=min_beats)})


@mcp.tool()
def find_motif(spec: dict, fragment: str, key: str = "",
               only: str = "") -> dict:
    """Build the song and list every place the notation `fragment`
    sounds with its rhythm and intervals intact, at any exact
    transposition: {section, voice, at, semitones}. `key` reads the
    fragment (the song's key by default); `only` names one section."""
    return _guard(lambda: {"matches": build_song(spec).find(
        fragment, key=key or None, only=only or None)})


@mcp.tool()
def analyze_midi(path: str, per: str = "bar", grid: int = 48,
                 motif: str = "", key: str = "",
                 split_sections: bool = False) -> dict:
    """Read the Standard MIDI File at `path` and return its report (with
    lint findings and rubs), the chords and Roman-numeral functional
    analysis per beat, half bar, or bar (`per`), and (with `motif` read
    in `key`) where that motif sounds. `split_sections=True` slices the
    score at SMF section markers."""
    def go():
        try:
            s = Song.from_midi(path, grid=grid or None,
                               split_sections=split_sections)
        except (OSError, EOFError, ValueError) as e:
            return {"error": f"cannot read {path}: {e}"}
        out = {"report": s.report(), "chords": s.chords(per=per),
               "roman_numerals": s.roman_numerals(per=per)}
        if motif:
            out["matches"] = s.find(motif, key=key or None)
        return out
    return _guard(go)


@mcp.tool()
def functional_harmony(spec: dict, per: str = "bar",
                       modulations: bool = True) -> dict:
    """Build the song and return Roman-numeral functional harmonic
    analysis (`roman`, `function`, `key`, `written_key`, `modulated`)
    across windows of `per` ('beat', 'half', or 'bar'), tracking
    secondary dominants, borrowed chords, and key-center modulations."""
    return _guard(lambda: {"harmony": build_song(spec).roman_numerals(
        per=per, modulations=modulations)})


@mcp.tool()
def musicxml(spec: dict, path: str = "", piano: str = "",
             auto_ottava: bool = False) -> dict:
    """Build the song and return MusicXML 4.0 source; also write it to
    `path` when given (compressed '.mxl' when `path` ends with '.mxl',
    else UTF-8 XML)."""
    def go():
        if piano not in ("", "auto", "true", "false"):
            raise CompositionError(
                'musicxml: piano is "", "auto", "true", or "false"')
        p_opt = None if piano in ("", "auto") else (piano == "true")
        xml = build_song(spec).to_musicxml(
            path or None, piano=p_opt, auto_ottava=auto_ottava
        )
        res = {"musicxml": xml}
        if path:
            res["path"] = path
        return res
    return _guard(go)


@mcp.tool()
def analyze_musicxml(path: str, per: str = "bar",
                     motif: str = "", key: str = "") -> dict:
    """Read a MusicXML 3.x/4.0 file (`.musicxml`, `.xml`, or `.mxl`) at
    `path` and return its report, chords, Roman-numeral functional
    harmony, and optional motif occurrences."""
    def go():
        s = Song.from_musicxml(path)
        out = {"report": s.report(), "chords": s.chords(per=per),
               "roman_numerals": s.roman_numerals(per=per)}
        if motif:
            out["matches"] = s.find(motif, key=key or None)
        return out
    return _guard(go)


@mcp.tool()
def same_shape(a: str, b: str, key: str = "C") -> dict:
    """Whether two notation fragments carry the same rhythm and the same
    intervals, one an exact chromatic transposition of the other: the
    check that a motif was moved without being altered."""
    return _guard(lambda: {"same": scoremill.same_shape(a, b, key)})


@mcp.tool()
def save_midi(spec: dict, path: str) -> dict:
    """Build the song and write it to a Standard MIDI File at `path`.
    Returns the path and the report."""
    def go():
        s = build_song(spec)
        s.save(path)
        return {"path": path, "report": s.report()}
    return _guard(go)


@mcp.tool()
def lilypond(spec: dict, path: str = "", piano: str = "",
             auto_ottava: bool = False) -> dict:
    """Build the song and return engraved LilyPond source; also write it
    to `path` when given. `piano` is "" (automatic grand-staff folding
    for solo piano scores), "true" (force two-staff PianoStaff), or
    "false" (one staff per voice role). Run the result through `lilypond`
    for a PDF."""
    def go():
        if piano not in ("", "auto", "true", "false"):
            raise CompositionError(
                'lilypond: piano is "", "auto", "true", or "false"')
        p_opt = None if piano in ("", "auto") else (piano == "true")
        return {"lilypond": build_song(spec).to_lilypond(
            path or None, piano=p_opt, auto_ottava=auto_ottava)}
    return _guard(go)


@mcp.tool()
def events(spec: dict) -> dict:
    """Build the song and return the raw event stream as a list of
    [tick, kind, channel, a, b] rows at 480 ticks per beat, kind in
    on/off/cc64/cc67/tempo."""
    return _guard(lambda: {"events": [list(e) for e in build_song(spec).events()]})


@mcp.tool()
def harmony_analysis(spec: dict, per: str = "beat") -> dict:
    """Build the song and name the chord that sounds in each window of a
    beat, half bar, or bar (`per`), merging runs of one chord: a list of
    {section, at, beats, chord}. Use it to check written harmony against
    the intended progression."""
    return _guard(lambda: {"chords": build_song(spec).chords(per=per)})


@mcp.tool()
def transform(kind: str, fragment: str, degrees: int = 0,
              axis: str = "g4", factor: float = 2.0,
              beats_per_bar: float = 4.0, semitones: int = 0,
              key: str = "C", octave: int = 4) -> dict:
    """Apply a motif transform to a notation fragment, string to string.
    kind: "shift" (uses degrees), "invert" (uses axis), "retro",
    "stretch" (uses factor), "rebar" (uses beats_per_bar), "transpose"
    (chromatic, uses semitones and the key the fragment is read in),
    "double" (adds each note a diatonic interval away: degrees 7 or -7
    for octaves, -2 for thirds), or "transpose_chords" (the fragment is
    chord symbols, moved by semitones and spelled for key, or for the
    new key when key is left at "C"). `octave` sets the opening sticky
    octave for shift, invert, transpose, and double."""
    def go():
        if kind == "transpose":
            return {"result": transpose(fragment, semitones, key,
                                        octave=octave)}
        if kind == "double":
            return {"result": double(fragment, degrees, octave=octave)}
        if kind == "transpose_chords":
            return {"result": transpose_chords(fragment, semitones,
                                               None if key == "C" else key)}
        if kind == "shift":
            return {"result": shift(fragment, degrees, octave=octave)}
        if kind == "invert":
            return {"result": invert(fragment, axis, octave=octave)}
        if kind == "retro":
            return {"result": retro(fragment)}
        if kind == "stretch":
            return {"result": stretch(fragment, factor)}
        if kind == "rebar":
            return {"result": rebar(fragment, beats_per_bar)}
        return {"error": f"unknown transform '{kind}'"}
    return _guard(go)


@mcp.tool()
def harmonize_melody(fragment: str, symbols: str, key: str = "C",
                     voices: int = 3, bass: str = "",
                     slots: str = "bar",
                     min_beats: float = 0.0,
                     span: int = 0) -> dict:
    """Voice a melody fragment as chords under chord symbols (one per
    bar, half bar, or `slots` beats given as a number), string to string,
    voicing notes of at least `min_beats` beats within `span` semitones
    below (0 chooses automatically by voice count) so that, wherever the
    chords leave a choice, no voices, and none against the optional
    `bass` fragment, move in consecutive fifths or octaves."""
    return _guard(lambda: {"result": harmonize(
        fragment, symbols, key, voices, span=span or None,
        bass=bass or None, slots=slots, min_beats=min_beats)})


@mcp.tool()
def note_pitch(name: str, key: str = "C") -> dict:
    """The MIDI pitch number of a written note with its octave ('c#5',
    'bb3'), applying `key`'s signature when no accidental is written."""
    return _guard(lambda: {"pitch": scoremill.note_pitch(name, key)})


@mcp.tool()
def note_name(pitch: int, key: str = "C") -> dict:
    """Spell a MIDI pitch number as a note name with an explicit
    accidental ('c#4', 'eb4', 'cn4'), spelled for `key`."""
    return _guard(lambda: {"name": scoremill.note_name(pitch, key)})


@mcp.tool()
def chord_tone_below(pitch: int, symbol: str, gap: int = 3) -> dict:
    """The highest tone of chord `symbol` at least `gap` semitones below
    `pitch`."""
    return _guard(
        lambda: {"pitch": scoremill.chord_tone_below(pitch, symbol, gap)})


@mcp.tool()
def chords(symbol: str, octave: int = 4) -> dict:
    """The MIDI pitches of a chord symbol (Cmaj9, D7b9, F/A), slash bass
    first when present."""
    return _guard(lambda: {"pitches": chord_pitches(symbol, octave)})


@mcp.tool()
def scale(key: str, octave: int = 4) -> dict:
    """The seven MIDI pitches of a key's diatonic scale, ascending from
    the tonic (major keys give major, minor keys give natural minor)."""
    return _guard(lambda: {"pitches": scale_pitches(key, octave)})


_PLAYER = None
_PLAY_TMP = None


def _close_player():
    global _PLAYER, _PLAY_TMP
    if _PLAYER is not None:
        try:
            _PLAYER.close()
        except Exception:
            pass
        _PLAYER = None
    if _PLAY_TMP and os.path.exists(_PLAY_TMP):
        try:
            os.remove(_PLAY_TMP)
        except OSError:
            pass
        _PLAY_TMP = None


@mcp.tool()
def play_song(spec: dict, port: str = "", remote: str = "",
              only: str = "", token: str = "",
              start_s: float = 0.0) -> dict:
    """Build the song from `spec` and start real-time background MIDI
    playback on a local hardware output (`port` substring, or the first
    available instrument) or over TCP to a `jukebox.py --forward` host
    (`remote`, e.g. '192.0.2.10' or '192.0.2.10:13949', with optional
    HMAC `token`). `only` auditions one section; `start_s` seeks into
    the piece. Use `stop_playback` to stop."""
    def go():
        global _PLAYER, _PLAY_TMP
        from scoremill import jukebox
        s = build_song(spec)
        _close_player()
        fd, tmp = tempfile.mkstemp(prefix="scoremill_mcp_", suffix=".mid")
        os.close(fd)
        try:
            s.save(tmp, only=only or None)
            rem = (jukebox._parse_hostport(remote,
                                           jukebox.DEFAULT_FORWARD_PORT)
                   if remote else None)
            player = jukebox.Player(port=port or None, remote=rem,
                                    token=token or None)
            player.play(tmp, title=s.title or "MCP Audition",
                        start_s=start_s)
        except (OSError, RuntimeError, ValueError) as e:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            return {"error": str(e)}
        _PLAYER = player
        _PLAY_TMP = tmp
        return {"playing": True, "port": player.port_name,
                "start_s": max(0.0, float(start_s)),
                "duration_s": s.report()["duration_s"]}
    return _guard(go)


@mcp.tool()
def to_notation(spec: dict) -> dict:
    """Build the song from `spec` and decompile every section back into
    compact, bar-checked scoremill notation `{section: {role: text}}`."""
    return _guard(lambda: {"notation": build_song(spec).to_notation()})


@mcp.tool()
def to_script(spec: dict, path: str = "") -> dict:
    """Build the song from `spec` and emit a standalone Python script
    reconstructing it through scoremill's `Song` API; optionally save to
    `path`."""
    def go():
        scr = build_song(spec).to_script()
        res = {"script": scr}
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(scr)
            res["path"] = path
        return res
    return _guard(go)


@mcp.tool()
def decompile_midi(path: str, grid: int = 48,
                   split_sections: bool = True,
                   as_script: bool = False) -> dict:
    """Read a Standard MIDI File at `path` and decompile it into compact,
    editable scoremill text notation (and a runnable Python script when
    `as_script=True`), returning its report alongside."""
    def go():
        try:
            s = Song.from_midi(path, grid=grid or None,
                               split_sections=split_sections,
                               split_bars=True)
        except (OSError, EOFError, ValueError) as e:
            return {"error": f"cannot read {path}: {e}"}
        out: dict[str, Any] = {"notation": s.to_notation(), "report": s.report()}
        if as_script:
            out["script"] = s.to_script()
        return out
    return _guard(go)


@mcp.tool()
def decompile_musicxml(path: str, as_script: bool = False) -> dict:
    """Read a MusicXML 3.x/4.0 file (`.musicxml`, `.xml`, or `.mxl`) at
    `path` and decompile it into editable scoremill text notation (and a
    runnable Python script when `as_script=True`)."""
    def go():
        s = Song.from_musicxml(path)
        out: dict[str, Any] = {"notation": s.to_notation(), "report": s.report()}
        if as_script:
            out["script"] = s.to_script()
        return out
    return _guard(go)


@mcp.tool()
def render_wav(spec: dict, path: str, sample_rate: int = 44100,
               only: str = "", normalize: bool = True,
               soundfont: str = "") -> dict:
    """Build the song from `spec`, synthesize a stereo 16-bit PCM `.wav`
    file at `path` (using the built-in multi-harmonic MPE synthesizer or
    `fluidsynth` when `soundfont` names an `.sf2`), and return `path`
    plus acoustic verification metrics."""
    def go():
        s = build_song(spec)
        s.to_wav(path, sample_rate=sample_rate, only=only or None,
                 normalize=normalize, soundfont=soundfont or None)
        return {
            "path": path,
            "audio_report": s.audio_report(
                sample_rate=min(sample_rate, 44100),
                only=only or None,
                normalize=normalize,
            ),
        }
    return _guard(go)


@mcp.tool()
def audio_check(spec: dict, sample_rate: int = 22050,
                only: str = "", normalize: bool = True) -> dict:
    """Synthesize the song from `spec` in memory and return acoustic
    verification metrics (`peak_dbfs`, `rms_dbfs`, `crest_factor_db`,
    `dynamic_range_db`, `clipping_samples`, `silence_ratio`,
    `spectral_centroid_hz`)."""
    return _guard(lambda: build_song(spec).audio_report(
        sample_rate=sample_rate, only=only or None, normalize=normalize))


@mcp.tool()
def stop_playback() -> dict:
    """Stop any active MCP MIDI playback and release all notes and pedals."""
    _close_player()
    return {"stopped": True}


@mcp.tool()
def cheatsheet() -> str:
    """The scoremill notation cheat sheet."""
    return scoremill.CHEATSHEET


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
