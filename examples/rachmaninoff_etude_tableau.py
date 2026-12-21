#!/usr/bin/env python3
"""Etude-Tableau in E-flat minor, Appassionato. In the manner of
Rachmaninoff.

A sonata-shaped study: a surging theme in octave chords over rolling
triplet arpeggios; a cantabile second theme in the relative major over a
line-cliche bass, joined by an alto line; a development that sequences
the motif up by minor thirds through four keys (chromatic transpose()),
breaks into bell chords over a bass falling to the bottom A of the
keyboard, holds, and drives a dominant pedal with the motif in the bass;
the recapitulation in full chords over the deep arpeggios; and a coda of
bells receding under the soft pedal.

Written in D minor, where the notation is plainest, and moved to E-flat
minor at the end with song.transpose(1)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from scoremill import Song, chord_tone_below, double, map_notes, transpose


def chords_over(frag, h1, h2, full=False):
    """A bar of melody as octave chords: each note with its octave below,
    and on quarters and longer the chord tone under it (two with
    `full`), from h1 in the first half of the bar and h2 in the second.
    The bar is read in D minor."""
    def voiced(n):
        h = h1 if n.at < 2 - 1e-9 else h2
        tones = [n.pitch - 12, n.pitch]
        if n.beats >= 1:
            inner = chord_tone_below(n.pitch, h)
            tones.append(inner)
            if full:
                tones.append(chord_tone_below(inner, h))
        return tones
    return map_notes(frag, voiced, key="Dm")


THEME = ["a4q d5q. e5e f5q", "g5h. f5q", "e5q. d5e c#5q e5q", "d5h. a4q",
         "bb4q g5q. f5e e5q", "g5q. f5e e5q c#5q", "d5q. e5e f5q d6q",
         "d6h c#6h",
         "a5q d6q. e6e f6q", "g6h. f6q", "e6q. d6e c6q bn5q",
         "a5q. g5e bb5q c#6q", "d6h. a5q", "bb5q. a5e g5q bb5q",
         "a5q. f5e d5q bb5q", "a5h g5q e5q"]
A_HARM = [("Dm", "Dm/C"), ("Bb", "Gm/Bb"), ("Em7b5/Bb", "A7"), ("Dm", "Dm"),
          ("Gm", "Gm/F"), ("Em7b5", "A7"), ("Dm/F", "Bb"), ("A7sus4", "A7"),
          ("Dm", "Dm/C"), ("Bb", "Bbm6"), ("F/A", "G#dim7"), ("Gm/Bb", "A7"),
          ("Dm/A", "Bbmaj7"), ("Gm7", "A7b9"), ("Dm", "Gm/D"), ("Dm", "C7")]
ARP = "0 2 3 4 3 2"

s = Song(tempo=88, time="4/4", key="Dm", humanize=1, expressive=True,
         title="Etude-Tableau in E-flat minor", composer="after Rachmaninoff")

# ── A: appassionato ──
A = s.section("A")
A.voice("rh").bars(
    [chords_over(m, *h) for m, h in zip(THEME, A_HARM)],
    dynamics={1: "!mf", 5: "cresc", 7: "!f", 8: "dim", 9: "!mf", 10: "cresc",
              13: "!ff", 14: "dim", 16: "!mf"},
)
lh = A.voice("lh", vel=46)
lh.harmony(" ".join(a + " " + b for a, b in A_HARM), slots="half", octave=2,
           pattern=ARP, unit=1 / 3)
A.pedal("half")
A.rubato(0.04, phrase=2, shape="arch")

# ── B: cantabile in F (18-bar asymmetrical period) ──
SONG = [
    "slur c5h. a4q", "a4q.%t bb4e c5q dn5q", "f5h. en5q // a4h g4h",
    "dn5q. c5e bn4q c5q endslur",
    "slur f5h. en5q // a4h bb4h", "dn5q. en5e f5q a5q", "g5h. bb4q",
    "a4w // rq f4q en4q eb4q endslur",
    "slur dn5h. c5q", "bb4q. c5e dn5q en5q", "en5h. f5q",
    "g5q. f5e en5q g5q endslur",
    "slur a5h. dn6q", "db6h. c6q", "bb5q. a5e g5q bb5q",
    "a5h. fn5q endslur",
    "slur db5h. c5q", "a4h c#5h^ endslur",
]
B_HARM1 = "F F/E F7/Eb Bb/D Bbm/Db F/C G7/B C7 F Am/E Dm Dm/C Gm7/Bb C7 F F7"
B_HARM2 = ("Bb Bbmaj7/A Gm C7 Am Dm Gm7 C7 F/A Bbmaj7 Bbm6 F/C Gm7 C7"
           " Dm Dm/C Bbm6 Bbm6 F/A A7")
ALTO = ["f4h. f4q", "g4h g4h", "c5h a4h", "dn5h c5h",
        "c5h f5h", "f5h. f5q", "dn5h en5h", "fn5h dn5h",
        "fb4h. eb4q", "dn4h en4h^"]
B = s.section("B")
B.voice("song").bars(SONG, dynamics={
    1: "!p", 5: "cresc", 7: "!mp", 9: "cresc", 13: "!mf", 15: "dim",
    17: "!pp",
})
alto_v = B.voice("alto")
alto_v.bars(["rw"] * 8 + ALTO, dynamics={9: "!pp"})
arp_b = B.voice("lh", vel=34)
arp_b.harmony(B_HARM1, slots="half", octave=2, pattern="0 2 3 4 3 2",
              unit=1 / 3)
arp_b.harmony(B_HARM2, slots="half", octave=2, pattern="0 2 4 5 4 2",
              unit=1 / 3, avoid=alto_v)
B.pedal("half", depth=92)
B.rubato(0.05, phrase=3, shape="cradle")
s.tempo_change("B", 1, 72)
s.ritardando("B", 16, 19, 58)

# ── DEVELOPMENT: the motif through four keys, then the bells ──
D = s.section("DEV")
motif = THEME[0] + " | " + THEME[1]
units = [(0, "Dm Dm/C Bb Gm/Bb"), (3, "Fm Fm/Eb Db Bbm/Db"),
         (6, "G#m G#m/F# E C#m/E"), (9, "Bm Bm/A G Em/G")]
seq = []
for n, _h in units:
    seq += double(transpose(motif, n, key="Dm"), -7).split(" | ")
bells_rh = ["[dn5 f5 a5 dn6]h> [c#5 en5 a5 c#6]h>",
            "[c5 f5 a5 c6]h> [bn4 dn5 g5 bn5]h>",
            "[bb4 dn5 g5 bb5]h> [a4 c#5 en5 a5]h>",
            "[a4 c#5 en5 g5 a5]w>&^"]
hammer = "{[c#5 en5 g5 bb5] [c#5 en5 g5 bb5] [c#5 en5 g5 bb5]}q*4"
D.voice("rh").bars(
    seq + bells_rh + [hammer] * 4,
    dynamics={1: "!mf", 3: "cresc", 5: "!f", 7: "cresc", 9: "!fff", 13: "!f",
              14: "cresc", 16: "!fff"},
)
dev_lh = D.voice("lh", vel=56)
dev_lh.harmony(" ".join(h for _n, h in units), slots="half", octave=2,
               pattern=ARP, unit=1 / 3)
dev_lh.bars(
    "!fff [dn1 dn2]h> [c#1 c#2]h> | [c1 c2]h> [bn0 bn1]h> |"
    " [bb0 bb1]h> [a0 a1]h> | [a0 a1 en2]w^ |"
    " !f [a1 a2]q [dn2 dn3]q. [en2 en3]e [f2 f3]q | [g2 g3]h. [f2 f3]q |"
    " cresc [en2 en3]q. [dn2 dn3]e [c#2 c#3]q [en2 en3]q |"
    " !fff [a1 a2]h> [a1 a2]h> |")
D.pedal("half")
s.tempo_change("DEV", 1, 96)
s.ritardando("DEV", 1, 9, 108)
s.tempo_change("DEV", 9, 76)
s.tempo_change("DEV", 13, 100)
s.ritardando("DEV", 13, 17, 112)

# ── RECAPITULATION: the theme in full chords ──
R = s.section("RECAP")
R.voice("rh").bars(
    [chords_over(m, *h, full=True) for m, h in zip(THEME, A_HARM)],
    dynamics={1: "!ff", 8: "dim", 9: "!f", 10: "cresc", 13: "!fff", 14: "dim",
              16: "!f"},
)
deep = R.voice("lh", vel=64)                 # root position this deep
deep.harmony(" ".join(a.split("/")[0] + " " + b.split("/")[0]
                      for a, b in A_HARM), slots="half",
             octave=1, pattern=ARP, unit=1 / 3)
R.pedal("half")
R.rubato(0.04, phrase=2, shape="arch")
s.tempo_change("RECAP", 1, 84)
s.ritardando("RECAP", 15, 17, 66)

# ── CODA: the bells recede ──
C = s.section("CODA")
C.voice("rh").bars(
    "!p [dn6 f6 a6]w | [dn6 g6 bb6]w | [dn6 f6 a6]w | [c#6 en6 a6]w |"
    " !pp [dn5 f5 a5]w | [dn5 g5 bb5]w | [dn5 f5 a5]w |"
    " [bb4 dn5 g5]h [a4 c#5 en5]h | !ppp [a4 dn5 f5 a5]w&^ | rw |")
C.voice("lh").bars(
    "!mp [a1 a2]q [dn2 dn3]q. [en2 en3]e [f2 f3]q | [g2 g3]h. [f2 f3]q |"
    " [en2 en3]q. [dn2 dn3]e [c#2 c#3]q [en2 en3]q | [a1 a2]w |"
    " !pp [dn2 a2]w | [g1 dn2]w | [dn2 a2]w | [g1 g2]h [a1 a2]h |"
    " !ppp [dn1 a1 dn2]w^ | [dn1 dn2]q rq rh |")
C.pedal("bar")
C.soft()
s.tempo_change("CODA", 1, 66)
s.ritardando("CODA", 5, 11, 40)

s.arrange("A B DEV RECAP CODA")
s.transpose(1)                     # D minor -> E-flat minor
s.describe()
s.lint(mode="homophonic")
print("A section, bar by bar:",
      " ".join(c["chord"] for c in s.chords(per="half")
               if c["section"] == "A")[:400])
out = s.save(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "rachmaninoff_etude_tableau.mid"))
print("wrote", out)
if "--play" in sys.argv:
    s.play()
