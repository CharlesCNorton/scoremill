#!/usr/bin/env python3
"""scoremill — text-notation MIDI composition for language-model agents.

Translates a compact text notation into expressive MIDI for solo piano
or multi-channel instruments. Input is validated at parse time — bar
lengths, instrument range, and voice alignment — and errors include
corrective suggestions.

Command line: --guide (worked example), --cheatsheet (syntax summary),
--test (test suite).

NOTATION REFERENCE

  Pitch     c d e f g a b, optional accidental (# b n), optional octave
            digit. The octave persists per voice until changed:
            "c4 d e f" = C4 D4 E4 F4. Octave 4 contains middle C. The
            song key signature is applied automatically: with key="F",
            "b" denotes B-flat and "bn" B natural. Minor keys ("Am",
            "Dm", ...) use the relative major signature; accidentals
            such as the raised leading tone are written explicitly.
            Pitches outside the instrument range (default 21-108, a
            standard piano) are rejected; Song(pitch_range=(lo, hi))
            overrides.
  Duration  trailing letter w h q e s t x (whole through sixty-fourth),
            with up to two dots (q. = 1.5 beats, q.. = 1.75). Persists
            until changed: "c4q d e f gh" is three further quarters,
            then a half. "r" denotes a rest.
  Repeat    c4e*4 writes a token four times; (c4e d4e)*3 repeats a
            group, which may hold barlines: (c4w |)*8.
  Chord     [c4 e g]h — simultaneous pitches with a shared duration.
  Tuplet    {c4 d4 e4}q — members divide the span equally. Members may
            be chords ({[c4 e4] d4 [c4 e4]}q) or tuplets of their own
            ({c4 {d4 e4 f4} g4}q), which divide their member's share,
            and do not carry duration letters.
  Grace     +d5 — sounds approximately 60 ticks before the next note;
            multiple grace notes stack.
  Tie       trailing ~ joins the note to the next note, which must
            repeat the same pitch (validated). A tie on a voice's
            final note means laissez vibrer: the note rings past its
            written length.
  Marks     > accent, ' staccato, _ legato, ^ fermata (the moment is
            held: time stretches by Song(fermata=) under the note, or
            under a rest for a general pause), & rolled chord, % trill
            (diatonic upper neighbor at Song(trill_rate=) beats per
            alternation).
  Pedal     ped presses the sustain pedal at the next note, or changes
            it there (lifted just before, pressed just after); lift
            releases it. A section ends with the pedal lifted.
  Dynamics  !ppp !pp !p !mp !mf !f !ff !fff set the level until
            changed; "cresc" and "dim" interpolate toward the next
            dynamic mark, which must exist (validated).
  Barline   | asserts the bar is exactly full. Errors report the
            difference and the offending bar's tokens. Song(pickup=N)
            permits a short first bar of exactly N beats; a full first
            bar remains legal. In a section that opens with a pickup,
            bar numbers, the pedal, tempo changes, swing, and the
            downbeat lean all count from the first downbeat.
  Meter     M:3/4 at the start of a bar changes the meter from that
            bar on, for every voice of the section;
            section.time_change(bar, "3/4") declares the same change.
            Bar checks, bar numbers, pedaling by the bar,
            harmony(slots="bar"), and the engraving follow the meters.
  Key       K:Am at the start of a bar changes the key signature from
            that bar on, for every voice of the section;
            section.key_change(bar, "Am") declares the same change.
  Onset     c5e@3 places a note's onset at beat 3 from the voice's
            start, after voice.absolute_onsets(); a gap is filled with
            a rest (the marks and graces written before the note stay
            with it), and an onset that earlier material has already
            passed is an error.
  Drums     section.drums() is a General MIDI percussion voice on
            channel 10, written with drum names in place of pitches:
            "bde hh sn hh | [bd hh]q ..." (names in DRUMS).

MOTIF TRANSFORMS (string to string)

  shift(frag, n)           diatonic transposition by n scale steps;
                           explicit alterations travel with their degree
  invert(frag, axis)       diatonic inversion about an axis pitch;
                           alterations are mirrored (# becomes b)
  retro(frag)              retrograde; graces stay with their notes and
                           tuplet members reverse (no barlines,
                           dynamics, or ties inside)
  stretch(frag, factor)    augmentation (2) or diminution (0.5)
  rebar(frag, beats)       insert barlines every N beats, following
                           sticky durations; errors if a token would
                           cross a barline
  transpose(frag, n, key)  chromatic transposition by n semitones,
                           spelled by interval with explicit accidentals
  double(frag, degrees)    every note doubled a diatonic interval away:
                           7 the octave above, -7 below, -2 in thirds
  harmonize(frag, symbols, key, voices=3, bass=, slots=, min_beats=0)
                           each melody note (at least min_beats long)
                           the top of a chord, the added notes chosen
                           over the whole passage so that, where the
                           chords leave a choice, no voices, nor any
                           against the bass, move in consecutive fifths
                           or octaves
  An onset anchor (c5e@3) stays with its note under every transform;
  stretch moves it with the note.
  map_notes(frag, fn, key) each note rewritten by fn, which receives a
                           Mapped (pitch, beats, at, bar) and returns a
                           pitch, a list of pitches (a chord), [] (a
                           rest), or None (unchanged)

QUERY HELPERS

  chord_pitches("Cmaj9"), scale_pitches("Am"), note_pitch("c#5", key=),
  note_name(61, key="Dm") -> "c#4" (spelled for the key, accidental
  explicit), transpose_chords("C G7/B", 1) -> "Db Ab7/C",
  chord_tone_below(72, "Dm7") -> 69 (the highest chord tone at least a
  minor third down), same_shape(a, b) (the same rhythm and intervals,
  one an exact transposition of the other).

HARMONY

  voice.harmony("C Am7 F G7", style=..., voicing=..., slots=...,
                avoid=..., pattern=..., unit=...)
  Qualities: m 7 maj7 m7 6 m6 dim dim7 m7b5 aug sus2 sus4 9 maj9 m9
  add9 mmaj7 m11 7sus4 9sus4 7b5 7#5 7b9 7#9 11 13; slash bass (C/G);
  "." repeats the previous symbol. slots="half" places two symbols per
  bar, and a number places one symbol per that many beats (slots=1
  splits a 3/4 bar 1 + 2 with "Dm A7 ."). voicing="smooth" selects
  inversions that minimize movement from
  the previous chord. avoid=<voice> drops accompaniment chord tones
  that would double that voice's pitch classes on a shared onset, and
  keeps every tone off a pitch that voice is sounding, struck or held
  (a figure tone moves an octave, a chord leaves it out). When the
  song has a pickup and the voice is empty, harmony inserts the pickup
  rest itself; the rest gives way when the voices written by hand open
  on a downbeat, whichever is written first.
  Styles: block root fifth waltz alberti arp broken stride (waltz,
  stride, and broken fill fractional meters). pattern= replaces the
  style with any figure: indices into the chord's tone ladder (its
  tones stacked up by octaves, a slash bass at 0), stepped `unit` beats
  at a time: pattern="0 2 3 4 3 2", unit=1/3 is a rolling triplet
  arpeggio; "0+4" strikes two ladder tones, "r" rests, and a step may
  carry its own length, as the habanera "0:e. 4:s 2+3:e 2+3:e" does.
  Symbols repeat with *: "Am*4".

STRUCTURE

  s = Song(tempo=92, time="3/4", key="F", pickup=1, title="Evening",
           composer="An Agent")              # title/composer: MIDI and LilyPond
  A = s.section("A")
  J = s.section("Jig", key="Bb", time="6/8")     # per-section overrides
  J.time_change(9, "9/8")                        # its meter from bar 9 on
  J.key_change(13, "Eb")                         # its key from bar 13 on
  A.voice("rh", vel=52).bars(["..."], dynamics={1: "!mf"})
  A.voice("str", program=48, channel=1)          # second timbre; a channel
                                                 # may change program by section
  echo = A.variant("A2", vel_scale=0.85)
  s.arrange("A A2 Jig A")
  s.save("piece.mid"); s.play(); s.play(only="Jig", port="Synth")

EXPRESSION

  Song(swing=0.62, swing_unit="eighth"|"sixteenth", humanize=2,
       expressive=True, fermata=1.55, trill_rate=0.125)
  section.rubato(depth, phrase, shape="arch"|"cradle")
  section.pedal("bar"|"half"|beats); section.soft()   # una corda
  section.swing(0.66, "eighth")                  # the section's own swing
  Song(dynamics={"p": 45, "f": 80})              # retune the levels
  s.tempo_change(section, bar, bpm)              # step change
  s.ritardando(section, bar_from, bar_to, bpm)   # linear ramp
  A tempo plan belongs to its section: every section begins at the
  song tempo.

ANALYSIS

  describe() prints a summary. lint() returns counterpoint findings
  located by bar and beat: unison collisions (including strikes
  against held notes) and consecutive parallel fifths and octaves on
  both the top and bottom lines of each voice pair.
  lint(mode="homophonic") keeps only collisions, for textures that
  double melody and accompaniment by design; lint(mode="strict") adds
  voice crossings, unresolved leading tones, unprepared dissonances,
  tessitura, and unrolled chords wider than a tenth; lint(only="Fugue")
  checks one section. report() returns
  a dictionary of sections, voices, ranges, density, per-voice pitch
  metrics, duration (tempo map included), lint results, and rubs,
  suitable for assertions. chords(per="beat"|"half"|"bar") names the harmony
  that sounds, window by window, so the progression can be checked
  without listening. rubs() finds notes of different voices a minor
  second, major seventh, or minor ninth apart that ring together,
  following the pedaling, since a note held by the pedal keeps
  sounding. find(frag) lists every place a motif sounds at any exact
  transposition, so a variation can be checked for leaving it intact.
  to_lilypond(path) engraves the song as LilyPond source with
  dynamics, hairpins, articulations, trills, pedaling, and tempo marks.
  Song.from_midi(path) reads a MIDI file into a Song, so all of these
  apply to music scoremill did not write.

RAW ACCESS

  song.events() returns the fully expressive event stream as sorted
  (tick, kind, channel, a, b) tuples, kind in {"on", "off", "cc64",
  "cc67", "tempo"}, at TPB (480) ticks per beat. Each key is well
  formed on its channel: a note is released no later than the next
  strike of the same pitch, and strikes of one key at one tick merge.
  play(count_in=N) taps N beats before the music; play(progress=fn)
  calls fn(msg) per message. Notes may also be appended to a Voice
  directly; direct injection bypasses notation validation, and
  Note(..., vels=[...]) gives each pitch of a chord its own velocity.

RECOMMENDED WORKFLOW

  1. Write sections with bars() and harmony(); structural errors are
     reported at parse time.
  2. Review describe(), lint(), and report().
  3. Audition with play(only=<section>).
  4. Render with save(<path>): a type 1 MIDI file with a conductor
     track and a track per voice role (tracks=False: one track).
"""
from __future__ import annotations

import bisect
import itertools
import math
import numbers
import re
import sys
import time
from collections import namedtuple
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from typing import TypeGuard

import mido

__version__ = "1.0.0"

TPB = 480
PIANO_LO, PIANO_HI = 21, 108
_MIN_TICKS = 20            # the shortest note the renderer sounds

STEP = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
LETTERS = "cdefgab"
SHARP_ORDER = ["f", "c", "g", "d", "a", "e", "b"]
FLAT_ORDER = ["b", "e", "a", "d", "g", "c", "f"]
KEYS = {
    "C": (0, "#"), "G": (1, "#"), "D": (2, "#"), "A": (3, "#"),
    "E": (4, "#"), "B": (5, "#"), "F#": (6, "#"), "C#": (7, "#"),
    "F": (1, "b"), "Bb": (2, "b"), "Eb": (3, "b"), "Ab": (4, "b"),
    "Db": (5, "b"), "Gb": (6, "b"), "Cb": (7, "b"),
}
RELATIVE_MAJOR = {
    "Am": "C", "Em": "G", "Bm": "D", "F#m": "A", "C#m": "E", "G#m": "B",
    "D#m": "F#", "A#m": "C#",
    "Dm": "F", "Gm": "Bb", "Cm": "Eb", "Fm": "Ab", "Bbm": "Db",
    "Ebm": "Gb", "Abm": "Cb",
}
DUR = {"w": 4.0, "h": 2.0, "q": 1.0, "e": 0.5, "s": 0.25, "t": 0.125,
       "x": 0.0625}
DUR_ORDER = "whqestx"
DYN = {"ppp": 18, "pp": 28, "p": 38, "mp": 48, "mf": 58, "f": 70,
       "ff": 84, "fff": 96}

# General MIDI percussion (channel 10): short drum names -> note numbers.
DRUMS = {
    "bd": 36, "kick": 36, "bd2": 35, "sn": 38, "snare": 38, "sd": 38,
    "rim": 37, "clap": 39, "esn": 40, "lt": 45, "mt": 47, "ht": 50,
    "lft": 41, "hft": 43, "hh": 42, "hc": 42, "ho": 46, "hp": 44,
    "cr": 49, "crash": 49, "cr2": 57, "sp": 55, "ch": 52, "rd": 51,
    "ride": 51, "rb": 53, "cb": 56, "tamb": 54, "clave": 75, "wood": 76,
    "tri": 81,
}
_DRUM_NAMES = sorted(DRUMS, key=len, reverse=True)

# LilyPond note spelling (english note names) and durations.
_LY_SHARP = {0: "c", 1: "cs", 2: "d", 3: "ds", 4: "e", 5: "f", 6: "fs",
             7: "g", 8: "gs", 9: "a", 10: "as", 11: "b"}
_LY_FLAT = {0: "c", 1: "df", 2: "d", 3: "ef", 4: "e", 5: "f", 6: "gf",
            7: "g", 8: "af", 9: "a", 10: "bf", 11: "b"}
_LY_DUR = {4.0: "1", 6.0: "1.", 2.0: "2", 3.0: "2.", 1.0: "4", 1.5: "4.",
           0.5: "8", 0.75: "8.", 0.25: "16", 0.375: "16.", 0.125: "32",
           0.1875: "32.", 0.0625: "64", 0.09375: "64.", 7.0: "1..",
           3.5: "2..", 1.75: "4..", 0.875: "8..", 0.4375: "16..",
           0.21875: "32..", 0.109375: "64..", 0.03125: "128",
           0.046875: "128.", 0.0546875: "128.."}

# LilyPond drum-mode names for the General MIDI percussion notes in DRUMS.
_LY_DRUM = {35: "bda", 36: "bd", 37: "ss", 38: "sn", 39: "hc", 40: "sne",
            41: "tomfl", 42: "hh", 43: "tomfh", 44: "hhp", 45: "toml",
            46: "hho", 47: "tomml", 49: "cymc", 50: "tomh", 51: "cymr",
            52: "cymch", 53: "rb", 54: "tamb", 55: "cyms", 56: "cb",
            57: "cymcb", 75: "cl", 76: "wbh", 81: "trio"}


def _ly_octave(octv: int) -> str:
    return "'" * (octv - 3) if octv >= 3 else "," * (3 - octv)


def _ly_pitch(midi: int, flat: bool) -> str:
    name = (_LY_FLAT if flat else _LY_SHARP)[midi % 12]
    return name + _ly_octave(midi // 12 - 1)


def _ly_spelled(letter: str, alter: int, octv: int) -> str:
    """A written spelling in LilyPond's english names: ef', css''."""
    return (letter + ("s" * alter if alter > 0 else "f" * -alter)
            + _ly_octave(octv))


def _ly_string(text) -> str:
    """Text as a LilyPond string, its quotes and backslashes escaped, so
    a title or a voice name can never end the string it is written in."""
    return ('"' + " ".join(str(text).split()).replace("\\", "\\\\")
            .replace('"', '\\"') + '"')


def _real(x: Any) -> "TypeGuard[float]":
    """Whether x is a finite real number; True and False are not."""
    return (isinstance(x, numbers.Real) and not isinstance(x, bool)
            and float("-inf") < float(x) < float("inf"))


CHORD_QUALITY = {
    "": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10),
    "maj7": (0, 4, 7, 11), "m7": (0, 3, 7, 10), "dim": (0, 3, 6),
    "dim7": (0, 3, 6, 9), "m7b5": (0, 3, 6, 10),
    "sus4": (0, 5, 7), "sus2": (0, 2, 7), "aug": (0, 4, 8),
    "6": (0, 4, 7, 9), "m6": (0, 3, 7, 9),
    "9": (0, 4, 7, 10, 14), "maj9": (0, 4, 7, 11, 14),
    "m9": (0, 3, 7, 10, 14), "add9": (0, 4, 7, 14),
    "mmaj7": (0, 3, 7, 11), "m11": (0, 3, 7, 10, 17),
    "7sus4": (0, 5, 7, 10), "9sus4": (0, 5, 7, 10, 14),
    "7b5": (0, 4, 6, 10), "7#5": (0, 4, 8, 10),
    "7b9": (0, 4, 7, 10, 13), "7#9": (0, 4, 7, 10, 15),
    "11": (0, 7, 10, 14, 17), "13": (0, 4, 10, 14, 21),
}

MARKS = "~>'_^&%"
MARKS_RX = r"(?:[~>'_^&]|%(?:[mwt])?(?:##|bb|#|b|n)?)*"
DUR_RX = r"[whqestx]\.{0,2}"           # a duration letter, up to two dots
CENTS_RX = r"[+-]\d+(?:\.\d+)?c"       # per-note microtonal cent offset
NOTE_RE = re.compile(
    r"^([a-gr])(##|bb|#|b|n)?(\d)?(?:" + CENTS_RX + r")?("
    + DUR_RX + r")?(" + MARKS_RX + r")$")
_NOTE_RE = re.compile(
    r"^([a-gr])(##|bb|#|b|n)?(\d)?(" + CENTS_RX + r")?("
    + DUR_RX + r")?(" + MARKS_RX + r")$")
CHORD_RE = re.compile(
    r"^\[([^\]]+)\](" + DUR_RX + r")?(" + MARKS_RX + r")$")
TUPLET_RE = re.compile(r"^\{(.+)\}(" + DUR_RX + r")?$", re.S)
METER_RE = re.compile(r"^M:(\d+)/(\d+)$")     # a meter change: M:3/4
KEY_RE = re.compile(r"^K:([A-G](?:#|b)?m?)$")  # a key change: K:Am
CC_RE = re.compile(r"^(?:cc:(\d+)|(mod|expr|bright)):(\d+)$")
BEND_RE = re.compile(r"^bend:([+-]?\d+(?:\.\d+)?)$")
TOUCH_RE = re.compile(r"^touch:(\d+)$")
_CC_ALIAS = {"mod": 1, "expr": 11, "bright": 74}
_TUPLET_IDS = itertools.count(1)              # tuplet group ids, for engraving
GROUP_RE = re.compile(r"\(([^()]*)\)\*(\d+)")
REPEAT_RE = re.compile(r"^(.+)\*(\d+)$")
PEDAL_MARKS = ("ped", "halfped", "lift")
SLUR_MARKS = ("slur", "endslur")
OTTAVA_MARKS = {"8va": 1, "8vb": -1, "loco": 0, "15ma": 2, "15mb": -2}
STAFF_MARKS = ("staff:up", "staff:down")
SYM_RE = re.compile(
    r"^([A-G])(#|b)?"
    r"(mmaj7|maj9|maj7|m7b5|dim7|add9|9sus4|7sus4|sus4|sus2"
    r"|m11|m9|m7|m6|7b9|7#9|7b5|7#5|aug|dim|m|13|11|9|7|6)?"
    r"(?:/([A-G])(#|b)?)?$")


class CompositionError(Exception):
    pass


def _resolve_key(key: str) -> str:
    """Accept major ('Eb') or minor ('Cm') names; return signature key."""
    if key in KEYS:
        return key
    if key in RELATIVE_MAJOR:
        return RELATIVE_MAJOR[key]
    raise CompositionError(
        f"unknown key '{key}' — majors {sorted(KEYS)} or minors "
        f"{sorted(RELATIVE_MAJOR)}")


# Chromatic tonic names for relabeling a transposed key. Every supported
# key's tonic maps to a pitch class; the reverse tables spell each major
# and minor key the way KEYS and RELATIVE_MAJOR name it.
_KEY_PC = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4,
           "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8, "Ab": 8, "A": 9,
           "A#": 10, "Bb": 10, "B": 11, "Cb": 11}
_PC_KEY = {0: "C", 1: "Db", 2: "D", 3: "Eb", 4: "E", 5: "F", 6: "F#",
           7: "G", 8: "Ab", 9: "A", 10: "Bb", 11: "B"}
_PC_MINOR = {0: "Cm", 1: "C#m", 2: "Dm", 3: "Ebm", 4: "Em", 5: "Fm",
             6: "F#m", 7: "Gm", 8: "G#m", 9: "Am", 10: "Bbm", 11: "Bm"}


def _transpose_key(key: str, semitones: int) -> str:
    """Relabel a key name (major 'Eb' or minor 'Cm') by semitones,
    keeping the mode and choosing a spelling _resolve_key accepts. A
    shift by whole octaves keeps the name; unknown names pass through
    unchanged."""
    minor = key.endswith("m")
    root = key[:-1] if minor else key
    if root not in _KEY_PC or semitones % 12 == 0:
        return key
    pc = (_KEY_PC[root] + semitones) % 12
    return _PC_MINOR[pc] if minor else _PC_KEY[pc]


def _chord_tones(sym: str, octave: int, where: str) -> tuple[list[int], bool]:
    """Parse a chord symbol into (tones, has_bass). A slash bass, when
    present, is the first tone and sits an octave below the root. `where`
    labels the error site. The single chord-symbol parser, shared by
    chord_pitches() and Voice.harmony()."""
    m = SYM_RE.match(sym)
    if not m:
        raise CompositionError(
            f"{where}: bad chord symbol '{sym}' (qualities: "
            f"{' '.join(sorted(q for q in CHORD_QUALITY if q))})")
    root_l, root_a, qual, bass_l, bass_a = m.groups()
    root = 12 * (octave + 1) + _pc(root_l.lower(), root_a)
    tones = [root + iv for iv in CHORD_QUALITY[qual or ""]]
    has_bass = bool(bass_l)
    if bass_l:
        tones.insert(0, 12 * octave + _pc(bass_l.lower(), bass_a))
    return tones, has_bass


def _alt_bass(sym: str) -> int:
    """The pitch class a bass alternates with under a chord symbol: the
    chord's fifth as its quality has it (diminished, perfect, or
    augmented), or the chord's root under a slash bass."""
    sm = SYM_RE.match(sym)
    assert sm is not None
    root_l, root_a, qual, bass_l, bass_a = sm.groups()
    root = _pc(root_l.lower(), root_a)
    if bass_l and (_pc(bass_l.lower(), bass_a) - root) % 12:
        return root % 12
    fifth = next((iv for iv in CHORD_QUALITY[qual or ""] if iv in (6, 7, 8)),
                 7)
    return (root + fifth) % 12


def chord_pitches(symbol: str, octave: int = 4) -> list[int]:
    """The MIDI pitches of a chord symbol ('Cmaj9', 'D7b9', 'F/A'), with
    a slash bass first when present. A query helper for building
    accompaniment or checking harmony without a Song."""
    return _chord_tones(symbol, octave, "chord_pitches")[0]


def scale_pitches(key: str, octave: int = 4) -> list[int]:
    """The seven MIDI pitches of a key's diatonic scale, ascending from
    the tonic. Major keys give the major scale; minor keys ('Am') give
    the natural minor. A query helper for melody construction."""
    sig = _resolve_key(key)
    tonic = key[0].lower()
    start = LETTERS.index(tonic)
    return [12 * (octave + 1) + _pc(LETTERS[(start + i) % 7], "", sig)
            + 12 * ((start + i) // 7) for i in range(7)]


def note_pitch(name: str, key: str = "C") -> int:
    """The MIDI pitch of a written note with its octave ('c#5', 'bb3');
    a letter without an accidental takes `key`'s signature, as it would
    in a voice in that key."""
    m = _NOTE_RE.match(name)
    if (not m or m.group(1) == "r" or not m.group(3) or m.group(4)
            or m.group(5) or m.group(6)):
        raise CompositionError(
            f"note_pitch: write one pitch with its octave, like 'c#5' "
            f"(got {name!r})")
    return 12 * (int(m.group(3)) + 1) + _pc(m.group(1), m.group(2) or "",
                                             _resolve_key(key))


# The scale degree (0-6 letters above the tonic) that spells each
# semitone above the tonic: the second degree for a lowered second, the
# third for a minor or major third, the fourth for a raised fourth, the
# sixth for either sixth, the seventh for either seventh. The same table
# serves major and minor, since the alteration comes from the letter.
_CHROMA = {0: 0, 1: 1, 2: 1, 3: 2, 4: 2, 5: 3, 6: 3, 7: 4, 8: 5, 9: 5,
           10: 6, 11: 6}


def _spelling(pc: int, key: str) -> tuple[str, int]:
    """(letter, alteration) spelling pitch class pc in `key`."""
    _resolve_key(key)
    root = key[:-1] if key in RELATIVE_MAJOR else key
    start = LETTERS.index(root[0].lower())
    letter = LETTERS[(start + _CHROMA[(pc - _KEY_PC[root]) % 12]) % 7]
    return letter, (pc - STEP[letter] + 6) % 12 - 6


def note_name(pitch: int, key: str = "C") -> str:
    """Spell a MIDI pitch as a note name with an explicit accidental ('n'
    for natural), so it reads the same under any key signature. `key`
    chooses the spelling: its own scale degrees; in major the lowered
    second, third, sixth, and seventh and the raised fourth; in minor the
    Neapolitan second and the raised third, fourth, sixth, and seventh
    (a double accidental where the key needs one).
    note_name(61, "Dm") is 'c#4', note_name(63, "Dm") is 'eb4'."""
    letter, alter = _spelling(pitch % 12, key)
    octave = (pitch - alter - STEP[letter]) // 12 - 1
    return f"{letter}{_ALTER[alter]}{octave}"


def transpose_chords(symbols: str, semitones: int,
                     key: str | None = None) -> str:
    """Transpose chord symbols ('C G7/B Am*2 .') by semitones, for moving
    a progression that harmony() will figure. Roots and slash basses are
    spelled as `key` spells them (see note_name); with no key, as the key
    of the first transposed chord does, so 'C F/A' up a semitone reads
    'Db Gb/Bb'. '|', '.', and '*N' repeats pass through."""
    parsed_syms: list[tuple[tuple[Any, ...], str] | None] = []
    raw_tokens: list[str] = []
    for tok in symbols.split():
        if tok in ("|", "."):
            parsed_syms.append(None)
            raw_tokens.append(tok)
            continue
        rm = re.match(r"^(.+?)(\*\d+)?$", tok)
        assert rm is not None
        sm = SYM_RE.match(rm.group(1))
        if not sm:
            raise CompositionError(f"transpose_chords: bad chord symbol "
                                   f"{rm.group(1)!r}")
        parsed_syms.append((sm.groups(), rm.group(2) or ""))
        raw_tokens.append(tok)

    def moved(letter, acc):
        return (_pc(letter.lower(), acc or "") + semitones) % 12

    if key is None:
        first = next((p for p in parsed_syms if p is not None), None)
        if first is not None:
            (root_l, root_a, qual, _bl, _ba), _rep = first
            pc = moved(root_l, root_a)
            minor = bool(qual) and qual.startswith("m") and not \
                qual.startswith("maj")
            key = _PC_MINOR[pc] if minor else _PC_KEY[pc]

    def name(letter, acc):
        pc = moved(letter, acc)
        if key:
            nl, alter = _spelling(pc, key)
            if abs(alter) <= 1:
                return nl.upper() + {-1: "b", 0: "", 1: "#"}[alter]
        return _PC_KEY[pc]

    out = []
    for idx_t, entry in enumerate(parsed_syms):
        if entry is None:
            out.append(raw_tokens[idx_t])
            continue
        (root_l, root_a, qual, bass_l, bass_a), rep = entry
        out.append(name(root_l, root_a) + (qual or "")
                   + ("/" + name(bass_l, bass_a) if bass_l else "") + rep)
    return " ".join(out)


def _pc(letter: str, acc: str, key: str = "C") -> int:
    v = STEP[letter]
    if acc == "n":
        return v
    if acc:
        return v + {"#": 1, "##": 2, "b": -1, "bb": -2}[acc]
    count, kind = KEYS.get(key, (0, "#"))
    if kind == "#" and letter in SHARP_ORDER[:count]:
        v += 1
    elif kind == "b" and letter in FLAT_ORDER[:count]:
        v -= 1
    return v


def _dur_value(durtok: str) -> float:
    """Beats in a duration token: a letter and up to two dots."""
    return DUR[durtok[0]] * (2 - 0.5 ** durtok.count("."))


def _meter_beats(time: str) -> float:
    """Quarter-note beats in a bar of a time signature ('6/8' is 3.0),
    rejecting one MIDI cannot state (a denominator not a power of two)."""
    m = re.match(r"^(\d+)/(\d+)$", str(time).strip())
    if not m or int(m.group(1)) < 1 or int(m.group(2)) not in (
            1, 2, 4, 8, 16, 32, 64):
        raise CompositionError(
            f"bad time signature {time!r} — write it like '3/4' or '6/8', "
            f"the denominator a power of two")
    return int(m.group(1)) * 4.0 / int(m.group(2))


def _beats_name(x: float) -> str | None:
    """Return the duration-letter name for a beat value, if exact."""
    for sym, val in DUR.items():
        if abs(val - x) < 1e-9:
            return f"a '{sym}'"
        if abs(val * 1.5 - x) < 1e-9:
            return f"a dotted '{sym}.'"
        if abs(val * 1.75 - x) < 1e-9:
            return f"a double-dotted '{sym}..'"
    return None


def _on_grid(x: float, step: float) -> bool:
    """Whether x is a whole number of steps, within float tolerance."""
    r = x % step
    return min(r, step - r) < 1e-6


def _pickup_of(length: float, pickup: float, bpb: float) -> float:
    """The pickup a passage of `length` beats opens with: `pickup` when
    the passage is that pickup plus whole bars, else 0.0."""
    if (pickup and not _on_grid(length, bpb)
            and _on_grid(length - pickup, bpb)):
        return pickup
    return 0.0


# ════════════════════════ motif transforms ════════════════════════
def _times(count: str) -> int:
    n = int(count)
    if not 1 <= n <= 999:
        raise CompositionError(f"repeat count {n} is outside 1-999")
    return n


_MAX_TOKENS = 100000


def _tokenize(text: str) -> list[str]:
    """Split notation into tokens, writing out repetitions first: a
    group '(c4e d4e)*3' (which may hold barlines) or a token 'c4e*4'."""
    while True:
        def _rep(m):
            n = _times(m.group(2))
            if (len(m.group(1)) + 1) * n > _MAX_TOKENS * 8:
                raise CompositionError(
                    f"repeated group expands past {_MAX_TOKENS} tokens")
            return " ".join([m.group(1)] * n)

        expanded = GROUP_RE.sub(_rep, text)
        if len(expanded) > _MAX_TOKENS * 8:
            raise CompositionError(
                f"repeated group expands past {_MAX_TOKENS} tokens")
        if expanded == text:
            break
        text = expanded
    if "(" in text or ")" in text:
        raise CompositionError(
            "unbalanced group: write a repeated group as '(c4e d4e)*3'")
    toks: list[str] = []
    for tok in _split(text):
        m = REPEAT_RE.match(tok)
        add = [m.group(1)] * _times(m.group(2)) if m else [tok]
        if len(toks) + len(add) > _MAX_TOKENS:
            raise CompositionError(
                f"notation expands past {_MAX_TOKENS} tokens")
        toks.extend(add)
    return toks


def _split(text: str) -> list[str]:
    """Split notation on whitespace, keeping a tuplet (whose braces may
    nest) or a chord whole, with the duration and marks after it."""
    toks, i, n = [], 0, len(text)
    while i < n:
        if text[i].isspace():
            i += 1
            continue
        j = i
        if text[i] == "{":
            depth = 0
            while j < n:
                depth += {"{": 1, "}": -1}.get(text[j], 0)
                if depth == 0:
                    break
                j += 1
            if j >= n:
                raise CompositionError(
                    f"unbalanced tuplet braces in '{text[i:i + 40]}'")
            j += 1
        elif text[i] == "[":
            j = text.find("]", i)
            if j < 0:
                raise CompositionError(
                    f"unbalanced chord bracket in '{text[i:i + 40]}'")
            j += 1
        while j < n and not text[j].isspace() and text[j] not in "{[":
            j += 1
        toks.append(text[i:j])
        i = j
    return toks


def _classify(tok: str):
    """Classify one notation token. The single point that decides what a
    token is, so the recognition rules live in one place instead of being
    re-derived in every parser and transform. Returns (kind, match, grace):
    kind is one of 'bar', 'split', 'dyn', 'cresc', 'pedal', 'slur',
    'ctrl', 'meter', 'key', 'tuplet', 'chord', 'note'; match is the regex
    match for tuplet/chord/note (None otherwise); grace is True when the
    token carried a leading '+'. A token that matches no note rule
    classifies as ('note', None, grace), leaving the caller to raise a
    context-specific error."""
    if tok == "|":
        return "bar", None, False
    if tok == "//":
        return "split", None, False
    if tok.startswith("!"):
        return "dyn", None, False
    if tok in ("cresc", "dim"):
        return "cresc", None, False
    if tok in PEDAL_MARKS:
        return "pedal", None, False
    if tok in SLUR_MARKS:
        return "slur", None, False
    if tok in OTTAVA_MARKS:
        return "ottava", None, False
    if tok in STAFF_MARKS:
        return "staff", None, False
    if CC_RE.match(tok) or BEND_RE.match(tok) or TOUCH_RE.match(tok):
        return "ctrl", None, False
    if METER_RE.match(tok):
        return "meter", None, False
    if KEY_RE.match(tok):
        return "key", None, False
    grace = tok.startswith("+")
    body = tok[1:] if grace else tok
    tm = TUPLET_RE.match(body)
    if tm:
        return "tuplet", tm, grace
    cm = CHORD_RE.match(body)
    if cm:
        return "chord", cm, grace
    return "note", _NOTE_RE.match(body), grace


def _parse_ctrl_token(raw: str, who: str) -> tuple[str, int, int]:
    """Parse an inline cc/bend/touch token into (kind, a, b)."""
    cm = CC_RE.match(raw)
    if cm:
        cc_num = int(cm.group(1)) if cm.group(1) else _CC_ALIAS[cm.group(2)]
        val = int(cm.group(3))
        if not (0 <= cc_num <= 127 and 0 <= val <= 127):
            raise CompositionError(
                f"voice '{who}': controller '{raw}' must keep CC and value "
                f"within 0-127")
        return ("cc", cc_num, val)
    bm = BEND_RE.match(raw)
    if bm:
        cents = float(bm.group(1))
        if not -200.0 <= cents <= 200.0:
            raise CompositionError(
                f"voice '{who}': pitch bend '{raw}' must lie within "
                f"-200..+200 cents")
        bend14 = max(-8192, min(8191, round(cents / 200.0 * 8192)))
        return ("bend", bend14, 0)
    tm = TOUCH_RE.match(raw)
    if tm:
        val = int(tm.group(1))
        if not 0 <= val <= 127:
            raise CompositionError(
                f"voice '{who}': aftertouch '{raw}' must lie within 0-127")
        return ("touch", val, 0)
    raise CompositionError(f"voice '{who}': bad controller token '{raw}'")


def _anchor(tok: str, who: str = "") -> tuple[str, str]:
    """Split an onset anchor off a token: 'c5e@3' is ('c5e', '@3'), and a
    token without one, or a dynamic, comes back whole. Every fragment
    walker reads a token through this first, so an anchored note is
    always read as the note it is."""
    if "@" not in tok or tok.startswith("!") or tok in ("cresc", "dim"):
        return tok, ""
    base, _, at = tok.partition("@")
    try:
        float(at)
    except ValueError:
        raise CompositionError(
            f"{who + ': ' if who else ''}bad onset anchor in '{tok}' "
            f"(write 'c5e@3', a beat number after '@')") from None
    return base, "@" + at


def _ornament(marks: str) -> tuple[str, str] | None:
    """None when `marks` has no '%' ornament; else `(kind, acc)` where
    `kind` is 'trill' ('%'), 'prall' ('%m', upper mordent), 'mordent'
    ('%w', lower mordent), or 'turn' ('%t'), and `acc` is the optional
    neighbor alteration ('', '#', 'b', 'n', '##', 'bb')."""
    if "%" not in marks:
        return None
    if marks.count("%") > 1:
        raise CompositionError(
            f"duplicate trill/ornament mark '%' in '{marks}'")
    m = re.search(r"%([mwt])?(##|bb|#|b|n)?", marks)
    if not m:
        return ("trill", "")
    sub = m.group(1) or ""
    kind = {"": "trill", "m": "prall", "w": "mordent", "t": "turn"}[sub]
    return (kind, m.group(2) or "")


def _trill_acc(marks: str) -> str | None:
    orn = _ornament(marks)
    return None if orn is None else orn[1]


def _apply(nm, fn, state, dur, marks_fn=None, cents_fn=None):
    letter, acc, octv = nm.group(1), nm.group(2), nm.group(3)
    cents_s = nm.group(4) or ""
    if octv:
        state["oct"] = int(octv)
    nl, na, no = fn(letter, acc or "", state["oct"])
    if cents_fn is not None and cents_s:
        cents_s = cents_fn(cents_s)
    marks = nm.group(6) or ""
    if marks_fn is not None and marks:
        marks = marks_fn(letter, acc or "", state["oct"], marks)
    return f"{nl}{na}{no}{cents_s}{dur}{marks}"


def _check_octave(octave: int, who: str) -> int:
    if isinstance(octave, bool) or not isinstance(octave, int) or not (
            0 <= octave <= 9):
        raise CompositionError(f"{who}: octave is an integer 0-9 (got "
                               f"{octave!r})")
    return octave


def _transform(frag, fn, who, octave: int = 4, marks_fn=None, cents_fn=None):
    """Rewrite every pitch of a fragment through fn(letter, accidental,
    octave); `who` names the transform in an error. Barlines, dynamics,
    pedal and meter marks pass through, an onset anchor stays on its
    note, and a token that is none of these is an error."""
    state = {"oct": _check_octave(octave, who), "who": who,
             "marks_fn": marks_fn}

    def map_tok(tok):
        kind, m, grace = _classify(tok)
        pre = "+" if grace else ""
        if kind == "tuplet":
            inner, dur = m.group(1), m.group(2) or ""
            parts = [map_tok(t) for t in _tokenize(inner)]
            return pre + "{" + " ".join(parts) + "}" + dur
        if kind == "chord":
            inner, dur, marks = m.group(1), m.group(2) or "", m.group(3) or ""
            parts = []
            for t in inner.split():
                nm = _NOTE_RE.match(t)
                if not nm or nm.group(1) == "r":
                    raise CompositionError(
                        f"{who}: bad chord member '{t}' in {tok}")
                parts.append(_apply(nm, fn, state, dur="",
                                    cents_fn=cents_fn))
            return pre + "[" + " ".join(parts) + "]" + dur + marks
        if m is None:
            raise CompositionError(
                f"{who}: unrecognized token '{tok}'." + _suggest(tok))
        if m.group(1) == "r":
            return tok
        return pre + _apply(m, fn, state, dur=(m.group(5) or ""),
                            marks_fn=marks_fn, cents_fn=cents_fn)

    out = []
    for tok in _tokenize(frag):
        if _classify(tok)[0] in ("bar", "split", "dyn", "cresc", "pedal",
                                 "slur", "ottava", "staff", "ctrl", "meter",
                                 "key"):
            out.append(tok)
            continue
        base, anchor = _anchor(tok, who)
        out.append(map_tok(base) + anchor)
    return " ".join(out)


def shift(frag: str, degrees: int, *, octave: int = 4) -> str:
    """Transpose every pitch in the fragment by N diatonic steps.
    Explicit alterations (#, b, n) travel with their scale degree."""
    def fn(letter, acc, octv):
        idx = octv * 7 + LETTERS.index(letter) + degrees
        return LETTERS[idx % 7], acc, idx // 7
    return _transform(frag, fn, "shift", octave=octave)


MIRROR_ACC = {"": "", "n": "n", "#": "b", "b": "#", "##": "bb", "bb": "##"}


def invert(frag: str, axis: str = "g4", *, octave: int = 4) -> str:
    """Invert the fragment diatonically about the given axis pitch.
    Alterations and cent offsets are mirrored: a raised degree inverts
    to a lowered one."""
    am = _NOTE_RE.match(axis)
    if not am:
        raise CompositionError(f"invert: bad axis '{axis}'")
    a_idx = int(am.group(3) or 4) * 7 + LETTERS.index(am.group(1))
    def fn(letter, acc, octv):
        idx = octv * 7 + LETTERS.index(letter)
        idx = 2 * a_idx - idx
        return LETTERS[idx % 7], MIRROR_ACC[acc], idx // 7
    def cents_fn(cs: str) -> str:
        cv = -float(cs[:-1])
        if abs(cv) < 1e-6:
            return ""
        return f"{cv:+.2f}".rstrip("0").rstrip(".") + "c"
    return _transform(frag, fn, "invert", octave=octave, cents_fn=cents_fn)


# Letter steps that spell a transposition of N semitones (0-11): a minor
# second is one letter, a tritone an augmented fourth, and so on.
_SEMI_STEPS = {0: 0, 1: 1, 2: 1, 3: 2, 4: 2, 5: 3, 6: 3, 7: 4, 8: 5, 9: 5,
               10: 6, 11: 6}
_ALTER = {-2: "bb", -1: "b", 0: "n", 1: "#", 2: "##"}


def transpose(frag: str, semitones: int, key: str = "C", *,
              octave: int = 4) -> str:
    """Transpose every pitch in the fragment by N semitones, chromatic
    where shift() is diatonic. `key` is the signature the fragment is
    read in (letters without an accidental take it). Results are spelled
    by interval, so up a minor third from B is D rather than C##, and
    carry explicit accidentals (n for natural), so they read the same
    under any key."""
    sig = _resolve_key(key)
    mag = abs(semitones)
    steps = (_SEMI_STEPS[mag % 12] + 7 * (mag // 12)) * (1 if semitones >= 0
                                                          else -1)

    def fn(letter, acc, octv):
        target = 12 * (octv + 1) + _pc(letter, acc, sig) + semitones
        idx = octv * 7 + LETTERS.index(letter) + steps
        nl, no = LETTERS[idx % 7], idx // 7
        alter = target - (12 * (no + 1) + STEP[nl])
        if alter not in _ALTER:
            raise CompositionError(
                f"transpose: {letter}{acc}{octv} by {semitones} cannot be "
                f"spelled on {nl.upper()}")
        return nl, _ALTER[alter], no

    def marks_fn(letter, _acc, octv, marks):
        orn = _ornament(marks)
        if not orn or not orn[1]:
            return marks
        sub = {"trill": "", "prall": "m", "mordent": "w", "turn": "t"}[orn[0]]
        step_dir = -1 if orn[0] == "mordent" else 1
        idx = octv * 7 + LETTERS.index(letter) + step_dir
        ul, uo = LETTERS[idx % 7], idx // 7
        _, ua, _ = fn(ul, orn[1], uo)
        return re.sub(r"%(?:[mwt])?(?:##|bb|#|b|n)?",
                      "%" + sub + ua, marks, count=1)

    return _transform(frag, fn, "transpose", octave=octave,
                      marks_fn=marks_fn)


def double(frag: str, degrees: int = 7, *, octave: int = 4) -> str:
    """Double every note of the fragment a diatonic interval away: 7 adds
    the octave above, -7 the octave below, -2 a third below, -5 a sixth
    below. An octave keeps the note's accidental, so it is exact; a
    third or a sixth takes the key signature, as a hand playing in thirds
    does, so a chromatic exception is written by hand. Chords double
    every member, tuplet members become chords, and rests, graces,
    marks, and onset anchors pass through. A trilled note cannot be
    doubled."""
    if degrees == 0:
        raise CompositionError("double: degrees must not be 0")
    exact = degrees % 7 == 0
    state = {"oct": _check_octave(octave, "double")}

    def members(nm):
        """The note and its double, low to high, octaves written out."""
        letter, acc, cents_s = nm.group(1), nm.group(2) or "", nm.group(4) or ""
        if nm.group(3):
            state["oct"] = int(nm.group(3))
        o = state["oct"]
        idx = o * 7 + LETTERS.index(letter) + degrees
        this = f"{letter}{acc}{o}{cents_s}"
        other = f"{LETTERS[idx % 7]}{acc if exact else ''}{idx // 7}{cents_s if exact else ''}"
        return [other, this] if degrees < 0 else [this, other]

    def chord_of(inner, where):
        names = []
        for t in inner.split():
            nm = _NOTE_RE.match(t)
            if not nm or nm.group(1) == "r" or nm.group(5) or nm.group(6):
                raise CompositionError(
                    f"double: bad chord member '{t}' in {where}")
            names += [n for n in members(nm) if n not in names]
        return "[" + " ".join(names) + "]"

    def tuplet_of(tok):
        """A tuplet with each member doubled, nested tuplets included."""
        tm = TUPLET_RE.match(tok)
        assert tm is not None
        parts = []
        for t in _tokenize(tm.group(1)):
            cm, nm = CHORD_RE.match(t), _NOTE_RE.match(t)
            if TUPLET_RE.match(t):
                parts.append(tuplet_of(t))
            elif cm:
                parts.append(chord_of(cm.group(1), tok)
                             + (cm.group(2) or "") + (cm.group(3) or ""))
            elif nm and nm.group(1) == "r":
                parts.append(t)
            elif nm:
                parts.append("[" + " ".join(members(nm)) + "]"
                             + (nm.group(5) or "") + (nm.group(6) or ""))
            else:
                raise CompositionError(
                    f"double: bad tuplet member '{t}' in {tok}")
        return "{" + " ".join(parts) + "}" + (tm.group(2) or "")

    out = []
    for tok in _tokenize(frag):
        tok, anchor = _anchor(tok, "double")
        kind, m, grace = _classify(tok)
        if kind in ("bar", "split", "dyn", "cresc", "pedal", "slur",
                    "ottava", "staff", "ctrl", "meter", "key"):
            out.append(tok)
            continue
        if grace:
            nm = _NOTE_RE.match(tok[1:])
            if not nm or nm.group(1) == "r":
                raise CompositionError(f"double: bad grace note '{tok}'")
            if nm.group(3):
                state["oct"] = int(nm.group(3))
            out.append(f"+{nm.group(1)}{nm.group(2) or ''}{state['oct']}"
                       f"{nm.group(4) or ''}{nm.group(6) or ''}{anchor}")
            continue
        if kind == "tuplet":
            out.append(tuplet_of(tok) + anchor)
        elif kind == "chord":
            assert m is not None
            out.append(chord_of(m.group(1), tok) + (m.group(2) or "")
                       + (m.group(3) or "") + anchor)
        elif m is None:
            raise CompositionError(f"double: unrecognized token '{tok}'")
        elif m.group(1) == "r":
            out.append(tok + anchor)
        elif "%" in (m.group(6) or ""):
            raise CompositionError(
                f"double: '{tok}' is trilled, and a trill takes one note")
        else:
            out.append("[" + " ".join(members(m)) + "]" + (m.group(5) or "")
                       + (m.group(6) or "") + anchor)
    return " ".join(out)


Mapped = namedtuple("Mapped", "pitch beats at bar")
Mapped.__doc__ = """A note handed to map_notes(): its MIDI pitch, its length
in beats, its onset in beats from the fragment's start, and its bar,
counted from 0 and advanced by each barline."""


def map_notes(frag: str, fn, key: str = "C") -> str:
    """Rewrite each single note of a fragment through `fn`, string to
    string: the general form of double(), and of the helper a hand
    voicing a tune otherwise writes for itself. `fn` receives a Mapped
    (pitch, beats, at, bar) for every note, tuplet members included, the
    pitch read in `key`; it returns a pitch, a list of pitches (written
    as a chord), an empty list (the note becomes a rest), or None (the
    note stays). Rests, chords, grace notes, marks, durations, dynamics,
    and onset anchors pass through. Every pitch comes back with its
    octave written out, and new pitches carry explicit accidentals, so
    the result reads the same under any signature:

        map_notes(tune, lambda n: [chord_tone_below(n.pitch, "Dm7"),
                                   n.pitch])
    """
    sig = _resolve_key(key)
    state = {"oct": 4, "dur": 1.0}
    where = {"t": 0.0, "bar": 0}

    def octave(nm):
        if nm.group(3):
            state["oct"] = int(nm.group(3))
        return state["oct"]

    def as_written(nm):
        return f"{nm.group(1)}{nm.group(2) or ''}{octave(nm)}{nm.group(4) or ''}"

    def mapped(nm, beats, at, dur, marks):
        written = as_written(nm)
        p = 12 * (state["oct"] + 1) + _pc(nm.group(1), nm.group(2) or "", sig)
        result = fn(Mapped(p, beats, at, where["bar"]))
        if result is None:
            return written + dur + marks
        ps = [result] if isinstance(result, int) else sorted(set(result))
        if not ps:
            return "r" + dur + ("^" if "^" in marks else "")
        if len(ps) > 1 and "%" in marks:
            raise CompositionError(
                f"map_notes: {written} is trilled, and a trill takes one "
                f"note")
        body = " ".join(note_name(q, key) for q in ps)
        return (body if len(ps) == 1 else f"[{body}]") + dur + marks

    def chord(cm):
        raw_mems = [_NOTE_RE.match(x) for x in cm.group(1).split()]
        if any(x is None or x.group(1) == "r" for x in raw_mems):
            raise CompositionError(
                f"map_notes: bad chord member in [{cm.group(1)}]")
        members = [x for x in raw_mems if x is not None]
        return ("[" + " ".join(as_written(x) for x in members) + "]"
                + (cm.group(2) or "") + (cm.group(3) or ""))

    def tuplet(tm, span, at):
        members = _tokenize(tm.group(1))
        each = span / len(members)
        parts = []
        for k, mem in enumerate(members):
            sub, cm, nm = (TUPLET_RE.match(mem), CHORD_RE.match(mem),
                           _NOTE_RE.match(mem))
            if sub:
                parts.append(tuplet(sub, each, at + k * each))
            elif cm:
                parts.append(chord(cm))
            elif nm and nm.group(1) == "r":
                parts.append(mem)
            elif nm:
                parts.append(mapped(nm, each, at + k * each, "",
                                    nm.group(6) or ""))
            else:
                raise CompositionError(
                    f"map_notes: bad tuplet member '{mem}'")
        return "{" + " ".join(parts) + "}" + (tm.group(2) or "")

    out = []
    for tok in _tokenize(frag):
        tok, anchor = _anchor(tok, "map_notes")
        if anchor:
            where["t"] = max(where["t"], float(anchor[1:]))
        kind, m, grace = _classify(tok)
        if kind in ("bar", "split", "dyn", "cresc", "pedal", "slur",
                    "ottava", "staff", "ctrl", "meter", "key"):
            if kind == "bar":
                where["bar"] += 1
            elif kind == "key":
                key = tok[2:]
                sig = _resolve_key(key)
            out.append(tok)
            continue
        if grace:
            nm = _NOTE_RE.match(tok[1:])
            if not nm or nm.group(1) == "r":
                raise CompositionError(f"map_notes: bad grace note '{tok}'")
            out.append("+" + as_written(nm) + (nm.group(6) or "") + anchor)
            continue
        if kind == "tuplet":
            if m.group(2):
                state["dur"] = _dur_value(m.group(2))
            out.append(tuplet(m, state["dur"], where["t"]) + anchor)
        elif kind == "chord":
            if m.group(2):
                state["dur"] = _dur_value(m.group(2))
            out.append(chord(m) + anchor)
        elif m is None:
            raise CompositionError(f"map_notes: unrecognized token '{tok}'")
        else:
            if m.group(5):
                state["dur"] = _dur_value(m.group(5))
            if m.group(1) == "r":
                out.append(tok + anchor)
            else:
                out.append(mapped(m, state["dur"], where["t"],
                                  m.group(5) or "", m.group(6) or "")
                           + anchor)
        where["t"] += state["dur"]
    return " ".join(out)


def chord_tone_below(pitch: int, symbol: str, gap: int = 3) -> int:
    """The highest tone of chord `symbol` at least `gap` semitones below
    `pitch`: the inner note a hand adds under a melody note, with
    map_notes()."""
    pcs = {p % 12 for p in chord_pitches(symbol)}
    return next(q for q in range(pitch - gap, pitch - gap - 12, -1)
                if q % 12 in pcs)


def _line(frag: str, key: str) -> list:
    """(onset, pitch, beats) for each note of a fragment, the top note of
    a chord, tuplet members included and tied notes joined; rests and
    grace notes leave no event."""
    sig = _resolve_key(key)
    state = {"oct": 4, "dur": 1.0, "tie": False}
    out: list[tuple[float, int, float]] = []
    t = 0.0

    def pitch(nm):
        if nm is None or nm.group(1) == "r":
            raise CompositionError(
                f"unreadable pitch in '{frag[:60]}' — a chord or tuplet "
                f"member is a note name like 'c#5'")
        if nm.group(3):
            state["oct"] = int(nm.group(3))
        return 12 * (state["oct"] + 1) + _pc(nm.group(1), nm.group(2) or "",
                                              sig)

    def add(at, p, beats, tied):
        last = out[-1] if out else None
        if (state["tie"] and last and last[1] == p
                and abs(last[0] + last[2] - at) < 1e-6):
            out[-1] = (last[0], p, last[2] + beats)
        else:
            out.append((at, p, beats))
        state["tie"] = tied

    def members(body, span, at):
        mems = _tokenize(body)
        each = span / len(mems)
        for k, mem in enumerate(mems):
            a = at + k * each
            tm, cm, nm = (TUPLET_RE.match(mem), CHORD_RE.match(mem),
                          _NOTE_RE.match(mem))
            if tm:
                members(tm.group(1), each, a)
            elif cm:
                add(a, max(pitch(_NOTE_RE.match(x))
                           for x in cm.group(1).split()),
                    each, "~" in (cm.group(3) or ""))
            elif nm and nm.group(1) != "r":
                add(a, pitch(nm), each, "~" in (nm.group(6) or ""))
            else:
                state["tie"] = False

    for tok in _tokenize(frag):
        tok, anchor = _anchor(tok)
        if anchor:
            t = max(t, float(anchor[1:]))
        kind, m, grace = _classify(tok)
        if kind == "key":
            sig = _resolve_key(tok[2:])
            continue
        if kind == "split":
            raise CompositionError(
                "motif/line reader does not accept '//' split-voice bars "
                "inside a search fragment")
        if kind in ("bar", "dyn", "cresc", "pedal", "slur", "ottava",
                    "staff", "ctrl", "meter"):
            continue
        if grace:
            nm = _NOTE_RE.match(tok[1:])
            if nm:
                pitch(nm)
            continue
        if m is None:
            raise CompositionError(f"unrecognized token '{tok}'")
        if kind == "tuplet":
            if m.group(2):
                state["dur"] = _dur_value(m.group(2))
            members(m.group(1), state["dur"], t)
        elif kind == "chord":
            if m.group(2):
                state["dur"] = _dur_value(m.group(2))
            add(t, max(pitch(_NOTE_RE.match(x)) for x in m.group(1).split()),
                state["dur"], "~" in (m.group(3) or ""))
        else:
            if m.group(5):
                state["dur"] = _dur_value(m.group(5))
            if m.group(1) == "r":
                state["tie"] = False
            else:
                add(t, pitch(m), state["dur"], "~" in (m.group(6) or ""))
        t += state["dur"]
    return out


def _shape_match(line: list, motif: list) -> int | None:
    """The transposition in semitones taking `motif` onto `line` when the
    two strike their notes at the same distances apart and every interval
    agrees, else None. Note lengths are not compared: staccato, legato,
    and a performance's releases leave a motif's rhythm as it was."""
    if len(line) != len(motif) or not motif:
        return None
    shift = line[0][1] - motif[0][1]
    for (ta, pa, _da), (tb, pb, _db) in zip(line, motif):
        if (abs((ta - line[0][0]) - (tb - motif[0][0])) > 1e-6
                or pa - pb != shift):
            return None
    return shift


def same_shape(a: str, b: str, key: str = "C") -> bool:
    """Whether two fragments carry the same rhythm and the same intervals,
    one an exact, chromatic transposition of the other, compared on the
    top note of each chord by where each note is struck, so articulation
    and note lengths do not count: the check that a motif was moved
    without being altered."""
    return _shape_match(_line(a, key), _line(b, key)) is not None


def _timed(frag: str, key: str) -> list:
    """Walk a fragment as a voice reads it, with sticky octaves and
    durations and the key signature applied: per token, (token, kind,
    onset, beats, pitches, bar, octave), kind being 'note', 'rest',
    'chord', 'tuplet', 'grace', 'bar', or a mark kind, and octave the
    sticky octave after the token. Graces and marks take no time; an
    onset anchor moves the clock."""
    sig = _resolve_key(key)
    state = {"oct": 4, "dur": 1.0}
    t, bar, out = 0.0, 0, []

    def pitch(nm):
        if nm is None:
            raise CompositionError(f"unreadable pitch in '{tok}'")
        if nm.group(3):
            state["oct"] = int(nm.group(3))
        return 12 * (state["oct"] + 1) + _pc(nm.group(1), nm.group(2) or "",
                                              sig)

    def dur(durtok):
        if durtok:
            state["dur"] = _dur_value(durtok)
        return state["dur"]

    def members(inner):
        """The pitches of a tuplet's members, nested tuplets included."""
        ps = []
        for mem in _tokenize(inner):
            tm, cm, nm = (TUPLET_RE.match(mem), CHORD_RE.match(mem),
                          _NOTE_RE.match(mem))
            if tm:
                ps += members(tm.group(1))
            elif cm:
                ps += [pitch(_NOTE_RE.match(x)) for x in cm.group(1).split()]
            elif nm is None or nm.group(1) != "r":
                ps.append(pitch(nm))
        return ps

    for tok in _tokenize(frag):
        base, beats, ps = tok, 0.0, []
        base, anchor = _anchor(tok)
        if anchor:
            t = max(t, float(anchor[1:]))
        kind, m, grace = _classify(base)
        if kind == "key":
            sig = _resolve_key(base[2:])
        elif kind == "split":
            raise CompositionError(
                "harmonize: remove '//' split-voice markers and harmonize "
                "one melodic line at a time")
        elif kind in ("bar", "dyn", "cresc", "pedal", "slur", "ottava",
                      "staff", "ctrl", "meter"):
            pass
        elif grace:
            kind, ps = "grace", [pitch(_NOTE_RE.match(base[1:]))]
        elif kind == "tuplet":
            ps = members(m.group(1))
            beats = dur(m.group(2))
        elif kind == "chord":
            ps = [pitch(_NOTE_RE.match(x)) for x in m.group(1).split()]
            beats = dur(m.group(2))
        elif m is None:
            raise CompositionError(f"unrecognized token '{tok}'")
        else:
            beats = dur(m.group(5))
            if m.group(1) == "r":
                kind = "rest"
            else:
                ps = [pitch(m)]
        out.append((tok, kind, t, beats, ps, bar, state["oct"]))
        t += beats
        if kind == "bar":
            bar += 1
    return out


def harmonize(frag: str, symbols: str, key: str = "C", voices: int = 3,
              span: int | None = None, bass: str | None = None,
              slots: str | float = "bar",
              min_beats: float = 0.0) -> str:
    """Voice a melody as chords, string to string: each note of `frag`
    at least `min_beats` long becomes the top of a chord of `voices`
    notes, the others drawn from the chord symbol sounding under it (one
    per bar, half bar, or `slots` beats; '.' repeats and '*N'
    multiplies, as in harmony()) within
    `span` semitones below (12 for two or three voices, widening up to a
    tenth for four voices so triad doublings have room for contrary and
    oblique motion). The added notes are chosen over the whole
    passage by dynamic programming so that, wherever the chords leave a
    choice, no two voices, and no voice against `bass` (a fragment of
    the bass line, which they stay above), move in consecutive fifths or
    octaves; the inner voices move as little as they can; each chord
    keeps its third and avoids doubling. A tied note keeps its chord.
    Rests, graces, chords, tuplets, trilled notes, notes shorter than
    `min_beats`, and marks pass through. `key` is the
    signature the fragment is read in, and spells the added notes (with
    explicit accidentals)."""
    if voices < 2:
        raise CompositionError("harmonize: voices is 2 or more")
    if span is None:
        span = 12 if voices <= 3 else min(24, 12 + 4 * (voices - 3))
    elif isinstance(span, bool) or not isinstance(span, int) or span < 1:
        raise CompositionError("harmonize: span is a positive integer")
    if not _real(min_beats) or min_beats < 0:
        raise CompositionError("harmonize: min_beats is 0 or more")
    if slots not in ("bar", "half"):
        try:
            per = 0.0 if isinstance(slots, bool) else float(slots)
        except (TypeError, ValueError):
            per = 0.0
        if not per > 0:
            raise CompositionError(
                f'harmonize: slots is "bar", "half", or a positive number '
                f'of beats (got {slots!r})')
        slots = per
    syms: list[str] = []
    for tok in _tokenize(symbols):
        if tok == "|":
            continue
        if tok == ".":
            if not syms:
                raise CompositionError("harmonize: '.' with no prior chord")
            tok = syms[-1]
        syms.append(tok)
    if not syms:
        raise CompositionError("harmonize: no chord symbols")
    walk = _timed(frag, key)
    bar_bounds: dict[int, list[float]] = {}
    for _tok, kind, t, b, _ps, bar, _o in walk:
        if kind == "bar":
            bar_bounds.setdefault(bar, [t, t])[1] = t
        else:
            bounds = bar_bounds.setdefault(bar, [t, t + b])
            bounds[0] = min(bounds[0], t)
            bounds[1] = max(bounds[1], t + b)
    lows = [(w[2], w[3], min(w[4])) for w in (_timed(bass, key) if bass
                                               else []) if w[4] and w[3] > 0]

    def bass_at(t):
        for t0, b, p in lows:
            if t0 - 1e-9 <= t < t0 + b - 1e-9:
                return p
        return None

    events = []                    # (walk index, onset, pitch, symbol)
    tied_in = False
    for i, (tok, kind, t, b, ps, bar, _o) in enumerate(walk):
        if kind in ("bar", "dyn", "cresc", "pedal", "meter", "key", "grace"):
            continue
        if kind != "note" or "%" in tok or (b < min_beats - 1e-9
                                            and not tied_in):
            tied_in = False
            continue
        tied_in = "~" in tok
        if slots == "bar":
            slot = bar
        elif slots == "half":
            b0, b1 = bar_bounds.get(bar, (t, t))
            slot = 2 * bar + (1 if t >= (b0 + b1) / 2 - 1e-9 else 0)
        else:
            slot = int((t + 1e-9) // float(slots))
        if slot >= len(syms):
            unit_desc = ("bar" if slots == "bar" else
                         "half bar" if slots == "half" else
                         f"{slots:g} beats")
            raise CompositionError(
                f"harmonize: {len(syms)} chord symbols, but the melody "
                f"reaches slot {slot + 1} (one symbol per {unit_desc})")
        events.append((i, t, ps[0], syms[slot]))

    options = []
    for i, t, p, sym in events:
        chord, has_bass = _chord_tones(sym, 4, "harmonize")
        core = chord[1:] if has_bass else chord
        pcs = {x % 12 for x in chord}
        third = core[1] % 12 if len(core) > 1 else core[0] % 12
        floor = bass_at(t)
        cands = [x for x in range(p - span, p)
                 if x % 12 in pcs and (floor is None or x > floor)]
        take = min(len(cands), voices - 1)
        opts = []
        if take > 0:
            for combo in itertools.combinations(cands, take):
                cost = 0.0
                held = {x % 12 for x in combo} | {p % 12}
                if third not in held:
                    cost += 3
                cost += 2 * (len(combo) + 1 - len(held))
                # a second against the melody grates; between inner voices it
                # is only close; beyond an octave, prefer compact hand spans
                cost += 4 * (p - combo[-1] < 3) + sum(
                    1 for a, b in zip(combo, combo[1:]) if b - a < 3)
                cost += 0.2 * max(0, p - combo[0] - 12)
                opts.append((combo, cost))
        options.append(opts or [((), 0.0)])

    def lines_cost(prev, cur, t):
        (pc, pp), (cc, cp) = prev, cur
        cost = 0.0
        a = list(pc) + [pp]
        b = list(cc) + [cp]
        pairs = list(zip(reversed(a), reversed(b)))
        b0, b1 = bass_at(t - 1e-6), bass_at(t)
        if b0 is not None and b1 is not None:
            pairs.append((b0, b1))
        for x in range(len(pairs)):
            for y in range(x + 1, len(pairs)):
                (u0, u1), (v0, v1) = pairs[x], pairs[y]
                if u0 != u1 and v0 != v1:
                    # the distance between the two lines, whichever is
                    # the upper: a fifth is 7 either way, a fourth is not
                    iv0, iv1 = abs(u0 - v0) % 12, abs(u1 - v1) % 12
                    if iv0 == iv1 and iv0 in (0, 7):
                        cost += 100
        if len(pc) == len(cc):
            cost += 0.5 * sum(abs(x - y) for x, y in zip(pc, cc))
        return cost

    best: list[dict[tuple[int, ...], tuple[float, tuple[int, ...] | None]]] = []
    for k, ((wi, t, p, _sym), opts) in enumerate(zip(events, options)):
        layer: dict[tuple[int, ...], tuple[float, tuple[int, ...] | None]] = {}
        prev_ev = events[k - 1] if k else None
        adjacent = (prev_ev is not None
                    and walk[prev_ev[0]][2] + walk[prev_ev[0]][3] >= t - 1e-9)
        tied = (prev_ev is not None and adjacent
                and "~" in walk[prev_ev[0]][0]
                and prev_ev[2] == p)
        for combo, cost in opts:
            if not best:
                layer[combo] = (cost, None)
                continue
            choices: list[tuple[float, tuple[int, ...]]] = []
            for pcombo, (pcost, _back) in best[-1].items():
                if tied and pcombo != combo:
                    continue
                move = (lines_cost((pcombo, prev_ev[2]), (combo, p), t)
                        if (adjacent and prev_ev is not None) else 0.0)
                choices.append((pcost + move + cost, pcombo))
            if choices:
                layer[combo] = min(choices, key=lambda c: c[0])
        if not layer:                      # a tie the chord cannot keep
            layer = {c: (best[-1][c][0], c) for c in best[-1]}
        best.append(layer)
    chosen: dict[int, tuple[int, ...]] = {}
    if best:
        cur_combo: tuple[int, ...] | None = min(
            best[-1], key=lambda c: best[-1][c][0]
        )
        for k in range(len(best) - 1, -1, -1):
            assert cur_combo is not None
            chosen[events[k][0]] = cur_combo
            cur_combo = best[k][cur_combo][1]
    out: list[str] = []
    for i, (tok, _kind, _t, _b, _ps, _bar, octave) in enumerate(walk):
        c_sel = chosen.get(i)
        if c_sel:
            base, at, anchor = tok.partition("@")
            m = _NOTE_RE.match(base)
            assert m is not None
            tok = ("[" + " ".join([note_name(x, key) for x in c_sel]
                                  + [f"{m.group(1)}{m.group(2) or ''}{octave}{m.group(4) or ''}"])
                   + "]" + (m.group(5) or "") + (m.group(6) or "") + at
                   + anchor)
        out.append(tok)
    return " ".join(out)


def retro(frag: str) -> str:
    """Reverse the fragment. A grace note travels with the note it
    ornaments, and tuplet members reverse within their tuplet. Sticky
    octaves and durations are written out first, so reversal cannot
    change what any token means. Barlines, dynamics, and ties are not
    permitted inside; strip them and reapply around the result."""
    toks = _tokenize(frag)
    if ("|" in toks or "//" in toks
            or any(METER_RE.match(t) or KEY_RE.match(t) for t in toks)):
        raise CompositionError(
            "retro: remove barlines, '//' voice splits, meter changes, and "
            "key changes from the fragment")
    for t in toks:
        if (t.startswith("!") or t in ("cresc", "dim") or t in PEDAL_MARKS
                or t in SLUR_MARKS or t in OTTAVA_MARKS or t in STAFF_MARKS
                or CC_RE.match(t) or BEND_RE.match(t) or TOUCH_RE.match(t)):
            raise CompositionError(
                "retro: remove dynamics, slurs, controllers, and pedal marks "
                "from the fragment and reapply them around the result")
        if "~" in t:
            raise CompositionError(
                "retro: remove ties from the fragment — a reversed tie "
                "points the wrong way")
        if "@" in t:
            raise CompositionError(
                "retro: remove '@' onset anchors from the fragment — a "
                "note placed by its beat cannot be played backwards")
    state = {"oct": 4, "dur": "q"}

    def explicit_pitch(nm):
        """The pitch part of a note token with its octave written out."""
        letter, acc = nm.group(1), nm.group(2) or ""
        if nm.group(3):
            state["oct"] = int(nm.group(3))
        if letter == "r":
            return letter
        return letter + acc + str(state["oct"]) + (nm.group(4) or "")

    def explicit_dur(durtok):
        if durtok:
            state["dur"] = durtok
        return state["dur"]

    def chord_members(inner, where):
        parts = []
        for t in inner.split():
            nm = _NOTE_RE.match(t)
            if not nm or nm.group(1) == "r":
                raise CompositionError(f"retro: bad chord member '{t}' "
                                       f"in {where}")
            parts.append(explicit_pitch(nm))
        return parts

    def reversed_members(inner, tok):
        """A tuplet's members reversed, nested tuplets reversed within."""
        members = []
        for t in _tokenize(inner):
            mc, mt = CHORD_RE.match(t), TUPLET_RE.match(t)
            if mt:
                members.append("{" + " ".join(reversed_members(mt.group(1),
                                                               tok)) + "}")
            elif mc:
                members.append(
                    "[" + " ".join(chord_members(mc.group(1), tok))
                    + "]" + (mc.group(2) or "") + (mc.group(3) or ""))
            else:
                mn = _NOTE_RE.match(t)
                if not mn:
                    raise CompositionError(
                        f"retro: bad tuplet member '{t}' in {tok}")
                members.append(explicit_pitch(mn)
                               + (mn.group(5) or "") + (mn.group(6) or ""))
        return list(reversed(members))

    units = []                     # each unit: [grace..., principal]
    graces = []
    for tok in toks:
        if tok.startswith("+"):
            nm = _NOTE_RE.match(tok[1:])
            if not nm or nm.group(1) == "r" or nm.group(5):
                raise CompositionError(f"retro: bad grace note '{tok}'")
            graces.append("+" + explicit_pitch(nm) + (nm.group(6) or ""))
            continue
        kind, m, _grace = _classify(tok)
        if kind == "tuplet":
            out = ("{" + " ".join(reversed_members(m.group(1), tok)) + "}"
                   + explicit_dur(m.group(2)))
        elif kind == "chord":
            out = ("[" + " ".join(chord_members(m.group(1), tok)) + "]"
                   + explicit_dur(m.group(2)) + (m.group(3) or ""))
        elif kind == "note" and m is not None:
            out = (explicit_pitch(m) + explicit_dur(m.group(5))
                   + (m.group(6) or ""))
        else:
            raise CompositionError(f"retro: unrecognized token '{tok}'")
        units.append(graces + [out])
        graces = []
    if graces:
        raise CompositionError(
            "retro: a trailing grace note has no note to ornament")
    return " ".join(t for unit in reversed(units) for t in unit)


_DUR_VALUE_TO_TOKEN = {}
for _sym, _val in DUR.items():
    _DUR_VALUE_TO_TOKEN[round(_val, 6)] = _sym
    _DUR_VALUE_TO_TOKEN[round(_val * 1.5, 6)] = _sym + "."
    _DUR_VALUE_TO_TOKEN.setdefault(round(_val * 1.75, 6), _sym + "..")


def stretch(frag: str, factor: float) -> str:
    """Scale every duration by `factor`: any positive number, with 2
    augmenting and 0.5 diminishing. Each resulting duration must be
    spellable as one of w h q e s t x, with up to two dots; a factor that
    lands a note on a value that cannot be written is rejected, naming
    the offending note and its would-be duration. A note that leans on
    a sticky duration is stretched with the rest (a fragment opens on a
    quarter, as a new voice does), and an onset anchor moves with its
    note: '@3' becomes '@6' under a factor of 2."""
    if not (_real(factor) and factor > 0):
        raise CompositionError("stretch: factor must be a positive number")
    state: dict[str, Any] = {"dur": 1.0, "out": None}

    def stretched(durtok, tok):
        """The duration to write: stretched, and written out wherever
        the result's own sticky duration would not already give it."""
        if durtok:
            state["dur"] = _dur_value(durtok)
        new = round(state["dur"] * factor, 6)
        name = _DUR_VALUE_TO_TOKEN.get(new)
        if name is None:
            raise CompositionError(
                f"stretch by {factor}: '{tok}' would become {new} beats, "
                f"which is not spellable as w/h/q/e/s/t/x (dotted at most "
                f"twice) — choose a factor whose result lands on a real "
                f"duration")
        written = name if durtok or state["out"] != new else ""
        state["out"] = new
        return written

    out = []
    for tok in _tokenize(frag):
        if _classify(tok)[0] in ("bar", "split", "dyn", "cresc", "pedal",
                                 "slur", "ottava", "staff", "ctrl", "meter",
                                 "key"):
            out.append(tok)
            continue
        base, anchor = _anchor(tok, "stretch")
        if anchor:
            anchor = f"@{float(anchor[1:]) * factor:.9g}"
        kind, m, grace = _classify(base)
        if m is None:
            raise CompositionError(
                f"stretch: unrecognized token '{tok}'." + _suggest(tok))
        if grace:                     # a grace note carries no duration
            out.append(base + anchor)
        elif kind == "tuplet":
            out.append("{" + m.group(1) + "}"
                       + stretched(m.group(2) or "", tok) + anchor)
        elif kind == "chord":
            out.append("[" + m.group(1) + "]"
                       + stretched(m.group(2) or "", tok)
                       + (m.group(3) or "") + anchor)
        else:
            out.append(m.group(1) + (m.group(2) or "") + (m.group(3) or "")
                       + (m.group(4) or "")
                       + stretched(m.group(5) or "", tok)
                       + (m.group(6) or "") + anchor)
    return " ".join(out)


def rebar(frag: str, beats_per_bar: float) -> str:
    """Insert barlines every `beats_per_bar` beats, honoring sticky
    durations, dots, tuplets, chords, graces, and dynamics tokens; a
    meter change (M:3/4) at a bar start sets the bar length from there.
    Errors if a token would cross a barline or the fragment does not
    end on one."""
    toks = _tokenize(frag)
    if "|" in toks or "//" in toks:
        raise CompositionError(
            "rebar: fragment already contains barlines or '//' voice splits")
    if any(_anchor(t, "rebar")[1] for t in toks):
        raise CompositionError(
            "rebar: the fragment places notes with '@' onset anchors, which "
            "count from the start of a voice — write its barlines by hand")

    def dur_of(durtok, state):
        if durtok:
            state["dur"] = _dur_value(durtok)
        return state["dur"]

    state = {"dur": 1.0}
    out = []
    filled = 0.0
    for tok in toks:
        beats = 0.0
        kind, m, grace = _classify(tok)
        if kind in ("meter", "key"):
            if filled > 1e-9:
                raise CompositionError(
                    f"rebar: {kind} change '{tok}' falls inside a bar")
            if kind == "meter":
                beats_per_bar = _meter_beats(tok[2:])
            else:
                _resolve_key(tok[2:])
            out.append(tok)
            continue
        if kind in ("dyn", "cresc", "pedal", "slur", "ottava", "staff",
                    "ctrl") or grace:
            pass                      # marks and grace notes carry no time
        elif kind == "tuplet":
            beats = dur_of(m.group(2), state)
        elif kind == "chord":
            beats = dur_of(m.group(2), state)
        elif kind == "note" and m is not None:
            beats = dur_of(m.group(5), state)
        else:
            raise CompositionError(f"rebar: unrecognized token '{tok}'")
        if beats - (beats_per_bar - filled) > 1e-9:
            raise CompositionError(
                f"rebar: token '{tok}' ({beats} beats) crosses a barline "
                f"with {beats_per_bar - filled} beats left in the bar — "
                f"split it or choose a different bar length")
        out.append(tok)
        filled += beats
        if abs(filled - beats_per_bar) < 1e-9:
            out.append("|")
            filled = 0.0
    if filled > 1e-9:
        raise CompositionError(
            f"rebar: fragment ends {beats_per_bar - filled} beats short "
            f"of a full bar")
    return " ".join(out)


# ════════════════════════ core model ════════════════════════
class Note:
    """One event of a voice: pitches struck together (none for a rest)
    for `beats` beats. `gate` is the sounding fraction of the written
    length; `hold` marks a fermata, which stretches time under the note;
    `trill` marks the notes a trill expands into; `marks` keeps the
    written articulation marks for engraving; `spell` keeps each pitch's
    written (letter, alteration, octave), so the engraving shows E-flat
    where E-flat was written; `tup` is the path of tuplets enclosing the
    note, outermost first, each (group id, members, span in beats);
    `vels`, when given, is each pitch's own velocity in the order of
    `pitches`, for a chord struck unevenly, `vel` then being the
    loudest."""
    __slots__ = ("pitches", "beats", "vel", "gate", "tie", "grace",
                 "roll", "trill", "hold", "marks", "spell", "tup", "vels",
                 "cents")

    def __init__(self, pitches: list[int], beats: float, vel: int,
                 gate: float = 0.92, tie: bool = False, grace: bool = False,
                 roll: bool = False, trill: bool = False, hold: bool = False,
                 marks: str = "", spell: list | None = None,
                 tup: tuple = (), vels: list | None = None,
                 cents: list[float] | None = None):
        self.pitches = pitches
        self.beats = beats
        self.vel = vel
        self.gate = gate
        self.tie = tie
        self.grace = grace
        self.roll = roll
        self.trill = trill
        self.hold = hold
        self.marks = marks
        self.spell = spell
        self.tup = tup
        self.vels = vels
        self.cents = cents


def _parse_lyrics(
    text: str | list[str] | tuple[str, ...],
) -> list[tuple[str, str]]:
    """Parse lyric underlay text ('Ky - ri - e e - le - i - son _' or
    'Twin-kle, twin-kle, lit-tle star') into [(syllable, syllabic_kind)]
    where `syllabic_kind` is 'single', 'begin', 'middle', 'end', or 'skip'."""
    if isinstance(text, str):
        raw_words = text.split()
    elif isinstance(text, (list, tuple)):
        raw_words = [w for item in text for w in str(item).split()]
    else:
        raise CompositionError("lyrics: expected a string or list of words")

    items: list[list[Any] | None] = []
    join_next = False

    def mark_prev_joined() -> None:
        for idx_back in range(len(items) - 1, -1, -1):
            it = items[idx_back]
            if it is not None:
                it[2] = True
                return

    for tok in raw_words:
        if tok in ("-", "--"):
            mark_prev_joined()
            join_next = True
            continue
        if tok in ("_", "__"):
            items.append(None)
            continue
        lead_h = tok.startswith("-")
        trail_h = tok.endswith("-")
        core = tok.strip("-")
        if not core:
            mark_prev_joined()
            join_next = True
            continue
        if lead_h:
            mark_prev_joined()
        parts = [p for p in core.split("-") if p]
        for pi, part in enumerate(parts):
            from_prev = (join_next or lead_h) if pi == 0 else True
            to_next = True if pi < len(parts) - 1 else trail_h
            items.append([part, from_prev, to_next])
        join_next = trail_h

    out_syls: list[tuple[str, str]] = []
    for it in items:
        if it is None:
            out_syls.append(("_", "skip"))
        else:
            s_txt, f_prev, t_next = str(it[0]), bool(it[1]), bool(it[2])
            if not f_prev and not t_next:
                kind = "single"
            elif not f_prev and t_next:
                kind = "begin"
            elif f_prev and t_next:
                kind = "middle"
            else:
                kind = "end"
            out_syls.append((s_txt, kind))
    return out_syls


def _format_lyrics(syls: list[tuple[str, str]]) -> str:
    parts: list[str] = []
    for s, kind in syls:
        if kind == "skip":
            parts.append("_")
        elif kind in ("begin", "middle"):
            parts.append(f"{s} -")
        else:
            parts.append(s)
    return " ".join(parts)


def _ly_lyric_token(s: str, kind: str) -> str:
    if kind == "skip":
        return "_"
    word = s if re.fullmatch(r"[A-Za-z']+", s) else _ly_string(s)
    return f"{word} --" if kind in ("begin", "middle") else word


def _transpose_spelled(
    pitch: int,
    sp: tuple[str, int, int] | None,
    semitones: int,
) -> tuple[int, tuple[str, int, int] | None]:
    """Shift `(pitch, sp)` by `semitones`, returning `(new_pitch, new_sp)`."""
    if semitones == 0:
        return pitch, sp
    np = pitch + semitones
    if sp is None:
        return np, None
    mag = abs(semitones)
    steps = (_SEMI_STEPS[mag % 12] + 7 * (mag // 12)) * (
        1 if semitones >= 0 else -1
    )
    lt, _alt, oc = sp
    idx = oc * 7 + LETTERS.index(lt) + steps
    nl, no = LETTERS[idx % 7], idx // 7
    alter = np - (12 * (no + 1) + STEP[nl])
    return np, ((nl, alter, no) if -2 <= alter <= 2 else None)


def _suggest(raw: str) -> str:
    """Return a correction hint for an unrecognized token, if any."""
    hints = []
    if raw and raw[0] in MARKS:
        hints.append(f"marks go after the duration — try "
                     f"'{raw[1:]}{raw[0]}'")
    if raw != raw.lower():
        hints.append(f"pitches are lowercase — try '{raw.lower()}'")
    m = re.match(r"^(\d)([a-g])(.*)$", raw)
    if m:
        hints.append(f"octave goes after the letter — try "
                     f"'{m.group(2)}{m.group(1)}{m.group(3)}'")
    if re.match(r"^[a-g].*\d\d", raw):
        hints.append("only one octave digit allowed")
    if raw.lower().rstrip(".") in ("pedal", "ped", "sus", "sustain", "*"):
        hints.append("pedal marks are 'ped' (press or change) and 'lift'")
    if "..." in raw:
        hints.append("a duration takes at most two dots")
    if raw.endswith("*") or re.search(r"\*\D", raw):
        hints.append("repeat with a count: 'c4e*4' or '(c4e d4e)*2'")
    return ("  hint: " + "; ".join(hints)) if hints else ""


class Voice:
    def __init__(self, name: str, song: "Song", vel: int = 50,
                 octave: int = 4, key: str | None = None, program: int = 0,
                 channel: int = 0, bpb: float | None = None,
                 absolute: bool = False, drums: bool = False,
                 transpose: int = 0):
        if (isinstance(transpose, bool) or not isinstance(transpose, int)
                or not -36 <= transpose <= 36):
            raise CompositionError(
                f"voice '{name}': transpose is an integer semitone offset "
                f"in -36..36 (e.g. -2 for Bb clarinet, -7 for F horn)")
        self.name = name
        self.song = song
        self.key = _resolve_key(key or song.key)
        self.program = program
        self.channel = channel
        self.written_transpose = transpose
        self.bpb = bpb or song.beats_per_bar
        self.notes: list[Note] = []
        self._oct = octave
        self._dur = 1.0
        self.init_vel = vel
        self._vel = vel
        self._cresc_from: tuple[int, int] | None = None
        self._started = False
        self.absolute = absolute
        self.drums = drums
        self.section: Section | None = None
        self.pedal_marks: list[tuple[float, str]] = []
        self.dyn_marks: dict[int, str] = {}
        self.hairpins: dict[int, str] = {}
        self.slurs: dict[int, str] = {}
        self.slur_ends: set[int] = set()
        self._in_slur = False
        self.ottavas: list[tuple[float, int]] = []
        self.staff_switches: list[tuple[float, str]] = []
        self.lyric_syllables: list[tuple[str, str]] = []
        self.controls: list[tuple[float, str, int, int]] = []
        self._subvoices: list[Voice] = []
        self._spelled: list[tuple[str, int, int]] = []
        self._cents_buf: list[float] = []
        self.barlines: list[float] = []
        self._bars_done = 0
        self._pickup_first = False

    def lyrics(self, text: str | list[str] | tuple[str, ...]) -> "Voice":
        """Attach lyric underlay to this voice ('Ky - ri - e _', or a
        list of words/syllables; '_' skips a melisma note). Appends to
        any lyrics already entered on this voice."""
        if self.drums:
            raise CompositionError(
                f"voice '{self.name}': drum voices do not carry lyrics")
        self.lyric_syllables.extend(_parse_lyrics(text))
        self.song._dirty()
        return self

    def _lyrics_text(self) -> str:
        return _format_lyrics(self.lyric_syllables)

    def to_notation(self) -> str:
        """Decompile this voice (including any '//' subvoices) back into
        a compact, bar-checked scoremill text-notation string."""
        from ._decompile import voice_to_notation
        return voice_to_notation(self)

    def cc(self, control: int, beat: float, value: int) -> "Voice":
        """Emit MIDI continuous controller `control` (0-127) with `value`
        (0-127) at voice-relative `beat`."""
        if (isinstance(control, bool) or isinstance(value, bool)
                or not (0 <= int(control) <= 127 and 0 <= int(value) <= 127)
                or not _real(beat) or beat < 0):
            raise CompositionError(
                "cc: control and value must be 0-127 and beat >= 0")
        self.controls.append((float(beat), "cc", int(control), int(value)))
        self.song._dirty()
        return self

    def cc_ramp(self, control: int, beat_from: float, beat_to: float,
                val_from: int, val_to: int, steps: int = 16) -> "Voice":
        """Linearly sweep MIDI CC `control` from `val_from` to `val_to`
        across `[beat_from, beat_to]`."""
        if not (_real(beat_from) and _real(beat_to)
                and 0 <= beat_from <= beat_to) or steps < 1:
            raise CompositionError(
                "cc_ramp: requires 0 <= beat_from <= beat_to and steps >= 1")
        for k in range(steps + 1):
            frac = k / steps
            b = beat_from + (beat_to - beat_from) * frac
            v = round(val_from + (val_to - val_from) * frac)
            self.cc(control, b, v)
        return self

    def pitch_bend(self, beat: float, cents: float) -> "Voice":
        """Emit a 14-bit MIDI pitch bend at `beat` for `cents` within
        -200..+200 cents (assuming standard +-2 semitone bend sensitivity)."""
        if (not _real(beat) or beat < 0 or not _real(cents)
                or not -200.0 <= cents <= 200.0):
            raise CompositionError(
                "pitch_bend: beat >= 0 and cents within -200..+200")
        bend14 = max(-8192, min(8191, round(float(cents) / 200.0 * 8192)))
        self.controls.append((float(beat), "bend", bend14, 0))
        self.song._dirty()
        return self

    def bend_ramp(self, beat_from: float, beat_to: float,
                  cents_from: float, cents_to: float,
                  steps: int = 16) -> "Voice":
        """Linearly glide pitch bend across `[beat_from, beat_to]`."""
        if not (_real(beat_from) and _real(beat_to)
                and 0 <= beat_from <= beat_to) or steps < 1:
            raise CompositionError(
                "bend_ramp: requires 0 <= beat_from <= beat_to and steps >= 1")
        for k in range(steps + 1):
            frac = k / steps
            self.pitch_bend(
                beat_from + (beat_to - beat_from) * frac,
                cents_from + (cents_to - cents_from) * frac,
            )
        return self

    def aftertouch(self, beat: float, value: int) -> "Voice":
        """Emit channel pressure / aftertouch `value` (0-127) at `beat`."""
        if (isinstance(value, bool) or not 0 <= int(value) <= 127
                or not _real(beat) or beat < 0):
            raise CompositionError("aftertouch: value 0-127 and beat >= 0")
        self.controls.append((float(beat), "touch", int(value), 0))
        self.song._dirty()
        return self

    def _bar_length(self, number: int) -> float:
        """Beats in bar `number` (1 = the first full bar) under the
        section's meters."""
        if self.section is not None:
            return self.section._meter_at(number)[0]
        return self.bpb

    def _declare_meter(self, bar: int, time: str) -> None:
        """Record a meter change a voice writes inline (M:3/4) with its
        section, where every voice shares it; voices may repeat a change
        but not contradict one."""
        if self.section is None:
            raise CompositionError(
                f"voice '{self.name}': a meter change needs a section")
        _meter_beats(time)
        have = self.section.meters.get(bar)
        if have is not None and have != time:
            raise CompositionError(
                f"voice '{self.name}' changes the meter to {time} at bar "
                f"{bar}, where its section already changes to {have}")
        self.section.meters[bar] = time
        self.song._dirty()

    def _declare_key(self, bar: int, key: str) -> None:
        """Record a key change a voice writes inline (K:Am) with its
        section, where every voice shares it; voices may repeat a change
        but not contradict one."""
        if self.section is None:
            raise CompositionError(
                f"voice '{self.name}': a key change needs a section")
        sig = _resolve_key(key)
        have = self.section.keys.get(bar)
        if have is not None and have != key:
            raise CompositionError(
                f"voice '{self.name}' changes the key to {key} at bar "
                f"{bar}, where its section already changes to {have}")
        self.section.keys[bar] = key
        self.key = sig
        self.song._dirty()

    def absolute_onsets(self, on: bool = True) -> "Voice":
        """Opt this voice into absolute-onset anchors. A note may then
        carry '@beat' (c5e@3) to place its onset at an exact beat from
        the voice's start: any gap is filled with a rest, and an onset
        that earlier material has already run past is an error rather
        than a silent drift. Sticky sequential timing stays the default;
        reach for this on long odd-meter lines where a fraction of a
        beat accumulates into a wrong bar."""
        self.absolute = on
        return self

    def _saved(self) -> tuple:
        """Everything a bars() or harmony() call can change, to put back
        if the call fails."""
        return (list(self.notes), [n.vel for n in self.notes], self._oct,
                self._dur, self._vel, self._cresc_from, self._started,
                self.key, list(self.pedal_marks), dict(self.dyn_marks),
                dict(self.hairpins), dict(self.slurs), set(self.slur_ends),
                self._in_slur, list(self.ottavas), list(self.staff_switches),
                list(self.lyric_syllables), list(self.controls),
                list(self._spelled), list(self._cents_buf),
                list(self.barlines), self._bars_done,
                self._pickup_first,
                [(sv, sv._saved()) for sv in self._subvoices],
                list(self.section.voices) if self.section is not None
                else None,
                dict(self.section.meters) if self.section is not None
                else None,
                dict(self.section.keys) if self.section is not None
                else None)

    def _restore(self, saved: tuple) -> None:
        (notes, vels, self._oct, self._dur, self._vel, self._cresc_from,
         self._started, self.key, self.pedal_marks, self.dyn_marks,
         self.hairpins, self.slurs, self.slur_ends, self._in_slur,
         self.ottavas, self.staff_switches, self.lyric_syllables,
         self.controls, self._spelled, self._cents_buf,
         self.barlines, self._bars_done,
         self._pickup_first, sub_saved, sec_voices, meters, keys) = saved
        self.notes[:] = notes          # in place: a caller may hold the list
        for n, vel in zip(notes, vels):
            n.vel = vel                # a hairpin rewrites earlier levels
        self._subvoices[:] = [sv for sv, _st in sub_saved]
        for sv, st in sub_saved:
            sv._restore(st)
        if self.section is not None:
            if sec_voices is not None:
                self.section.voices[:] = sec_voices
            if meters is not None:
                self.section.meters.clear()
                self.section.meters.update(meters)
            if keys is not None:
                self.section.keys.clear()
                self.section.keys.update(keys)
        self.song._dirty()

    @staticmethod
    def _format_bars(text, dynamics, who: str) -> str:
        """Accept a notation string or a list/tuple of bar strings, and
        prefix 1-based bar marks from `dynamics` when given."""
        if isinstance(text, str) and dynamics is None:
            return text
        trailing_bar = True
        if isinstance(text, (list, tuple)):
            parts: list[str] = []
            for item in text:
                if not isinstance(item, str):
                    raise CompositionError(
                        f"voice '{who}': bars() takes a string or a sequence "
                        f"of bar strings (got {type(item).__name__})")
                stripped = item.strip().rstrip("|").strip()
                if stripped:
                    parts.extend(s.strip() for s in stripped.split("|"))
        elif isinstance(text, str):
            raw_parts = [s.strip() for s in text.split("|")]
            if raw_parts and raw_parts[-1] == "":
                raw_parts.pop()
            else:
                trailing_bar = False
            parts = raw_parts
        else:
            raise CompositionError(
                f"voice '{who}': bars() takes a string or a sequence of bar "
                f"strings (got {type(text).__name__})")
        if dynamics is not None:
            if not isinstance(dynamics, dict):
                raise CompositionError(
                    f"voice '{who}': dynamics is a dict of {{bar: mark}} "
                    f"counting bars from 1")
            for k, mark in sorted(dynamics.items(),
                                  key=lambda kv: (0, kv[0])
                                  if isinstance(kv[0], int) else (1, 0)):
                if (not isinstance(k, int) or isinstance(k, bool)
                        or not 1 <= k <= len(parts)):
                    raise CompositionError(
                        f"voice '{who}': dynamics bar {k!r} is outside "
                        f"1-{len(parts)}")
                if not isinstance(mark, str) or not mark.strip():
                    raise CompositionError(
                        f"voice '{who}': bad dynamic mark {mark!r} at bar {k}")
                for tok in mark.split():
                    ok = ((tok.startswith("!") and tok[1:] in DYN)
                          or tok in ("cresc", "dim") or tok in PEDAL_MARKS
                          or tok in SLUR_MARKS
                          or tok in OTTAVA_MARKS
                          or tok in STAFF_MARKS
                          or bool(CC_RE.match(tok))
                          or bool(BEND_RE.match(tok))
                          or bool(TOUCH_RE.match(tok))
                          or bool(METER_RE.match(tok))
                          or bool(KEY_RE.match(tok)))
                    if not ok:
                        hint = (f" (try '!{tok}')" if tok in DYN else "")
                        raise CompositionError(
                            f"voice '{who}': bad mark '{tok}' in dynamics "
                            f"at bar {k}{hint}")
                parts[k - 1] = f"{mark.strip()} {parts[k - 1]}".strip()
        if not parts:
            return ""
        return " | ".join(parts) + (" |" if trailing_bar else "")

    def bars(self, text: str | list | tuple,
             dynamics: dict | None = None) -> "Voice":
        """Enter notation (see the module docstring): a notation string or
        a sequence of bar strings (joined with barlines), with optional
        1-based bar marks in `dynamics` ({1: "!mf", 5: "cresc", 8: "!f"}).
        Calls add up, so a voice may be written a phrase at a time. A
        call that raises leaves the voice as it was before the call, so
        the corrected text can simply be entered again."""
        saved = self._saved()
        try:
            return self._bars(self._format_bars(text, dynamics, self.name))
        except BaseException:
            self._restore(saved)
            raise

    def _ensure_subvoice(self, idx: int, bar_start: float) -> "Voice":
        """Return 1-based companion layer `idx` (`name__2`, `name__3`, ...)
        for inline '//' polyphony, padding it with rests up to `bar_start`."""
        while len(self._subvoices) < idx:
            k = len(self._subvoices) + 2
            sv = Voice(f"{self.name}__{k}", self.song, vel=self._vel,
                       octave=self._oct, key=self.key, program=self.program,
                       channel=self.channel, bpb=self.bpb,
                       absolute=self.absolute, drums=self.drums,
                       transpose=self.written_transpose)
            sv.section = self.section
            sv._pickup_first = self._pickup_first
            if self.section is not None:
                anchor_v = (self._subvoices[-1]
                            if self._subvoices else self)
                pos_v = self.section.voices.index(anchor_v) + 1
                self.section.voices.insert(pos_v, sv)
            self._subvoices.append(sv)
        sv = self._subvoices[idx - 1]
        gap = round(bar_start - sv.total_beats(), 6)
        if gap > 1e-6:
            sv.notes.append(Note([], gap, 0))
        sv._started = self._started or bar_start > 1e-6
        sv._bars_done = max(0, self._bars_done - 1)
        if self.section is not None:
            sv.key = _resolve_key(self.section._key_at(sv._bars_done + 1))
        else:
            sv.key = self.key
        return sv

    def _pad_subvoices_to(self, end_beat: float,
                          skip: set[int] | None = None) -> None:
        for idx, sv in enumerate(self._subvoices, start=1):
            if skip and idx in skip:
                continue
            gap = round(end_beat - sv.total_beats(), 6)
            if gap > 1e-6:
                sv.notes.append(Note([], gap, 0))
            sv._started = self._started
            sv._bars_done = self._bars_done
            sv._pickup_first = self._pickup_first
            if not sv.barlines or abs(sv.barlines[-1] - end_beat) > 1e-6:
                sv.barlines.append(end_beat)
            sv.key = self.key

    def _bars(self, text: str) -> "Voice":
        toks = _tokenize(text)
        if "//" not in toks:
            return self._bars_stream(toks, pad_subs=True)
        # Group into bar chunks terminated by '|'; reject trailing partial bar.
        bar_chunks: list[list[str]] = []
        cur_chunk: list[str] = []
        for t in toks:
            if t == "|":
                bar_chunks.append(cur_chunk)
                cur_chunk = []
            else:
                cur_chunk.append(t)
        if cur_chunk:
            # Delegate to _bars_stream so its exact trailing-partial-bar error fires.
            return self._bars_stream([x for x in cur_chunk if x != "//"],
                                     pad_subs=False)
        for chunk in bar_chunks:
            if "//" not in chunk:
                self._bars_stream(chunk + ["|"], pad_subs=True)
                continue
            branches: list[list[str]] = [[]]
            for t in chunk:
                if t == "//":
                    branches.append([])
                else:
                    branches[-1].append(t)
            if any(not br for br in branches):
                raise CompositionError(
                    f"voice '{self.name}': empty '//' voice branch in bar "
                    f"{self._bars_done + 1}")
            # A trailing 'endslur' written after the whole split bar closes a
            # phrase slur opened in the primary branch.
            if (len(branches[-1]) > 1 and branches[-1][-1] == "endslur"
                    and "slur" not in branches[-1]
                    and (self._in_slur or "slur" in branches[0])):
                branches[-1].pop()
                branches[0].append("endslur")
            bar_start = self.total_beats()
            self._bars_stream(branches[0] + ["|"], pad_subs=False)
            bar_end = self.total_beats()
            active_subs: set[int] = set()
            for bi, br in enumerate(branches[1:], start=1):
                sv = self._ensure_subvoice(bi, bar_start)
                sv._bars_stream(br + ["|"], pad_subs=False)
                active_subs.add(bi)
            self._pad_subvoices_to(bar_end, skip=active_subs)
        return self

    def _bars_stream(self, toks: list[str], pad_subs: bool = True) -> "Voice":
        self.song._dirty()
        if self.section is not None:
            self.key = _resolve_key(
                self.section._key_at(self._bars_done + 1))
        beats_in_bar = 0.0
        first_bar = not self._started
        bar_tokens: list[str] = []
        for raw in toks:
            if raw == "|":
                number = self._bars_done + 1
                want = self._bar_length(number)
                pickup = bool(first_bar and self.song.pickup and abs(
                    beats_in_bar - self.song.pickup) <= 1e-6)
                if pickup:
                    want = self.song.pickup
                if abs(beats_in_bar - want) > 1e-6:
                    diff = want - beats_in_bar
                    how = (f"short by {diff}" if diff > 0
                           else f"over by {-diff}")
                    name = _beats_name(abs(diff))
                    if name:
                        how += f" beats ({name})"
                    else:
                        how += " beats"
                    hint = (f" (a {self.song.pickup}-beat pickup bar is "
                            f"also legal here)"
                            if first_bar and self.song.pickup else "")
                    raise CompositionError(
                        f"voice '{self.name}' bar {number}: has "
                        f"{beats_in_bar} beats, expected {want} — {how}."
                        f"{hint}\n    bar was: {' '.join(bar_tokens)}")
                if pickup:
                    self._pickup_first = True
                else:
                    self._bars_done += 1
                if self.section is not None:
                    self.key = _resolve_key(
                        self.section._key_at(self._bars_done + 1))
                end_b = self.total_beats()
                self.barlines.append(end_b)
                beats_in_bar = 0.0
                bar_tokens = []
                first_bar = False
                self._started = True
                if pad_subs and self._subvoices:
                    self._pad_subvoices_to(end_b)
                continue
            bar_tokens.append(raw)
            if METER_RE.match(raw):
                if beats_in_bar > 1e-6:
                    raise CompositionError(
                        f"voice '{self.name}': the meter change '{raw}' "
                        f"must open a bar — put it after the barline")
                self._declare_meter(self._bars_done + 1, raw[2:])
                continue
            if KEY_RE.match(raw):
                if beats_in_bar > 1e-6:
                    raise CompositionError(
                        f"voice '{self.name}': the key change '{raw}' "
                        f"must open a bar — put it after the barline")
                self._declare_key(self._bars_done + 1, raw[2:])
                continue
            if raw in PEDAL_MARKS:
                self.pedal_marks.append((self.total_beats(), raw))
                continue
            if raw in OTTAVA_MARKS:
                self.ottavas.append((self.total_beats(), OTTAVA_MARKS[raw]))
                continue
            if raw in STAFF_MARKS:
                self.staff_switches.append(
                    (self.total_beats(), raw.split(":", 1)[1]))
                continue
            if raw in SLUR_MARKS:
                if raw == "slur":
                    if self._in_slur:
                        raise CompositionError(
                            f"voice '{self.name}': 'slur' while an earlier "
                            f"slur is still open — close it with 'endslur' "
                            f"first")
                    self.slurs[len(self.notes)] = "start"
                    self._in_slur = True
                else:
                    if not self._in_slur:
                        raise CompositionError(
                            f"voice '{self.name}': 'endslur' with no open "
                            f"'slur'")
                    last_i = len(self.notes) - 1
                    while last_i >= 0 and (
                            self.notes[last_i].grace
                            or not self.notes[last_i].pitches):
                        last_i -= 1
                    if last_i < 0 or self.slurs.get(len(self.notes)) == "start":
                        raise CompositionError(
                            f"voice '{self.name}': 'endslur' must follow at "
                            f"least one sounded note inside 'slur'")
                    self.slur_ends.add(last_i)
                    # Final note of the slur returns to normal release gate
                    # unless explicitly marked '_' or '^'.
                    end_n = self.notes[last_i]
                    if "_" not in end_n.marks and not end_n.hold and "'" not in end_n.marks:
                        end_n.gate = 0.92
                    self._in_slur = False
                continue
            if CC_RE.match(raw) or BEND_RE.match(raw) or TOUCH_RE.match(raw):
                ck, ca, cb = _parse_ctrl_token(raw, self.name)
                self.controls.append((self.total_beats(), ck, ca, cb))
                continue
            if "@" in raw and not (raw.startswith("!")
                                   or raw in ("cresc", "dim")):
                base, _, ostr = raw.partition("@")
                if not self.absolute:
                    raise CompositionError(
                        f"voice '{self.name}': '@' onset anchors require "
                        f"absolute mode — call voice.absolute_onsets() first")
                try:
                    onset = float(ostr)
                except ValueError:
                    raise CompositionError(
                        f"voice '{self.name}': bad onset anchor in '{raw}' "
                        f"(write 'c5e@3', a beat number after '@')")
                cur = self.total_beats()
                gap = round(onset - cur, 6)
                if gap < -1e-6:
                    raise CompositionError(
                        f"voice '{self.name}': onset @{onset:g} is before the "
                        f"current position ({cur:g} beats) — earlier material "
                        f"drifted past it; check the durations")
                if gap > 1e-6:
                    self._fill_gap(gap, cur, onset)
                    beats_in_bar += gap
                raw = base
            if raw.startswith("!"):
                if raw[1:] not in DYN:
                    raise CompositionError(
                        f"unknown dynamic '{raw}' "
                        f"(use !ppp !pp !p !mp !mf !f !ff !fff)")
                self._apply_dynamic(self.song.levels[raw[1:]])
                self.dyn_marks[len(self.notes)] = raw[1:]
                continue
            if raw in ("cresc", "dim"):
                if self._cresc_from is not None:
                    raise CompositionError(
                        f"voice '{self.name}': '{raw}' while an earlier "
                        f"cresc/dim is still open — give the first one "
                        f"its target dynamic (!ppp..!fff) first")
                self._cresc_from = (len(self.notes), self._vel)
                self.hairpins[len(self.notes)] = "<" if raw == "cresc" else ">"
                continue
            if raw.startswith("+"):
                m = _NOTE_RE.match(raw[1:])
                if not m or m.group(1) == "r":
                    raise CompositionError(f"bad grace note '{raw}'")
                if m.group(5):
                    raise CompositionError(
                        f"grace note '{raw}' must not carry a duration — "
                        f"a grace is a fixed flick before the next note")
                self._spelled = []
                self._cents_buf = []
                self.notes.append(Note([self._pitch(m)], 0.0,
                                       max(20, self._vel - 8), grace=True,
                                       spell=self._take_spell(),
                                       cents=self._take_cents()))
                # a mark written before a grace belongs to the note it
                # ornaments
                self._shift_marks(len(self.notes) - 1)
                continue
            self._spelled = []
            self._cents_buf = []
            beats_in_bar += self._token(raw)
        if beats_in_bar > 1e-6:
            raise CompositionError(
                f"voice '{self.name}': trailing partial bar "
                f"({beats_in_bar} beats) — end on a barline '|'")
        self._check_ties()
        return self

    def _shift_marks(self, k: int) -> None:
        """Move the dynamics, hairpins, and slurs keyed at note index k or
        later one note on, past a note inserted at k."""
        for marks in (self.dyn_marks, self.hairpins, self.slurs):
            for idx in sorted((i for i in marks if i >= k), reverse=True):
                marks[idx + 1] = marks.pop(idx)
        if any(i >= k for i in self.slur_ends):
            self.slur_ends = {(i + 1 if i >= k else i)
                              for i in self.slur_ends}

    def _fill_gap(self, gap: float, cur: float, onset: float) -> None:
        """Fill the gap before an onset anchor with a rest, ahead of any
        graces written for the anchored note, so they stay with it. The
        pedal marks, dynamics, and hairpins written for that note move
        past the rest to it."""
        k = len(self.notes)
        while k and self.notes[k - 1].grace:
            k -= 1
        self.notes.insert(k, Note([], gap, 0))
        self._shift_marks(k)
        if self._cresc_from is not None and self._cresc_from[0] >= k:
            self._cresc_from = (self._cresc_from[0] + 1, self._cresc_from[1])
        self.pedal_marks = [(onset if abs(b - cur) < 1e-9 else b, kind)
                            for b, kind in self.pedal_marks]
        self.ottavas = [(onset if abs(b - cur) < 1e-9 else b, ov)
                        for b, ov in self.ottavas]
        self.staff_switches = [(onset if abs(b - cur) < 1e-9 else b, sv)
                               for b, sv in self.staff_switches]

    def _check_ties(self) -> None:
        """Validate that each tie is followed by the same pitch. A tie on
        the voice's current last sounding note is left pending: at parse
        time it may still resolve in a later bars() call, and at render
        time it is laissez vibrer. Run at the end of every bars() so a
        mismatch surfaces at parse time, not deferred to render."""
        body = [n for n in self.notes if not n.grace]
        for i, n in enumerate(body):
            if n.tie and n.pitches and i + 1 < len(body):
                if set(body[i + 1].pitches) != set(n.pitches):
                    raise CompositionError(
                        f"voice '{self.name}': tie on MIDI {n.pitches} is "
                        f"not followed by the same pitch — remove '~' or "
                        f"repeat the note")

    def _apply_dynamic(self, target):
        if self._cresc_from is not None:
            i0, v0 = self._cresc_from
            span = self.notes[i0:]
            # Each note takes the level the ramp reaches where it ends, so
            # the ramp follows time, not the note count (a trill does not
            # swallow it); a grace takes the level of the note it
            # ornaments. The ramp replaces the level each note was entered
            # at and keeps its offset from it (an accent, a trill's
            # shading, a grace's lift).
            total = sum(n.beats for n in span if not n.grace) or 1.0
            raw_ends: list[float | None] = []
            t = 0.0
            for n in span:
                if not n.grace:
                    t += n.beats
                raw_ends.append(None if n.grace else t)
            ends = [total] * len(raw_ends)
            nxt = total
            for k in range(len(raw_ends) - 1, -1, -1):
                val_e = raw_ends[k]
                if val_e is not None:
                    nxt = val_e
                ends[k] = nxt
            for n, end in zip(span, ends):
                if n.pitches:
                    level = v0 + (target - v0) * end / total
                    n.vel = max(1, min(127, int(level + n.vel - v0)))
            self._cresc_from = None
        self._vel = target

    def _token(self, raw: str) -> float:
        if self.drums:
            return self._drum(raw)
        kind, match, _grace = _classify(raw)
        tm = match if kind == "tuplet" else None
        if tm:
            span = self._beats(tm.group(2))
            self._tuplet(tm.group(1), span, raw, ())
            return span
        m = match if kind == "chord" else None
        if m:
            inner, durtok, marks = m.groups()
            pitches = []
            for t in inner.split():
                nm = _NOTE_RE.match(t)
                if not nm or nm.group(1) == "r":
                    raise CompositionError(f"bad chord member '{t}' in {raw}")
                if nm.group(5):
                    raise CompositionError(
                        f"chord member '{t}' in {raw} must not carry a "
                        f"duration — write it once after the ']': "
                        f"[c4 e4]{nm.group(5)}")
                if nm.group(6):
                    raise CompositionError(
                        f"chord member '{t}' in {raw} must not carry "
                        f"marks — put them after the ']' and duration: "
                        f"[c4 e4]q{nm.group(6)}")
                pitches.append(self._pitch(nm))
            beats = self._beats(durtok)
            self._push(pitches, beats, marks or "")
            return beats
        m = match if kind == "note" else None
        if not m:
            raise CompositionError(
                f"voice '{self.name}': unrecognized token '{raw}'."
                + _suggest(raw))
        letter = m.group(1)
        beats = self._beats(m.group(5))
        if letter == "r":
            if m.group(4):
                raise CompositionError(
                    f"voice '{self.name}': rest '{raw}' cannot carry a "
                    f"microtonal cent offset")
            self.notes.append(Note([], beats, 0,
                                   hold="^" in (m.group(6) or "")))
        else:
            self._push([self._pitch(m)], beats, m.group(6) or "")
        return beats

    def _tuplet(self, inner: str, span: float, raw: str, path: tuple) -> None:
        """Divide `span` beats equally among a tuplet's members: notes,
        rests, chords, or tuplets of their own ({c4 {d4 e4 f4} g4}q),
        which divide their member's share in turn. Each Note keeps the
        path of groups enclosing it, for engraving."""
        members = _tokenize(inner)
        if not members:
            raise CompositionError(f"empty tuplet '{raw}'")
        each = span / len(members)
        path = path + ((next(_TUPLET_IDS), len(members), span),)
        for t in members:
            tm = TUPLET_RE.match(t)
            if tm:
                if tm.group(2):
                    raise CompositionError(
                        f"nested tuplet '{t}' in {raw} must not carry a "
                        f"duration — it takes its member's share")
                self._tuplet(tm.group(1), each, raw, path)
                continue
            cm = CHORD_RE.match(t)
            if cm:
                if cm.group(2):
                    raise CompositionError(
                        f"tuplet member '{t}' must not carry a "
                        f"duration — the span divides equally")
                if (cm.group(3) or "").replace("~", ""):
                    raise CompositionError(
                        f"tuplet member '{t}' in {raw}: only a tie "
                        f"'~' may mark a tuplet member")
                self._spelled = []
                self._cents_buf = []
                pitches = []
                for ct in cm.group(1).split():
                    cn = _NOTE_RE.match(ct)
                    if not cn or cn.group(1) == "r":
                        raise CompositionError(
                            f"bad chord member '{ct}' in tuplet {raw}")
                    if cn.group(5) or cn.group(6):
                        raise CompositionError(
                            f"chord member '{ct}' in tuplet {raw} "
                            f"must not carry a duration or marks")
                    pitches.append(self._pitch(cn))
                self.notes.append(Note(pitches, each, self._vel, gate=0.9,
                                       tie="~" in (cm.group(3) or ""),
                                       spell=self._take_spell(), tup=path,
                                       cents=self._take_cents()))
                continue
            nm = _NOTE_RE.match(t)
            if not nm:
                raise CompositionError(
                    f"bad tuplet member '{t}' in {raw} (no duration "
                    f"letters inside tuplets)")
            if nm.group(5):
                raise CompositionError(
                    f"tuplet member '{t}' must not carry a duration — "
                    f"the span divides equally")
            if (nm.group(6) or "").replace("~", ""):
                raise CompositionError(
                    f"tuplet member '{t}' in {raw}: only a tie '~' "
                    f"may mark a tuplet member")
            if nm.group(1) == "r":
                if nm.group(4):
                    raise CompositionError(
                        f"voice '{self.name}': rest '{t}' cannot carry a "
                        f"microtonal cent offset")
                self.notes.append(Note([], each, 0, tup=path))
            else:
                self._spelled = []
                self._cents_buf = []
                self.notes.append(Note([self._pitch(nm)], each, self._vel,
                                       gate=0.9,
                                       tie="~" in (nm.group(6) or ""),
                                       spell=self._take_spell(), tup=path,
                                       cents=self._take_cents()))

    def _take_spell(self):
        """The written spellings gathered since the last Note, handed
        over to the Note being made."""
        spelled, self._spelled = self._spelled, []
        return spelled or None

    def _take_cents(self) -> list[float] | None:
        """Microtonal cent offsets gathered since the last Note, or None
        when all pitches are unbent."""
        cbuf, self._cents_buf = self._cents_buf, []
        return cbuf if any(abs(c) > 1e-6 for c in cbuf) else None

    def _pitch(self, m):
        letter, acc, octv, cents_raw = (m.group(1), m.group(2), m.group(3),
                                        m.group(4))
        if octv:
            self._oct = int(octv)
        c_val = float(cents_raw[:-1]) if cents_raw else 0.0
        if not -200.0 <= c_val <= 200.0:
            raise CompositionError(
                f"voice '{self.name}': microtonal offset '{cents_raw}' must "
                f"lie within -200c..+200c")
        p = 12 * (self._oct + 1) + _pc(letter, acc, self.key)
        self._spelled.append((letter, _pc(letter, acc, self.key)
                              - STEP[letter], self._oct))
        self._cents_buf.append(c_val)
        if not self.song.pitch_lo <= p <= self.song.pitch_hi:
            raise CompositionError(
                f"voice '{self.name}': {letter}{acc or ''}{self._oct} "
                f"(MIDI {p}) is outside the instrument range "
                f"{self.song.pitch_lo}-{self.song.pitch_hi}")
        return p

    def _diatonic_upper(self, pitch: int) -> int:
        for cand in range(pitch + 1, pitch + 3):
            pc = cand % 12
            for letter in LETTERS:
                if _pc(letter, "", self.key) == pc:
                    return cand
        return pitch + 2

    def _diatonic_lower(self, pitch: int) -> int:
        for cand in range(pitch - 1, pitch - 3, -1):
            pc = cand % 12
            for letter in LETTERS:
                if _pc(letter, "", self.key) == pc:
                    return cand
        return pitch - 2

    def _beats(self, durtok):
        if durtok:
            self._dur = _dur_value(durtok)
        return self._dur

    def _push(self, pitches, beats, marks):
        spell = self._take_spell()
        cents = self._take_cents()
        vel = self._vel + (12 if ">" in marks else 0)
        gate = 1.02 if self._in_slur else 0.92
        if "'" in marks:
            gate = 0.65 if self._in_slur else 0.45
        if "_" in marks:
            gate = 1.04
        hold = "^" in marks        # a fermata: time stretches under it
        if hold:
            gate = 1.0
        orn = _ornament(marks)
        if orn is not None:
            okind, tacc = orn
            if len(pitches) != 1:
                raise CompositionError(
                    f"ornament '{okind}' works on single notes")
            self.song._check_settings()
            main = pitches[0]
            main_sp = spell

            def neighbor_up(acc_str: str):
                if spell:
                    lt, _al, oc = spell[0]
                    idx = LETTERS.index(lt) + 1
                    nl, no = LETTERS[idx % 7], oc + idx // 7
                    up_p = (12 * (no + 1) + _pc(nl, acc_str, self.key)
                            if acc_str else self._diatonic_upper(main))
                    return up_p, [(nl, up_p - 12 * (no + 1) - STEP[nl], no)]
                return self._diatonic_upper(main), None

            def neighbor_dn(acc_str: str):
                if spell:
                    lt, _al, oc = spell[0]
                    idx = oc * 7 + LETTERS.index(lt) - 1
                    nl, no = LETTERS[idx % 7], idx // 7
                    dn_p = (12 * (no + 1) + _pc(nl, acc_str, self.key)
                            if acc_str else self._diatonic_lower(main))
                    return dn_p, [(nl, dn_p - 12 * (no + 1) - STEP[nl], no)]
                return self._diatonic_lower(main), None

            if okind == "trill":
                unit = self.song.trill_rate
                k = int(beats / unit + 1e-9)
                if k < 3:
                    raise CompositionError(
                        f"trill '%' on a {beats}-beat note at "
                        f"trill_rate={unit}: too short to alternate — "
                        f"lengthen the note or lower Song(trill_rate=)")
                if k % 2 == 0:
                    k -= 1          # alternation ends upper → main, no stutter
                upper, up_sp = neighbor_up(tacc)
                if upper <= main:
                    raise CompositionError(
                        f"voice '{self.name}': trill neighbor MIDI {upper} "
                        f"must sit above principal MIDI {main}")
                if upper > self.song.pitch_hi:
                    raise CompositionError(
                        f"voice '{self.name}': trill on MIDI {main} "
                        f"alternates with MIDI {upper}, outside the "
                        f"instrument range {self.song.pitch_lo}-"
                        f"{self.song.pitch_hi}")
                for i in range(k - 1):
                    self.notes.append(Note(
                        [main if i % 2 == 0 else upper], unit,
                        max(20, vel - 6), gate=0.9, trill=True, hold=hold,
                        spell=main_sp if i % 2 == 0 else up_sp,
                        cents=cents if i % 2 == 0 else None))
                rem = beats - (k - 1) * unit
                self.notes.append(Note([main], rem, vel, gate,
                                       tie="~" in marks, trill=True,
                                       hold=hold, marks=marks, spell=main_sp,
                                       cents=cents))
                return

            if okind in ("prall", "mordent"):
                flick = min(self.song.trill_rate * 0.5, beats / 4.0)
                if flick * TPB < _MIN_TICKS:
                    raise CompositionError(
                        f"ornament '%{'m' if okind == 'prall' else 'w'}' on "
                        f"a {beats}-beat note: too short to articulate")
                if okind == "prall":
                    aux, aux_sp = neighbor_up(tacc)
                    if aux <= main or aux > self.song.pitch_hi:
                        raise CompositionError(
                            f"voice '{self.name}': upper mordent neighbor "
                            f"MIDI {aux} invalid or out of range")
                else:
                    aux, aux_sp = neighbor_dn(tacc)
                    if aux >= main or aux < self.song.pitch_lo:
                        raise CompositionError(
                            f"voice '{self.name}': lower mordent neighbor "
                            f"MIDI {aux} invalid or out of range")
                # Propagate slur start index if opened on this ornament:
                # self.slurs already points to len(self.notes) (first flick),
                # which _collapse_voice_events and to_lilypond read at index i.
                self.notes.append(Note([main], flick, vel, gate=0.95,
                                       trill=True, hold=hold, spell=main_sp,
                                       cents=cents))
                self.notes.append(Note([aux], flick, max(20, vel - 5),
                                       gate=0.95, trill=True, hold=hold,
                                       spell=aux_sp))
                self.notes.append(Note([main], beats - 2 * flick, vel, gate,
                                       tie="~" in marks, trill=True,
                                       hold=hold, marks=marks, spell=main_sp,
                                       cents=cents))
                return

            # okind == "turn": upper -> main -> lower -> main
            flick = min(self.song.trill_rate, beats / 4.0)
            if flick * TPB < _MIN_TICKS:
                raise CompositionError(
                    f"turn '%t' on a {beats}-beat note: too short to "
                    f"articulate")
            upper, up_sp = neighbor_up(tacc)
            lower, dn_sp = neighbor_dn("")
            if not (self.song.pitch_lo <= lower < main < upper
                    <= self.song.pitch_hi):
                raise CompositionError(
                    f"voice '{self.name}': turn '%t' on MIDI {main} "
                    f"({lower}..{upper}) leaves range "
                    f"{self.song.pitch_lo}-{self.song.pitch_hi}")
            self.notes.append(Note([upper], flick, max(20, vel - 4),
                                   gate=0.95, trill=True, hold=hold,
                                   spell=up_sp))
            self.notes.append(Note([main], flick, max(20, vel - 2),
                                   gate=0.95, trill=True, hold=hold,
                                   spell=main_sp, cents=cents))
            self.notes.append(Note([lower], flick, max(20, vel - 5),
                                   gate=0.95, trill=True, hold=hold,
                                   spell=dn_sp))
            self.notes.append(Note([main], beats - 3 * flick, vel, gate,
                                   tie="~" in marks, trill=True, hold=hold,
                                   marks=marks, spell=main_sp, cents=cents))
            return
        self.notes.append(Note(pitches, beats, min(127, vel), gate,
                               tie="~" in marks, roll="&" in marks,
                               hold=hold, marks=marks, spell=spell,
                               cents=cents))

    # ── percussion (channel 10) ──────────────────────────
    def _drum(self, raw: str) -> float:
        """Parse one token of a drum voice: a rest, a drum name, or a
        stack. A duration letter and marks attach to the name; sticky
        durations carry as in melodic notation."""
        m = re.match(r"^r(" + DUR_RX + r")?$", raw)
        if m:
            beats = self._beats(m.group(1))
            self.notes.append(Note([], beats, 0))
            return beats
        if raw.startswith("["):
            cm = re.match(r"^\[([^\]]+)\](" + DUR_RX + r")?([" + MARKS
                          + r"]*)$", raw)
            if not cm:
                raise CompositionError(
                    f"voice '{self.name}': bad drum stack '{raw}'")
            pitches = [self._drum_pitch(nm) for nm in cm.group(1).split()]
            beats = self._beats(cm.group(2))
            self._push_drum(pitches, beats, cm.group(3) or "")
            return beats
        for nm in _DRUM_NAMES:
            if raw.startswith(nm):
                rest = re.match(r"^(" + DUR_RX + r")?([" + MARKS + r"]*)$",
                                raw[len(nm):])
                if rest:
                    beats = self._beats(rest.group(1))
                    self._push_drum([DRUMS[nm]], beats, rest.group(2) or "")
                    return beats
        raise CompositionError(
            f"voice '{self.name}': unknown drum token '{raw}' — names are "
            f"{' '.join(sorted(set(DRUMS)))}, attached to a duration, e.g. "
            f"'bde hh sn hh' or '[bd hh]q'")

    def _drum_pitch(self, name: str) -> int:
        if name not in DRUMS:
            raise CompositionError(
                f"voice '{self.name}': unknown drum '{name}' in a stack — "
                f"names are {' '.join(sorted(set(DRUMS)))}")
        return DRUMS[name]

    def _push_drum(self, pitches, beats, marks) -> None:
        vel = self._vel + (14 if ">" in marks else 0)
        self.notes.append(Note(pitches, beats, min(127, max(1, vel)),
                               gate=0.5, marks=marks))

    # ── harmony ──────────────────────────────────────────
    def harmony(self, symbols: str, style: str = "block", slots: str = "bar",
                octave: int = 3, voicing: str = "plain",
                avoid: "Voice | None" = None, pattern: str | None = None,
                unit: float = 0.5) -> "Voice":
        """Render chord symbols as an accompaniment figure, one symbol
        per `slots`: "bar", "half", or a number of beats. `octave`
        places the chord roots and is independent of the octave the
        voice uses for melodic input. The fifth, broken, and stride
        styles pair the bass with the chord's own fifth (diminished or
        augmented as the chord is), or with its root under a slash
        bass. `pattern`, in place of a style,
        figures each chord by indices into its tone ladder (the chord's
        tones stacked up by octaves, a slash bass at index 0): "0 2 4 5
        4 2" steps through the ladder `unit` beats at a time (1/3 for
        triplet eighths), repeating to fill each slot; "r" rests and
        "0+4" strikes two ladder tones together. A step may carry its
        own length after a colon, so a pattern can have a rhythm: the
        habanera is "0:e. 4:s 2+3:e 2+3:e". `avoid` names another
        Voice, written first: chord tones that would double its pitch
        classes on a shared onset are dropped, and no tone lands on a
        pitch that voice is sounding, struck or held (a single figure
        tone moves an octave away, a chord leaves it out). When the song
        defines a pickup and this voice is still empty, the pickup rest
        is inserted automatically; it gives way when the voices written
        by hand open on a downbeat, whichever is written first. Symbols
        repeat with '*': "Am*4". A call that raises leaves the voice as
        it was before the call."""
        saved = self._saved()
        try:
            return self._harmony(symbols, style, slots, octave, voicing,
                                 avoid, pattern, unit)
        except BaseException:
            self._restore(saved)
            raise

    def _harmony(self, symbols, style, slots, octave, voicing, avoid,
                 pattern, unit) -> "Voice":
        self.song._dirty()
        steps = None if pattern is None else self._parse_pattern(pattern)
        if unit <= 0:
            raise CompositionError("harmony: unit must be a positive number "
                                   "of beats")
        if self.song.pickup and not self.notes:
            written = [v for v in (self.section.voices if self.section
                                   else ())
                       if v is not self and v.notes]
            if not written or any(v._anacrusis() for v in written):
                # marked, so it can yield to voices written later
                self.notes.append(Note([], self.song.pickup, 0,
                                       marks="pickup"))
        avoid_map = None
        if avoid is not None:
            # the avoided voice: what it strikes at each onset, and each
            # of its notes as (start, end, pitches), in order
            onsets: dict[float, set[int]] = {}
            spans: list[tuple[float, float, set[int]]] = []
            t = 0.0
            for n in avoid.notes:
                if n.grace:
                    continue
                if n.pitches:
                    onsets.setdefault(round(t, 6), set()).update(n.pitches)
                    spans.append((t, t + n.beats, set(n.pitches)))
                t += n.beats
            avoid_map = (onsets, [s[0] for s in spans], spans)
        if voicing not in ("plain", "smooth", "shell", "rootless", "drop2"):
            raise CompositionError(
                "harmony: voicing is plain, smooth, shell, rootless, "
                f"or drop2 (got {voicing!r})")
        if (isinstance(slots, (int, float)) and not isinstance(slots, bool)
                and slots > 0):
            def slot_at(_t):
                return float(slots)
        elif slots in ("bar", "half"):
            anac = self.song.pickup if (
                self._pickup_first or (self.notes
                                       and self.notes[0].marks == "pickup")
            ) else 0.0

            def slot_at(t):
                """The rest of the bar (or half bar) that beat t is in,
                under the section's meters."""
                pos, number = anac, 1
                while True:
                    beats = self._bar_length(number)
                    if t < pos + beats - 1e-9:
                        break
                    pos, number = pos + beats, number + 1
                if slots == "half" and t < pos + beats / 2 - 1e-9:
                    return pos + beats / 2 - t
                return pos + beats - t
        else:
            raise CompositionError(
                f'harmony: slots is "bar", "half", or a positive number of '
                f'beats (got {slots!r})')
        prev_sym = None
        prev_voicing = None
        t0 = self.total_beats()
        for sym in _tokenize(symbols):
            if sym == "|":
                continue
            if sym == ".":
                if prev_sym is None:
                    raise CompositionError("harmony: '.' with no prior chord")
                sym = prev_sym
            prev_sym = sym
            tones, has_bass = self._chord_pitches(sym, octave)
            if voicing in ("shell", "rootless", "drop2"):
                tones = self._voice_chord(tones, has_bass, voicing)
            elif voicing == "smooth" and prev_voicing:
                tones = [tones[0]] + self._lead(prev_voicing[1:], tones[1:])
            prev_voicing = tones
            slot_beats = slot_at(t0)
            if steps is not None:
                self._pattern(tones, has_bass, steps, unit, slot_beats, t0,
                              avoid_map)
            else:
                self._figure(tones, style, slot_beats, t0, avoid_map,
                             _alt_bass(sym))
            t0 += slot_beats
        # bars() written after this counts on from the bars it filled,
        # and reads its next bar as a full bar, not a pickup
        self._started = True
        if self.section is not None:
            opened = self._pickup_first or (
                self.notes and self.notes[0].marks == "pickup")
            done, whole = self.section._walk(
                self.song.pickup if opened else 0.0, self.total_beats())
            if whole:
                self._bars_done = len(done)
        return self

    @staticmethod
    def _parse_pattern(pattern: str) -> list:
        """[(ladder indices, or None for a rest; beats, or None to take
        `unit`)] for each step: '0', '0+4', or 'r', with an optional
        ':' and a duration, as in '0:e.' or 'r:s'."""
        steps: list[tuple[list[int] | None, float | None]] = []
        for tok in pattern.split():
            body, colon, dur = tok.partition(":")
            beats = None
            if colon:
                if not re.fullmatch(DUR_RX, dur):
                    raise CompositionError(
                        f"harmony: bad pattern step {tok!r} — a length "
                        f"follows the colon, like '0:e.' or 'r:s'")
                beats = _dur_value(dur)
            if body == "r":
                steps.append((None, beats))
                continue
            try:
                idx = [int(x) for x in body.split("+")]
            except ValueError:
                idx = [-1]
            if min(idx) < 0:
                raise CompositionError(
                    f"harmony: bad pattern step {tok!r} — write ladder "
                    f"indices like '0 2 4 2', stacks like '0+4', or 'r', "
                    f"each with an optional length like '0:e.'")
            steps.append((idx, beats))
        if not steps:
            raise CompositionError("harmony: the pattern is empty")
        return steps

    def _pattern(self, tones, has_bass, steps, unit, beats, t0, avoid_map):
        """Figure one chord by a parsed pattern over its tone ladder,
        cycling the steps until the slot is exactly full."""
        bass = [tones[0]] if has_bass else []
        core = tones[1:] if has_bass else list(tones)
        ladder = bass + sorted(p + 12 * k for k in range(5) for p in core)
        if all(d is None for _s, d in steps):
            count = beats / unit
            if int(round(count)) < 1 or abs(count - round(count)) > 1e-6:
                raise CompositionError(
                    f"harmony: a pattern unit of {unit:g} beats does not "
                    f"divide a {beats:g}-beat slot")
        t, i = 0.0, 0
        while t < beats - 1e-6:
            step, d = steps[i % len(steps)]
            d = d or unit
            if t + d > beats + 1e-6:
                cycle = sum(x or unit for _s, x in steps)
                raise CompositionError(
                    f"harmony: the pattern's steps overrun a {beats:g}-beat "
                    f"slot ({t:g} beats in, the next step is {d:g}); one "
                    f"cycle of the pattern is {cycle:g} beats")
            if step is None:
                self.notes.append(Note([], d, 0))
            else:
                if max(step) >= len(ladder):
                    raise CompositionError(
                        f"harmony: pattern index {max(step)} is past the "
                        f"chord's {len(ladder)}-tone ladder")
                vel = self._vel if i == 0 else max(20, self._vel - 6)
                self._emit([ladder[j] for j in step], d, vel, t, t0,
                           avoid_map)
            t += d
            i += 1

    def _emit(self, pitches, beats, vel, offset, t0, avoid_map, gate=0.92):
        """Append one accompaniment note at t0+offset, yielding to the
        avoided voice: a chord drops the tones that double the pitch
        classes it strikes at that onset; and no tone lands on a pitch
        the avoided voice sounds, struck or held, while the tone lasts:
        a single tone moves an octave away, a chord leaves it out."""
        if avoid_map:
            onsets, starts, spans = avoid_map
            at = t0 + offset
            struck = onsets.get(round(at, 6), ())
            taken = set()                 # its pitches sounding meanwhile
            k = max(0, bisect.bisect_right(starts, at + 1e-9) - 1)
            while k < len(spans) and spans[k][0] < at + beats - 1e-6:
                if spans[k][1] - at > 1e-6:
                    taken |= spans[k][2]
                k += 1
            if len(pitches) > 1:
                clear = [p for p in pitches if p not in taken]
                if not clear:             # every tone taken: move the chord
                    for step in (-12, 12):
                        moved = [p + step for p in pitches]
                        if not taken & set(moved) and all(
                                self.song.pitch_lo <= q <= self.song.pitch_hi
                                for q in moved):
                            clear = moved
                            break
                classes = {p % 12 for p in struck}
                kept = [p for p in (clear or pitches)
                        if p % 12 not in classes]
                pitches = kept or clear or pitches
            elif pitches[0] in taken:
                p = pitches[0]
                for step in (-12, 12, -24, 24):
                    moved = p + step
                    if (self.song.pitch_lo <= moved <= self.song.pitch_hi
                            and moved not in taken):
                        pitches = [moved]
                        break
        for p in pitches:
            if not self.song.pitch_lo <= p <= self.song.pitch_hi:
                raise CompositionError(
                    f"voice '{self.name}': harmony figure reaches MIDI "
                    f"{p}, outside the instrument range "
                    f"{self.song.pitch_lo}-{self.song.pitch_hi} — "
                    f"adjust harmony(octave=)")
        self.notes.append(Note(pitches, beats, vel, gate))

    def _lead(self, prev_upper, upper):
        if not prev_upper or not upper:
            return upper
        center = sum(prev_upper) / len(prev_upper)
        out = []
        for t in upper:
            best = min((t + 12 * k for k in (-1, 0, 1)),
                       key=lambda x: abs(x - center))
            out.append(max(self.song.pitch_lo,
                           min(self.song.pitch_hi, best)))
        return sorted(out)

    def _chord_pitches(self, sym: str, octave: int) -> tuple[list[int], bool]:
        return _chord_tones(sym, octave, "harmony")

    @staticmethod
    def _voice_chord(tones, has_bass, mode):
        """Re-voice a chord's tones. 'shell' keeps root, third, and
        seventh (or fifth if there is no seventh); 'rootless' drops the
        root for the accompaniment while a slash bass, if present, is
        kept; 'drop2' lowers the second voice from the top by an octave.
        A slash bass is never disturbed."""
        bass = [tones[0]] if has_bass else []
        core = tones[1:] if has_bass else list(tones)
        if not core:
            return tones
        root = core[0]
        if mode == "shell":
            third = next((t for t in core if (t - root) % 12 in (3, 4)), None)
            seventh = next((t for t in core if (t - root) % 12 in (10, 11)),
                           None)
            fifth = next((t for t in core if (t - root) % 12 in (6, 7, 8)),
                         None)
            sel = [root] + [x for x in (third, seventh or fifth)
                            if x is not None]
            core = sorted(set(sel))
        elif mode == "rootless":
            if len(core) >= 3:
                core = core[1:]                      # drop the root
        elif mode == "drop2":
            core = sorted(core)
            if len(core) >= 2:
                core[-2] -= 12
                core = sorted(core)
        return bass + core

    def _figure(self, tones, style, beats, t0=0.0, avoid_map=None,
                alt_pc=None):
        """Figure one chord in a style. `alt_pc` is the pitch class the
        bass alternates with (see _alt_bass); the styles that add a
        second bass tone take the nearest one above the lowest tone, so
        every tone a style adds belongs to the chord."""
        v = self._vel
        root, top = tones[0], tones[1:]
        alt = (root + 7 if alt_pc is None
               else root + ((alt_pc - root) % 12 or 12))
        if style == "block":
            self._emit(tones, beats, v, 0.0, t0, avoid_map)
        elif style == "root":
            self._emit([root], beats, v, 0.0, t0, avoid_map)
        elif style == "fifth":
            self._emit([root, alt], beats, v, 0.0, t0, avoid_map)
        elif style == "waltz":
            off = min(1.0, beats)
            self._emit([root], off, v, 0.0, t0, avoid_map)
            chord = top or [root + 12]
            while beats - off > 1e-6:
                d = min(1.0, beats - off)
                self._emit(chord, d, max(20, v - 8), off, t0, avoid_map)
                off += d
        elif style in ("alberti", "arp"):
            if style == "alberti":
                third = tones[1] if len(tones) > 1 else root
                fifth = tones[2] if len(tones) > 2 else tones[-1]
                seq = [root, fifth, third, fifth]
            else:
                seq = tones + [root + 12]
            n = int(beats * 2 + 1e-9)
            for i in range(n):
                self._emit([seq[i % len(seq)]], 0.5, max(20, v - 6),
                           i * 0.5, t0, avoid_map)
            if beats - n * 0.5 > 1e-6:      # a slot of no whole eighths
                self.notes.append(Note([], beats - n * 0.5, 0))
        elif style == "stride":
            chord = [t + 12 for t in top] or [root + 12]
            use_fifth = False
            b = 0.0
            while b < beats - 1e-6:
                bass = (alt if use_fifth else root) - 12
                use_fifth = not use_fifth
                d = min(1.0, beats - b)
                self._emit([bass], d, v + 4, b, t0, avoid_map)
                b += d
                if b < beats - 1e-6:
                    d = min(1.0, beats - b)
                    self._emit(chord, d, max(20, v - 10), b, t0, avoid_map,
                               gate=0.5)
                    b += d
        elif style == "broken":
            self._emit([root], min(1.0, beats), v, 0.0, t0, avoid_map)
            if beats > 1 + 1e-6:
                self._emit([alt], min(1.0, beats - 1.0),
                           max(20, v - 6), 1.0, t0, avoid_map)
            rest = beats - 2
            if rest > 1e-6:
                self._emit([t + 12 for t in top] or [root + 12], rest,
                           max(20, v - 6), 2.0, t0, avoid_map)
        else:
            raise CompositionError(
                f"harmony: unknown style '{style}' (block root fifth waltz "
                f"alberti arp broken stride)")

    def total_beats(self):
        return sum(n.beats for n in self.notes)

    def _anacrusis(self) -> float:
        """Beats of pickup before this voice's first downbeat (0.0 when
        it opens on one), judged from its length."""
        if self.section is not None:
            return self.section._anacrusis_of(self.total_beats())
        return _pickup_of(self.total_beats(), self.song.pickup, self.bpb)

    def _line(self) -> list:
        """(onset, top pitch, beats) for each struck note or chord, tied
        notes joined; grace notes and rests leave no event."""
        out: list[tuple[float, int, float]] = []
        t, tied = 0.0, False
        for n in self.notes:
            if n.grace:
                continue
            if n.pitches:
                top = max(n.pitches)
                last = out[-1] if out else None
                if (tied and last and last[1] == top
                        and abs(last[0] + last[2] - t) < 1e-6):
                    out[-1] = (last[0], top, last[2] + n.beats)
                else:
                    out.append((round(t, 6), top, n.beats))
                tied = n.tie
            else:
                tied = False
            t += n.beats
        return out

    def pitch_metrics(self) -> dict:
        """Pitch-content statistics from the parsed notes: a 12-bin
        pitch-class histogram, the out-of-key rate against the voice's
        key signature, the melodic interval distribution (signed
        semitones between the tops of consecutive sounding notes), mean
        bar-to-bar pitch-class self-similarity, and the grace-note
        count. Lets an agent assert on the content it wrote, graces
        included: a grace carries no duration and so vanishes without a
        trace if dropped, which this count makes visible."""
        if self.drums:
            return {"grace": sum(1 for n in self.notes if n.grace),
                    "drum": True}
        sounding = [n for n in self.notes if n.pitches and not n.grace]
        pcs = [0] * 12
        for n in sounding:
            for p in n.pitches:
                pcs[p % 12] += 1
        total_p = sum(pcs)
        scale = {p % 12 for p in scale_pitches(self.key)}
        out = sum(c for pc, c in enumerate(pcs) if pc not in scale)
        tops = [max(n.pitches) for n in sounding]
        intervals: dict[int, int] = {}
        for a, b in zip(tops, tops[1:]):
            intervals[b - a] = intervals.get(b - a, 0) + 1
        bar_of = (self.section._bar_index(self.total_beats())
                  if self.section is not None else None)
        anac = self._anacrusis()       # a pickup is bar 0, its own bar
        bar_pcs: dict[int, set[int]] = {}
        t = 0.0
        for n in self.notes:
            if n.grace:
                continue
            if n.pitches:
                bar = (bar_of(t) if bar_of else
                       int((t - anac + 1e-9) // self.bpb) + (1 if anac else 0))
                bar_pcs.setdefault(bar, set()).update(
                    p % 12 for p in n.pitches)
            t += n.beats
        bars = ([bar_pcs.get(i, set()) for i in range(max(bar_pcs) + 1)]
                if bar_pcs else [])
        sims = [len(a & b) / len(a | b) for a, b in zip(bars, bars[1:]) if a | b]
        return {
            "grace": sum(1 for n in self.notes if n.grace),
            "pitch_classes": pcs,
            "out_of_key_rate": round(out / total_p, 3) if total_p else 0.0,
            "intervals": {str(k): v for k, v in sorted(intervals.items())},
            "self_similarity": round(sum(sims) / len(sims), 3) if sims else 0.0,
        }


def _base_role(role: str) -> str:
    """Strip inline '//' subvoice suffix ('rh__2' -> 'rh')."""
    return role.split("__", 1)[0]


class Section:
    def __init__(self, name: str, song: "Song", key: str | None = None,
                 time: str | None = None):
        self.name = name
        self.song = song
        self.key = key
        self.bpb = _meter_beats(time) if time else song.beats_per_bar
        self.time_sig = time or song.time_sig
        self.meters: dict[int, str] = {}
        self.keys: dict[int, str] = {}
        self.voices: list[Voice] = []
        self.pedal_mode: str | float | None = None
        self.pedal_depth: int = 127
        self.soft_pedal = False
        self.rubato_depth = 0.0
        self.rubato_phrase: float = 2
        self.rubato_shape = "arch"
        self.swing_amount: float | None = None
        self.swing_unit: str | None = None
        self.repeat_times: int = 1
        self.repeat_endings: tuple[str, ...] = ()

    def repeat(self, times: int = 2,
               endings: list[str] | tuple[str, ...] | None = None) -> "Section":
        """Mark this section as a repeated strain (`\\repeat volta N` in
        LilyPond, `<repeat>` barlines in MusicXML, and expanded N times
        during MIDI/WAV playback). Optional `endings` names N volta-ending
        sections (`['A_1', 'A_2']`), engraved under 1st/2nd-ending brackets
        and alternated (`A -> A_1 -> A -> A_2`) in playback."""
        if isinstance(times, bool) or not isinstance(times, int) or times < 2:
            raise CompositionError(
                f"repeat: times is an integer >= 2 (got {times!r})")
        end_tup: tuple[str, ...] = ()
        if endings is not None:
            if not isinstance(endings, (list, tuple)) or len(endings) != times:
                raise CompositionError(
                    f"repeat: endings must list {times} section names "
                    f"(one per pass)")
            for en in endings:
                if not isinstance(en, str) or not en.strip():
                    raise CompositionError(
                        "repeat: each ending must be a section name")
            end_tup = tuple(endings)
        self.repeat_times = times
        self.repeat_endings = end_tup
        self.song._dirty()
        return self

    def _claim(self, name: str) -> str:
        """The full name of a new voice, refusing one the section has: a
        second voice of the same name would sound beside the first, not
        continue it."""
        full = f"{self.name}.{name}"
        if any(v.name == full for v in self.voices):
            raise CompositionError(
                f"section '{self.name}' already has a voice '{name}' — to "
                f"continue it, keep the Voice that voice() returned and "
                f"call bars() on it again; a second line needs its own name")
        return full

    def voice(self, name: str, vel: int = 50, octave: int = 4,
              program: int = 0, channel: int = 0,
              absolute: bool = False, transpose: int = 0) -> Voice:
        """A new voice of the section: one line of music, a hand or an
        instrument, named for its role (the MIDI track and the engraved
        staff carry the name). Notes are written in concert pitch;
        `transpose` sets the instrument's semitone transposition relative
        to written C (e.g. -2 for Bb clarinet, -7 for F horn, +12 for
        piccolo) so LilyPond and MusicXML engrave transposed parts."""
        v = Voice(self._claim(name), self.song, vel, octave,
                  key=self.key, program=program, channel=channel,
                  bpb=self.bpb, absolute=absolute, transpose=transpose)
        v.section = self
        self.voices.append(v)
        self.song._dirty()
        return v

    def drums(self, name: str = "kit", vel: int = 70) -> Voice:
        """A General MIDI percussion voice on channel 10 (the drum
        channel). Write it with drum names in place of pitches: bd sn hh
        ho lt mt ht cr rd cb and more (see DRUMS), each carrying a
        duration and sticky like any note, e.g.
        bars("bde hh sn hh | bd hh sn hh |"). Stacks play a kick and
        hat together, [bd hh]q, and '>' accents a hit."""
        v = Voice(self._claim(name), self.song, vel,
                  channel=9, bpb=self.bpb, drums=True)
        v.section = self
        self.voices.append(v)
        self.song._dirty()
        return v

    def pedal(self, mode: str | float | None = "bar",
              depth: int = 127) -> "Section":
        """Sustain pedal, re-applied every bar ("bar"), half bar
        ("half"), or every N beats when given a number; None takes it
        off again. `depth` (1-127, 64 for half-pedal) sets CC64 value."""
        if mode is not None and mode != "bar" and mode != "half":
            if not (_real(mode) and float(mode) > 0):
                raise CompositionError(
                    f'pedal: mode is "bar", "half", or a positive number of '
                    f'beats (got {mode!r})')
        if (isinstance(depth, bool) or not isinstance(depth, int)
                or not 1 <= depth <= 127):
            raise CompositionError(
                f"pedal: depth is an integer 1-127 (got {depth!r})")
        self.pedal_mode = mode
        self.pedal_depth = depth
        self.song._dirty()
        return self

    def soft(self, on: bool = True) -> "Section":
        """Una corda: hold the soft pedal (CC67) through the section."""
        self.soft_pedal = on
        self.song._dirty()
        return self

    def swing(self, amount: float = 0.62,
              unit: str = "eighth") -> "Section":
        """Swing this section by its own amount (0.5 is straight), in
        place of the song's: a straight verse into a swung chorus."""
        if unit not in ("eighth", "sixteenth"):
            raise CompositionError('swing: unit is "eighth" or "sixteenth"')
        if not (_real(amount) and 0 < amount < 1):
            raise CompositionError("swing: amount is between 0 and 1 "
                                   "(0.5 is straight)")
        self.swing_amount, self.swing_unit = amount, unit
        self.song._dirty()
        return self

    def rubato(self, depth: float = 0.05, phrase: int = 2,
               shape: str = "arch") -> "Section":
        """Tempo inflection per phrase: "arch" presses forward through
        the phrase and relaxes its end; "cradle" broadens mid-phrase."""
        if shape not in ("arch", "cradle"):
            raise CompositionError('rubato: shape is "arch" or "cradle"')
        if not (_real(depth) and 0 <= depth < 0.5):
            raise CompositionError(
                f"rubato: depth is the share of the tempo given and taken, "
                f"from 0 up to 0.5 (got {depth!r})")
        if not (_real(phrase) and phrase > 0):
            raise CompositionError(
                f"rubato: phrase is a length in bars, a positive number "
                f"(got {phrase!r})")
        self.rubato_depth = depth
        self.rubato_phrase = phrase
        self.rubato_shape = shape
        self.song._dirty()
        return self

    def time_change(self, bar: int, time: str) -> "Section":
        """Change the meter from `bar` on, bar 1 being the first full
        bar: time_change(5, "3/4"). A voice may write the same change
        inline as M:3/4 at the start of that bar. Bar checks, bar
        numbers, pedaling by the bar, harmony(slots="bar"), and the
        engraving all follow the meters; harmony() sees the changes
        declared before it runs."""
        _meter_beats(time)
        if int(bar) != bar or bar < 1:
            raise CompositionError(
                f"time_change: bar is a bar number from 1 (got {bar!r})")
        self.meters[int(bar)] = time
        self.song._dirty()
        return self

    def _meter_at(self, bar: int) -> tuple[float, str]:
        """(beats per bar, time signature) in force at bar `bar`."""
        time = self.time_sig
        for b in sorted(self.meters):
            if b > bar:
                break
            time = self.meters[b]
        return _meter_beats(time), time

    def key_change(self, bar: int, key: str) -> "Section":
        """Change the key signature from `bar` on, bar 1 being the first
        full bar: key_change(5, "A"). A voice may write the same change
        inline as K:A at the start of that bar."""
        _resolve_key(key)
        if isinstance(bar, bool) or int(bar) != bar or bar < 1:
            raise CompositionError(
                f"key_change: bar is a bar number from 1 (got {bar!r})")
        self.keys[int(bar)] = key
        self.song._dirty()
        return self

    def _key_at(self, bar: int) -> str:
        """The key name in force at bar `bar`."""
        key = self.key or self.song.key
        for b in sorted(self.keys):
            if b > bar:
                break
            key = self.keys[b]
        return key

    def _walk(self, start: float, length: float) -> tuple[list, bool]:
        """The full bars from `start` up to `length` beats as (start,
        beats, number, time), and whether the last ends exactly at
        `length`."""
        bars, pos, number = [], start, 1
        while pos < length - 1e-9:
            beats, time = self._meter_at(number)
            bars.append((pos, beats, number, time))
            pos += beats
            number += 1
        return bars, abs(pos - length) < 1e-6

    def _anacrusis_of(self, length: float) -> float:
        """The pickup a passage of `length` beats opens with: the song's
        pickup when the passage is that pickup plus whole bars, else 0."""
        pickup = self.song.pickup
        if not pickup or self._walk(0.0, length)[1]:
            return 0.0
        return pickup if self._walk(pickup, length)[1] else 0.0

    def _anacrusis(self) -> float:
        """Beats of pickup before the section's first downbeat (0.0 when
        it opens on one), judged from the section's length."""
        sec_len = max((v.total_beats() for v in self.voices), default=0.0)
        return self._anacrusis_of(sec_len)

    def bar_grid(self, length: float | None = None) -> list[tuple]:
        """The section's bars as (start beat, beats, bar number, time):
        a pickup as bar 0 when the section opens with one, then the full
        bars in the meters in force."""
        if length is None:
            length = max((v.total_beats() for v in self.voices), default=0.0)
        anac = self._anacrusis_of(length)
        bars = self._walk(anac, length)[0]
        return ([(0.0, anac, 0, self.time_sig)] if anac else []) + bars

    def _bar_index(self, length: float):
        """A function mapping a beat to its bar number (0 for a pickup)."""
        grid = self.bar_grid(length)

        def bar_of(t):
            number = 1
            for start, _beats, n, _time in grid:
                if t < start - 1e-9:
                    break
                number = n
            return number
        return bar_of

    def _bar_position(self, length: float):
        """A function mapping a beat to its fractional bar number, 1.0
        at the first downbeat: bar 3 beat 2 of a 4/4 bar is 3.25. A
        pickup counts back from 1.0, and beats past the end continue in
        the last meter."""
        grid = [g for g in self.bar_grid(length) if g[2] >= 1]
        anac = self._anacrusis_of(length)

        def position(t):
            if not grid:
                return 1.0 + (t - anac) / self.bpb
            if t < grid[0][0]:
                return 1.0 + (t - grid[0][0]) / grid[0][1]
            for start, beats, number, _time in reversed(grid):
                if t >= start - 1e-9:
                    return number + (t - start) / beats
            return 1.0
        return position

    def _bar_beat(self, length: float):
        """The inverse of _bar_position(): a function mapping a
        fractional bar number to its beat in the section."""
        grid = [g for g in self.bar_grid(length) if g[2] >= 1]
        anac = self._anacrusis_of(length)

        def beat(b):
            if not grid:
                return anac + (b - 1.0) * self.bpb
            if b < 1.0:
                return grid[0][0] + (b - 1.0) * grid[0][1]
            for start, beats, number, _time in reversed(grid):
                if b >= number - 1e-9:
                    return start + (b - number) * beats
            return grid[0][0]
        return beat

    def bar_count(self, length: float | None = None) -> float:
        """Bars in the section, a pickup counting as its fraction of the
        first full bar."""
        grid = self.bar_grid(length)
        full = [g for g in grid if g[2] >= 1]
        pickup = grid[0][1] if grid and grid[0][2] == 0 else 0.0
        first = full[0][1] if full else self.bpb
        return len(full) + pickup / first

    def locate(self, t: float) -> str:
        """Render a section-relative beat offset as 'bar B beat N',
        accounting for a pickup and for meter changes."""
        return self._locator()(t)

    def _locator(self, length: float | None = None):
        """locate() for many beats of one section: a function of a beat,
        the section's bars worked out once."""
        grid = self.bar_grid(length)
        starts = [g[0] for g in grid]

        def where(t):
            if not grid:
                return f"bar 1 beat {t + 1:g}"
            k = max(0, bisect.bisect_right(starts, t + 1e-9) - 1)
            start, _beats, number, _time = grid[k]
            if number == 0:
                return f"pickup beat {t + 1:g}"
            return f"bar {number} beat {round(t - start, 6) + 1:g}"
        return where

    def variant(self, name: str, vel_scale: float = 1.0) -> "Section":
        """Return a copy of this section with velocities scaled. The copy
        keeps the key, time signature, pedal, soft pedal, and rubato, and
        each voice keeps its channel, program, drum and onset modes, and
        notation state, so bars() may continue it."""
        clone = self.song.section(name, key=self.key, time=self.time_sig)
        clone.bpb = self.bpb
        clone.meters = dict(self.meters)
        clone.keys = dict(self.keys)
        clone.pedal_mode = self.pedal_mode
        clone.pedal_depth = self.pedal_depth
        clone.soft_pedal = self.soft_pedal
        clone.rubato_depth = self.rubato_depth
        clone.rubato_phrase = self.rubato_phrase
        clone.rubato_shape = self.rubato_shape
        clone.swing_amount = self.swing_amount
        clone.swing_unit = self.swing_unit
        clone.repeat_times = self.repeat_times
        clone.repeat_endings = self.repeat_endings

        def scaled(vel):
            return max(15, min(127, int(vel * vel_scale)))
        for v in self.voices:
            nv = Voice(f"{name}.{v.name.split('.', 1)[1]}", self.song,
                       key=v.key, program=v.program, channel=v.channel,
                       bpb=v.bpb, absolute=v.absolute, drums=v.drums,
                       transpose=v.written_transpose)
            nv.section = clone
            nv._oct, nv._dur, nv._started = v._oct, v._dur, v._started
            nv._bars_done, nv._pickup_first = v._bars_done, v._pickup_first
            nv.barlines = list(v.barlines)
            nv.init_vel = scaled(v.init_vel)
            nv._vel = scaled(v._vel)
            if v._cresc_from is not None:
                nv._cresc_from = (v._cresc_from[0], scaled(v._cresc_from[1]))
            nv.pedal_marks = list(v.pedal_marks)
            nv.dyn_marks = dict(v.dyn_marks)
            nv.hairpins = dict(v.hairpins)
            nv.slurs = dict(v.slurs)
            nv.slur_ends = set(v.slur_ends)
            nv._in_slur = v._in_slur
            nv.ottavas = list(v.ottavas)
            nv.staff_switches = list(v.staff_switches)
            nv.lyric_syllables = list(v.lyric_syllables)
            nv.controls = list(v.controls)
            for n in v.notes:
                nv.notes.append(Note(list(n.pitches), n.beats, scaled(n.vel),
                                     n.gate, n.tie, n.grace, n.roll, n.trill,
                                     n.hold, n.marks,
                                     list(n.spell) if n.spell else None,
                                     n.tup,
                                     [scaled(x) for x in n.vels]
                                     if n.vels else None,
                                     list(n.cents) if n.cents else None))
            clone.voices.append(nv)
        self.song._dirty()
        return clone

    def _reconcile_pickup(self) -> None:
        """harmony() opens an empty voice with the song's pickup rest when
        it cannot yet know how the section begins; when the voices
        written by hand turn out to open on a downbeat, that rest
        yields, so the order the voices are written in does not matter."""
        if not self.song.pickup:
            return
        auto = [v for v in self.voices
                if v.notes and v.notes[0].marks == "pickup"]
        hand = [v for v in self.voices if v.notes and v not in auto]
        if auto and hand and not any(v._anacrusis() for v in hand):
            for v in auto:
                v.notes.pop(0)
            self.song._dirty()

    def length_beats(self) -> float:
        self._reconcile_pickup()
        for v in self.voices:
            if v._cresc_from is not None:
                raise CompositionError(
                    f"voice '{v.name}': 'cresc'/'dim' never reaches a "
                    f"dynamic mark — follow it with one of !pp..!ff")
            if v._in_slur:
                raise CompositionError(
                    f"voice '{v.name}': 'slur' is never closed — end the "
                    f"phrase with 'endslur'")
            v._check_ties()
            pending = False
            prev = None
            for n in v.notes:
                if n.grace:
                    pending = True
                    continue
                if pending:
                    struck = bool(n.pitches)
                    if (struck and prev is not None and prev.tie
                            and prev.pitches
                            and set(prev.pitches) == set(n.pitches)):
                        struck = False    # a tie continuation, not a strike
                    if not struck:
                        what = ("a rest" if not n.pitches
                                else "a tied continuation")
                        raise CompositionError(
                            f"voice '{v.name}': a grace note must directly "
                            f"precede a struck note, not {what}")
                    pending = False
                prev = n
            if pending:
                raise CompositionError(
                    f"voice '{v.name}': a grace note at the end of the "
                    f"voice has no note to ornament")
        lens = [(v.name, v.total_beats()) for v in self.voices]
        vals = set(round(x, 4) for _name, x in lens)
        if len(vals) > 1:
            pretty = ", ".join(f"{k} {x / self.bpb:.2f} bars"
                               for k, x in lens)
            raise CompositionError(
                f"section '{self.name}': voices differ in length: {pretty}")
        length = next(iter(vals)) if vals else 0.0
        if self.meters:
            # a barline written before a meter change was declared must
            # still fall where the section's meters put one
            starts = {round(g[0], 4) for g in self.bar_grid(length)}
            starts.add(round(length, 4))
            for v in self.voices:
                for pos in v.barlines:
                    if round(pos, 4) not in starts:
                        raise CompositionError(
                            f"voice '{v.name}': a barline at beat {pos:g} "
                            f"falls inside a bar of the section's meters "
                            f"{self.meters} — rewrite the bars around the "
                            f"meter change")
        return length


def _grid(total: int, anac: int, step: int) -> list[int]:
    """Section-relative ticks where a periodic change falls: the start,
    then every `step` ticks from the first downbeat, `anac` ticks in."""
    marks = [0] if anac else []
    pos = anac
    while pos < total:
        marks.append(pos)
        pos += step
    return marks


# Chord templates for analysis, simplest first so a tie keeps the plainer
# reading; intervals are pitch classes above the root.
_ANALYSIS = [("", (0, 4, 7)), ("m", (0, 3, 7)), ("dim", (0, 3, 6)),
             ("aug", (0, 4, 8)), ("sus4", (0, 5, 7)), ("sus2", (0, 2, 7)),
             ("7", (0, 4, 7, 10)), ("maj7", (0, 4, 7, 11)),
             ("m7", (0, 3, 7, 10)), ("m7b5", (0, 3, 6, 10)),
             ("dim7", (0, 3, 6, 9)), ("mmaj7", (0, 3, 7, 11)),
             ("6", (0, 4, 7, 9)), ("m6", (0, 3, 7, 9)),
             ("7sus4", (0, 5, 7, 10)), ("9", (0, 2, 4, 7, 10)),
             ("m9", (0, 2, 3, 7, 10)), ("maj9", (0, 2, 4, 7, 11)),
             ("7b9", (0, 1, 4, 7, 10))]
_PC_SHARP = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
_PC_FLAT = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]


def _name_chord(weight: list[float], bass: int | None, flat: bool) -> str:
    """Name the chord best matching a 12-bin pitch-class weighting (beats
    sounded), with `bass` the lowest pitch sounding: the template that
    covers the most sound, penalized for sound it leaves out and for
    tones it asks for that are absent, favoring a root in the bass; or a
    non-tertian 'cluster' / 'quartal' label when pitch classes form a
    chromatic cluster or pure 4+/5-note fourth stack. A bass other than
    the root is written as a slash."""
    from ._harmony import detect_non_tertian
    names = _PC_FLAT if flat else _PC_SHARP
    total = sum(weight)
    present = [pc for pc in range(12) if weight[pc] > 1e-9]
    if not present:
        return "N.C."
    if len(present) == 1:
        return names[present[0]]
    non_t = detect_non_tertian(weight, bass, flat)
    if non_t is not None:
        return non_t
    unit = total / len(present)
    best: tuple[float, int, str] | None = None
    for root in range(12):
        for rank, (qual, ivs) in enumerate(_ANALYSIS):
            tones = {(root + i) % 12 for i in ivs}
            cover = sum(weight[pc] for pc in tones)
            missing = sum(1 for pc in tones if weight[pc] <= 1e-9)
            score = (cover - (total - cover) - 0.6 * unit * missing
                     - 0.01 * unit * rank)
            if bass is not None and bass % 12 == root:
                score += 0.3 * unit
            if best is None or score > best[0] + 1e-9:
                best = (score, root, qual)
    assert best is not None
    _score, root, qual = best
    name = names[root] + qual
    if bass is not None and bass % 12 != root:
        name += "/" + names[bass % 12]
    return name


_RUB = {1: "minor second", 11: "major seventh", 13: "minor ninth"}


def _merge_spans(spans) -> list:
    """Sorted (start, end) spans with overlapping ones merged."""
    merged: list[tuple[Any, Any]] = []
    for a, b in sorted(spans):
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    return merged


def _settle(strikes) -> set:
    """Make every key's notes well formed on its channel, in place. A
    note sounds at least _MIN_TICKS; it is released no later than the
    next strike of the same key, as a piano damps a string struck again
    (a later note-off would silence the new note); and strikes of one
    key at one tick merge into the louder and longer. Takes (on, off)
    event lists and returns the ids of the events to drop."""
    drop: set[int] = set()
    keys: dict[tuple[int, int], list[tuple[Any, Any]]] = {}
    for on, off in strikes:
        off[0] = max(off[0], on[0] + _MIN_TICKS)
        keys.setdefault((on[2], on[3]), []).append((on, off))
    for seq in keys.values():
        seq.sort(key=lambda s: s[0][0])
        held = None
        for on, off in seq:
            if held is not None:
                h_on, h_off = held
                if on[0] == h_on[0]:
                    h_on[4] = max(h_on[4], on[4])
                    h_off[0] = max(h_off[0], off[0])
                    drop.update((id(on), id(off)))
                    continue
                h_off[0] = min(h_off[0], on[0])
            held = (on, off)
    return drop


class Song:
    def __init__(self, tempo: float = 100, time: str = "4/4",
                 key: str = "C", pickup: float = 0.0, humanize: int = 0,
                 swing: float = 0.5, swing_unit: str = "eighth",
                 expressive: bool = True, fermata: float = 1.55,
                 trill_rate: float = 0.125,
                 pitch_range: tuple[int, int] = (PIANO_LO, PIANO_HI),
                 title: str | None = None, composer: str | None = None,
                 dynamics: dict | None = None):
        self.title = title
        self.composer = composer
        # velocity for each dynamic mark; dynamics= retunes some of them
        # to an instrument's touch
        self.levels = dict(DYN)
        for mark, vel in (dynamics or {}).items():
            if mark not in DYN or not 1 <= int(vel) <= 127:
                raise CompositionError(
                    f"dynamics: {mark!r}={vel!r} — marks are "
                    f"{' '.join(DYN)}, velocities 1-127")
            self.levels[mark] = int(vel)
        self.tempo = tempo
        self.beats_per_bar = _meter_beats(time)
        self.time_sig = time
        _resolve_key(key)          # validate early
        self.key = key
        self.pitch_lo, self.pitch_hi = pitch_range
        self.pickup = pickup
        self.humanize = humanize
        self.swing = swing
        if swing_unit not in ("eighth", "sixteenth"):
            raise CompositionError(
                'swing_unit is "eighth" or "sixteenth"')
        self.swing_unit = swing_unit
        self.expressive = expressive
        self.fermata = fermata
        self.trill_rate = trill_rate
        self.sections: dict[str, Section] = {}
        self.order: list[str] = []
        self._staff_groups: list[tuple[str, list[str], str]] = []
        self._tempo_changes: dict[tuple[str, float], float] = {}
        self._ramps: list[tuple[str, float, float, float]] = []
        self._rev = 0
        self._events_cache: dict[Any, Any] = {}
        self._check_settings()

    def _check_settings(self) -> None:
        """The song's own numbers, checked when the song is made and
        again before every render: they are plain attributes, so one may
        be assigned later."""
        if not _real(self.tempo) or not self.tempo > 0:
            raise CompositionError(
                f"tempo is beats per minute, a positive number (got "
                f"{self.tempo!r})")
        if not _real(self.fermata) or not self.fermata > 0:
            raise CompositionError(
                f"fermata is how many times longer a held moment lasts, a "
                f"positive number (got {self.fermata!r})")
        if not _real(self.trill_rate) or not self.trill_rate > 0:
            raise CompositionError(
                f"trill_rate is the beats each note of a trill takes, a "
                f"positive number (got {self.trill_rate!r})")
        if not _real(self.swing) or not 0 < self.swing < 1:
            raise CompositionError(
                f"swing is between 0 and 1, 0.5 being straight (got "
                f"{self.swing!r})")
        if self.swing_unit not in ("eighth", "sixteenth"):
            raise CompositionError('swing_unit is "eighth" or "sixteenth"')
        if not _real(self.pickup) or self.pickup < 0:
            raise CompositionError(
                f"pickup is the beats before the first barline, 0 or more "
                f"(got {self.pickup!r})")
        if (not _real(self.humanize) or self.humanize < 0
                or self.humanize % 1):
            raise CompositionError(
                f"humanize is a whole number, 0 or more (got "
                f"{self.humanize!r})")
        lo, hi = self.pitch_lo, self.pitch_hi
        if not (_real(lo) and _real(hi) and 0 <= lo <= hi <= 127):
            raise CompositionError(
                f"pitch_range is (lowest, highest) MIDI notes within 0-127 "
                f"(got {(lo, hi)!r})")

    def _dirty(self) -> None:
        """Invalidate the memoized event stream after a structural change.
        The built-in composition methods call this. Editing or appending
        Note objects by hand is also caught (the render signature reads
        note content), so calling this yourself is optional but harmless."""
        self._rev += 1
        self._events_cache.clear()

    def _render_sig(self):
        """A value signature of everything the render reads: the mutation
        counter, the song's and each section's settings, and each Note's
        content. Comparing it by value means a setting assigned or a Note
        edited in place, neither of which bumps _rev, still invalidates
        the memoized stream."""
        return (self._rev, self.tempo, self.swing, self.swing_unit,
                self.humanize, self.expressive, self.fermata, self.pickup,
                tuple(self.order), tuple(sorted(self._tempo_changes.items())),
                tuple(self._ramps), tuple(
                    (name, sec.bpb, sec.time_sig, sec.key,
                     tuple(sorted(sec.meters.items())),
                     tuple(sorted(sec.keys.items())), sec.pedal_mode,
                     sec.pedal_depth,
                     sec.soft_pedal, sec.rubato_depth, sec.rubato_phrase,
                     sec.rubato_shape, sec.swing_amount, sec.swing_unit,
                     sec.repeat_times, sec.repeat_endings,
                     tuple(
                         (v.name, v.channel, v.program, v.drums,
                          v.written_transpose,
                          tuple(v.pedal_marks), tuple(v.controls),
                          tuple((tuple(n.pitches), n.beats, n.vel, n.gate,
                                 n.tie, n.grace, n.roll, n.trill, n.hold,
                                 tuple(n.vels) if n.vels else None,
                                 tuple(n.cents) if n.cents else None)
                                for n in v.notes))
                         for v in sec.voices))
                    for name, sec in self.sections.items()))

    def section(self, name: str, key: str | None = None,
                time: str | None = None) -> Section:
        if name in self.sections:
            raise CompositionError(
                f"section '{name}' already exists — pick a new name "
                f"(a variant needs its own name too)")
        s = Section(name, self, key=key, time=time)
        self.sections[name] = s
        self._dirty()
        return s

    def arrange(self, order: str) -> "Song":
        self.order = order.split()
        for name in self.order:
            if name not in self.sections:
                raise CompositionError(f"arrange: unknown section '{name}'")
        self._dirty()
        return self

    def staff_group(self, name: str,
                    roles: list[str] | tuple[str, ...],
                    bracket: str = "bracket") -> "Song":
        """Group voice `roles` under a system bracket in LilyPond and
        MusicXML (`bracket` in 'bracket', 'brace', 'choir', 'grand',
        'square', 'none')."""
        if not isinstance(name, str) or not name.strip():
            raise CompositionError("staff_group: name must be a non-empty string")
        if (not isinstance(roles, (list, tuple)) or not roles
                or not all(isinstance(r, str) and r.strip() for r in roles)):
            raise CompositionError(
                "staff_group: roles must be a non-empty list of role names")
        if bracket not in ("bracket", "brace", "choir", "grand", "square",
                           "none"):
            raise CompositionError(
                "staff_group: bracket is 'bracket', 'brace', 'choir', "
                f"'grand', 'square', or 'none' (got {bracket!r})")
        self._staff_groups.append((name.strip(), [r.strip() for r in roles],
                                   bracket))
        self._dirty()
        return self

    def _ending_sections(self) -> set[str]:
        return {en for sec in self.sections.values()
                for en in sec.repeat_endings}

    def _engraving_order(self) -> list[str]:
        if self.order:
            return list(self.order)
        endings = self._ending_sections()
        return [n for n in self.sections if n not in endings]

    def _playback_order(self, order: list[str] | None = None) -> list[str]:
        raw = (list(order) if order is not None
               else self._engraving_order())
        expanded: list[str] = []
        for sname in raw:
            if sname not in self.sections:
                raise CompositionError(
                    f"unknown section '{sname}' — sections are "
                    f"{list(self.sections)}")
            sec = self.sections[sname]
            if sec.repeat_times > 1:
                if sec.repeat_endings:
                    for en in sec.repeat_endings:
                        if en not in self.sections:
                            raise CompositionError(
                                f"section '{sname}' repeat ending '{en}' "
                                f"does not exist in song sections")
                    for k in range(sec.repeat_times):
                        expanded.append(sname)
                        expanded.append(sec.repeat_endings[k])
                else:
                    expanded.extend([sname] * sec.repeat_times)
            else:
                expanded.append(sname)
        return expanded

    def transpose(self, semitones: int) -> "Song":
        """Shift every already-entered note by a number of semitones,
        in place, and relabel the keys, each voice's signature included,
        so later bars() input, trills, and pitch metrics follow the new
        key. Drum voices stay as they are: their notes name instruments,
        not pitches. Call it after the sections are written. Raises,
        changing nothing, if any note would leave the instrument range."""
        if not _real(semitones) or semitones % 1:
            raise CompositionError(
                f"transpose: semitones is a whole number (got {semitones!r})")
        semitones = int(semitones)
        self._dirty()
        for sec in self.sections.values():
            for v in sec.voices:
                if v.drums:
                    continue
                for n in v.notes:
                    for p in n.pitches:
                        if not self.pitch_lo <= p + semitones <= self.pitch_hi:
                            raise CompositionError(
                                f"transpose by {semitones}: MIDI {p} would "
                                f"leave the range {self.pitch_lo}-"
                                f"{self.pitch_hi}")
        mag = abs(semitones)
        steps = (_SEMI_STEPS[mag % 12] + 7 * (mag // 12)) * (
            1 if semitones >= 0 else -1)

        def respell(sp, p):
            """A written spelling moved by the interval, or None when the
            new letter would need more than a double accidental."""
            letter, _alter, octv = sp
            idx = octv * 7 + LETTERS.index(letter) + steps
            nl, no = LETTERS[idx % 7], idx // 7
            alter = p - (12 * (no + 1) + STEP[nl])
            return (nl, alter, no) if -2 <= alter <= 2 else None

        for sec in self.sections.values():
            for v in sec.voices:
                if v.drums:
                    continue
                for n in v.notes:
                    n.pitches = [p + semitones for p in n.pitches]
                    if n.spell:
                        spell = [respell(sp, p)
                                 for sp, p in zip(n.spell, n.pitches)]
                        n.spell = spell if all(spell) else None
                v.key = _transpose_key(v.key, semitones)
            if sec.key:
                sec.key = _transpose_key(sec.key, semitones)
            if sec.keys:
                sec.keys = {b: _transpose_key(k, semitones)
                            for b, k in sec.keys.items()}
        self.key = _transpose_key(self.key, semitones)
        return self

    def _plan_check(self, what: str, section: str, bpm, *bars) -> None:
        """A tempo instruction names a section that exists, bars counted
        from 1, and a positive tempo."""
        if not isinstance(section, str) or section not in self.sections:
            raise CompositionError(
                f"{what}: unknown section {section!r} — sections are "
                f"{list(self.sections)} (make the section first)")
        if not _real(bpm) or not bpm > 0:
            raise CompositionError(
                f"{what}: the tempo is beats per minute, a positive number "
                f"(got {bpm!r})")
        for bar in bars:
            if not _real(bar) or bar < 1:
                raise CompositionError(
                    f"{what}: bars count from 1, the first full bar (got "
                    f"{bar!r})")

    def tempo_change(self, section: str, bar: int, bpm: float) -> None:
        """Set the tempo of `section` to `bpm` from `bar` on, bar 1 being
        its first full bar (a pickup before it plays at bar 1's tempo).
        The change belongs to its section: the next section begins at
        the song tempo again."""
        self._plan_check("tempo_change", section, bpm, bar)
        self._tempo_changes[(section, bar)] = bpm
        self._dirty()

    def ritardando(self, section: str, bar_from: int, bar_to: int,
                   bpm_to: float) -> None:
        """Apply a linear tempo ramp across the given bars. A target
        faster than the prevailing tempo produces an accelerando."""
        self._plan_check("ritardando", section, bpm_to, bar_from, bar_to)
        if bar_to < bar_from:
            raise CompositionError(
                f"ritardando: the ramp ends at bar {bar_to}, before it "
                f"begins at bar {bar_from}")
        self._ramps.append((section, bar_from, bar_to, bpm_to))
        self._dirty()

    @classmethod
    def from_midi(cls, path: str, grid: int | None = 48,
                  section: str = "MIDI", *,
                  split_sections: bool = False,
                  split_bars: bool = False) -> "Song":
        """Read a Standard MIDI File into a Song, so its harmony,
        counterpoint, dissonance, and motifs can be examined with
        chords(), roman_numerals(), lint(), rubs(), find(), and report(),
        and it can be transposed, engraved, exported to MusicXML, or
        rendered again. By default it becomes one section, `section`;
        with `split_sections=True`, SMF `marker` events on barlines slice
        the score back into named sections. Rolled chords (`&`) are
        reassembled from staggered low-to-high strikes rather than split
        across voices; under a quantized `grid` (default 48), beats whose
        onsets form a 5-, 7-, or 9-tuplet snap cleanly to that tuplet
        division; and `split_bars=True` splits barline-crossing notes
        into tied segments."""
        try:
            mid = mido.MidiFile(path, charset="utf-8")
        except UnicodeDecodeError:
            mid = mido.MidiFile(path)
        tpb = mid.ticks_per_beat
        raw_exact = grid is None
        base_grid = tpb if grid is None else grid
        sgrid = (tpb if raw_exact
                 else math.lcm(base_grid, 5, 7, 9))

        tempos: list[tuple[int, float]] = []
        meters: list[tuple[int, str]] = []
        keys: list[tuple[int, str]] = []
        markers: list[tuple[int, str]] = []
        title: str | None = None
        composer: str | None = None
        ends: list[int] = [0]
        groups: dict[tuple[int, int], list[tuple[int, int, int, int]]] = {}
        programs: dict[int, int] = {}
        names: dict[int, str] = {}
        pedal: dict[tuple[int, int], list[tuple[int, str]]] = {}
        ctrls: dict[tuple[int, int], list[tuple[int, str, int, int]]] = {}

        for ti, track in enumerate(mid.tracks):
            tick = 0
            on: dict[tuple[int, int], tuple[int, int]] = {}

            def close(ch: int, note: int, end: int) -> None:
                s0, v0 = on.pop((ch, note))
                groups.setdefault((ti, ch), []).append((s0, end, note, v0))

            for msg in track:
                tick += msg.time
                if msg.type == "set_tempo":
                    tempos.append((tick, mido.tempo2bpm(msg.tempo)))
                elif msg.type == "time_signature":
                    meters.append((tick, f"{msg.numerator}/{msg.denominator}"))
                elif msg.type == "key_signature":
                    keys.append((tick, msg.key))
                elif msg.type == "marker" and msg.text.strip():
                    markers.append((tick, msg.text.strip()))
                elif msg.type == "text" and msg.text.startswith("composer: "):
                    composer = composer or msg.text[10:].strip()
                elif msg.type == "track_name" and msg.name.strip():
                    names.setdefault(ti, msg.name.strip())
                    if ti == 0:
                        title = title or msg.name.strip()
                elif msg.type == "program_change":
                    programs.setdefault(msg.channel, msg.program)
                elif msg.type == "control_change":
                    if msg.control == 64:
                        pkind = ("ped" if msg.value >= 96
                                 else "halfped" if msg.value >= 32
                                 else "lift")
                        pedal.setdefault((ti, msg.channel), []).append(
                            (tick, pkind))
                    elif msg.control not in (67, 123):
                        ctrls.setdefault((ti, msg.channel), []).append(
                            (tick, "cc", msg.control, msg.value))
                elif msg.type == "pitchwheel":
                    ctrls.setdefault((ti, msg.channel), []).append(
                        (tick, "bend", msg.pitch, 0))
                elif msg.type == "aftertouch":
                    ctrls.setdefault((ti, msg.channel), []).append(
                        (tick, "touch", msg.value, 0))
                elif msg.type == "note_on" and msg.velocity:
                    if (msg.channel, msg.note) in on:
                        close(msg.channel, msg.note, tick)
                    on[(msg.channel, msg.note)] = (tick, msg.velocity)
                elif (msg.type in ("note_on", "note_off")
                      and (msg.channel, msg.note) in on):
                    close(msg.channel, msg.note, tick)
            for ch, note in list(on):
                close(ch, note, tick)
            ends.append(tick)

        def base_cell(tick: int) -> int:
            if raw_exact:
                return tick
            step = sgrid // base_grid
            return round(tick * base_grid / tpb) * step

        def coalesce_rolls(
            raw_notes: list[tuple[int, int, int, int]], is_drum: bool
        ) -> list[tuple[int, int, list[int], dict[int, int], bool]]:
            """Merge rapid low-to-high staggered strikes sharing a release
            into single rolled chords `(s0, s1, pitches, vel_map, is_roll)`."""
            ordered = sorted(raw_notes, key=lambda x: (x[0], x[2]))
            if is_drum or len(ordered) < 2:
                return [(s0, s1, [p], {p: v}, False)
                        for s0, s1, p, v in ordered]
            max_step = max(2, round(0.08 * tpb))
            rel_tol = max(2, round(0.045 * tpb))
            out_r: list[tuple[int, int, list[int], dict[int, int], bool]] = []
            idx = 0
            while idx < len(ordered):
                s0, s1, p0, v0 = ordered[idx]
                chain = [(s0, s1, p0, v0)]
                j = idx + 1
                while j < len(ordered):
                    ns0, ns1, np, nv = ordered[j]
                    prev_s0, _ps1, prev_p, _pv = chain[-1]
                    dt = ns0 - prev_s0
                    if dt > max_step:
                        break
                    if (0 < dt <= max_step and np > prev_p
                            and abs(ns1 - s1) <= rel_tol
                            and (ns0 - s0) <= min(round(0.36 * tpb),
                                                  max(1, (s1 - s0) * 2 // 3))):
                        chain.append((ns0, ns1, np, nv))
                        j += 1
                    else:
                        break
                if len(chain) >= 2:
                    end_max = max(c[1] for c in chain)
                    ps = [c[2] for c in chain]
                    vmap = {c[2]: c[3] for c in chain}
                    out_r.append((s0, end_max, ps, vmap, True))
                    idx = j
                else:
                    out_r.append((s0, s1, [p0], {p0: v0}, False))
                    idx += 1
            return out_r

        def beat_tuplet_map(
            rolled: list[tuple[int, int, list[int], dict[int, int], bool]]
        ) -> dict[int, int]:
            """For each beat index `B`, detect whether its note onsets fit
            a 5-, 7-, or 9-tuplet markedly better than `base_grid`."""
            if raw_exact:
                return {}
            by_beat: dict[int, list[float]] = {}
            for s0, _s1, _ps, _vm, _ir in rolled:
                bf = s0 / tpb
                b_idx = int(round(bf)) if abs(bf - round(bf)) < 0.01 else int(bf)
                frac = bf - b_idx
                if -0.01 <= frac < 0.995:
                    by_beat.setdefault(b_idx, []).append(max(0.0, frac))
            tmap: dict[int, int] = {}
            for b_idx, fracs in by_beat.items():
                uniq = sorted({round(f, 4) for f in fracs})
                if len(uniq) < 3:
                    continue
                base_err = max(abs(f * base_grid - round(f * base_grid)) / base_grid
                               for f in uniq)
                if base_err <= 0.008:
                    continue
                for div in (5, 7, 9):
                    err = max(abs(f * div - round(f * div)) / div for f in uniq)
                    interior = sum(1 for f in uniq if round(f * div) not in (0, div))
                    if err <= 0.008 and interior >= 2:
                        tmap[b_idx] = div
                        break
            return tmap

        def snap_tick(tick: int, tmap: dict[int, int]) -> int:
            if raw_exact or not tmap:
                return base_cell(tick)
            bf = tick / tpb
            b_idx = int(round(bf)) if abs(bf - round(bf)) < 0.008 else int(bf)
            div = tmap.get(b_idx)
            if div is None:
                # Check if tick is the release at the end of a tuplet beat.
                prev_div = tmap.get(b_idx - 1)
                if prev_div is not None and abs(bf - b_idx) < 0.008:
                    return b_idx * sgrid
                return base_cell(tick)
            step = sgrid // div
            k = round((bf - b_idx) * div)
            return b_idx * sgrid + k * step

        pcs = dict(_KEY_PC, **{"Fb": 4, "E#": 5, "B#": 0})

        def known(key: str) -> str:
            if key in KEYS or key in RELATIVE_MAJOR:
                return key
            minor = key.endswith("m")
            root = key[:-1] if minor else key
            if root not in pcs:
                return "C"
            return (_PC_MINOR if minor else _PC_KEY)[pcs[root]]

        def valid(time_s: str) -> bool:
            try:
                _meter_beats(time_s)
                return True
            except CompositionError:
                return False

        meters = sorted((m for m in meters if valid(m[1])),
                        key=lambda m: m[0])
        keys.sort(key=lambda k: k[0])
        tempos.sort(key=lambda t: t[0])
        markers.sort(key=lambda m: m[0])
        time0 = next((t for tk, t in reversed(meters) if tk == 0), "4/4")
        key0 = next((k for tk, k in reversed(keys) if tk == keys[0][0]),
                    "C") if keys else "C"
        bpm0 = next((b for tk, b in reversed(tempos) if tk == 0), 120.0)
        song = cls(tempo=round(bpm0, 3), time=time0, key=known(key0),
                   expressive=False, pitch_range=(0, 127), title=title,
                   composer=composer)
        sec = song.section(section)
        bar, start_b, bpb, now = 1, 0.0, _meter_beats(time0), time0
        for tick, meter in meters:
            nb = (base_cell(tick) / sgrid - start_b) / bpb
            if (meter != now and round(nb) >= 1
                    and abs(nb - round(nb)) < 1e-6):
                bar, start_b = bar + round(nb), base_cell(tick) / sgrid
                bpb, now = _meter_beats(meter), meter
                sec.time_change(bar, meter)

        coalesced_groups: dict[
            tuple[int, int],
            tuple[list[tuple[int, int, list[int], dict[int, int], bool]],
                  dict[int, int]]
        ] = {}
        all_end_cells = [base_cell(max(ends))]
        for (ti, ch), raw_ns in sorted(groups.items()):
            rolled = coalesce_rolls(raw_ns, ch == 9)
            tmap = beat_tuplet_map(rolled)
            coalesced_groups[(ti, ch)] = (rolled, tmap)
            for _s0, s1, _ps, _vm, _ir in rolled:
                all_end_cells.append(snap_tick(s1, tmap))

        last = max(all_end_cells)
        min_step = 1 if raw_exact else (sgrid // base_grid)
        used: set[str] = set()
        reach: dict[str, int] = {}
        channels: dict[int, set[int]] = {}
        for ti, ch in coalesced_groups:
            channels.setdefault(ti, set()).add(ch)

        tup_divs = tuple(d for d in (3, 5, 6, 7, 9, 12) if sgrid % d == 0)

        for (ti, ch), (rolled, tmap) in sorted(coalesced_groups.items()):
            chords_map: dict[tuple[int, int], tuple[dict[int, int], bool]] = {}
            for s0, s1, ps, vmap, is_roll in rolled:
                at, stop = snap_tick(s0, tmap), snap_tick(s1, tmap)
                if stop <= at:
                    at = max(0, min(at, last - min_step))
                    stop = at + min_step
                entry = chords_map.get((at, stop - at))
                if entry is None:
                    struck_d = dict(vmap)
                    chords_map[(at, stop - at)] = (struck_d, is_roll)
                else:
                    struck_d, prev_roll = entry
                    for p, vv in vmap.items():
                        struck_d[p] = max(struck_d.get(p, 0), vv)
                    chords_map[(at, stop - at)] = (struck_d, prev_roll or is_roll)

            layers: list[list[Any]] = []
            for (at, span), (struck_d, is_roll) in sorted(chords_map.items()):
                for layer in layers:
                    if layer[0] <= at:
                        break
                else:
                    layer = [0, []]
                    layers.append(layer)
                layer[1].append((at, span, sorted(struck_d), struck_d, is_roll))
                layer[0] = at + span

            if mid.type == 0:
                base = f"ch{ch + 1}"
            else:
                base = (re.sub(r"[^0-9A-Za-z]+", "_", names.get(ti, ""))
                        .strip("_").lower() or f"t{ti}")
                if len(channels[ti]) > 1:
                    base += f"_ch{ch + 1}"

            for k, (_end, events) in enumerate(layers):
                name = base if k == 0 else f"{base}{k + 1}"
                while name in used:
                    name += "_"
                used.add(name)
                v = (sec.drums(name) if ch == 9 else
                     sec.voice(name, program=programs.get(ch, 0), channel=ch))
                t = 0
                for ei, (at, span, ps, struck_d, is_roll) in enumerate(events):
                    if at > t:
                        v.notes.append(Note([], (at - t) / sgrid, 0))
                    nxt = events[ei + 1][0] if ei + 1 < len(events) else last
                    full, gate = span, 1.0
                    gap_span = nxt - at
                    exact_tup = (gap_span == span and any(
                        span % (sgrid // d) == 0 and span <= 2 * (sgrid // d)
                        for d in tup_divs))
                    gap_is_tup = (gap_span > 0 and any(
                        gap_span % (sgrid // d) == 0
                        and gap_span <= 2 * (sgrid // d)
                        for d in tup_divs))
                    gb = round(gap_span / sgrid, 6)
                    micro_gap = (0 < gap_span - span
                                 and (gap_span - span) / sgrid < 0.0625 - 1e-6)
                    if (gb in (0.125, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0)
                            and gap_span > 0 and at % gap_span == 0
                            and 0.3 <= span / gap_span <= 0.55):
                        full, gate = gap_span, span / gap_span
                    elif (micro_gap and (gb in _LY_DUR or gap_is_tup)
                          and span / gap_span >= 0.8):
                        full, gate = gap_span, span / gap_span
                    elif (round(span / sgrid, 6) not in _LY_DUR
                          and not exact_tup):
                        # Search candidate grid/tuplet points in [span+1, min(gap_span, 4*sgrid)].
                        cands_set = {gap_span} if gap_span > span else set()
                        for dur_b in _LY_DUR:
                            cs = round(dur_b * sgrid)
                            if span < cs <= min(gap_span, 4 * sgrid):
                                cands_set.add(cs)
                        for d in tup_divs:
                            tu = sgrid // d
                            for mult in (1, 2):
                                cs = mult * tu
                                if span < cs <= min(gap_span, 4 * sgrid):
                                    cands_set.add(cs)
                        for cand in sorted(cands_set):
                            b = round(cand / sgrid, 6)
                            is_tup = (cand == gap_span and any(
                                cand % (sgrid // d) == 0 for d in tup_divs))
                            if (b in _LY_DUR or is_tup) and (
                                    span / cand >= 0.8):
                                full, gate = cand, span / cand
                                break
                    vels = [struck_d[p] for p in ps]
                    n_marks = "&" if is_roll else ("'" if gate <= 0.55 else "")
                    v.notes.append(Note(
                        ps, full / sgrid, max(vels), gate=gate,
                        roll=is_roll, marks=n_marks,
                        vels=vels if len(set(vels)) > 1 else None))
                    t = at + full
                reach[v.name] = t
                if k == 0:
                    down_state = "lift"
                    for tick, pkind in pedal.get((ti, ch), []):
                        if pkind != "lift" or down_state != "lift":
                            v.pedal_marks.append((base_cell(tick) / sgrid, pkind))
                        down_state = pkind
                    for tick, ck, ca, cb in ctrls.get((ti, ch), []):
                        v.controls.append((base_cell(tick) / sgrid, ck, ca, cb))

        end = max([last] + list(reach.values())) / sgrid
        bars_walk = sec._walk(0.0, end)[0]
        barline = bars_walk[-1][0] + bars_walk[-1][1] if bars_walk else end
        if barline - end <= 1 + 1e-9:
            end = barline
        for v in sec.voices:
            gap = end - reach[v.name] / sgrid
            if gap > 1e-9:
                v.notes.append(Note([], gap, 0))

        grid_info = sec.bar_grid(end)
        bar_starts = {round(g[0], 6): g[2] for g in grid_info if g[2] >= 1}
        cur_key = song.key
        for tick, raw_k in keys:
            if tick > 0:
                b_num = bar_starts.get(round(base_cell(tick) / sgrid, 6))
                kk = known(raw_k)
                if b_num is not None and kk != cur_key:
                    sec.key_change(b_num, kk)
                    cur_key = kk
        position = sec._bar_position(end)
        prev_bpm = song.tempo
        for tick, bpm in tempos:
            rb = round(bpm, 3)
            if tick > 0 and abs(rb - prev_bpm) > 1e-6:
                song.tempo_change(section, position(base_cell(tick) / sgrid), rb)
                prev_bpm = rb

        def split_voice_at_cuts(v_obj: Voice, cuts: list[float]) -> None:
            if not cuts:
                return
            cut_set = sorted(set(round(c, 6) for c in cuts if c > 1e-6))
            new_notes: list[Note] = []
            cur_t = 0.0
            for n in v_obj.notes:
                if n.grace or n.beats <= 1e-9:
                    new_notes.append(n)
                    continue
                n_end = cur_t + n.beats
                inside = [c for c in cut_set if cur_t + 1e-6 < c < n_end - 1e-6]
                if not inside:
                    new_notes.append(n)
                    cur_t = n_end
                    continue
                pts = [cur_t] + inside + [n_end]
                for pi_s in range(len(pts) - 1):
                    seg_b = round(pts[pi_s + 1] - pts[pi_s], 6)
                    last_seg = pi_s == len(pts) - 2
                    if not n.pitches:
                        new_notes.append(Note([], seg_b, 0, hold=n.hold if last_seg else False))
                    else:
                        seg_tie = True if not last_seg else n.tie
                        seg_marks = n.marks if last_seg else (
                            n.marks + ("~" if "~" not in n.marks else ""))
                        new_notes.append(Note(
                            list(n.pitches), seg_b, n.vel,
                            gate=(n.gate if last_seg else 1.0),
                            tie=seg_tie,
                            roll=(n.roll if pi_s == 0 else False),
                            hold=(n.hold if last_seg else False),
                            marks=seg_marks,
                            spell=(list(n.spell) if n.spell else None),
                            vels=(list(n.vels) if n.vels else None),
                        ))
                cur_t = n_end
            v_obj.notes[:] = new_notes

        if split_bars:
            bar_cuts = [g[0] for g in grid_info if g[0] > 1e-6]
            for v in sec.voices:
                split_voice_at_cuts(v, bar_cuts)

        if split_sections and markers:
            # Slice at marker beats that land on bar boundaries.
            valid_marks: list[tuple[float, str]] = []
            seen_beats: set[float] = set()
            for tk, mtext in markers:
                mb = round(base_cell(tk) / sgrid, 6)
                if (mb == 0.0 or mb in bar_starts) and mb < end - 1e-6 and mb not in seen_beats:
                    valid_marks.append((mb, mtext))
                    seen_beats.add(mb)
            if valid_marks:
                if valid_marks[0][0] > 1e-6:
                    valid_marks.insert(0, (0.0, "INTRO"))
                spans_sec = [
                    (valid_marks[i][0],
                     valid_marks[i + 1][0] if i + 1 < len(valid_marks) else end,
                     valid_marks[i][1])
                    for i in range(len(valid_marks))
                ]
                cut_points = [s0 for s0, _s1, _nm in spans_sec if s0 > 1e-6]
                for v in sec.voices:
                    split_voice_at_cuts(v, cut_points)
                bar_of = sec._bar_index(end)
                new_order: list[str] = []
                orig_tempos = dict(song._tempo_changes)
                song.sections.clear()
                song._tempo_changes.clear()
                sec_fingerprints: dict[str, tuple[Any, ...]] = {}

                for sb0, sb1, raw_sname in spans_sec:
                    b0 = max(1, bar_of(sb0))
                    s_key = sec._key_at(b0)
                    s_time = sec._meter_at(b0)[1]
                    # Build candidate slice data to detect exact repeats (e.g. A B A).
                    v_slices: list[tuple[Voice, list[Note]]] = []
                    for v in sec.voices:
                        sub_ns: list[Note] = []
                        ct = 0.0
                        for vn in v.notes:
                            if vn.grace:
                                if sb0 - 1e-6 <= ct < sb1 - 1e-6:
                                    sub_ns.append(vn)
                                continue
                            if ct >= sb0 - 1e-6 and ct + vn.beats <= sb1 + 1e-6:
                                sub_ns.append(vn)
                            ct += vn.beats
                        if any(nn.pitches for nn in sub_ns):
                            v_slices.append((v, sub_ns))
                    fp = (
                        round(sb1 - sb0, 6), s_key, s_time,
                        tuple((v.name.split(".", 1)[1],
                               tuple((tuple(nn.pitches), round(nn.beats, 6), nn.vel)
                                     for nn in sns))
                              for v, sns in v_slices),
                    )
                    if raw_sname in song.sections and sec_fingerprints.get(raw_sname) == fp:
                        new_order.append(raw_sname)
                        continue
                    sname = raw_sname
                    suffix_k = 2
                    while sname in song.sections:
                        sname = f"{raw_sname}_{suffix_k}"
                        suffix_k += 1
                    nsec = song.section(sname, key=s_key, time=s_time)
                    sec_fingerprints[sname] = fp
                    # Transfer mid-section meter and key changes inside (sb0, sb1).
                    sub_bars = [g for g in grid_info if sb0 - 1e-6 <= g[0] < sb1 - 1e-6]
                    for local_bi, (gb_start, _gbb, orig_bn, gb_sig) in enumerate(sub_bars, start=1):
                        if local_bi > 1:
                            if gb_sig != nsec._meter_at(local_bi - 1)[1]:
                                nsec.time_change(local_bi, gb_sig)
                            gk = sec._key_at(max(1, orig_bn))
                            if gk != nsec._key_at(local_bi - 1):
                                nsec.key_change(local_bi, gk)
                    for v, sns in v_slices:
                        role_n = v.name.split(".", 1)[1]
                        nv = (nsec.drums(role_n) if v.drums
                              else nsec.voice(role_n, program=v.program, channel=v.channel))
                        for nn in sns:
                            nv.notes.append(Note(
                                list(nn.pitches), nn.beats, nn.vel, nn.gate,
                                nn.tie, nn.grace, nn.roll, nn.trill, nn.hold,
                                nn.marks, list(nn.spell) if nn.spell else None,
                                nn.tup, list(nn.vels) if nn.vels else None))
                        nv.pedal_marks = [
                            (round(pb - sb0, 6), pk)
                            for pb, pk in v.pedal_marks
                            if sb0 - 1e-6 <= pb < sb1 - 1e-6
                        ]
                        nv.controls = [
                            (round(cb - sb0, 6), ck, ca, cv)
                            for cb, ck, ca, cv in v.controls
                            if sb0 - 1e-6 <= cb < sb1 - 1e-6
                        ]
                    if not nsec.voices:
                        ev_v = nsec.voice("rh")
                        ev_v.notes.append(Note([], round(sb1 - sb0, 6), 0))
                    # Transfer tempo changes falling inside [sb0, sb1).
                    local_pos = nsec._bar_position(sb1 - sb0)
                    active_at_s0 = song.tempo
                    for tk_t, bpm_t in tempos:
                        if base_cell(tk_t) / sgrid <= sb0 + 1e-6:
                            active_at_s0 = round(bpm_t, 3)
                    if abs(active_at_s0 - song.tempo) > 1e-6:
                        song.tempo_change(sname, 1, active_at_s0)
                    prev_local_bpm = active_at_s0
                    for tk_t, bpm_t in tempos:
                        bt = base_cell(tk_t) / sgrid
                        rb_t = round(bpm_t, 3)
                        if sb0 + 1e-6 < bt < sb1 - 1e-6 and abs(rb_t - prev_local_bpm) > 1e-6:
                            song.tempo_change(sname, local_pos(bt - sb0), rb_t)
                            prev_local_bpm = rb_t
                    new_order.append(sname)
                song.arrange(" ".join(new_order))
                return song

        song.arrange(section)
        return song

    # ── rendering ────────────────────────────────────────
    def _swing_shift(self, tick: int, sec: "Section | None" = None) -> int:
        """Ticks to delay a note at `tick` (from the first downbeat) under
        the section's swing, or the song's where the section sets none."""
        amount: float = self.swing
        unit: str = self.swing_unit
        if sec is not None and sec.swing_amount is not None:
            amount = sec.swing_amount
            unit = sec.swing_unit or self.swing_unit
        if abs(amount - 0.5) < 1e-6:
            return 0
        period = TPB if unit == "eighth" else TPB // 2
        if tick % period == period // 2:
            return int((amount - 0.5) * period)
        return 0

    def _base_bpm_fn(self, sec_name: str, barpos):
        # Steps and ramps apply in bar order, so a later instruction
        # overrides an earlier one: (start, kind, end, bpm), a step being
        # a ramp that ends where it starts; a step sorts first at a bar.
        # `barpos` maps a beat to its fractional bar number.
        plan = sorted(
            [(bar, 0, bar, bpm) for (sn, bar), bpm
             in self._tempo_changes.items() if sn == sec_name]
            + [(f, 1, t, bpm) for (sn, f, t, bpm) in self._ramps
               if sn == sec_name])

        def at(pos_ticks):
            # Bar 1 begins at the first downbeat; a pickup before it
            # plays at bar 1's tempo. The comparisons allow for float
            # error, so a change at a fractional bar starts at its tick.
            bar = max(1.0, barpos(pos_ticks / TPB))
            bpm = self.tempo
            for start, _kind, end, target in plan:
                if bar < start - 1e-9:
                    break
                if bar >= end - 1e-9:
                    bpm = target
                else:
                    frac = (bar - start) / max(1e-9, end - start)
                    bpm = bpm + (target - bpm) * frac
            return bpm
        return at, bool(plan)

    def _events(self, order=None):
        """Return (events, cursor), memoized on a content signature so
        repeated report()/events()/save() calls on an unchanged song do
        not re-render. A built-in mutator bumps the counter; a hand-built
        or hand-edited Note is caught by the fingerprint (see _render_sig)."""
        return self._render(order)[1]

    def _events_full(self, order=None):
        """(events, cursor, roles): the memoized render, with the voice
        role of each note event (None for pedal and tempo events), which
        the multi-track MIDI file uses."""
        return self._render(order)[0]

    def _render(self, order):
        key = tuple(order) if order is not None else None
        sig = self._render_sig()
        hit = self._events_cache.get(key)
        if hit is not None and hit[0] == sig:
            return hit[1], hit[2]
        full = self._compute_events(order)
        pair = full[:2]
        self._events_cache[key] = (sig, full, pair)
        return full, pair

    def _compute_events(self, order=None):
        import math
        import random
        self._check_settings()
        rng = random.Random(20)
        events: list[Any] = []
        strikes: list[tuple[list[Any], list[Any]]] = []
        bpm_now = self.tempo       # the tempo the stream has reached
        cursor = 0

        def strike(on_t, off_t, ch, p, vel, role):
            on = [on_t, "on", ch, p, vel, role]
            off = [off_t, "off", ch, p, 0, role]
            events.extend((on, off))
            strikes.append((on, off))

        seq = self._playback_order(order)
        used_channels = {
            v.channel for sn in seq for v in self.sections[sn].voices
        }
        mpe_pool = [c for c in range(16)
                    if c != 9 and c not in used_channels]
        mpe_free_at: dict[int, int] = {c: 0 for c in mpe_pool}
        mpe_prog: dict[int, int] = {}

        def emit_pitched(p_on: int, p_off: int, base_ch: int, prog: int,
                         pitch: int, cent: float, vel_i: int, role_s: str,
                         is_drum: bool, sec_mpe: set[int]) -> None:
            if not is_drum and abs(cent) > 1e-6:
                bend14 = max(-8192, min(8191, round(cent / 200.0 * 8192)))
                if mpe_pool:
                    use_ch = min(
                        mpe_pool,
                        key=lambda c: (mpe_free_at[c] > p_on, mpe_free_at[c]),
                    )
                    mpe_free_at[use_ch] = max(mpe_free_at[use_ch], p_off)
                    sec_mpe.add(use_ch)
                    if mpe_prog.get(use_ch) != prog:
                        mpe_prog[use_ch] = prog
                        events.append([p_on, "prog", use_ch, prog, 0, role_s])
                    events.append([p_on, "bend", use_ch, bend14, 0, role_s])
                    strike(p_on, p_off, use_ch, pitch, vel_i, role_s)
                    return
                events.append([p_on, "bend", base_ch, bend14, 0, role_s])
                strike(p_on, p_off, base_ch, pitch, vel_i, role_s)
                events.append([p_off, "bend", base_ch, 0, 0, role_s])
                return
            strike(p_on, p_off, base_ch, pitch, vel_i, role_s)

        for sec_name in seq:
            sec = self.sections[sec_name]
            sec_len = sec.length_beats()
            end = round(sec_len * TPB)
            # Bar-relative effects (downbeat lean, swing, pedal changes,
            # tempo plans, rubato phrases) count from the first downbeat,
            # which follows the pickup when the section opens with one,
            # and follow the section's meters.
            grid = sec.bar_grid(sec_len)
            anac = int(round(sec._anacrusis_of(sec_len) * TPB))
            downbeats = {round(g[0] * TPB) for g in grid if g[2] >= 1}
            barpos = sec._bar_position(sec_len)
            holds = []                 # section-relative spans under fermatas
            sec_mpe_chans: set[int] = set()
            for v in sec.voices:
                ch = v.channel
                role = _base_role(v.name.split(".", 1)[1])
                sounding = [n for n in v.notes if n.pitches and not n.grace]
                avg = (sum(p for n in sounding for p in n.pitches)
                       / max(1, sum(len(n.pitches) for n in sounding)))
                tb = 0.0                   # beats into the section
                carried = None
                pending_grace = []
                # the next note that is not a grace, for each note: where
                # a tie leads
                after: list[Note | None] = [None] * len(v.notes)
                later: Note | None = None
                for k in range(len(v.notes) - 1, -1, -1):
                    after[k] = later
                    if not v.notes[k].grace:
                        later = v.notes[k]
                for i, n in enumerate(v.notes):
                    if n.grace:
                        pending_grace.append(n)
                        continue
                    # ticks from the running beat count, so tuplets whose
                    # members are not whole ticks never drift
                    t = cursor + round(tb * TPB)
                    ticks = cursor + round((tb + n.beats) * TPB) - t
                    tb += n.beats
                    if n.hold:
                        holds.append((t - cursor, t - cursor + ticks))
                    if n.pitches:
                        nxt = after[i]
                        if (n.tie and nxt
                                and set(nxt.pitches) == set(n.pitches)
                                and nxt.cents == n.cents):
                            carried = carried if carried is not None else t
                        else:
                            start = carried if carried is not None else t
                            carried = None
                            length = t + ticks - start
                            start += self._swing_shift(start - cursor - anac,
                                                       sec)
                            for gi, g in enumerate(reversed(pending_grace)):
                                gt = max(cursor, start - 60 * (gi + 1))
                                for gp_i, p in enumerate(g.pitches):
                                    gc = (g.cents[gp_i]
                                          if (g.cents
                                              and len(g.cents) == len(g.pitches))
                                          else 0.0)
                                    emit_pitched(gt, gt + 55, ch, v.program,
                                                 p, gc, g.vel, role, v.drums,
                                                 sec_mpe_chans)
                            pending_grace = []
                            vel = n.vel
                            if self.expressive:
                                if start - cursor in downbeats:
                                    vel += 3
                                if not v.drums:
                                    top = max(n.pitches)
                                    vel += max(-6, min(6,
                                                       int((top - avg) / 4)))
                            if self.humanize:
                                vel += rng.randint(-2, 2)
                            jitter = (rng.randint(-self.humanize,
                                                  self.humanize) * 4
                                      if self.humanize else 0)
                            on_t = max(0, start + jitter)
                            gate = n.gate
                            if n.tie and nxt is None:
                                gate = max(gate, self.fermata)   # l.v.
                            off_t = start + int(length * gate)
                            # A roll spreads its strikes over no more than
                            # the chord sounds, so the top note is struck
                            # before the chord is released.
                            spread = 0
                            if n.roll and len(n.pitches) > 1:
                                spread = min(28, max(0, off_t - on_t
                                                     - _MIN_TICKS)
                                             // (len(n.pitches) - 1))
                            ordered_idxs = sorted(
                                range(len(n.pitches)),
                                key=lambda idx_p: (
                                    n.pitches[idx_p],
                                    n.cents[idx_p]
                                    if (n.cents
                                        and len(n.cents) == len(n.pitches))
                                    else 0.0,
                                ),
                            )
                            top_p = max(n.pitches)
                            for pi, idx_p in enumerate(ordered_idxs):
                                p = n.pitches[idx_p]
                                cent_p = (
                                    n.cents[idx_p]
                                    if (n.cents
                                        and len(n.cents) == len(n.pitches))
                                    else 0.0
                                )
                                pv = vel
                                if n.vels:          # its own, shaded alike
                                    pv += n.vels[idx_p] - n.vel
                                if (self.expressive and not v.drums
                                        and len(n.pitches) > 1
                                        and p == top_p):
                                    pv += 5
                                emit_pitched(
                                    on_t + pi * spread, off_t, ch, v.program,
                                    p, cent_p, max(1, min(127, pv)), role,
                                    v.drums, sec_mpe_chans,
                                )
            chans = sorted({v.channel for v in sec.voices} | sec_mpe_chans)
            if sec.pedal_mode:
                if isinstance(sec.pedal_mode, (int, float)):
                    marks = _grid(end, anac,
                                  max(1, int(sec.pedal_mode * TPB)))
                else:
                    marks_set: set[int] = {0} if anac else set()
                    for start, beats, number, _time in grid:
                        if number >= 1:
                            marks_set.add(round(start * TPB))
                            if sec.pedal_mode == "half":
                                marks_set.add(round((start + beats / 2) * TPB))
                    marks = sorted(m for m in marks_set if m < end)
                # re-pedal just after each change and lift just before the
                # next; the last lift falls inside the section
                for a, b in zip(marks, marks[1:] + [end]):
                    for ch in chans:
                        events.append((cursor + a + 10, "cc64", ch,
                                       sec.pedal_depth, 0, None))
                        events.append((cursor + max(a + 10, b - 20),
                                       "cc64", ch, 0, 0, None))
            # notated pedaling: 'ped'/'halfped' changes (lift just before the
            # note, press just after), 'lift' releases; section ends lifted
            down = False
            for pos, kind in sorted({(round(b * TPB), kind)
                                     for v in sec.voices
                                     for b, kind in v.pedal_marks}):
                for ch in chans:
                    if down:
                        events.append((cursor + max(0, pos - 20), "cc64",
                                       ch, 0, 0, None))
                    if kind in ("ped", "halfped"):
                        pval = 64 if kind == "halfped" else 127
                        events.append((cursor + pos + 10, "cc64", ch, pval, 0,
                                       None))
                down = kind in ("ped", "halfped")
            if down:
                for ch in chans:
                    events.append((cursor + max(0, end - 20), "cc64", ch, 0, 0,
                                   None))
            if sec.soft_pedal:
                for ch in chans:
                    events.append((cursor + 5, "cc67", ch, 127, 0, None))
                    events.append((cursor + end - 10, "cc67", ch, 0, 0, None))
            # per-voice continuous controllers, pitch bends, and aftertouch
            for v in sec.voices:
                v_role = _base_role(v.name.split(".", 1)[1])
                for cb, ckind, ca, cv in v.controls:
                    ctk = cursor + max(0, min(end, round(cb * TPB)))
                    if ckind == "cc" and ca == 64:
                        events.append((ctk, "cc64", v.channel, cv, 0, None))
                    elif ckind == "cc" and ca == 67:
                        events.append((ctk, "cc67", v.channel, cv, 0, None))
                    else:
                        events.append((ctk, ckind, v.channel, ca, cv, v_role))
            # Tempo: the section's plan and rubato beat by beat, divided by
            # Song(fermata=) under every fermata; a section with no plan of
            # its own returns to the song tempo.
            bpm_at, has_plan = self._base_bpm_fn(sec_name, barpos)
            spans = _merge_spans(holds)
            points = (set(_grid(end, anac, TPB))
                      if sec.rubato_depth > 0 or has_plan else set())
            if has_plan:               # a change off the beat, on its tick
                beat_of = sec._bar_beat(sec_len)
                bars = [b for (sn, b) in self._tempo_changes
                        if sn == sec_name]
                bars += [b for (sn, f, t, _bpm) in self._ramps
                         if sn == sec_name for b in (f, t)]
                points.update(tk for tk in (round(beat_of(b) * TPB)
                                            for b in bars)
                              if 0 <= tk < end)
            for a, b in spans:
                points.update(p for p in (a, b) if p < end)
            if abs(bpm_now - self.tempo) > 1e-9:
                points.add(0)
            phrase = sec.rubato_phrase
            for pos in sorted(points):
                bpm = bpm_at(pos)
                if sec.rubato_depth > 0:
                    x = (round(barpos(pos / TPB) - 1.0, 9) % phrase) / phrase
                    bend = sec.rubato_depth * math.sin(math.pi * x)
                    mult = (1.0 + bend if sec.rubato_shape == "arch"
                            else 1.0 - bend)
                    if x > 0.85 and sec.rubato_shape == "arch":
                        mult *= 1.0 - sec.rubato_depth * 1.2
                    bpm *= mult
                if any(a <= pos < b for a, b in spans):
                    bpm /= self.fermata
                bpm_now = bpm
                events.append((cursor + pos, "tempo", 0, bpm, 0, None))
            cursor += end
        drop = _settle(strikes)
        kept = [e for e in events if id(e) not in drop]
        kept.sort(key=lambda e: (e[0], e[1] != "off"))
        return [tuple(e[:5]) for e in kept], cursor, [e[5] for e in kept]

    def _midifile(self, order: list[str] | None = None,
                  tracks: bool = True) -> "mido.MidiFile":
        """The song as a Standard MIDI File. With `tracks`, type 1: a
        conductor track (title, composer, tempo map, time and key
        signatures, a marker at each section) and one named track per
        voice role, each holding its notes and its channel's program
        changes, the pedals of a channel riding on the first track that
        plays it; without, type 0, everything in one track."""
        events, total, roles = self._events_full(order)
        seq = self._playback_order(order)
        role_order: list[str] = []
        for name in seq:
            for v in self.sections[name].voices:
                role = _base_role(v.name.split(".", 1)[1])
                if role not in role_order:
                    role_order.append(role)
        home: dict[int, str] = {}      # channel -> the role that carries it
        for name in seq:
            for v in self.sections[name].voices:
                home.setdefault(v.channel, _base_role(v.name.split(".", 1)[1]))
        lanes: dict[str | None, list[tuple[int, int, Any]]] = {None: []}
        for role in role_order:
            lanes[role] = []
        # (tick, rank, message): metas first at a tick, then programs,
        # then the rendered stream in its own order
        conductor = lanes[None]
        conductor.append((0, 0, mido.MetaMessage(
            "set_tempo", tempo=mido.bpm2tempo(self.tempo))))
        if self.title:
            conductor.append((0, 0, mido.MetaMessage("track_name",
                                                     name=self.title)))
        if self.composer:
            conductor.append((0, 0, mido.MetaMessage(
                "text", text=f"composer: {self.composer}")))
        current: dict[int, int] = {}
        cursor = 0
        for name in seq:
            sec = self.sections[name]
            ln = sec.length_beats()
            conductor.append((cursor, 0, mido.MetaMessage("marker",
                                                          text=name)))
            prev_key = None
            prev = None
            grid_bars = sec.bar_grid(ln) or [(0.0, sec.bpb, 1, sec.time_sig)]
            for start, _beats, number, sig in grid_bars:
                kn = sec._key_at(max(1, number))
                if kn != prev_key:
                    conductor.append((cursor + round(start * TPB), 0,
                                      mido.MetaMessage("key_signature",
                                                       key=kn)))
                    prev_key = kn
                if sig != prev:
                    num, den = sig.split("/")
                    conductor.append((cursor + round(start * TPB), 0,
                                      mido.MetaMessage(
                                          "time_signature",
                                          numerator=int(num),
                                          denominator=int(den))))
                    prev = sig
            # each channel's program where a section starts using it or
            # changes it, so a channel can change instrument by section
            for v in sec.voices:
                if current.get(v.channel) != v.program:
                    current[v.channel] = v.program
                    lanes[_base_role(v.name.split(".", 1)[1])].append(
                        (cursor, 1, mido.Message("program_change",
                                                 channel=v.channel,
                                                 program=v.program)))
            cursor += round(ln * TPB)
        for rank, ((tick, kind, ch, a, b), role) in enumerate(
                zip(events, roles), start=2):
            lane_key: str | None = role
            if kind == "on":
                msg: Any = mido.Message("note_on", channel=ch, note=a, velocity=b)
            elif kind == "off":
                msg = mido.Message("note_off", channel=ch, note=a, velocity=0)
            elif kind in ("cc64", "cc67"):
                msg = mido.Message("control_change", channel=ch,
                                   control=int(kind[2:]), value=a)
                lane_key = home.get(ch) or (role_order[0] if role_order else None)
            elif kind == "prog":
                msg = mido.Message("program_change", channel=ch, program=a)
                lane_key = role or home.get(ch)
            elif kind == "cc":
                msg = mido.Message("control_change", channel=ch,
                                   control=a, value=b)
                lane_key = role or home.get(ch)
            elif kind == "bend":
                msg = mido.Message("pitchwheel", channel=ch, pitch=a)
                lane_key = role or home.get(ch)
            elif kind == "touch":
                msg = mido.Message("aftertouch", channel=ch, value=a)
                lane_key = role or home.get(ch)
            else:
                msg = mido.MetaMessage("set_tempo", tempo=mido.bpm2tempo(a))
                lane_key = None
            lanes[lane_key].append((tick, rank, msg))
        # A file's text is Latin-1, the long-standing convention, unless
        # a title or a name needs more, when it is UTF-8.
        text = "".join([self.title or "", self.composer or ""]
                       + role_order + list(seq))
        try:
            text.encode("latin-1")
            charset = "latin1"
        except UnicodeEncodeError:
            charset = "utf-8"
        mid = mido.MidiFile(type=1 if tracks else 0, ticks_per_beat=TPB,
                            charset=charset)
        groups = ([lanes[None]] + [lanes[r] for r in role_order] if tracks
                  else [[e for lane in lanes.values() for e in lane]])
        for index, lane in enumerate(groups):
            tr = mido.MidiTrack()
            if tracks and index:
                tr.append(mido.MetaMessage("track_name",
                                           name=role_order[index - 1]))
            last = 0
            for tick, _rank, msg in sorted(lane, key=lambda e: e[:2]):
                tr.append(msg.copy(time=tick - last))
                last = tick
            tr.append(mido.MetaMessage("end_of_track",
                                       time=max(0, total - last)))
            mid.tracks.append(tr)
        return mid

    def events(self, order: list[str] | None = None) -> list:
        """Return the fully expressive event stream: sorted
        (tick, kind, channel, a, b) tuples at TPB (480) ticks per
        beat, kind in {"on", "off", "cc64", "cc67", "tempo"} with bpm
        in `a` for tempo events. Each key is well formed on its
        channel: its note-ons and note-offs alternate, a note is
        released no later than the next strike of the same pitch, and
        strikes of one key at one tick merge. This is exactly what
        save() and play() render; use it to work below the notation.
        The list is a fresh snapshot; the underlying render is cached
        until the song changes."""
        return list(self._events(order)[0])

    def _count_in_taps(self, count_in: int, pitch: int = 84, vel: int = 26):
        """Metronome taps for play(): (seconds_from_start, message)."""
        beat = 60.0 / self.tempo
        taps = []
        for i in range(int(count_in)):
            taps.append((i * beat,
                         mido.Message("note_on", channel=0, note=pitch,
                                      velocity=vel)))
            taps.append((i * beat + 0.08,
                         mido.Message("note_off", channel=0, note=pitch,
                                      velocity=0)))
        return taps

    def save(self, path: str, only: str | None = None,
             tracks: bool = True) -> str:
        """Write the song to a Standard MIDI File and return the path: a
        type 1 file with a conductor track and a track per voice role,
        which a DAW opens as separate parts, or with tracks=False a
        single-track type 0 file."""
        self._midifile([only] if only else None, tracks).save(path)
        return path

    def play(self, port: str | None = None, only: str | None = None,
             count_in: int = 0, progress=None) -> str:
        """Stream the song to a MIDI output in real time.

        `port` selects an output by case-insensitive substring of its
        mido port name; when omitted, the first output that is not a
        software through-port is used. `count_in` taps N beats on a
        soft high tick before the music. `progress`, if given, is
        called with each message as it is sent. Sends all-notes-off
        and releases the pedals on every used channel when playback
        ends or is interrupted (Ctrl-C is safe). Returns the name of
        the port used."""
        names = mido.get_output_names()
        if not names:
            raise CompositionError("no MIDI output ports available")
        if port:
            chosen = next((n for n in names
                           if port.lower() in n.lower()), None)
            if chosen is None:
                raise CompositionError(
                    f"no MIDI output matching {port!r}; "
                    f"available: {names}")
        else:
            chosen = next((n for n in names
                           if "through" not in n.lower()), names[0])
        mid = self._midifile([only] if only else None)
        channels = sorted({v.channel for sec in self.sections.values()
                           for v in sec.voices})
        with mido.open_output(chosen) as out:
            try:
                if count_in:
                    t0 = time.monotonic()
                    for at, msg in self._count_in_taps(count_in):
                        wait = at - (time.monotonic() - t0)
                        if wait > 0:
                            time.sleep(wait)
                        out.send(msg)
                    time.sleep(max(0.0, count_in * 60.0 / self.tempo
                                   - (time.monotonic() - t0)))
                for msg in mid.play():
                    out.send(msg)
                    if progress:
                        progress(msg)
            finally:
                for ch in channels:
                    out.send(mido.Message("control_change", channel=ch,
                                          control=123, value=0))
                    out.send(mido.Message("control_change", channel=ch,
                                          control=64, value=0))
                    out.send(mido.Message("control_change", channel=ch,
                                          control=67, value=0))
        return chosen

    # ── feedback for agents ──────────────────────────────
    def _section_seconds(self, order=None) -> list[float]:
        """Rendered seconds for each section in `order`, integrating
        step changes, ramps, rubato, and fermatas across its tick span."""
        seq = self._playback_order(order)
        events, _total = self._events(order)
        changes = sorted((tk, bpm) for (tk, kind, _, bpm, _) in events
                         if kind == "tempo")
        spans = []
        cursor = 0
        for name in seq:
            end = cursor + round(self.sections[name].length_beats() * TPB)
            spans.append((cursor, end))
            cursor = end
        out = []
        ci, cur = 0, self.tempo
        for s0, s1 in spans:
            while ci < len(changes) and changes[ci][0] <= s0:
                cur = changes[ci][1]
                ci += 1
            secs, pos = 0.0, s0
            while ci < len(changes) and changes[ci][0] < s1:
                tk, bpm = changes[ci]
                if tk > pos:
                    secs += (tk - pos) / TPB * 60.0 / cur
                    pos = tk
                cur = bpm
                ci += 1
            if s1 > pos:
                secs += (s1 - pos) / TPB * 60.0 / cur
            out.append(secs)
        return out

    def _duration_s(self):
        """Total seconds, integrating the tempo map (step changes,
        ritardando ramps, and rubato) rather than assuming base tempo."""
        return round(sum(self._section_seconds()), 1)

    def lint(self, quiet: bool = False, mode: str = "full",
             only: str | list[str] | None = None) -> list[str]:
        """Check counterpoint across each section's voices, locating
        each finding by bar and beat. Collisions catch two voices
        sounding the same pitch at once, whether struck together or
        struck against a held note. Parallel fifths and octaves are
        checked on both the top and the bottom line of each voice pair,
        sampling the sounding pitch at every onset so a parallel taken
        against a held note is caught, not only note-aligned ones.
        mode="homophonic" reports only collisions, for textures that
        deliberately double melody and accompaniment. mode="strict" adds
        five advisory checks on top of the full set: voice crossings,
        unresolved leading tones, unprepared dissonances struck on a
        beat, extreme or very wide tessitura, and unrolled chords wider
        than a tenth (beyond one hand). These fire on free counterpoint
        by design, so read them, do not fear them. `only` names a
        section, or a list of them, to check alone: a fugato held to
        strict counterpoint inside a homophonic piece. Returns a list of
        finding strings; prints them unless quiet=True."""
        if mode not in ("full", "homophonic", "strict"):
            raise CompositionError(
                'lint: mode is "full", "homophonic", or "strict"')
        all_issues: list[str] = []
        order = self._playback_order(None)
        if only is not None:
            names = [only] if isinstance(only, str) else list(only)
            for name in names:
                if name not in self.sections:
                    raise CompositionError(
                        f"lint: unknown section '{name}' — sections are "
                        f"{list(self.sections)}")
            order = [n for n in order if n in names] or names
        seen = set()
        for sec_name in order:
            if sec_name in seen:
                continue
            seen.add(sec_name)
            sec = self.sections[sec_name]
            anac = sec._anacrusis()   # beats count from the first downbeat
            where = sec._locator()
            issues = []
            spans = []
            for v in sec.voices:
                if v.drums:
                    continue          # percussion has no counterpoint
                t = 0.0
                iv = []
                onsets = {}
                for n in v.notes:
                    if n.grace:
                        continue
                    if n.pitches:
                        iv.append((round(t, 6), round(t + n.beats, 6),
                                   set(n.pitches)))
                        onsets[round(t, 6)] = tuple(n.pitches)
                    t += n.beats
                spans.append((v.name, iv, onsets))
            for i in range(len(spans)):
                for j in range(i + 1, len(spans)):
                    n1, iv1, on1 = spans[i]
                    n2, iv2, on2 = spans[j]
                    seen_coll = set()
                    both = set(on1) & set(on2)
                    # Each voice's notes follow one another, so the pairs
                    # that sound together are found by walking the two
                    # voices side by side, in time proportional to their
                    # length.
                    a = b = 0
                    while a < len(iv1) and b < len(iv2):
                        s1, e1, p1 = iv1[a]
                        s2, e2, p2 = iv2[b]
                        lo = max(s1, s2)
                        shared = p1 & p2
                        if shared and min(e1, e2) - lo > 1e-6:
                            key = (round(lo, 6), frozenset(shared))
                            if key not in seen_coll:
                                seen_coll.add(key)
                                held = round(lo, 6) not in both
                                tag = "held-unison" if held else "unison"
                                pitches = ",".join(str(p)
                                                   for p in sorted(shared))
                                issues.append(
                                    f"{tag} {n1}/{n2} at {where(lo)} "
                                    f"(MIDI {pitches})")
                        if e1 <= e2:
                            a += 1
                        else:
                            b += 1
                    if mode == "homophonic":
                        continue
                    # Sample each voice's sounding sonority at the union of
                    # onsets and flag consecutive events whose outer lines
                    # move together into the same perfect interval. Reading
                    # the sounding pitch, not only shared onsets, catches a
                    # parallel taken against a note held in the other voice.

                    def sampler(iv):
                        """A function giving the pitches a voice sounds at
                        a time, for times asked in rising order."""
                        k = 0

                        def at(t):
                            nonlocal k
                            while k < len(iv) and iv[k][1] - 1e-9 <= t:
                                k += 1
                            if k < len(iv) and iv[k][0] <= t:
                                return iv[k][2]
                            return None
                        return at
                    times = sorted({s for (s, _e, _p) in iv1}
                                   | {s for (s, _e, _p) in iv2})
                    seen_par = set()
                    prev = None
                    snd1, snd2 = sampler(iv1), sampler(iv2)
                    for t in times:
                        p1, p2 = snd1(t), snd2(t)
                        if p1 is None or p2 is None:
                            prev = None            # a rest breaks the line
                            continue
                        if prev is not None:
                            _, pp1, pp2 = prev
                            for pick in (max, min):
                                x0, y0 = pick(pp1), pick(pp2)
                                x1, y1 = pick(p1), pick(p2)
                                iv0 = abs(x0 - y0) % 12
                                ivn = abs(x1 - y1) % 12
                                if (x0 != x1 and y0 != y1
                                        and iv0 == ivn and iv0 in (0, 7)):
                                    kind = "octaves" if iv0 == 0 else "fifths"
                                    hi, low = max(x1, y1), min(x1, y1)
                                    dkey = (round(t, 6), kind, hi, low)
                                    if dkey in seen_par:
                                        continue
                                    seen_par.add(dkey)
                                    issues.append(
                                        f"parallel {kind} {n1}/{n2} at "
                                        f"{where(t)} ({hi}/{low})")
                        prev = (t, p1, p2)
                    if mode != "strict":
                        continue
                    # voice crossing: the lower-register voice sounding
                    # above the higher-register one
                    a1 = [pp for (_s, _e, p) in iv1 for pp in p]
                    a2 = [pp for (_s, _e, p) in iv2 for pp in p]
                    if a1 and a2:
                        hi_iv, lo_iv = ((iv1, iv2)
                                        if sum(a1) / len(a1) >= sum(a2) / len(a2)
                                        else (iv2, iv1))
                        seen_x = set()
                        snd_hi, snd_lo = sampler(hi_iv), sampler(lo_iv)
                        for t in times:
                            ph, pl = snd_hi(t), snd_lo(t)
                            if ph and pl and min(pl) > max(ph):
                                k = round(t, 6)
                                if k not in seen_x:
                                    seen_x.add(k)
                                    issues.append(
                                        f"voice crossing {n1}/{n2} at "
                                        f"{where(t)} "
                                        f"({min(pl)} over {max(ph)})")
                    # unprepared dissonance: a hard dissonance struck in both
                    # voices on a beat, with neither note held to prepare it
                    seen_d = set()
                    snd1, snd2 = sampler(iv1), sampler(iv2)
                    for t in times:
                        tb = t - anac
                        if (round(t, 6) not in on1 or round(t, 6) not in on2
                                or abs(tb - round(tb)) > 1e-6):
                            continue
                        p1, p2 = snd1(t), snd2(t)
                        if not p1 or not p2:
                            continue
                        d = abs(max(p1) - max(p2)) % 12
                        if d in (1, 2, 6, 10, 11):
                            k = round(t, 6)
                            if k not in seen_d:
                                seen_d.add(k)
                                issues.append(
                                    f"unprepared dissonance {n1}/{n2} at "
                                    f"{where(t)} (interval {d})")
            if mode == "strict":
                bar_of = sec._bar_index(sec.length_beats())
                for (name, iv, onsets) in spans:
                    tops = [max(p) for (_s, _e, p) in iv]
                    starts = [s for (s, _e, _p) in iv]
                    for k, tp in enumerate(tops):
                        kn = sec._key_at(max(1, bar_of(starts[k])))
                        root = kn[:-1] if kn.endswith("m") else kn
                        tpc = _KEY_PC.get(root)
                        ltpc = (tpc - 1) % 12 if tpc is not None else None
                        if ltpc is None or tp % 12 != ltpc:
                            continue
                        nxt = tops[k + 1] if k + 1 < len(tops) else None
                        if nxt is not None and nxt % 12 == tpc:
                            continue                 # resolved up to the tonic
                        if nxt is None or abs(nxt - tp) > 2:   # exposed, not step
                            issues.append(
                                f"unresolved leading tone {name} at "
                                f"{where(starts[k])} (MIDI {tp})")
                    allp = sorted(pp for (_s, _e, p) in iv for pp in p)
                    if allp:
                        med, span = allp[len(allp) // 2], allp[-1] - allp[0]
                        if med >= 82:
                            issues.append(f"tessitura {name}: median MIDI "
                                          f"{med} sits high")
                        elif med <= 45:
                            issues.append(f"tessitura {name}: median MIDI "
                                          f"{med} sits low")
                        if span > 33:
                            issues.append(f"tessitura {name}: span {span} "
                                          f"semitones is very wide")
                # a chord one hand cannot reach unless it is rolled
                for v in sec.voices:
                    if v.drums:
                        continue
                    t = 0.0
                    for n in v.notes:
                        if n.grace:
                            continue
                        reach = (max(n.pitches) - min(n.pitches)
                                 if len(n.pitches) > 1 else 0)
                        if reach > 16 and not n.roll:
                            issues.append(
                                f"wide chord {v.name} at {where(t)}: "
                                f"spans {reach} semitones — roll it (&) or "
                                f"split it between the hands")
                        t += n.beats
            if issues and not quiet:
                print(f"[lint] section {sec_name}:")
                for line in issues:
                    print("  " + line)
            all_issues.extend(f"[{sec_name}] {i}" for i in issues)
        if not quiet:
            print(f"[lint] {len(all_issues)} finding(s)")
        return all_issues

    def report(self) -> dict:
        """Return a structured summary of the song: sections, voices,
        ranges, note density, tempo-integrated duration, and lint
        findings."""
        self._check_settings()
        order = self._playback_order(None)
        sec_secs = self._section_seconds(None)
        out: dict[str, Any] = {
            "tempo": self.tempo, "key": self.key,
            "beats_per_bar": self.beats_per_bar,
            "swing": self.swing, "sections": [], "lint": [],
        }
        for name, sec_s in zip(order, sec_secs):
            sec = self.sections[name]
            ln = sec.length_beats()
            voices = []
            for v in sec.voices:
                pitches = [p for n in v.notes for p in n.pitches]
                notes = sum(1 for n in v.notes if n.pitches and not n.grace)
                voices.append({
                    "name": v.name, "channel": v.channel,
                    "program": v.program, "notes": notes,
                    "range": ([min(pitches), max(pitches)]
                              if pitches else None),
                    "density_nps": round(notes / max(0.001, sec_s), 2),
                    **v.pitch_metrics(),
                })
            out["sections"].append({
                "name": name, "bars": sec.bar_count(ln), "key": sec.key,
                "duration_s": round(sec_s, 1),
                "pedal": sec.pedal_mode, "soft": sec.soft_pedal,
                "rubato": sec.rubato_depth, "voices": voices,
            })
        out["duration_s"] = round(sum(sec_secs), 1)
        out["lint"] = self.lint(quiet=True)
        out["rubs"] = self.rubs(quiet=True)
        return out

    def _sections(self, what: str, only) -> list[str]:
        """The sections to examine, in arrangement order, each once:
        all of them, or those `only` names."""
        names = [only] if isinstance(only, str) else list(only or [])
        for name in names:
            if name not in self.sections:
                raise CompositionError(
                    f"{what}: unknown section '{name}' — sections are "
                    f"{list(self.sections)}")
        order = self._playback_order(None)
        if names:
            order = [n for n in order if n in names] or names
        return list(dict.fromkeys(order))

    def _pedal_plan(self, sec: "Section",
                    length: float) -> list[tuple[float, float, bool]]:
        """The stretches, as (start, end, is_half) beats, in which a
        section holds the sustain pedal down: its pedal() setting and its
        notated ped, halfped, and lift marks. A section ends lifted."""
        downs: list[tuple[float, float, bool]] = []
        mode = sec.pedal_mode
        if mode:
            is_half_sec = sec.pedal_depth <= 80
            anac = sec._anacrusis_of(length)
            if isinstance(mode, (int, float)) and not isinstance(mode, bool):
                marks_l = [0.0] if anac else []
                pos = anac
                while pos < length - 1e-9:
                    marks_l.append(pos)
                    pos += float(mode)
            else:
                marks_s = {0.0} if anac else set()
                for start, beats, number, _t in sec.bar_grid(length):
                    if number >= 1:
                        marks_s.add(start)
                        if mode == "half":
                            marks_s.add(start + beats / 2)
                marks_l = sorted(m for m in marks_s if m < length - 1e-9)
            downs += [(a, b, is_half_sec)
                      for a, b in zip(marks_l, marks_l[1:] + [length])]
        down_at: float | None = None
        down_half = False
        for b, kind in sorted({(b, k) for v in sec.voices
                               for b, k in v.pedal_marks}):
            if down_at is not None and b > down_at + 1e-9:
                downs.append((down_at, b, down_half))
            if kind in ("ped", "halfped"):
                down_at = b
                down_half = kind == "halfped"
            else:
                down_at = None
        if down_at is not None:
            downs.append((down_at, length, down_half))
        return sorted(downs)

    def rubs(self, quiet: bool = False,
             only: str | list[str] | None = None,
             min_beats: float = 0.5) -> list[str]:
        """Notes of different voices a minor second, a major seventh, or a
        minor ninth apart that ring together for at least `min_beats`: the
        dissonance a listener hears, which the counterpoint checks in
        lint() do not look for. A note rings until its release, or, when
        the sustain pedal is down then, until the pedal next changes,
        following the section's pedal() setting and its notated ped and
        lift marks; a grace note counts, since under the pedal it rings
        on. Each finding names the two voices, the notes, the interval,
        and how long they sound together, located where the later note
        is struck. `only` names a section, or a list of them. Returns the
        finding strings and prints them unless quiet=True."""
        found = []
        for name in self._sections("rubs", only):
            sec = self.sections[name]
            length = sec.length_beats()
            where = sec._locator(length)
            downs = self._pedal_plan(sec, length)

            def rings_to(end):
                for a, b, is_half in downs:
                    if a - 1e-9 <= end < b - 1e-9:
                        return min(b, end + 0.75) if is_half else b
                return end

            bar_of = sec._bar_index(length)

            def label(p, n, at):
                """The pitch as written, when the note kept its spelling."""
                if n.spell and len(n.spell) == len(n.pitches):
                    letter, alter, octv = n.spell[n.pitches.index(p)]
                    return f"{letter}{_ALTER.get(alter, '')}{octv}"
                return note_name(p, sec._key_at(max(1, bar_of(at))))

            spans: list[tuple[float, float, int, str, str]] = []
            for v in sec.voices:
                if v.drums:
                    continue
                events_r: list[list[Any]] = []
                t = 0.0
                graces: list[Note] = []
                for n in v.notes:
                    if n.grace:
                        graces.append(n)
                        continue
                    if n.pitches:
                        for gi, g in enumerate(reversed(graces)):
                            events_r.append([max(0.0, t - 0.125 * (gi + 1)),
                                             0.115, g, 1.0, False])
                        last = events_r[-1] if events_r else None
                        if (last and last[4]
                                and set(last[2].pitches) == set(n.pitches)
                                and abs(last[0] + last[1] - t) < 1e-6):
                            last[1] += n.beats
                            last[3], last[4] = n.gate, n.tie
                        else:
                            events_r.append([t, n.beats, n, n.gate, n.tie])
                    graces = []
                    t += n.beats
                role = v.name.split(".", 1)[1]
                for i, (s0, beats, n_ev, gate, tie) in enumerate(events_r):
                    end = (length if tie and i == len(events_r) - 1
                           else s0 + beats * gate)
                    end = rings_to(end)
                    spans += [(s0, end, p, role, label(p, n_ev, s0))
                              for p in n_ev.pitches]
            spans.sort(key=lambda x: x[:4])
            active: list[tuple[float, float, int, str, str]] = []
            seen = set()
            for s0, e0, p, role, name0 in spans:
                active = [a for a in active if a[1] > s0 + 1e-9]
                for _s1, e1, q, other, name1 in active:
                    d = abs(p - q)
                    overlap = min(e0, e1) - s0
                    if (other == role or d not in _RUB
                            or overlap < min_beats - 1e-9):
                        continue
                    lo, hi = sorted(((q, other, name1), (p, role, name0)))
                    k = (round(s0, 4), lo[:2], hi[:2])
                    if k in seen:
                        continue
                    seen.add(k)
                    both = round(overlap, 3)
                    found.append(
                        f"[{name}] rub {lo[1]}/{hi[1]} at {where(s0)}: "
                        f"{lo[2]} against {hi[2]} ({_RUB[d]}), ringing "
                        f"together {both:g} beat{'' if both == 1 else 's'}")
                active.append((s0, e0, p, role, name0))
        if not quiet:
            for line in found:
                print("[rubs] " + line)
            print(f"[rubs] {len(found)} finding(s)")
        return found

    def find(self, frag: str, key: str | None = None,
             only: str | list[str] | None = None) -> list[dict]:
        """Every place a motif sounds: the same rhythm and the same
        intervals as `frag`, at any exact transposition, compared on each
        voice's top notes with tied notes joined. Rhythm is where the
        notes are struck, so a staccato statement, or one read from a
        performance by from_midi(), matches the motif as written. `key`
        reads the fragment, the song's key by default. Returns dicts of
        section, voice, at ('bar 3 beat 1'), and semitones, the
        transposition from `frag` as written. A statement altered in any
        interval or onset does not match, so this checks that a motif
        survived a variation intact."""
        motif = _line(frag, key or self.key)
        if not motif:
            raise CompositionError("find: the fragment has no notes")
        out = []
        for name in self._sections("find", only):
            sec = self.sections[name]
            where = sec._locator()
            for v in sec.voices:
                if v.drums:
                    continue
                line = v._line()
                for i in range(len(line) - len(motif) + 1):
                    shift = _shape_match(line[i:i + len(motif)], motif)
                    if shift is not None:
                        out.append({"section": name,
                                    "voice": v.name.split(".", 1)[1],
                                    "at": where(line[i][0]),
                                    "semitones": shift})
        return out

    def chords(self, per: str = "beat", *,
               functional: bool = False) -> list[dict]:
        """Name the harmony that sounds, so an agent can check what it
        wrote against what it meant without listening. Each section in
        arrangement order (a repeat once) is cut into windows of a beat,
        half a bar, or a bar (`per`), counted from the first downbeat so a
        pickup is its own window; every pitched voice's sounding pitch
        classes are weighed by how long they sound in the window, and the
        closest chord template (including 'quartal' and 'cluster') is
        named, with a slash bass when the lowest note is not the root.
        Runs of one chord merge. With `functional=True`, adds `written_key`,
        `key`, `roman`, `function`, and `modulated` (see roman_numerals())."""
        if per not in ("beat", "half", "bar"):
            raise CompositionError('chords: per is "beat", "half", or "bar"')
        if functional:
            return self.roman_numerals(per=per)
        out: list[dict[str, Any]] = []
        seen = set()
        for name in self._playback_order(None):
            if name in seen:
                continue
            seen.add(name)
            sec = self.sections[name]
            length = sec.length_beats()
            anac = sec._anacrusis()
            tracks: list[list[tuple[float, float, list[int]]]] = []
            for v in sec.voices:
                if v.drums:
                    continue
                t = 0.0
                track: list[tuple[float, float, list[int]]] = []
                for n in v.notes:
                    if n.grace:
                        continue
                    if n.pitches:
                        track.append((t, t + n.beats, n.pitches))
                    t += n.beats
                tracks.append(track)
            where = sec._locator(length)
            edge_set = {0.0, length}
            if per == "beat":
                k = 0
                while anac + k < length - 1e-9:
                    edge_set.add(round(anac + k, 9))
                    k += 1
            else:
                for start, beats, number, _time in sec.bar_grid(length):
                    edge_set.add(round(start, 9))
                    if per == "half" and number >= 1:
                        edge_set.add(round(start + beats / 2, 9))
            edges = sorted(edge_set)
            bar_of = sec._bar_index(length)
            # The windows rise in time and each voice's notes follow one
            # another, so each voice is read once, from where the last
            # window left it.
            first = [0] * len(tracks)
            for a, b in zip(edges, edges[1:]):
                kn = sec._key_at(max(1, bar_of(a)))
                flat = KEYS.get(_resolve_key(kn), (0, "#"))[1] == "b"
                weight = [0.0] * 12
                bass = None
                for ti, track in enumerate(tracks):
                    k = first[ti]
                    while k < len(track) and track[k][1] - a <= 1e-9:
                        k += 1                    # over before this window
                    first[ti] = k
                    while k < len(track) and track[k][0] < b:
                        s0, e0, pitches = track[k]
                        overlap = min(e0, b) - max(s0, a)
                        if overlap > 1e-9:
                            for p in pitches:
                                weight[p % 12] += overlap
                                bass = p if bass is None else min(bass, p)
                        k += 1
                chord = _name_chord(weight, bass, flat)
                if out and out[-1]["section"] == name and out[-1]["chord"] == chord:
                    out[-1]["beats"] = round(out[-1]["beats"] + b - a, 6)
                    continue
                out.append({"section": name, "at": where(a),
                            "beats": round(b - a, 6), "chord": chord})
        return out

    def roman_numerals(self, per: str = "bar", *,
                       modulations: bool = True) -> list[dict]:
        """Functional Roman-numeral analysis across windows of `per`
        ('beat', 'half', or 'bar'), tracking secondary dominants, modal
        mixture, Neapolitan and augmented-sixth chords, and (with
        `modulations=True`) Viterbi key-center modulations."""
        from ._harmony import analyze_roman
        return analyze_roman(self, per=per, modulations=modulations)

    def to_musicxml(self, path: str | None = None, *,
                    piano: bool | None = None,
                    auto_ottava: bool = False) -> str:
        """Export the song to MusicXML 4.0 (`<score-partwise version="4.0">`),
        writing compressed `.mxl` when `path` ends with '.mxl' or UTF-8 XML
        otherwise, and returning the XML string."""
        from ._musicxml import to_musicxml
        return to_musicxml(self, path=path, piano=piano,
                           auto_ottava=auto_ottava)

    @classmethod
    def from_musicxml(cls, path_or_xml: str,
                      section: str = "MusicXML") -> "Song":
        """Read a MusicXML 3.x/4.0 file (`.musicxml`, `.xml`, compressed
        `.mxl`, or raw XML string) into a `Song`."""
        from ._musicxml import from_musicxml
        return from_musicxml(cls, path_or_xml, section=section)

    def to_notation(self) -> dict[str, dict[str, str]]:
        """Decompile every section of the song back into compact,
        bar-checked scoremill notation strings `{section: {role: text}}`."""
        from ._decompile import song_to_notation
        return song_to_notation(self)

    def to_script(self) -> str:
        """Decompile the song into a standalone, runnable Python script
        reconstructing it via the public `Song` / `Section` / `Voice` API."""
        from ._decompile import song_to_script
        return song_to_script(self)

    def to_wav(self, path: str, *, sample_rate: int = 44100,
               only: str | None = None, normalize: bool = True,
               soundfont: str | None = None) -> str:
        """Synthesize the song to a 16-bit stereo PCM `.wav` file at
        `path` and return `path` (built-in multi-harmonic synthesizer
        with MPE microtonal support by default, or `fluidsynth` when
        `soundfont` names an `.sf2` file)."""
        from ._synth import to_wav
        return to_wav(self, path, sample_rate=sample_rate, only=only,
                      normalize=normalize, soundfont=soundfont)

    def audio_report(self, *, sample_rate: int = 22050,
                     only: str | None = None,
                     normalize: bool = True) -> dict[str, Any]:
        """Headlessly synthesize the song and return acoustic verification
        metrics (`peak_dbfs`, `rms_dbfs`, `crest_factor_db`,
        `dynamic_range_db`, `clipping_samples`, `silence_ratio`,
        `spectral_centroid_hz`)."""
        from ._synth import audio_report
        return audio_report(self, sample_rate=sample_rate, only=only,
                            normalize=normalize)

    def to_lilypond(self, path: str | None = None, *,
                    piano: bool | None = None,
                    auto_ottava: bool = False) -> str:
        """Engrave the song as LilyPond source: a text score that both
        diffs and typesets. Multi-voice solo piano scores (two hands, or
        three-hand/fugato/MIDI-imported layers on program 0, channel 0
        with at most four simultaneous voices per hand) fold onto a
        two-staff PianoStaff using LilyPond polyphony; pass piano=True
        to force a two-staff PianoStaff or piano=False for one staff per
        voice role. Supports transposing instruments, StaffGroup/ChoirStaff
        brackets, 8va/8vb/loco (and auto_ottava=True), cross-staff
        switching, repeat barlines with volta endings, microtonal
        quarter-tones and cent annotations, and lyric underlay."""
        from fractions import Fraction
        order = self._engraving_order()
        all_sec_names: list[str] = []
        for sname in order:
            if sname not in self.sections:
                raise CompositionError(
                    f"unknown section '{sname}' — sections are "
                    f"{list(self.sections)}")
            if sname not in all_sec_names:
                all_sec_names.append(sname)
            for en in self.sections[sname].repeat_endings:
                if en not in self.sections:
                    raise CompositionError(
                        f"section '{sname}' repeat ending '{en}' does not "
                        f"exist in song sections")
                if en not in all_sec_names:
                    all_sec_names.append(en)

        plain = {Fraction(4) / 2 ** k for k in range(8)}   # whole .. 128th
        roles: list[str] = []
        drum_roles: set[str] = set()
        for name in all_sec_names:
            for v in self.sections[name].voices:
                r = _base_role(v.name.split(".", 1)[1])
                if r not in roles:
                    roles.append(r)
                if v.drums:
                    drum_roles.add(r)

        has_staff_switches = any(
            v.staff_switches
            for name in all_sec_names
            for v in self.sections[name].voices
        )
        has_orchestral_or_vocal = bool(self._staff_groups) or any(
            v.written_transpose != 0 or bool(v.lyric_syllables)
            for name in all_sec_names
            for v in self.sections[name].voices
        )

        def dur_of(b):
            return _LY_DUR.get(round(float(b), 6))

        def length(b):
            """A LilyPond length for b beats: one (dotted) value, else a
            count of the longest plain value that divides it."""
            if dur_of(b):
                return dur_of(b)
            f = Fraction(b).limit_denominator(64)
            unit = Fraction(4)
            if abs(float(f) - b) <= 1e-5:
                while unit >= Fraction(1, 16) and f % unit:
                    unit /= 2
                if unit >= Fraction(1, 16):
                    return f"{dur_of(unit)}*{f / unit}"
            raise CompositionError(
                f"to_lilypond: a note of {b:g} beats has no written form "
                f"— give raw Note objects lengths the notation can write")

        def pieces(b):
            """Written values summing to b beats, longest first, when b is
            a sum of plain and dotted values (a long chord in an odd meter,
            a rest before an onset anchor); None otherwise."""
            f = Fraction(b).limit_denominator(64)
            if abs(float(f) - b) > 1e-5:
                return None
            out = []
            for val in sorted(_LY_DUR, reverse=True):
                while f >= Fraction(val):
                    out.append(_LY_DUR[val])
                    f -= Fraction(val)
            return out if f == 0 else None

        def tuplet(b):
            """(group size, written value, ratio denominator) for tuplet
            members of b beats, or None when b is not a single tuplet
            value."""
            fb = Fraction(b).limit_denominator(64)
            if abs(float(fb) - b) > 1e-5:
                return None
            w = Fraction(4)
            while w / 2 >= fb:
                w /= 2
            for size in range(2, 65):
                den = fb * size / w
                if dur_of(fb * size) and dur_of(w) and den.denominator == 1:
                    return size, dur_of(w), den.numerator
            return None

        def key_cmd(kn):
            minor = kn.endswith("m")
            base = kn[:-1] if minor else kn
            root = (base[0].lower()
                    + base[1:].replace("#", "s").replace("b", "f"))
            return f"\\key {root} \\{'minor' if minor else 'major'} "

        def head(kn, ts, drums, t_semi=0):
            n, d = ts.split("/")
            if drums:
                return f"\\time {n}/{d} "
            w_kn = _transpose_key(kn, -t_semi) if t_semi else kn
            return f"{key_cmd(w_kn)}\\time {n}/{d} "

        def _apply_quarter_tone(ly_p: str, cent: float) -> tuple[str, str]:
            """Apply native LilyPond english quarter-tone inflection when
            `cent` is +-50c, or return a cent markup annotation."""
            if abs(cent) <= 1e-4:
                return ly_p, ""
            m_ly = re.match(r"^([a-g])(s*|f*)([',]*)$", ly_p)
            if m_ly and abs(abs(cent) - 50.0) <= 0.05:
                lt_s, acc_s, oct_s = m_ly.group(1), m_ly.group(2), m_ly.group(3)
                q_map_up = {"": "qs", "s": "sqs", "f": "qf"}
                q_map_dn = {"": "qf", "f": "fqf", "s": "qs"}
                q_tbl = q_map_up if cent > 0 else q_map_dn
                if acc_s in q_tbl:
                    return f"{lt_s}{q_tbl[acc_s]}{oct_s}", ""
            c_fmt = f"{cent:+.1f}".rstrip("0").rstrip(".") + "c"
            return ly_p, c_fmt

        def pitch_names_and_cents(n, flat, t_semi=0):
            """Written LilyPond pitch strings and any non-quarter-tone cent
            annotations for note `n`, low to high."""
            ordered = sorted(
                range(len(n.pitches)),
                key=lambda idx_p: (
                    n.pitches[idx_p],
                    n.cents[idx_p]
                    if (n.cents and len(n.cents) == len(n.pitches))
                    else 0.0,
                ),
            )
            names_out: list[str] = []
            c_tags: list[str] = []
            for idx_p in ordered:
                p = n.pitches[idx_p]
                sp = (n.spell[idx_p]
                      if (n.spell and len(n.spell) == len(n.pitches))
                      else None)
                wp, wsp = _transpose_spelled(p, sp, -t_semi)
                base_ly = (_ly_spelled(*wsp) if wsp is not None
                           else _ly_pitch(wp, flat))
                cent = (n.cents[idx_p]
                        if (n.cents and len(n.cents) == len(n.pitches))
                        else 0.0)
                adj_ly, c_tag = _apply_quarter_tone(base_ly, cent)
                names_out.append(adj_ly)
                if c_tag:
                    c_tags.append(c_tag)
            return names_out, c_tags

        def pitch_names(n, flat, t_semi=0):
            return pitch_names_and_cents(n, flat, t_semi)[0]

        def note_str(n, flat, drums, t_semi=0):
            if drums:
                missing = [p for p in n.pitches if p not in _LY_DRUM]
                if missing:
                    raise CompositionError(
                        f"to_lilypond: no drum name for MIDI {missing[0]}")
                names = [_LY_DRUM[p] for p in sorted(n.pitches)]
            else:
                names = pitch_names(n, flat, t_semi)
            return names[0] if len(names) == 1 else "<" + " ".join(names) + ">"

        def marks(n, flat=False, drums=False, t_semi=0):
            """(attack, release): accents, tenuto, staccato, arpeggio, and
            non-quarter-tone microtonal cent markup sit on the first written
            value of a note, a fermata on its last."""
            attack = "".join(a for m, a in ((">", "->"), ("_", "--"))
                             if m in n.marks)
            if n.gate <= 0.5:
                attack += "-."
            if n.roll and len(n.pitches) > 1:
                attack += "\\arpeggio"
            if not drums and n.cents:
                _nms, c_tags = pitch_names_and_cents(n, flat, t_semi)
                if c_tags:
                    lbl = "/".join(c_tags)
                    attack += f'^\\markup {{ \\tiny {_ly_string(lbl)} }}'
            return attack, ("\\fermata" if n.hold else "")

        def cues(sec_name, sec):
            """Beat -> [word, metronome mark] for the section: a step
            change as a metronome mark, a ramp as rit. or accel., both
            in one mark where they start together."""
            length = sec.length_beats()
            beat_of = sec._bar_beat(length)
            bpm_at, _has_plan = self._base_bpm_fn(
                sec_name, sec._bar_position(length))
            marks_at: dict[float, list[str]] = {}
            last_metro = None
            for bar, bpm in sorted((bar, bpm) for (sn, bar), bpm
                                   in self._tempo_changes.items()
                                   if sn == sec_name):
                metro = f"4 = {int(round(bpm))}"
                if metro != last_metro:
                    b = round(beat_of(bar), 6)
                    marks_at.setdefault(b, ["", ""])[1] = metro
                    last_metro = metro
            for sn, f, t, bpm in self._ramps:
                if sn == sec_name:
                    b = round(beat_of(f), 6)
                    if t <= f:               # a ramp of no length is a step
                        marks_at.setdefault(b, ["", ""])[1] = (
                            f"4 = {int(round(bpm))}")
                        continue
                    # against the tempo in force where the ramp begins
                    was = bpm_at(round(b * TPB))
                    if abs(bpm - was) > 1e-9:
                        word = "rit." if bpm < was else "accel."
                        marks_at.setdefault(b, ["", ""])[0] = f'"{word}"'
            return marks_at

        tempo_marks, shown = [], None
        for name in order:
            sec = self.sections[name]
            sec_len = sec.length_beats()
            bpm_at = self._base_bpm_fn(name, sec._bar_position(sec_len))[0]
            at = cues(name, sec)
            opening = bpm_at(0)
            if shown is None or abs(opening - shown) > 1e-9:
                metro = f"4 = {int(round(opening))}"
                at.setdefault(0.0, ["", ""])[1] = metro
                first = round(sec._anacrusis_of(sec_len), 6)
                if first and at.get(first) == ["", metro]:
                    del at[first]            # said once, before the pickup
            shown = bpm_at(round(sec_len * TPB))
            tempo_marks.append({b: "\\tempo " + " ".join(x for x in m if x)
                                + " " for b, m in at.items()})

        def meter_marks(sec, grid):
            """Beat -> \\time command where the meter changes inside the
            section (the section's opening meter is in its head)."""
            marks_at, prev = {}, sec.time_sig
            for start, _beats, number, sig in grid:
                if number >= 1 and sig != prev:
                    marks_at[start] = f"\\time {sig} "
                prev = sig if number >= 1 else prev
            return marks_at

        def key_marks(sec, grid, drums, t_semi=0):
            """Beat -> (\\key command, flat) where the key changes inside
            the section (the section's opening key is in its head)."""
            if drums:
                return {}
            marks_at, prev = {}, sec._key_at(1)
            for start, _beats, number, _sig in grid:
                if number >= 1:
                    kn = sec._key_at(number)
                    if kn != prev:
                        w_kn = _transpose_key(kn, -t_semi) if t_semi else kn
                        fl = KEYS.get(_resolve_key(w_kn), (0, "#"))[1] == "b"
                        marks_at[start] = (key_cmd(w_kn), fl)
                        prev = kn
            return marks_at

        def compute_auto_ottavas(v_obj: Voice) -> list[tuple[float, int]]:
            if v_obj.ottavas or v_obj.drums or not auto_ottava:
                return list(v_obj.ottavas)
            t_semi = v_obj.written_transpose
            cur_o = 0
            pos_b = 0.0
            res: list[tuple[float, int]] = []
            for n in v_obj.notes:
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

        def one_tuplet(fb):
            """(open, dur, close) for a single tuplet note of fb beats,
            when fb has a written tuplet form; else None."""
            w = Fraction(4)
            while w / 2 >= fb and w >= Fraction(1, 32):
                w /= 2
            if not dur_of(w):
                return None
            for size in range(2, 65):
                den = fb * size / w
                if dur_of(fb * size) and den.denominator == 1:
                    return (f"\\tuplet {size}/{den.numerator} {{ ",
                            dur_of(w), " }")
            return None

        def atoms(b):
            """[(open, dur, close), ...] summing to b beats: plain and
            dotted values, a single tuplet note, or plain/dotted values
            tied to a tuplet tail."""
            d = dur_of(b)
            if d:
                return [("", d, "")]
            ps = pieces(b)
            if ps:
                return [("", x, "") for x in ps]
            fb = Fraction(b).limit_denominator(64)
            if abs(float(fb) - b) > 1e-5:
                return [("", length(b), "")]
            single = one_tuplet(fb)
            if single:
                return [single]
            for j in range(1, min(64, int(fb * fb.denominator))):
                rem = Fraction(j, fb.denominator)
                head_ps = pieces(fb - rem)
                tail = one_tuplet(rem) if head_ps else None
                if head_ps and tail:
                    return [("", x, "") for x in head_ps] + [tail]
            return [("", length(b), "")]

        def tuplet_ratio(members, span):
            if dur_of(span / members):
                return None
            for m in (list(range(members - 1, 0, -1))
                      + list(range(members + 1, 4 * members + 1))):
                if span / m in plain:
                    return m, span / m
            for m in range(1, 4 * members + 1):
                if dur_of(span / m):
                    return m, span / m
            raise CompositionError(
                f"to_lilypond: {members} tuplet members in {float(span):g} "
                f"beats have no written form")

        def body(v, flat, tempo_at, meters_at, keys_at, bars, last_section):
            out, grace, notes, i, pos = [], [], v.notes, 0, 0.0
            t_semi = v.written_transpose
            pedal = sorted(v.pedal_marks)
            ott_q = sorted(compute_auto_ottavas(v))
            stf_q = sorted(v.staff_switches)
            cur_ott = 0
            down = False
            tempo_at = dict(tempo_at)
            meters_at = dict(meters_at)
            keys_at = dict(keys_at)

            def before(at):
                """Key, meter, tempo, ottava, and staff-switch marks due
                at beat `at`, emitted ahead of a note."""
                nonlocal flat, cur_ott
                ks = []
                for b in sorted(b for b in keys_at if b <= at + 1e-9):
                    cmd, flat = keys_at.pop(b)
                    ks.append(cmd)
                s = "".join(ks) + "".join(
                    meters_at.pop(b) for b in
                    sorted(b for b in meters_at if b <= at + 1e-9))
                due = sorted(b for b in tempo_at if b <= at + 1e-9)
                s += "".join(tempo_at.pop(b) for b in due)
                while stf_q and stf_q[0][0] <= at + 1e-9:
                    _sb, sv = stf_q.pop(0)
                    target_st = "rh" if sv == "up" else "lh"
                    s += f'\\change Staff = "{target_st}" '
                while ott_q and ott_q[0][0] <= at + 1e-9:
                    _ob, ov = ott_q.pop(0)
                    s += f"\\ottava #{ov} "
                    cur_ott = ov
                return s

            def segments(at, beats):
                """[at, at + beats) cut at the barlines inside it, as
                (start, length) pieces."""
                cuts = [b for b in bars if at + 1e-9 < b < at + beats - 1e-9]
                out_, s = [], at
                for c in cuts + [at + beats]:
                    out_.append((s, c - s))
                    s = c
                return out_

            def held(text, at, beats, first, last, tie_out):
                vals = []
                for s, ln in segments(at, beats):
                    for k, (op, x, cl) in enumerate(atoms(ln)):
                        vals.append((before(s) if k == 0 else "",
                                     op, text(flat), x, cl))
                return " ".join(
                    lead + op + t + x + (first if k == 0 else "")
                    + (last if k == len(vals) - 1 else "")
                    + ("~" if k < len(vals) - 1 or tie_out else "") + cl
                    for k, (lead, op, t, x, cl) in enumerate(vals))

            def silent(at, beats, first):
                vals = []
                for s, ln in segments(at, beats):
                    for k, (op, x, cl) in enumerate(atoms(ln)):
                        vals.append((before(s) if k == 0 else "", op, x, cl))
                return " ".join(lead + op + "r" + x
                                + (first if k == 0 else "") + cl
                                for k, (lead, op, x, cl) in enumerate(vals))

            def group(idxs, level, scale):
                nonlocal pos
                _gid, members, span = notes[idxs[0]].tup[level]
                span_w = Fraction(span).limit_denominator(4096) / scale
                ratio = tuplet_ratio(members, span_w)
                inner = scale if ratio is None else scale * Fraction(
                    ratio[0], members)
                parts, k = [], 0
                while k < len(idxs):
                    j = idxs[k]
                    g = notes[j]
                    if len(g.tup) > level + 1:
                        sub_id = g.tup[level + 1][0]
                        sub = [x for x in idxs[k:] if len(notes[x].tup)
                               > level + 1 and notes[x].tup[level + 1][0]
                               == sub_id]
                        parts.append(group(sub, level + 1, inner))
                        k += len(sub)
                        continue
                    wd = dur_of(Fraction(g.beats).limit_denominator(4096)
                                / inner)
                    if wd is None:
                        raise CompositionError(
                            f"to_lilypond: a tuplet member of {g.beats:g} "
                            f"beats has no written form")
                    lead = before(pos)
                    parts.append(
                        lead + (("r" + wd) if not g.pitches
                                else note_str(g, flat, v.drums, t_semi) + wd)
                        + slur_mark(j, True) + after(j, pos)
                        + slur_mark(j, False) + ("~" if g.tie else ""))
                    pos += g.beats
                    k += 1
                if ratio is None:
                    return " ".join(parts)
                return (f"\\tuplet {members}/{ratio[0]} {{ "
                        + " ".join(parts) + " }")

            def slur_mark(idx_n: int, opening: bool) -> str:
                if opening:
                    return "(" if idx_n in v.slurs else ""
                return ")" if idx_n in v.slur_ends else ""

            def after(j, at):
                nonlocal down
                s = ""
                if j in v.dyn_marks:
                    s += "\\" + v.dyn_marks[j]
                if j in v.hairpins:
                    s += "\\" + v.hairpins[j]
                while pedal and pedal[0][0] <= at + 1e-9:
                    _b, kind = pedal.pop(0)
                    if kind in ("ped", "halfped"):
                        half_tag = ('^\\markup { \\italic "1/2 ped." }'
                                    if kind == "halfped" else "")
                        s += (("\\sustainOff\\sustainOn" if down
                               else "\\sustainOn") + half_tag)
                    elif down:
                        s += "\\sustainOff"
                    down = kind in ("ped", "halfped")
                return s

            while i < len(notes):
                n = notes[i]
                if n.grace:
                    grace.append(pitch_names(n, flat, t_semi)[0] + "8")
                    i += 1
                    continue
                if grace:
                    out.append(before(pos) + "\\grace { " + " ".join(grace)
                               + " }")
                    grace = []
                if n.trill and n.pitches:
                    j, total = i, 0.0
                    while j < len(notes):
                        total += notes[j].beats
                        if _ornament(notes[j].marks) is not None:
                            break
                        j += 1
                    last_note = notes[min(j, len(notes) - 1)]
                    attack, release = (
                        ("", "") if v.drums
                        else marks(last_note, flat, v.drums, t_semi)
                    )
                    sl_open = slur_mark(i, True)
                    sl_close = (
                        ")" if (j in v.slur_ends or i in v.slur_ends) else ""
                    )
                    orn_info = _ornament(last_note.marks) or ("trill", "")
                    okind, tacc = orn_info
                    orn_cmd = {
                        "trill": "\\trill",
                        "prall": "\\prall",
                        "mordent": "\\mordent",
                        "turn": "\\turn",
                    }[okind]
                    if (okind == "trill" and tacc
                            and i + 1 < len(notes) and notes[i + 1].pitches):
                        aux = pitch_names(notes[i + 1], flat, t_semi)[0]
                        trilled = held(
                            lambda fl, ln_n=last_note: "\\pitchedTrill "
                            + pitch_names(ln_n, fl, t_semi)[0],
                            pos, total,
                            sl_open + attack + after(i, pos)
                            + f"\\startTrillSpan {aux}",
                            release + sl_close, last_note.tie)
                        out.append(trilled + " s1*0\\stopTrillSpan")
                    else:
                        out.append(held(
                            lambda fl, ln_n=last_note: pitch_names(
                                ln_n, fl, t_semi)[0],
                            pos, total,
                            sl_open + attack + after(i, pos) + orn_cmd,
                            release + sl_close, last_note.tie))
                    pos += total
                    i = j + 1
                    continue
                if n.tup:
                    gid = n.tup[0][0]
                    idxs = []
                    while (i < len(notes) and notes[i].tup
                           and notes[i].tup[0][0] == gid):
                        idxs.append(i)
                        i += 1
                    out.append(before(pos) + group(idxs, 0, Fraction(1)))
                    continue
                d = dur_of(n.beats)
                tup_info = (tuplet(n.beats) if not d
                            and pieces(n.beats) is None and not any(
                                pos + 1e-9 < b < pos + n.beats - 1e-9
                                for b in bars) else None)
                if tup_info is not None:
                    b = n.beats
                    size, wd, den = tup_info
                    grp = []
                    while (i < len(notes) and not notes[i].grace
                           and not notes[i].tup
                           and abs(notes[i].beats - b) < 1e-9):
                        grp.append((i, notes[i]))
                        i += 1
                    for k in range(0, len(grp), size):
                        pre = before(pos)
                        inner = []
                        for j, g in grp[k:k + size]:
                            lead = before(pos)
                            inner.append(
                                lead + (("r" + wd) if not g.pitches
                                        else note_str(g, flat, v.drums, t_semi)
                                        + wd)
                                + slur_mark(j, True) + after(j, pos)
                                + slur_mark(j, False) + ("~" if g.tie else ""))
                            pos += b
                        out.append(pre + f"\\tuplet {size}/{den} {{ "
                                   + " ".join(inner) + " }")
                    continue
                if not n.pitches:
                    out.append(silent(pos, n.beats, after(i, pos)))
                else:
                    attack, release = (
                        ("", "") if v.drums
                        else marks(n, flat, v.drums, t_semi)
                    )
                    out.append(held(
                        lambda fl, n=n: note_str(n, fl, v.drums, t_semi),
                        pos, n.beats,
                        slur_mark(i, True) + attack + after(i, pos),
                        release + slur_mark(i, False), n.tie))
                pos += n.beats
                i += 1
            while ott_q and ott_q[0][0] <= pos + 1e-9:
                _ob, ov = ott_q.pop(0)
                out.append(f"\\ottava #{ov}")
                cur_ott = ov
            if cur_ott != 0:
                out.append("\\ottava #0")
            if v.hairpins and max(v.hairpins) < len(notes) and not any(
                    max(v.hairpins) < d < len(notes) for d in v.dyn_marks):
                out.append("s1*0\\!")
            if down and not last_section:
                out.append("s1*0\\sustainOff")
            return " ".join(out)

        _UPPER_ROLES = {"rh", "right", "treble", "soprano", "sop", "piccolo",
                        "picc", "filigree", "fil", "hi", "top", "sparkle",
                        "galop", "bells", "bell", "cimbalom", "wave"}
        _LOWER_ROLES = {"lh", "left", "bass", "lo", "low", "counter",
                        "trombone", "baritone", "aria"}
        _VOICE_CMDS = ("\\voiceOne ", "\\voiceTwo ", "\\voiceThree ",
                       "\\voiceFour ")

        def voice_median(v):
            ps = sorted(p for n in v.notes for p in n.pitches)
            return ps[len(ps) // 2] if ps else None

        def split_hands(sec):
            """Partition a section's non-drum voices into (upper, lower)
            grand-staff lists, sorted high-to-low within each hand."""
            up, lo = [], []
            for v in sec.voices:
                if v.drums:
                    continue
                raw_role = v.name.split(".", 1)[1]
                if "__" in raw_role and not any(n.pitches for n in v.notes):
                    continue
                role = _base_role(raw_role).lower()
                base = re.sub(r"\d+_*$", "", role)
                med = voice_median(v)
                if base in _UPPER_ROLES:
                    up.append((med, v))
                elif base in _LOWER_ROLES:
                    lo.append((med, v))
                elif base == "alto":
                    (up if med is None or med >= 55 else lo).append((med, v))
                else:
                    (up if (med if med is not None else 60) >= 57
                     else lo).append((med, v))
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

        def silent_section(anac, grid, keys_at, meters_at):
            rests = [f"R{length(anac)}"] if anac else []
            run, count = None, 0
            for start, beats, number, _time in grid:
                if number < 1:
                    continue
                mark = ((keys_at[start][0] if start in keys_at else "")
                        + meters_at.get(start, ""))
                if run is not None and (mark or beats != run[1]):
                    rests.append(run[0] + f"R{length(run[1])}"
                                 + (f"*{count}" if count > 1 else ""))
                    run, count = None, 0
                if run is None:
                    run = (mark, beats)
                count += 1
            if run is not None:
                rests.append(run[0] + f"R{length(run[1])}"
                             + (f"*{count}" if count > 1 else ""))
            return " ".join(rests)

        def render_voices_block(vs_list, sec, t_at, drums, t_semi, last_sec):
            kn = sec._key_at(1)
            w_kn = _transpose_key(kn, -t_semi) if t_semi else kn
            flat = KEYS.get(_resolve_key(w_kn), (0, "#"))[1] == "b"
            sec_len = sec.length_beats()
            grid = sec.bar_grid(sec_len)
            anac = sec._anacrusis_of(sec_len)
            meters_at = meter_marks(sec, grid)
            keys_at = key_marks(sec, grid, drums, t_semi)
            bars_g = [g[0] for g in grid if g[0] > 0]
            hdr = head(kn, sec.time_sig, drums, t_semi)
            if anac:
                hdr += f"\\partial {length(anac)} "
            if not vs_list:
                lead = "".join(t_at[b] for b in sorted(t_at))
                music = lead + silent_section(anac, grid, keys_at, meters_at)
            elif len(vs_list) == 1:
                music = body(vs_list[0], flat, t_at, meters_at, keys_at,
                             bars_g, last_sec)
            else:
                sub_b = []
                for vi, rv in enumerate(vs_list):
                    vt = t_at if vi == 0 else {}
                    vm = meters_at if vi == 0 else {}
                    vk = (keys_at if vi == 0
                          else {b: ("", fl)
                                for b, (_c, fl) in keys_at.items()})
                    vcmd = _VOICE_CMDS[min(vi, len(_VOICE_CMDS) - 1)]
                    vb = body(rv, flat, vt, vm, vk, bars_g, last_sec)
                    prefix = "" if vi == 0 else "\\new Voice "
                    sub_b.append(f"{prefix}{{ {vcmd}{vb} }}")
                music = "<< " + " ".join(sub_b) + " >> \\oneVoice"
            return hdr, music

        pitched_voices = [v for name in all_sec_names
                          for v in self.sections[name].voices if not v.drums]
        fold_piano = False
        if piano is True:
            fold_piano = bool(pitched_voices)
        elif (piano is None and not has_orchestral_or_vocal
              and not drum_roles and len(roles) > 2
              and pitched_voices
              and all(v.program == 0 and v.channel == 0
                      for v in pitched_voices)):
            splits = [split_hands(self.sections[n]) for n in set(all_sec_names)]
            base_roles = {re.sub(r"\d+_*$", "", r.lower()) for r in roles}
            known_piano = base_roles <= (
                _UPPER_ROLES | _LOWER_ROLES
                | {"alto", "tenor", "voice", "melody", "song", "chant",
                   "harp", "ch", "t"})
            cap = 64 if known_piano else 4
            fold_piano = (any(lo for _up, lo in splits)
                          and all(len(up) <= cap and len(lo) <= cap
                                  for up, lo in splits))

        staves: list[str] = []
        if fold_piano:
            hand_parts: list[list[str]] = [[], []]
            for index, name in enumerate(order):
                sec = self.sections[name]
                last_sec = (index == len(order) - 1
                            and not sec.repeat_endings)
                up, lo = split_hands(sec)
                tempo_hand = 0 if up else 1
                for h_idx, hv in enumerate((up, lo)):
                    t_at = (tempo_marks[index]
                            if (h_idx == tempo_hand and (hv or not (up or lo)))
                            else {})
                    hdr, music = render_voices_block(
                        hv, sec, t_at, False, 0, last_sec
                    )
                    if sec.repeat_times > 1:
                        seg = f"{hdr}\\repeat volta {sec.repeat_times} {{ {music} }}"
                        if sec.repeat_endings:
                            alts: list[str] = []
                            end_bar = max(1, int(sec.bar_count()))
                            prev_k = sec._key_at(end_bar)
                            prev_t = sec._meter_at(end_bar)[1]
                            for ei, ename in enumerate(sec.repeat_endings):
                                esec = self.sections[ename]
                                eup, elo = split_hands(esec)
                                ehv = (eup, elo)[h_idx]
                                elast = (index == len(order) - 1
                                         and ei == len(sec.repeat_endings) - 1)
                                ehdr, emusic = render_voices_block(
                                    ehv, esec, {}, False, 0, elast
                                )
                                need_eh = (esec._key_at(1) != prev_k
                                           or esec.time_sig != prev_t)
                                alts.append(
                                    f"{{ {(ehdr if need_eh else '')}{emusic} }}"
                                )
                            seg += " \\alternative { " + " ".join(alts) + " }"
                    else:
                        seg = hdr + music
                    hand_parts[h_idx].append(seg)
            rh_ctx = ' = "rh"' if has_staff_switches else ""
            lh_ctx = ' = "lh"' if has_staff_switches else ""
            piano_pair = [
                f'  \\new Staff{rh_ctx} \\with {{ instrumentName = "rh" }} {{\n'
                '    ' + " ".join(hand_parts[0]) + "\n  }",
                f'  \\new Staff{lh_ctx} \\with {{ instrumentName = "lh" }} {{\n'
                '    \\clef bass ' + " ".join(hand_parts[1]) + "\n  }",
            ]
            staves.append(
                "  \\new PianoStaff <<\n"
                + "\n".join("  " + x.replace("\n", "\n  ")
                            for x in piano_pair)
                + "\n  >>")
            iter_roles = [r for r in roles if r in drum_roles]
        else:
            iter_roles = roles

        def count_struck_notes(v_obj: Voice | None) -> int:
            if v_obj is None:
                return 0
            from ._decompile import _collapse_events
            evs = _collapse_events(v_obj)
            cnt = 0
            prev_tie = False
            for ev in evs:
                has_p = bool(ev["pitches"])
                if has_p and not prev_tie:
                    cnt += 1
                prev_tie = has_p and bool(ev["tie"])
            return cnt

        role_staves: dict[str, str] = {}
        for role in iter_roles:
            drums = role in drum_roles
            sample_v = next(
                (x for sn in all_sec_names
                 for x in self.sections[sn].voices
                 if _base_role(x.name.split(".", 1)[1]) == role),
                None,
            )
            t_semi = sample_v.written_transpose if (sample_v and not drums) else 0
            parts = []
            has_any_lyrics = (not drums) and any(
                bool(x.lyric_syllables)
                for sn in all_sec_names
                for x in self.sections[sn].voices
                if _base_role(x.name.split(".", 1)[1]) == role
            )
            lyric_tokens: list[str] = []

            for index, name in enumerate(order):
                sec = self.sections[name]
                role_vs = [
                    x for x in sec.voices
                    if _base_role(x.name.split(".", 1)[1]) == role
                    and ("__" not in x.name or any(n.pitches for n in x.notes))
                ]
                carrier = (None if fold_piano else next(
                    (r for r in iter_roles
                     if any(_base_role(x.name.split(".", 1)[1]) == r
                            for x in sec.voices)),
                    None,
                ))
                t_at = tempo_marks[index] if role == carrier else {}
                last_sec = (index == len(order) - 1
                            and not sec.repeat_endings)
                hdr, music = render_voices_block(
                    role_vs, sec, t_at, drums, t_semi, last_sec
                )
                if has_any_lyrics:
                    pv = role_vs[0] if role_vs else None
                    if pv and pv.lyric_syllables:
                        lyric_tokens.extend(
                            _ly_lyric_token(s, k)
                            for s, k in pv.lyric_syllables
                        )
                    else:
                        lyric_tokens.extend(["_"] * count_struck_notes(pv))

                if sec.repeat_times > 1:
                    seg = f"{hdr}\\repeat volta {sec.repeat_times} {{ {music} }}"
                    if sec.repeat_endings:
                        alts_r: list[str] = []
                        end_bar = max(1, int(sec.bar_count()))
                        prev_k = sec._key_at(end_bar)
                        prev_t = sec._meter_at(end_bar)[1]
                        for ei, ename in enumerate(sec.repeat_endings):
                            esec = self.sections[ename]
                            erole_vs = [
                                x for x in esec.voices
                                if _base_role(x.name.split(".", 1)[1]) == role
                                and ("__" not in x.name
                                     or any(n.pitches for n in x.notes))
                            ]
                            elast = (index == len(order) - 1
                                     and ei == len(sec.repeat_endings) - 1)
                            ehdr, emusic = render_voices_block(
                                erole_vs, esec, {}, drums, t_semi, elast
                            )
                            need_eh = (esec._key_at(1) != prev_k
                                       or esec.time_sig != prev_t)
                            alts_r.append(
                                f"{{ {(ehdr if need_eh else '')}{emusic} }}"
                            )
                            if has_any_lyrics:
                                epv = erole_vs[0] if erole_vs else None
                                if epv and epv.lyric_syllables:
                                    lyric_tokens.extend(
                                        _ly_lyric_token(s, k)
                                        for s, k in epv.lyric_syllables
                                    )
                                else:
                                    lyric_tokens.extend(
                                        ["_"] * count_struck_notes(epv)
                                    )
                        seg += " \\alternative { " + " ".join(alts_r) + " }"
                else:
                    seg = hdr + music
                parts.append(seg)

            kind, mode = ("DrumStaff", "\\drummode ") if drums else ("Staff", "")
            sounded = sorted(p - t_semi for name in all_sec_names
                             for x in self.sections[name].voices
                             if _base_role(x.name.split(".", 1)[1]) == role
                             for n in x.notes for p in n.pitches)
            clef = ("\\clef bass " if not drums and sounded
                    and sounded[len(sounded) // 2] < 57 else "")
            trans_cmd = ""
            if t_semi:
                fl_c = (60 + t_semi) % 12 in (1, 3, 6, 8, 10)
                trans_cmd = f"\\transposition {_ly_pitch(60 + t_semi, fl_c)} "
            ctx_id = ""
            if has_staff_switches and not fold_piano and len(iter_roles) == 2:
                ctx_id = ' = "rh"' if role == iter_roles[0] else ' = "lh"'
            staff_block = (
                f'  \\new {kind}{ctx_id} \\with {{ instrumentName = '
                f'{_ly_string(role)} }} {mode}{{\n'
                f'    {clef}{trans_cmd}' + " ".join(parts) + "\n  }"
            )
            if has_any_lyrics and lyric_tokens:
                staff_block += (
                    "\n  \\addlyrics { " + " ".join(lyric_tokens) + " }"
                )
            role_staves[role] = staff_block

        if self._staff_groups and not fold_piano:
            emitted: set[str] = set()
            group_by_first: dict[str, list[tuple[str, list[str], str]]] = {}
            for gname, groles, gbracket in self._staff_groups:
                present = [r for r in groles if r in role_staves]
                if present:
                    group_by_first.setdefault(present[0], []).append(
                        (gname, present, gbracket)
                    )
            for role in iter_roles:
                if role in group_by_first:
                    for gname, present, gbracket in group_by_first[role]:
                        fresh = [r for r in present if r not in emitted]
                        if not fresh:
                            continue
                        g_cmd = {
                            "choir": "ChoirStaff",
                            "brace": "GrandStaff",
                            "grand": "GrandStaff",
                        }.get(gbracket, "StaffGroup")
                        delim = (
                            " systemStartDelimiter = #'SystemStartBar"
                            if gbracket == "none" else ""
                        )
                        inner_s = "\n".join(
                            "  " + role_staves[r].replace("\n", "\n  ")
                            for r in fresh
                        )
                        staves.append(
                            f"  \\new {g_cmd} \\with {{ instrumentName = "
                            f"{_ly_string(gname)}{delim} }} <<\n"
                            f"{inner_s}\n  >>"
                        )
                        emitted.update(fresh)
                if role not in emitted and role in role_staves:
                    staves.append(role_staves[role])
                    emitted.add(role)
        else:
            for role in iter_roles:
                staves.append(role_staves[role])

        # two pitched staves and nothing else are one piano's two hands
        if (not fold_piano and not has_orchestral_or_vocal
                and piano is not False and len(staves) == 2
                and not drum_roles):
            staves = ["  \\new PianoStaff <<\n"
                      + "\n".join("  " + x.replace("\n", "\n  ") for x in staves)
                      + "\n  >>"]

        header = ""
        if self.title or self.composer:
            header = ("\\header {\n"
                      + (f"  title = {_ly_string(self.title)}\n"
                         if self.title else "")
                      + (f"  composer = {_ly_string(self.composer)}\n"
                         if self.composer else "")
                      + "}\n\n")
        src = ('\\version "2.24.0"\n\\language "english"\n\n' + header
               + "\\score {\n  <<\n"
               + "\n".join(staves) + "\n  >>\n  \\layout { }\n}\n")
        if path:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(src)
        return src

    def describe(self) -> None:
        order = self.order or list(self.sections)
        feats = []
        if abs(self.swing - 0.5) > 1e-6:
            feats.append(f"swing={self.swing}")
        if self.humanize:
            feats.append(f"humanize={self.humanize}")
        if self.expressive:
            feats.append("expressive")
        print(f"Song: {self.tempo}bpm, {self.beats_per_bar}-beat bars, "
              f"key {self.key}" + (f"  [{', '.join(feats)}]" if feats else ""))
        for name in order:
            sec = self.sections[name]
            ln = sec.length_beats()
            extras = []
            if sec.key:
                extras.append(f"key={sec.key}")
            if sec.bpb != self.beats_per_bar:
                extras.append(f"{sec.bpb}-beat bars")
            if sec.meters:
                extras.append("meters " + ", ".join(
                    f"{t} at bar {b}" for b, t in sorted(sec.meters.items())))
            if sec.keys:
                extras.append("keys " + ", ".join(
                    f"{k} at bar {b}" for b, k in sorted(sec.keys.items())))
            if sec.pedal_mode:
                extras.append(f"pedal={sec.pedal_mode}")
            if sec.soft_pedal:
                extras.append("soft")
            if sec.rubato_depth:
                extras.append(f"rubato={sec.rubato_depth}")
            if sec.swing_amount is not None:
                extras.append(f"swing={sec.swing_amount}")
            chans = {v.channel for v in sec.voices}
            if chans != {0}:
                extras.append(f"channels={sorted(chans)}")
            print(f"  [{name}] {sec.bar_count(ln):.1f} bars, "
                  f"{len(sec.voices)} voices"
                  + (f" ({', '.join(extras)})" if extras else ""))
        print(f"  total ~ {self._duration_s():.0f}s")


# ════════════════════════ documentation ════════════════════════
GUIDE = '''
WORKED EXAMPLE

    from scoremill import Song, shift

    s = Song(tempo=96, time="4/4", key="Am", humanize=1)

    MOTIF = "a4e c5e e5q d5e c5e"          # three beats of material
    A = s.section("A")
    A.voice("rh", vel=52).bars(
        f"!mp {MOTIF} b4q | {shift(MOTIF, -1)} a4q |"
        "  e5q {d5 c5 b4}q g#4h |"          # triplet on beat two
        "  [a3 c4 e4]w^& |")                # rolled final chord, fermata
    lh = A.voice("lh", vel=36)
    lh.harmony("Am G E7 Am", style="alberti", voicing="smooth", octave=2,
               avoid=A.voices[0])           # dodge the melody's pitches
    A.pedal("bar")
    s.ritardando("A", 3, 4, 70)             # smooth final rit
    s.arrange("A")

    s.describe()                            # printed summary
    print(s.report()["duration_s"])         # tempo-integrated duration
    s.lint()                                # findings, by bar and beat
    s.play(count_in=4)                       # tap four, then perform

WORKFLOW: write bars() (validated at parse time); review describe(),
lint(), and report(); audition with play(only=...); iterate; publish
with save(). Bar errors state the beat difference and show the
offending bar. Below the notation, song.events() is the raw stream.
'''

CHEATSHEET = '''
PITCH  c..b [+ # b n ## bb] [+octave] [+cents: c4+50c e4-14c]  sticky octave
DUR    w h q e s t x [+ . or ..]  sticky;  r = rest (re = eighth rest)
REPEAT c4e*4   (c4e d4e)*3   (c4w |)*8      tokens or groups, barlines allowed
CHORD  [c4 e g]h   [c4 e4-14c g4+2c]h (MPE just/microtonal chords)
TUPLET {c d e}q or {[c4 e4] d4}q   GRACE +d5   TIE c5h~
        tuplets nest: {c4 {d4 e4 f4} g4}q
MARKS  > accent  ' stacc  _ legato  ^ fermata (holds time; rh^ = pause)
        & roll  % trill (%# %b %n)  %m upper mordent  %w lower mordent  %t turn
SLUR   slur ... endslur   phrasing slur (legato connection + engraved slur)
STAFF  8va  8vb  15ma  15mb  loco (ottava)   staff:up  staff:down (cross-staff)
SPLIT  g5h f5h // c5q b4q a4q g4q |   inline multi-voice polyphony in one bar
PEDAL  ped (full)   halfped (CC64=64 half-damper)   lift (release)
CTRL   cc:N:V  mod:V (CC1)  expr:V (CC11)  bright:V (CC74)  bend:+50  touch:V
DYN    !ppp !pp !p !mp !mf !f !ff !fff   cresc/dim toward next !dyn
BAR    | must be exactly full (pickup= allows short OR full first bar)
METER  M:3/4 opens a bar: the meter from there on, for the whole section
KEY    K:Am opens a bar: the key from there on, for the whole section
LV     a tie on a voice's final note lets it ring (laissez vibrer)
ONSET  c5e@3  absolute onset at beat 3 (voice.absolute_onsets() to opt in;
        fills a gap with a rest, errors if earlier material drifted past it)
DRUMS  section.drums(); write names not pitches: bde hh sn hh | [bd hh]q ...
        bd sn hh ho hp lt mt ht cr rd cb rim clap ... (channel 10)
HARMONY voice.harmony("C Am7 F G7", style=block|root|fifth|waltz|
        alberti|arp|broken|stride, voicing=plain|smooth|shell|rootless|drop2,
        slots=bar|half|beats, avoid=<voice>)  qualities incl 9 11 13 7b9 mmaj7
        pattern="0 2 3 4 3 2", unit=1/3   any figure over the chord's ladder
        pattern="0:e. 4:s 2+3:e 2+3:e"   steps with their own lengths
TRANSFORMS shift(frag,n) invert(frag,axis) retro(frag)
        stretch(frag, any factor) rebar(frag, beats_per_bar)
        transpose(frag, semitones, key=)   chromatic, spelled by interval
        double(frag, degrees)   octaves (7, -7) or thirds (-2) added
        harmonize(frag, "Dm A7", key=, voices=3, bass=, slots=, min_beats=)
                chords under a melody, no parallels against the bass
        map_notes(frag, fn, key=)   fn(n) -> pitch | [pitches] | [] | None
HELPERS chord_pitches(sym) scale_pitches(key) note_pitch("c#5", key=)
        note_name(61, key=) transpose_chords("C G7/B", semitones, key=)
        chord_tone_below(pitch, sym, gap=3) same_shape(frag_a, frag_b)
SONG   Song(tempo,time,key,pickup,humanize,swing,swing_unit,
        expressive,fermata,trill_rate,title,composer,dynamics={"p": 45})
       .section(name,key=,time=) .arrange("A A B A") .events()
       .staff_group(name, roles, bracket="bracket"|"brace"|"choir"|"grand")
       .tempo_change(sec,bar,bpm) .ritardando(sec,from,to,bpm)
       .describe() .lint(mode=full|homophonic|strict, only=) .report()
       .chords(per=, functional=) .roman_numerals(per=, modulations=)
       .save(path, tracks=) .to_lilypond(piano=, auto_ottava=)
       .to_musicxml(path, piano=, auto_ottava=)
       .to_notation() .to_script() .to_wav(path) .audio_report()
       .play(port=,only=,count_in=,progress=)
       Song.from_midi(path, grid=48, split_sections=, split_bars=)
       Song.from_musicxml(path_or_xml)
REPORT per-voice pitch metrics: pitch_classes, out_of_key_rate, intervals,
       self_similarity, grace.  strict lint adds crossings, unresolved
       leading tones, unprepared dissonances, tessitura, wide chords.
CHORDS song.chords(per="beat"|"half"|"bar") names what sounds: check the
       progression you meant against the one you wrote.
RUBS   song.rubs(only=, min_beats=0.5)   notes of two voices a minor 2nd,
       major 7th, or minor 9th apart ringing together, pedal included
FIND   song.find(frag)   each place a motif sounds, at any transposition
MIDI   Song.from_midi(path, grid=48)   a MIDI file as a Song to analyze;
       grid=None keeps every tick
SECTION .voice(name,vel,octave,program,channel,absolute=,transpose=) .drums()
        .pedal("bar"|"half"|N, depth=) .soft() .rubato(...) .swing(...)
        .repeat(times=2, endings=[...]) .time_change(...) .key_change(...)
        voice.bars(str_or_bar_list, dynamics={1: "!mf"}) .lyrics("Ky - ri - e")
'''


def _test():
    # Motif transforms produce the expected note strings.
    assert shift("c4q e4e g4e", 1) == "d4q f4e a4e"
    assert shift("g#4q", -1) == "f#4q"          # alterations travel
    assert invert("c4q e4q", axis="c4") == "c4q a3q"
    assert invert("c#4q", axis="c4") == "cb4q"  # alterations mirror
    assert retro("c4q e4e g4e") == "g4e e4e c4q"
    assert stretch("c4q d4e", 2) == "c4h d4q"

    # retro rejects dynamics and ties rather than reversing them.
    for bad, word in [("!mf c4q d4q", "dynamics"), ("c4q~ c4q", "ties")]:
        try:
            retro(bad)
            raise AssertionError("retro check did not fire")
        except CompositionError as e:
            assert word in str(e)

    # A mark placed before the pitch draws a corrective hint.
    try:
        Song().section("M").voice("m").bars(">c4q d4q e4q f4q |")
        raise AssertionError("mark-position hint did not fire")
    except CompositionError as e:
        assert "after the duration" in str(e)

    # cresc without a target dynamic is rejected at validation.
    orphan = Song()
    orphan.section("O").voice("m").bars("cresc c4q d4q e4q f4q |")
    try:
        orphan.report()
        raise AssertionError("cresc check did not fire")
    except CompositionError as e:
        assert "cresc" in str(e)

    # A tie not followed by the same pitch is rejected at parse time.
    dangling = Song().section("D").voice("m")
    try:
        dangling.bars("c4h~ d4h |")
        raise AssertionError("tie check did not fire")
    except CompositionError as e:
        assert "tie" in str(e)

    # A minor key applies its signature: in D minor, 'b' is B-flat.
    minor = Song(key="Dm").section("K").voice("m")
    minor.bars("b4q d5q a4q b4q |")
    assert 70 in minor.notes[0].pitches, minor.notes[0].pitches

    # A triplet divides one beat into three equal members.
    triplet = Song().section("T").voice("m")
    triplet.bars("{c4 d4 e4}q c4q c4h |")
    assert abs(triplet.total_beats() - 4.0) < 1e-9
    assert len(triplet.notes) == 5
    assert abs(triplet.notes[0].beats - 1 / 3) < 1e-9

    # A ninth chord voices five pitches.
    ninths = Song().section("N").voice("x")
    ninths.harmony("Cmaj9 Dm9 G9 Cadd9 C6", style="block")
    assert len(ninths.notes[0].pitches) == 5

    # A ritardando emits a descending tempo ramp.
    rit = Song(tempo=100)
    rit.section("R").voice("m").bars("c4w | c4w | c4w | c4w |")
    rit.ritardando("R", 2, 4, 60)
    rit.arrange("R")
    tempos = [a for (_, k, _, a, _) in rit._events()[0] if k == "tempo"]
    assert len(tempos) >= 8 and tempos[-1] < 75, tempos[-3:]

    # A short bar is rejected with the beat difference and the bar's tokens.
    try:
        Song().section("E").voice("m").bars("c4q d4q e4q |")
        raise AssertionError("bar check did not fire")
    except CompositionError as e:
        assert "short by 1.0" in str(e) and "'q'" in str(e), e
    # An uppercase pitch is rejected with a correction hint.
    try:
        Song().section("E2").voice("m").bars("C4q |")
        raise AssertionError("suggestion did not fire")
    except CompositionError as e:
        assert "lowercase" in str(e)

    # report() returns the duration and per-voice pitch range.
    rep = Song(tempo=120)
    rep.section("A").voice("m").bars("c4q e4q g4q c5q |")
    rep.arrange("A")
    r = rep.report()
    assert r["duration_s"] == 2.0
    assert r["sections"][0]["voices"][0]["range"] == [60, 72], r

    # lint() detects parallel fifths, located by bar, droppable in
    # homophonic mode.
    par = Song()
    par.section("X").voice("a").bars("c4q d4q e4q f4q |")
    par.sections["X"].voice("b").bars("g4q a4q b4q c5q |")
    par.arrange("X")
    findings = par.lint(quiet=True)
    assert any("parallel fifths" in f for f in findings), findings
    assert all("bar" in f for f in findings), findings
    assert par.lint(quiet=True, mode="homophonic") == []

    # lint() catches a strike against a held note (not onset-aligned).
    held = Song()
    held.section("H").voice("a").bars("c4w |")
    held.sections["H"].voice("b").bars("rh c4h |")
    held.arrange("H")
    hf = held.lint(quiet=True)
    assert any("bar 1 beat 3" in f for f in hf), hf

    # rebar inserts barlines and rejects a token that crosses one.
    assert rebar("c4q d4 e4 d4 c4 d4", 3) == "c4q d4 e4 | d4 c4 d4 |"
    try:
        rebar("c4h d4h", 3)
        raise AssertionError("rebar crossing check did not fire")
    except CompositionError as e:
        assert "crosses" in str(e)

    # A tuplet may contain chords.
    tc = Song().section("TC").voice("m")
    tc.bars("{[c4 e4] d4 [c4 e4]}q c4q c4h |")
    assert tc.notes[0].pitches == [60, 64]

    # Extended qualities: a thirteenth voices five tones.
    ext = Song().section("Q").voice("x")
    ext.harmony("C13 Fm11 G7b9", style="block")
    assert len(ext.notes[0].pitches) == 5

    # The full dynamic range from ppp to fff.
    dyn = Song().section("DY").voice("m")
    dyn.bars("!ppp c4q !fff d4q c4h |")
    assert dyn.notes[0].vel == 18 and dyn.notes[1].vel == 96

    # A tie on the final note is laissez vibrer: it rings past the end.
    lv = Song()
    lv.section("LV").voice("m").bars("c4h c4h~ |")
    lv.arrange("LV")
    lv.report()          # must not raise
    offs = [t for (t, k, _, _, _) in lv.events() if k == "off"]
    assert max(offs) > 1920

    # harmony(avoid=) drops chord tones that double the melody.
    av = Song()
    asec = av.section("AV")
    mel = asec.voice("rh")
    mel.bars("e4w |")
    asec.voice("lh").harmony("C", style="block", avoid=mel)
    classes = {p % 12 for p in asec.voices[1].notes[0].pitches}
    assert 4 not in classes and {0, 7} <= classes

    # soft() emits an una-corda pedal event.
    sp = Song()
    sp.section("SP").voice("m").bars("c4w |")
    sp.sections["SP"].soft()
    sp.arrange("SP")
    assert "cc67" in {k for (_, k, _, _, _) in sp.events()}

    # events() exposes the raw stream; count_in taps per beat.
    ev = Song(tempo=120)
    ev.section("EV").voice("m").bars("c4q e4q g4q c5q |")
    ev.arrange("EV")
    assert any(k == "on" for (_, k, _, _, _) in ev.events())
    assert len(ev._count_in_taps(4)) == 8

    # report() duration integrates a ritardando (slower than base).
    dur = Song(tempo=120)
    dur.section("DR").voice("m").bars("c4w | c4w | c4w | c4w |")
    dur.ritardando("DR", 1, 4, 60)
    dur.arrange("DR")
    assert dur.report()["duration_s"] > 8.0

    # A full first bar is legal even when a pickup is declared.
    pu = Song(pickup=1)
    puv = pu.section("PU").voice("m")
    puv.bars("c4q d4q e4q f4q | g4q a4q b4q c5q |")
    assert abs(puv.total_beats() - 8.0) < 1e-9

    # Query helpers: chord and scale pitches.
    assert chord_pitches("Cmaj9") == [60, 64, 67, 71, 74]
    assert chord_pitches("C/G")[0] % 12 == 7
    assert scale_pitches("C") == [60, 62, 64, 65, 67, 69, 71]
    assert scale_pitches("Am") == [69, 71, 72, 74, 76, 77, 79]

    # Chromatic transpose shifts pitches and relabels the key.
    tr = Song(key="C")
    tr.section("A").voice("m").bars("c4q e4q g4q c5q |")
    tr.arrange("A")
    tr.transpose(3)
    assert tr.sections["A"].voices[0].notes[0].pitches == [63]
    assert tr.key == "Eb"

    # Harmony voicings: shell = root/third/seventh; drop2 spreads wider.
    sh = Song().section("S").voice("x")
    sh.harmony("Cmaj7", style="block", voicing="shell")
    assert sorted(p % 12 for p in sh.notes[0].pitches) == [0, 4, 11]
    try:
        Song().section("U").voice("x").harmony("C", voicing="bogus")
        raise AssertionError("voicing check did not fire")
    except CompositionError as e:
        assert "voicing" in str(e)

    # retro reverses tuplet members, keeps a grace with its note, and
    # writes sticky octaves and durations out explicitly.
    assert retro("{c4 d4 e4}q f4q") == "f4q {e4 d4 c4}q"
    assert retro("+d5 c5q e5q") == "e5q +d5 c5q"
    assert retro("c5q d e") == "e5q d5q c5q"

    # A trill too short to alternate is rejected.
    try:
        Song().section("TR").voice("m").bars("c4s% c4s c4e c4q c4h |")
        raise AssertionError("trill length check did not fire")
    except CompositionError as e:
        assert "trill" in str(e)

    # A chord member must not carry its own duration.
    try:
        Song().section("CM").voice("m").bars("[c4q e4]h [c4 e4]h |")
        raise AssertionError("chord member duration check did not fire")
    except CompositionError as e:
        assert "after the ']'" in str(e)

    # A duplicate section name is rejected rather than replaced.
    dup = Song()
    dup.section("A")
    try:
        dup.section("A")
        raise AssertionError("duplicate section check did not fire")
    except CompositionError as e:
        assert "already exists" in str(e)

    # A harmony figure cannot leave the instrument range silently.
    try:
        Song().section("HR").voice("m").harmony("C", style="stride",
                                                octave=1)
        raise AssertionError("harmony range check did not fire")
    except CompositionError as e:
        assert "range" in str(e)

    print("tests passed")


def _load_score_file(path: str) -> Song:
    low = path.lower()
    if low.endswith((".musicxml", ".xml", ".mxl")):
        return Song.from_musicxml(path)
    return Song.from_midi(path, split_sections=True)


def main(argv: list[str] | None = None) -> None:
    import json
    args = sys.argv[1:] if argv is None else list(argv)
    if "--test" in args:
        _test()
    elif "--guide" in args:
        print(GUIDE)
    elif "--cheatsheet" in args:
        print(CHEATSHEET)
    elif "--version" in args:
        print(__version__)
    elif "--decompile" in args:
        idx = args.index("--decompile")
        if idx + 1 >= len(args):
            raise SystemExit("usage: scoremill --decompile FILE [--script]")
        s = _load_score_file(args[idx + 1])
        if "--script" in args:
            print(s.to_script(), end="")
        else:
            print(json.dumps(s.to_notation(), indent=2))
    elif "--wav" in args:
        idx = args.index("--wav")
        if idx + 2 >= len(args):
            raise SystemExit("usage: scoremill --wav IN.{mid,musicxml,mxl} OUT.wav")
        s = _load_score_file(args[idx + 1])
        s.to_wav(args[idx + 2])
        print(args[idx + 2])
    elif "--audio-report" in args:
        idx = args.index("--audio-report")
        if idx + 1 >= len(args):
            raise SystemExit("usage: scoremill --audio-report FILE")
        s = _load_score_file(args[idx + 1])
        print(json.dumps(s.audio_report(), indent=2))
    elif "--report" in args:
        idx = args.index("--report")
        if idx + 1 >= len(args):
            raise SystemExit("usage: scoremill --report FILE")
        s = _load_score_file(args[idx + 1])
        print(json.dumps(s.report(), indent=2))
    elif "--musicxml" in args:
        idx = args.index("--musicxml")
        if idx + 1 >= len(args):
            raise SystemExit("usage: scoremill --musicxml IN [OUT]")
        s = _load_score_file(args[idx + 1])
        out_p = args[idx + 2] if idx + 2 < len(args) and not args[idx + 2].startswith("--") else None
        xml = s.to_musicxml(out_p)
        if out_p is None:
            print(xml, end="")
        else:
            print(out_p)
    elif "--lilypond" in args:
        idx = args.index("--lilypond")
        if idx + 1 >= len(args):
            raise SystemExit("usage: scoremill --lilypond IN [OUT]")
        s = _load_score_file(args[idx + 1])
        out_p = args[idx + 2] if idx + 2 < len(args) and not args[idx + 2].startswith("--") else None
        ly = s.to_lilypond(out_p)
        if out_p is None:
            print(ly, end="")
        else:
            print(out_p)
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
