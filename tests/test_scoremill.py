"""Test suite for scoremill. Runs under pytest or directly."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import jukebox
from scoremill import (CompositionError, Song, chord_pitches,
                       chord_tone_below, double, harmonize, invert, map_notes,
                       note_name, note_pitch, rebar, retro, same_shape,
                       scale_pitches, shift, stretch, transpose,
                       transpose_chords)


def test_transforms():
    assert shift("c4q e4e g4e", 1) == "d4q f4e a4e"
    assert invert("c4q e4q", axis="c4") == "c4q a3q"
    assert retro("c4q e4e g4e") == "g4e e4e c4q"
    assert stretch("c4q d4e", 2) == "c4h d4q"


def test_shift_preserves_alterations():
    assert shift("g#4q", -1) == "f#4q"
    assert shift("bb3e", 2) == "db4e"


def test_invert_mirrors_alterations():
    assert invert("c#4q", axis="c4") == "cb4q"
    assert invert("bb3q", axis="g4") == "e#5q"


def test_retro_rejects_dynamics_and_ties():
    try:
        retro("!mf c4q d4q")
        raise AssertionError("dynamics check did not fire")
    except CompositionError as e:
        assert "dynamics" in str(e)
    try:
        retro("c4q~ c4q")
        raise AssertionError("tie check did not fire")
    except CompositionError as e:
        assert "ties" in str(e)


def test_mark_position_hint():
    try:
        Song().section("M").voice("m").bars(">c4q d4q e4q f4q |")
        raise AssertionError("hint did not fire")
    except CompositionError as e:
        assert "after the duration" in str(e)


def test_cresc_requires_target():
    song = Song()
    song.section("O").voice("m").bars("cresc c4q d4q e4q f4q |")
    try:
        song.report()
        raise AssertionError("cresc check did not fire")
    except CompositionError as e:
        assert "cresc" in str(e)


def test_tie_requires_same_pitch():
    song = Song()
    try:
        song.section("D").voice("m").bars("c4h~ d4h |")   # rejected at parse
        raise AssertionError("tie check did not fire")
    except CompositionError as e:
        assert "tie" in str(e)


def test_tie_mismatch_across_bars_calls():
    # A tie on a bars() call's trailing note is pending, and resolves
    # (or errors) when the next bars() call supplies the following note.
    voice = Song().section("X").voice("m")
    voice.bars("c4h c4h~ |")          # trailing tie: pending, no error yet
    try:
        voice.bars("d4h d4h |")       # resolves against d4: mismatch
        raise AssertionError("carried tie check did not fire")
    except CompositionError as e:
        assert "tie" in str(e)


def test_tie_carries_through():
    song = Song()
    song.section("T").voice("m").bars("c4h~ c4h |")
    song.arrange("T")
    events, total = song._events()
    ons = [e for e in events if e[1] == "on"]
    assert len(ons) == 1          # one sounding note, not two
    assert total == 4 * 480


def test_trill_preserves_beats():
    voice = Song().section("T").voice("m")
    voice.bars("c4h% c4h |")
    assert abs(voice.total_beats() - 4.0) < 1e-9
    pitches = [n.pitches[0] for n in voice.notes]
    assert 62 in pitches and 60 in pitches    # upper-neighbor alternation


def test_roll_staggers_onsets():
    song = Song()
    song.section("R").voice("m").bars("[c4 e4 g4]w& |")
    song.arrange("R")
    ons = [e for e in song._events()[0] if e[1] == "on"]
    assert [t for t, *_ in ons] == [0, 28, 56]


def test_grace_sounds_before_the_beat():
    song = Song()
    song.section("G").voice("m").bars("c4q +d4 e4q c4q c4q |")
    song.arrange("G")
    ons = [e for e in song._events()[0] if e[1] == "on"]
    t_grace = next(t for t, _, _, p, _ in ons if p == 62)
    t_main = next(t for t, _, _, p, _ in ons if p == 64)
    assert t_grace < t_main


def test_variant_scales_velocity():
    song = Song()
    a = song.section("A")
    a.voice("m", vel=60).bars("c4q d4q e4q f4q |")
    a.variant("A2", vel_scale=0.5)
    va = song.sections["A"].voices[0].notes[0].vel
    vb = song.sections["A2"].voices[0].notes[0].vel
    assert vb == max(15, int(va * 0.5))


def test_pickup_allows_short_first_bar():
    song = Song(pickup=1)
    voice = song.section("P").voice("m")
    voice.bars("c4q | d4q e4q f4q g4q |")
    assert abs(voice.total_beats() - 5.0) < 1e-9


def test_slash_bass_sits_below_root():
    voice = Song().section("S").voice("x")
    voice.harmony("C/G", style="block")
    assert min(voice.notes[0].pitches) % 12 == 7


def test_section_time_override():
    song = Song(time="4/4")
    sec = song.section("W", time="6/8")
    sec.voice("m").bars("c4e d4e e4e f4e g4e a4e |")
    assert sec.length_beats() == 3.0


def test_rebar_inserts_barlines():
    assert rebar("c4q d4 e4 d4 c4 d4", 3) == "c4q d4 e4 | d4 c4 d4 |"


def test_rebar_rejects_crossing_token():
    try:
        rebar("c4h d4h", 3)
        raise AssertionError("crossing check did not fire")
    except CompositionError as e:
        assert "crosses" in str(e)


def test_tuplet_admits_chords():
    voice = Song().section("TC").voice("m")
    voice.bars("{[c4 e4] d4 [c4 e4]}q c4q c4h |")
    assert abs(voice.total_beats() - 4.0) < 1e-9
    assert voice.notes[0].pitches == [60, 64]


def test_extended_chord_qualities():
    voice = Song().section("Q").voice("x")
    voice.harmony("C13 Fm11 G7b9 D7#5", style="block")
    assert len(voice.notes[0].pitches) == 5      # a thirteenth


def test_extended_dynamic_range():
    voice = Song().section("DY").voice("m")
    voice.bars("!ppp c4q !fff d4q c4h |")
    assert voice.notes[0].vel == 18
    assert voice.notes[1].vel == 96


def test_final_tie_is_laissez_vibrer():
    song = Song()
    song.section("LV").voice("m").bars("c4h c4h~ |")
    song.arrange("LV")
    song.report()          # a dangling final tie must not raise
    offs = [t for (t, k, _, _, _) in song.events() if k == "off"]
    assert max(offs) > 1920


def test_lint_locates_by_bar():
    song = Song()
    song.section("X").voice("a").bars("c4q d4q e4q f4q |")
    song.sections["X"].voice("b").bars("g4q a4q b4q c5q |")
    song.arrange("X")
    findings = song.lint(quiet=True)
    assert findings and all("bar" in f for f in findings)


def test_lint_homophonic_drops_parallels():
    song = Song()
    song.section("X").voice("a").bars("c4q d4q e4q f4q |")
    song.sections["X"].voice("b").bars("g4q a4q b4q c5q |")
    song.arrange("X")
    assert song.lint(quiet=True, mode="homophonic") == []


def test_lint_catches_held_note_collision():
    song = Song()
    song.section("H").voice("a").bars("c4w |")
    song.sections["H"].voice("b").bars("rh c4h |")
    song.arrange("H")
    findings = song.lint(quiet=True)
    assert any("bar 1 beat 3" in f for f in findings)


def test_harmony_avoid_drops_doubling():
    song = Song()
    sec = song.section("AV")
    mel = sec.voice("rh")
    mel.bars("e4w |")
    sec.voice("lh").harmony("C", style="block", avoid=mel)
    classes = {p % 12 for p in sec.voices[1].notes[0].pitches}
    assert 4 not in classes and {0, 7} <= classes


def test_soft_pedal_emits_cc67():
    song = Song()
    song.section("SP").voice("m").bars("c4w |")
    song.sections["SP"].soft()
    song.arrange("SP")
    assert "cc67" in {k for (_, k, _, _, _) in song.events()}


def test_events_exposes_raw_stream():
    song = Song(tempo=120)
    song.section("EV").voice("m").bars("c4q e4q g4q c5q |")
    song.arrange("EV")
    ev = song.events()
    assert any(k == "on" for (_, k, _, _, _) in ev)
    assert len(song._count_in_taps(4)) == 8


def test_duration_integrates_ritardando():
    song = Song(tempo=120)
    song.section("DR").voice("m").bars("c4w | c4w | c4w | c4w |")
    song.ritardando("DR", 1, 4, 60)
    song.arrange("DR")
    assert song.report()["duration_s"] > 8.0


def test_pickup_allows_full_first_bar():
    song = Song(pickup=1)
    voice = song.section("PU").voice("m")
    voice.bars("c4q d4q e4q f4q | g4q a4q b4q c5q |")
    assert abs(voice.total_beats() - 8.0) < 1e-9


def test_swing_sixteenth_unit():
    straight = Song(swing=0.5)
    straight.section("A").voice("m").bars("c4s d4s e4s f4s g4q c5h |")
    swung = Song(swing=0.66, swing_unit="sixteenth")
    swung.section("A").voice("m").bars("c4s d4s e4s f4s g4q c5h |")
    straight.arrange("A")
    swung.arrange("A")
    on_s = [t for (t, k, _, _, _) in straight.events() if k == "on"]
    on_w = [t for (t, k, _, _, _) in swung.events() if k == "on"]
    assert on_w[1] > on_s[1]      # the offbeat sixteenth is delayed


def test_chord_pitches_helper():
    assert chord_pitches("C") == [60, 64, 67]
    assert chord_pitches("Cmaj9") == [60, 64, 67, 71, 74]
    assert chord_pitches("C/G")[0] % 12 == 7          # slash bass first


def test_scale_pitches_helper():
    assert scale_pitches("C") == [60, 62, 64, 65, 67, 69, 71]
    assert scale_pitches("Am") == [69, 71, 72, 74, 76, 77, 79]
    assert scale_pitches("F")[6] == 76                # E natural in F major


def test_transpose_shifts_and_relabels():
    song = Song(key="C")
    song.section("A").voice("m").bars("c4q e4q g4q c5q |")
    song.arrange("A")
    song.transpose(3)
    assert song.sections["A"].voices[0].notes[0].pitches == [63]
    assert song.key == "Eb"


def test_transpose_range_guard():
    song = Song()
    song.section("H").voice("m").bars("a7q a7q a7q a7q |")
    song.arrange("H")
    try:
        song.transpose(24)
        raise AssertionError("range guard did not fire")
    except CompositionError as e:
        assert "range" in str(e)


def test_voicing_shell():
    voice = Song().section("S").voice("x")
    voice.harmony("Cmaj7", style="block", voicing="shell")
    assert sorted(p % 12 for p in voice.notes[0].pitches) == [0, 4, 11]


def test_voicing_rootless_drops_root():
    voice = Song().section("R").voice("x")
    voice.harmony("Cmaj9", style="block", voicing="rootless")
    assert 0 not in [p % 12 for p in voice.notes[0].pitches]


def test_voicing_drop2_widens_spread():
    drop = Song().section("D").voice("x")
    drop.harmony("Cmaj7", style="block", voicing="drop2")
    plain = Song().section("P").voice("y")
    plain.harmony("Cmaj7", style="block", voicing="plain")

    def spread(v):
        p = v.notes[0].pitches
        return max(p) - min(p)
    assert spread(drop) > spread(plain)


def test_voicing_unknown_rejected():
    try:
        Song().section("U").voice("x").harmony("C", voicing="bogus")
        raise AssertionError("voicing check did not fire")
    except CompositionError as e:
        assert "voicing" in str(e)


def test_jukebox_tempo_factor():
    assert jukebox.tempo_factor(100) == 1.0
    assert jukebox.tempo_factor(200) == 2.0
    assert jukebox.tempo_factor(50) == 0.5
    assert jukebox.tempo_factor(5) == 0.1        # clamped floor
    assert jukebox.tempo_factor(9000) == 4.0     # clamped ceiling


def test_jukebox_pretty_title():
    assert jukebox.pretty_title("a/b/silver_dollar_saloon.mid") == \
        "Silver Dollar Saloon"
    assert jukebox.pretty_title("player_piano_study_1.mid") == \
        "Player Piano Study 1"


def test_jukebox_port_selection():
    pick = jukebox.Player._auto_select
    assert pick(["Midi Through:0", "Digital Piano:1"]) == "Digital Piano:1"
    assert pick(["Midi Through:0", "Some Device"]) == "Some Device"
    assert pick(["Midi Through:0"]) == "Midi Through:0"   # loopback fallback


def test_minor_key_signature():
    voice = Song(key="Dm").section("K").voice("m")
    voice.bars("b4q d5q a4q b4q |")
    assert 70 in voice.notes[0].pitches  # B-flat via the key signature


def test_tuplet_division():
    voice = Song().section("T").voice("m")
    voice.bars("{c4 d4 e4}q c4q c4h |")
    assert abs(voice.total_beats() - 4.0) < 1e-9
    assert len(voice.notes) == 5
    assert abs(voice.notes[0].beats - 1 / 3) < 1e-9


def test_ninth_chord_voicing():
    voice = Song().section("N").voice("x")
    voice.harmony("Cmaj9 Dm9 G9 Cadd9 C6", style="block")
    assert len(voice.notes[0].pitches) == 5


def test_smooth_voicing_reduces_movement():
    song = Song()
    plain = song.section("P").voice("x")
    plain.harmony("C G", style="block", voicing="plain")
    smooth = song.section("S").voice("y")
    smooth.harmony("C G", style="block", voicing="smooth")

    def movement(v):
        a, b = v.notes[0].pitches, v.notes[1].pitches
        return sum(abs(x - y) for x, y in zip(sorted(a), sorted(b)))

    assert movement(smooth) <= movement(plain)


def test_ritardando_ramp():
    song = Song(tempo=100)
    song.section("R").voice("m").bars("c4w | c4w | c4w | c4w |")
    song.ritardando("R", 2, 4, 60)
    song.arrange("R")
    tempos = [a for (_, k, _, a, _) in song._events()[0] if k == "tempo"]
    assert len(tempos) >= 8
    assert tempos[-1] < 75


def test_bar_error_reports_difference():
    try:
        Song().section("E").voice("m").bars("c4q d4q e4q |")
        raise AssertionError("bar check did not fire")
    except CompositionError as e:
        assert "short by 1.0" in str(e)
        assert "'q'" in str(e)


def test_uppercase_pitch_hint():
    try:
        Song().section("E2").voice("m").bars("C4q |")
        raise AssertionError("suggestion did not fire")
    except CompositionError as e:
        assert "lowercase" in str(e)


def test_pitch_range():
    try:
        Song().section("R1").voice("m").bars("c0q c0q c0q c0q |")
        raise AssertionError("range check did not fire")
    except CompositionError as e:
        assert "instrument range" in str(e)
    wide = Song(pitch_range=(0, 127)).section("R2").voice("m")
    wide.bars("c0q c0q c0q c0q |")
    assert wide.notes[0].pitches == [12]


def test_report_structure():
    song = Song(tempo=120)
    song.section("A").voice("m").bars("c4q e4q g4q c5q |")
    song.arrange("A")
    r = song.report()
    assert r["duration_s"] == 2.0
    assert r["sections"][0]["voices"][0]["range"] == [60, 72]


def test_lint_detects_parallel_fifths():
    song = Song()
    sec = song.section("X")
    sec.voice("a").bars("c4q d4q e4q f4q |")
    sec.voice("b").bars("g4q a4q b4q c5q |")
    song.arrange("X")
    findings = song.lint(quiet=True)
    assert any("parallel fifths" in f for f in findings)


def test_retro_reverses_tuplet_members():
    assert retro("{c4 d4 e4}q f4q") == "f4q {e4 d4 c4}q"


def test_retro_keeps_grace_attached():
    assert retro("+d5 c5q e5q") == "e5q +d5 c5q"


def test_retro_writes_sticky_state_explicitly():
    assert retro("c5q d e") == "e5q d5q c5q"          # octaves explicit
    assert retro("c4e {d4 e4 f4} g4q") == "g4q {f4 e4 d4}e c4e"
    assert retro("c4q d4'") == "d4q' c4q"             # dur before marks


def test_chord_member_duration_rejected():
    try:
        Song().section("CM").voice("m").bars("[c4q e4]h [c4 e4]h |")
        raise AssertionError("member duration check did not fire")
    except CompositionError as e:
        assert "after the ']'" in str(e)


def test_chord_member_mark_rejected():
    try:
        Song().section("CM").voice("m").bars("[c4> e4]h [c4 e4]h |")
        raise AssertionError("member mark check did not fire")
    except CompositionError as e:
        assert "marks" in str(e)


def test_tuplet_member_mark_rejected():
    try:
        Song().section("TM").voice("m").bars("{c4> d4 e4}q c4q c4h |")
        raise AssertionError("tuplet member mark check did not fire")
    except CompositionError as e:
        assert "tie" in str(e)


def test_trill_too_short_rejected():
    try:
        Song().section("TR").voice("m").bars("c4s% c4s c4e c4q c4h |")
        raise AssertionError("trill length check did not fire")
    except CompositionError as e:
        assert "trill" in str(e)


def test_trill_alternates_without_stutter():
    song = Song(humanize=0, expressive=False)
    song.section("T").voice("m").bars("c4h% c4h |")
    song.arrange("T")
    trill = [n.pitches[0] for n in song.sections["T"].voices[0].notes][:-1]
    assert 62 in trill                    # the upper neighbor sounds
    assert all(a != b for a, b in zip(trill, trill[1:]))   # no repeat


def test_harmony_range_guard():
    try:
        Song().section("HR").voice("m").harmony("C", style="stride",
                                                octave=1)
        raise AssertionError("harmony range check did not fire")
    except CompositionError as e:
        assert "range" in str(e)


def test_unknown_section_reported():
    song = Song()
    song.section("A").voice("m").bars("c4w |")
    song.arrange("A")
    try:
        song.events(order=["Nope"])
        raise AssertionError("unknown section check did not fire")
    except CompositionError as e:
        assert "Nope" in str(e)


def test_duplicate_section_rejected():
    song = Song()
    song.section("A")
    try:
        song.section("A")
        raise AssertionError("duplicate section check did not fire")
    except CompositionError as e:
        assert "already exists" in str(e)


def test_harmony_slots_validated():
    try:
        Song().section("SL").voice("m").harmony("C G", slots="quarter")
        raise AssertionError("slots check did not fire")
    except CompositionError as e:
        assert "slots" in str(e)


def test_grace_needs_following_strike():
    song = Song()
    song.section("G1").voice("m").bars("c4h. e4q +g4 |")
    try:
        song.report()
        raise AssertionError("trailing grace check did not fire")
    except CompositionError as e:
        assert "grace" in str(e)
    song2 = Song()
    song2.section("G2").voice("m").bars("c4q +d4 rq e4h |")
    try:
        song2.report()
        raise AssertionError("grace-before-rest check did not fire")
    except CompositionError as e:
        assert "rest" in str(e)


def test_grace_duration_rejected():
    try:
        Song().section("GD").voice("m").bars("+d5q c5q c5q c5h |")
        raise AssertionError("grace duration check did not fire")
    except CompositionError as e:
        assert "duration" in str(e)


def test_tie_accepts_reordered_chord():
    song = Song()
    song.section("TC").voice("m").bars("[c4 e4]h~ [e4 c4]h |")
    song.arrange("TC")
    song.report()                         # must not raise
    ons = [e for e in song.events() if e[1] == "on"]
    assert len(ons) == 2                  # tie carries: one strike per pitch


def test_double_cresc_rejected():
    try:
        Song().section("DC").voice("m").bars(
            "cresc c4q dim d4q !f e4q f4q |")
        raise AssertionError("double cresc check did not fire")
    except CompositionError as e:
        assert "still open" in str(e)


def test_render_stamp_skips_and_rerenders():
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        script = os.path.join(d, "one.py")
        with open(script, "w") as fh:
            fh.write("open('one.mid','wb').write(b'x')\n"
                     "open('count.txt','a').write('.')\n")

        def runs():
            with open(os.path.join(d, "count.txt")) as fh:
                return len(fh.read())

        midis, errors = jukebox.render_scores(d)
        assert midis and not errors and runs() == 1
        jukebox.render_scores(d)              # unchanged: not re-run
        assert runs() == 1
        mtime = os.path.getmtime(script)
        os.utime(script, (mtime + 2, mtime + 2))
        jukebox.render_scores(d)              # edited: re-run
        assert runs() == 2
        jukebox.render_scores(d, force=True)  # forced: re-run
        assert runs() == 3
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_forwarder_survives_port_failures():
    import random
    import socket
    import threading
    import time
    real_get = jukebox.mido.get_output_names
    real_open = jukebox.mido.open_output
    calls = {"n": 0}

    def fake_get():
        calls["n"] += 1
        return [] if calls["n"] == 1 else ["Fake Piano"]

    def fake_open(name):
        raise RuntimeError("port busy")

    jukebox.mido.get_output_names = fake_get
    jukebox.mido.open_output = fake_open
    try:
        started = None
        for _ in range(5):                    # find a free port
            port = random.randint(21000, 39000)
            th = threading.Thread(target=jukebox.run_forwarder,
                                  args=("127.0.0.1", port), daemon=True)
            th.start()
            time.sleep(0.3)
            if th.is_alive():
                started = port
                break
        assert started, "forwarder never started"
        for _ in range(3):    # no-ports, then open-failure, then again:
            c = socket.create_connection(("127.0.0.1", started), timeout=5)
            c.close()         # each failure must leave the daemon alive
            time.sleep(0.3)
    finally:
        jukebox.mido.get_output_names = real_get
        jukebox.mido.open_output = real_open


def test_lint_catches_parallel_against_held_note():
    # Voice b holds c4 across beat 2 while the top line moves; the fifths
    # fall between the held note and the note struck against it, which a
    # shared-onset check misses and sounding-pitch sampling catches.
    song = Song()
    song.section("H").voice("a").bars("c5q g4q a4q g4q |")
    song.sections["H"].voice("b").bars("c4h d4q e4q |")
    song.arrange("H")
    findings = song.lint(quiet=True)
    assert any("parallel fifths" in f and "beat 3" in f for f in findings), \
        findings


def test_events_memoized_until_mutation():
    song = Song(tempo=120)
    sec = song.section("A")
    sec.voice("m").bars("c4q e4q g4q c5q |")
    song.arrange("A")
    first = song._events()
    assert song._events() is first          # unchanged: served from cache
    sec.voice("n").bars("e4q g4q c5q e5q |")
    assert song._events() is not first      # a new voice invalidated it
    assert song.report()["duration_s"] == 2.0


def test_cache_reflects_inplace_note_edit():
    # Editing a Note in place is the advertised raw-API path and changes
    # neither _rev nor the note count, so the render must be invalidated
    # by content, not by a count heuristic.
    song = Song(expressive=False, humanize=0)   # so velocity passes through
    voice = song.section("A").voice("m")
    voice.bars("c4q d4q e4q f4q |")
    song.arrange("A")
    assert [p for (_, k, _, p, _) in song.events() if k == "on"][0] == 60
    voice.notes[0].pitches = [72]              # raw in-place pitch edit
    assert [p for (_, k, _, p, _) in song.events() if k == "on"][0] == 72
    voice.notes[0].vel = 33                     # a non-pitch field too
    assert [b for (_, k, _, p, b) in song.events()
            if k == "on" and p == 72][0] == 33


def test_chord_pitches_matches_harmony_voice():
    # The module helper and the harmony path share one chord parser.
    for sym in ("C", "Am7", "F/A", "Cmaj9", "D7b9"):
        voice = Song().section("S").voice("x")
        voice.harmony(sym, style="block", octave=4)
        assert voice.notes[0].pitches == chord_pitches(sym, octave=4), sym


def test_stretch_any_factor():
    assert stretch("c4e", 3) == "c4q."             # 0.5 * 3 = 1.5
    assert stretch("c4q d4e", 0.5) == "c4e d4s"
    try:
        stretch("c4q", 5)                          # 5 beats: unspellable
        raise AssertionError("stretch factor check did not fire")
    except CompositionError as e:
        assert "not spellable" in str(e)


def test_report_pitch_metrics():
    s = Song(key="C")
    s.section("A").voice("m").bars("c4q e4q g4q +a4 c5q | c4q f#4q e4q c5q |")
    s.arrange("A")
    m = s.report()["sections"][0]["voices"][0]
    assert m["grace"] == 1                          # the a4 grace is counted
    assert len(m["pitch_classes"]) == 12
    assert 0 < m["out_of_key_rate"] < 1             # sounding f# is out of key
    assert isinstance(m["intervals"], dict)
    assert 0 <= m["self_similarity"] <= 1


def test_absolute_onset_anchor():
    v = Song(time="7/8").section("A").voice("m").absolute_onsets()
    v.bars("c5e d5e e5e@1 f5e g5e@2 a5e b5e |")
    assert abs(v.total_beats() - 3.5) < 1e-9
    fill = Song().section("F").voice("m").absolute_onsets()
    fill.bars("c5q d5q@3 |")                        # a rest fills to beat 3
    assert abs(fill.total_beats() - 4.0) < 1e-9
    assert fill.notes[1].pitches == []


def test_absolute_onset_optin_and_drift():
    try:
        Song().section("N").voice("m").bars("c5q@0 c5q c5q c5q |")
        raise AssertionError("opt-in check did not fire")
    except CompositionError as e:
        assert "absolute mode" in str(e)
    try:
        Song().section("D").voice("m").absolute_onsets().bars("c5h d5h@1 |")
        raise AssertionError("drift check did not fire")
    except CompositionError as e:
        assert "before the current position" in str(e)


def test_onset_anchor_carries_its_marks():
    # Marks and a grace written for an anchored note stay with it rather
    # than with the rest that fills the gap before it.
    s = Song(expressive=False, humanize=0)
    v = s.section("A").voice("m").absolute_onsets()
    v.bars("c5q ped !f +e5 d5q@3 |")
    s.arrange("A")
    s.report()                                      # the grace precedes d5
    cc = [(t, a) for (t, k, _c, a, _b) in s.events() if k == "cc64"]
    assert cc == [(3 * 480 + 10, 127), (1900, 0)]   # pressed at the anchor
    assert v.dyn_marks == {3: "f"}                  # on d5, past rest and grace
    assert "\\f" in s.to_lilypond()
    plain = Song()
    plain.section("B").voice("m").bars("c5q !f +e5 d5q e5h |")
    plain.arrange("B")
    assert "\\f" in plain.to_lilypond()             # a dynamic before a grace


def test_drum_voice():
    s = Song(time="4/4")
    k = s.section("A").drums("kit", vel=80)
    k.bars("bde hh sn hh bd hh sn hh | [bd hh]q sn hh sn |")
    s.arrange("A")
    ons = [e for e in s.events() if e[1] == "on"]
    assert {e[2] for e in ons} == {9}               # GM percussion channel
    assert {36, 38, 42} <= {e[3] for e in ons}      # bd, sn, hh
    assert s.report()["sections"][0]["voices"][0]["drum"] is True
    try:
        Song().section("Z").drums("k").bars("zzq |")
        raise AssertionError("unknown drum check did not fire")
    except CompositionError as e:
        assert "unknown drum" in str(e)


def test_lint_strict_adds_checks():
    s = Song(key="C")
    s.section("X").voice("hi").bars("g4q g4q c4q g4q |")   # dips below lo
    s.sections["X"].voice("lo").bars("e4q e4q e4q e4q |")
    s.arrange("X")
    full = s.lint(quiet=True)
    strict = s.lint(quiet=True, mode="strict")
    assert len(strict) >= len(full)
    assert any("crossing" in f for f in strict)
    try:
        s.lint(quiet=True, mode="bogus")
        raise AssertionError("mode check did not fire")
    except CompositionError as e:
        assert "strict" in str(e)


def test_lilypond_export():
    s = Song(tempo=90, time="3/4", key="F")
    s.section("A").voice("rh").bars("f4q a4q c5q | [f4 a4 c5]h.^ |")
    s.arrange("A")
    ly = s.to_lilypond()
    assert "\\version" in ly and "\\score" in ly
    assert "\\key f \\major" in ly and "\\time 3/4" in ly
    assert "\\new Staff" in ly
    assert "<f' a' c''>" in ly                      # chord, engraved


def _key_notes(song):
    """(on, off) ticks per (channel, pitch), asserting that each key's
    note-ons and note-offs alternate."""
    keys = {}
    for t, k, ch, p, _b in song.events():
        if k in ("on", "off"):
            keys.setdefault((ch, p), []).append((t, k))
    notes = {}
    for key, seq in keys.items():
        assert [k for _t, k in seq] == ["on", "off"] * (len(seq) // 2), \
            (key, seq)
        notes[key] = [(seq[i][0], seq[i + 1][0])
                      for i in range(0, len(seq), 2)]
    return notes


def test_legato_does_not_cut_a_restrike():
    song = Song(expressive=False, humanize=0)
    song.section("A").voice("m").bars("c4q_ c4q c4h |")
    song.arrange("A")
    notes = _key_notes(song)[(0, 60)]
    assert notes[1] == (480, 480 + int(480 * 0.92))   # full length


def test_swing_does_not_cut_a_restrike():
    song = Song(swing=0.64, expressive=False, humanize=0)
    song.section("A").voice("m").bars("c4e c4e c4e c4e c4h |")
    song.arrange("A")
    notes = _key_notes(song)[(0, 60)]
    assert notes[-1] == (960, 960 + int(960 * 0.92))  # the closing half note


def test_short_rolled_chord_releases_every_note():
    song = Song(expressive=False, humanize=0)
    song.section("A").voice("m").bars("[c4 e4 g4 c5 e5]s& c4s c4e c4q c4h |")
    song.arrange("A")
    notes = _key_notes(song)
    assert all(on < off for seq in notes.values() for on, off in seq)
    assert [seq[0][0] for p, seq in sorted(notes.items())
            if p[1] != 60] == [22, 44, 66, 88]        # the roll, compressed


def test_unison_strikes_merge():
    song = Song(expressive=False, humanize=0)
    sec = song.section("U")
    sec.voice("a").bars("c4w |")
    sec.voice("b").bars("c4h e4h |")
    song.arrange("U")
    assert _key_notes(song)[(0, 60)] == [(0, int(1920 * 0.92))]


def test_tempo_plan_stays_in_its_section():
    song = Song(tempo=120)
    song.section("A").voice("m").bars("c4w | c4w |")
    song.section("B").voice("m").bars("c4w | c4w |")
    song.ritardando("A", 1, 2, 60)
    song.arrange("A B")
    tempos = [(t, a) for (t, k, _c, a, _b) in song.events() if k == "tempo"]
    assert tempos[-1] == (8 * 480, 120)               # B starts a tempo


def test_step_after_ramp_takes_effect():
    song = Song(tempo=100)
    song.section("A").voice("m").bars("c4w | c4w | c4w | c4w | c4w |")
    song.ritardando("A", 1, 3, 60)
    song.tempo_change("A", 4, 120)
    song.arrange("A")
    tempos = dict((t, a) for (t, k, _c, a, _b) in song.events()
                  if k == "tempo")
    assert tempos[2 * 1920] == 60                    # the ramp's target
    assert tempos[3 * 1920] == 120                   # the later step wins


def test_cresc_keeps_accents():
    voice = Song().section("A").voice("m", vel=40)
    voice.bars("cresc c4q> d4q e4q f4q> | !f g4w |")
    assert [n.vel for n in voice.notes] == [59, 55, 62, 82, 70]


def test_tied_trill_holds_into_next_note():
    def strikes(text):
        song = Song(expressive=False, humanize=0)
        song.section("T").voice("m").bars(text)
        song.arrange("T")
        return len(_key_notes(song)[(0, 60)])
    assert strikes("c4h%~ c4h |") == strikes("c4h% c4h |") - 1
    try:
        Song().section("X").voice("m").bars("c4h%~ d4h |")
        raise AssertionError("trill tie check did not fire")
    except CompositionError as e:
        assert "tie" in str(e)


def test_trill_neighbor_stays_in_range():
    try:
        Song().section("T").voice("m").bars("c8h% c8h |")
        raise AssertionError("trill range check did not fire")
    except CompositionError as e:
        assert "range" in str(e)


def test_transpose_moves_voice_keys():
    song = Song(key="C")
    voice = song.section("A").voice("m")
    voice.bars("c4q d4q e4q f4q | g4q a4q b4q c5q |")
    song.arrange("A")
    song.transpose(3)
    assert song.report()["sections"][0]["voices"][0]["out_of_key_rate"] == 0
    voice.bars("e4q f4q g4q a4q |")                   # read in E-flat now
    assert voice.notes[-4].pitches == [63]


def test_transpose_spells_every_key():
    for key, semis, want in (("Am", -1, "G#m"), ("Cm", 1, "C#m"),
                             ("G#m", 2, "Bbm"), ("Gb", 12, "Gb")):
        song = Song(key=key)
        song.section("A").voice("m").bars("a4w |")
        song.arrange("A")
        song.transpose(semis)
        assert song.key == want, (key, semis, song.key)
        song.to_lilypond()                            # the label resolves


def test_transpose_range_error_changes_nothing():
    song = Song()
    sec = song.section("H")
    sec.voice("lo").bars("c4w |")
    sec.voice("hi").bars("a7w |")
    song.arrange("H")
    try:
        song.transpose(24)
        raise AssertionError("range guard did not fire")
    except CompositionError:
        pass
    assert sec.voices[0].notes[0].pitches == [60]


def test_variant_keeps_drums_and_meter():
    song = Song(time="4/4")
    sec = song.section("J", time="6/8")
    sec.voice("bass").bars("c2e d2e c2e d2e c2e d2e |")
    sec.drums("kit").bars("bde sne bde sne bde sne |")
    sec.variant("J2")
    song.arrange("J J2")
    j2 = song.sections["J2"]
    assert [v.drums for v in j2.voices] == [False, True]
    assert j2.time_sig == "6/8"
    assert song.lint(quiet=True, mode="homophonic") == []
    assert "\\time 4/4" not in song.to_lilypond()


def test_pickup_aligns_bar_effects():
    song = Song(tempo=100, time="3/4", pickup=1, humanize=0)
    sec = song.section("A")
    sec.voice("m", vel=50).bars("c4q | e4q e4q e4q | e4q e4q e4q |")
    sec.pedal("bar")
    song.tempo_change("A", 2, 50)
    song.arrange("A")
    ev = song.events()
    assert [t for (t, k, _c, _p, b) in ev if k == "on" and b == 53] \
        == [480, 1920]                                # the two downbeats
    assert [t for (t, k, _c, a, _b) in ev if k == "cc64" and a == 127] \
        == [10, 490, 1930]                            # pickup, bar 1, bar 2
    assert next(t for (t, k, _c, a, _b) in ev
                if k == "tempo" and a == 50) == 1920


def test_swing_follows_a_half_beat_pickup():
    song = Song(swing=0.64, pickup=0.5, expressive=False, humanize=0)
    song.section("A").voice("m").bars(
        "g4e | c5e d5e e5e f5e g5e a5e b5e c6e |")
    song.arrange("A")
    ons = [t for (t, k, _c, _p, _b) in song.events() if k == "on"]
    assert ons[:4] == [67, 240, 547, 720]             # offbeats swing


def test_pedal_lift_stays_inside_its_section():
    song = Song()
    a = song.section("A")
    a.voice("m").bars("c4w |")
    a.pedal(1.5)
    b = song.section("B")
    b.voice("m").bars("e4w |")
    b.pedal("bar")
    song.arrange("A B")
    cc = [(t, v) for (t, k, _c, v, _b) in song.events() if k == "cc64"]
    assert (1900, 0) in cc and (1930, 127) in cc
    assert not any(1930 < t < 3820 for t, _v in cc)   # B's pedal holds


def test_harmony_follows_the_section_pickup():
    song = Song(pickup=1)
    a = song.section("A")
    a.voice("rh").bars("g4q | c5q d5q e5q f5q |")
    a.voice("lh").harmony("C")
    b = song.section("B")
    b.voice("rh").bars("c5q d5q e5q f5q |")
    b.voice("lh").harmony("C")
    song.arrange("A B")
    song.report()                                     # lengths agree
    assert a.voices[1].notes[0].pitches == []         # A's pickup rest
    assert b.voices[1].notes[0].pitches != []         # B opens on beat 1


def test_harmony_before_melody_still_fits_a_downbeat_section():
    song = Song(pickup=1)
    b = song.section("B")
    b.voice("lh").harmony("C G7")                 # written first: guesses
    b.voice("rh").bars("c5q d5q e5q f5q | g5w |") # opens on a downbeat
    song.arrange("B")
    song.report()                                 # the guessed rest yields
    assert b.voices[0].notes[0].pitches != []
    a = Song(pickup=1).section("A")
    a.voice("lh").harmony("C")
    a.voice("rh").bars("g4q | c5q d5q e5q f5q |") # a pickup: the rest stays
    assert a.length_beats() == 5.0


def test_lilypond_tuplets_and_pickups():
    s = Song(pickup=1)
    s.section("A").voice("m").bars(
        "g4q | {c4 d4 e4 f4 g4}q {a4 b4 c5}q c5h |")
    s.arrange("A")
    ly = s.to_lilypond()
    assert "\\partial 4" in ly
    assert "\\tuplet 5/4 { c'16 d'16 e'16 f'16 g'16 }" in ly
    assert "\\tuplet 3/2 { a'8 b'8 c''8 }" in ly


def test_lilypond_splits_lengths_with_no_single_value():
    s = Song(time="5/4")
    sec = s.section("A")
    sec.voice("rh").bars("c5h. e5h |")
    sec.voice("lh").harmony("C", style="block")      # a 5-beat chord
    s.arrange("A")
    assert "<c e g>1~ <c e g>4" in s.to_lilypond()


def test_lilypond_drum_staff():
    s = Song()
    s.section("A").drums("kit").bars("bde hh sn hh [bd hh]q snq |")
    s.arrange("A")
    ly = s.to_lilypond()
    assert "\\new DrumStaff" in ly and "\\drummode" in ly
    assert "bd8 hh8 sn8 hh8 <bd hh>4 sn4" in ly


def test_double_dotted_durations():
    voice = Song().section("D").voice("m")
    voice.bars("c4q.. c4s c4h |")
    assert [n.beats for n in voice.notes] == [1.75, 0.25, 2.0]
    assert stretch("c4q..", 2) == "c4h.."


def test_repetition_of_tokens_and_groups():
    voice = Song().section("R").voice("m")
    voice.bars("c4e*8 | (d4e e4e)*4 | (f4q g4q a4q b4q |)*2")
    assert len(voice.notes) == 24 and abs(voice.total_beats() - 16) < 1e-9
    try:
        Song().section("U").voice("m").bars("(c4e d4e c4q c4h |")
        raise AssertionError("unbalanced group check did not fire")
    except CompositionError as e:
        assert "group" in str(e)


def test_notated_pedaling():
    song = Song()
    song.section("P").voice("m").bars("ped c4h e4h | ped g4h lift c5h |")
    song.arrange("P")
    cc = [(t, v) for (t, k, _c, v, _b) in song.events() if k == "cc64"]
    assert cc == [(10, 127), (1900, 0), (1930, 127), (2860, 0)]


def test_fermata_holds_time():
    song = Song(tempo=60, fermata=1.5)
    song.section("F").voice("m").bars("c4h c4h^ |")
    song.section("G").voice("m").bars("c4w |")
    song.arrange("F G")
    assert song.report()["duration_s"] == 2 + 3 + 4    # the hold, then a tempo


def test_fermata_on_a_rest_is_a_pause():
    song = Song(tempo=60, fermata=2.0)
    song.section("P").voice("m").bars("c4h rh^ |")
    song.arrange("P")
    assert song.report()["duration_s"] == 2 + 4


def test_harmony_pattern_figures_the_ladder():
    voice = Song().section("H").voice("x")
    voice.harmony("C", octave=3, pattern="0 2 4 2", unit=0.5)
    assert [n.pitches for n in voice.notes][:4] == [[48], [55], [64], [55]]
    trip = Song().section("T").voice("x")
    trip.harmony("C G/B", slots="half", octave=2, pattern="0 1 2", unit=1 / 3)
    assert len(trip.notes) == 12 and trip.notes[6].pitches == [35]  # the B
    for bad, word in (("0 x", "pattern step"), ("0 99", "ladder")):
        try:
            Song().section("E").voice("x").harmony("C", pattern=bad)
            raise AssertionError("pattern check did not fire")
        except CompositionError as e:
            assert word in str(e)


def test_transpose_fragment_spells_by_interval():
    assert transpose("b4q c5e d#5e", 3) == "dn5q eb5e f#5e"
    assert transpose("bb4q e5 f#5", -1, key="F") == "an4q d#5 e#5"
    assert transpose("c4q", 12) == "cn5q"


def test_double_adds_octaves_and_thirds():
    assert double("a4q d5q. e5e", -7) == "[a3 a4]q [d4 d5]q. [e4 e5]e"
    assert double("c4q e g |", 7) == "[c4 c5]q [e4 e5] [g4 g5] |"
    assert double("c#5q", -7) == "[c#4 c#5]q"          # an exact octave
    assert double("f5q e5", -2) == "[d5 f5]q [c5 e5]"  # thirds in the key
    assert double("{c4 d4 e4}q +f4 g4q c5e@2", 7) == \
        "{[c4 c5] [d4 d5] [e4 e5]}q +f4 [g4 g5]q [c5 c6]e@2"
    v = Song(key="Dm", time="3/4").section("A").voice("m")
    v.bars(double("f5q e5q d5q | c#5h. |", -2))
    assert v.notes[3].pitches == [69, 73]               # a4 under c#5
    try:
        double("c5h% c5h", 7)
        raise AssertionError("trill check did not fire")
    except CompositionError as e:
        assert "trill" in str(e)


def test_harmonize_voices_cleanly_against_the_bass():
    mel = ("a4q d5q. e5e | f5q e5q. d5e | c#5q d5q. a4e | b4q c5q. g4e |"
           " a4q f5q. e5e | c5q g5q. f5e | e5q d5q. f5e | e5h. |")
    bass = ("d3q f3q bb2q | a2q c#3q e3q | a2q d3q f3q | e3q c3q bb2q |"
            " f2q a2q c3q | e3q c3q g2q | a2q f3q d3q | e3q a2q c#3q |")
    for voices in (2, 3, 4):
        out = harmonize(mel, "Dm A7 Dm C7 F C Dm A", key="Dm",
                        voices=voices, bass=bass)
        s = Song(time="3/4", key="Dm")
        sec = s.section("C")
        sec.voice("rh").bars(out)
        sec.voice("lh").bars(bass)
        s.arrange("C")
        assert s.lint(quiet=True) == [], voices     # no parallels at all
        assert all(len(n.pitches) == voices for n in sec.voices[0].notes)


def test_harmonize_passes_marks_and_keeps_ties():
    out = harmonize("!p c5h~ c5q +d5 e5q | rq g5q.% f5e e5q |", "C G7")
    assert out.startswith("!p [") and "+d5" in out and "g5q.%" in out
    v = Song().section("T").voice("m")
    v.bars(out)                                    # the tie holds its chord
    assert v.notes[0].pitches == v.notes[1].pitches
    assert harmonize("c5q d5 e5 f5 |", "C G7", slots=2).count("[") == 4
    try:
        harmonize("c5q d5q e5q f5q | g5w |", "C")
        raise AssertionError("symbol count check did not fire")
    except CompositionError as e:
        assert "chord symbols" in str(e)


def test_harmonize_rejects_bad_slots():
    for bad in ("quarter", 0, -2, True):
        try:
            harmonize("c5q d5q e5q f5q |", "C", slots=bad)
            raise AssertionError("slots check did not fire")
        except CompositionError as e:
            assert "slots" in str(e)
    assert harmonize("c5h e5h |", "C G7", slots="half") == \
        harmonize("c5h e5h |", "C G7", slots=2)
    # a number written as a string, as the MCP tool passes it
    assert harmonize("c5q d5 e5 f5 |", "C G7", slots="2") == \
        harmonize("c5q d5 e5 f5 |", "C G7", slots=2)


def test_note_pitch_and_name():
    assert note_pitch("c#5") == 73
    assert note_pitch("b4", key="F") == 70             # the signature applies
    assert note_pitch("bn4", key="F") == 71
    assert note_name(61, "Dm") == "c#4"                 # the leading tone
    assert note_name(63, "Dm") == "eb4"                 # the Neapolitan
    assert note_name(71, "Gb") == "cb5" and note_name(65, "F#") == "e#4"
    assert note_name(60) == "cn4"                       # explicit natural
    for key in ("C", "Dm", "Gb", "F#", "Bbm", "E"):
        for p in range(21, 109):
            assert note_pitch(note_name(p, key)) == p, (key, p)
    try:
        note_pitch("c#")
        raise AssertionError("octave check did not fire")
    except CompositionError as e:
        assert "octave" in str(e)


def test_transpose_chords_spells_consistently():
    assert transpose_chords("C G7/B Am*2 . | F/A", 1) == \
        "Db Ab7/C Bbm*2 . | Gb/Bb"
    assert transpose_chords("Dm A7 Bb Gm/Bb", 3) == "Fm C7 Db Bbm/Db"
    assert transpose_chords("Am E7", 4, key="C#m") == "C#m G#7"
    v = Song().section("A").voice("x")
    v.harmony(transpose_chords("C G7", 2))
    assert v.notes[0].pitches == chord_pitches("D", 3)


def test_harmony_slots_by_the_beat():
    v = Song(time="3/4").section("A").voice("x")
    v.harmony("Dm A7 .", slots=1)                      # i-V split 1 + 2
    assert [n.beats for n in v.notes] == [1.0, 1.0, 1.0]
    assert v.notes[1].pitches == chord_pitches("A7", 3)
    w = Song(time="5/16").section("B").voice("x")
    w.harmony("C G", style="alberti")                  # slots of 1.25 beats
    assert abs(w.total_beats() - 2.5) < 1e-9


def test_lint_only_one_section():
    s = Song()
    a = s.section("A")
    a.voice("x").bars("c4q d4q e4q f4q |")
    a.voice("y").bars("g4q a4q b4q c5q |")
    b = s.section("B")
    b.voice("x").bars("c4w |")
    b.voice("y").bars("e4w |")
    s.arrange("A B")
    assert s.lint(quiet=True, only="B") == []
    assert s.lint(quiet=True, only=["A"])            # the parallels in A
    try:
        s.lint(quiet=True, only="Z")
        raise AssertionError("section check did not fire")
    except CompositionError as e:
        assert "Z" in str(e)


def test_chords_names_the_harmony():
    s = Song(key="C")
    a = s.section("A")
    a.voice("rh").bars("e5q g5q c6h | d5q f5q b5h |")
    a.voice("lh").harmony("C G7", octave=2, pattern="0 2 4 2", unit=0.5)
    s.arrange("A")
    assert [c["chord"] for c in s.chords(per="bar")] == ["C", "G7"]
    minor = Song(key="Am")
    minor.section("M").voice("x").harmony("Am Dm/F E7 Am", octave=3)
    minor.arrange("M")
    assert [c["chord"] for c in minor.chords(per="bar")] == \
        ["Am", "Dm/F", "E7", "Am"]


def test_cresc_follows_time_not_note_count():
    voice = Song().section("C").voice("m", vel=40)
    voice.bars("cresc c4h% c4q c4q | !f c4w |")
    after_trill = voice.notes[-3]                 # the quarter on beat 3
    assert after_trill.vel == int(40 + (70 - 40) * 3 / 4)


def test_title_and_composer_metadata():
    s = Song(title="Evening", composer="An Agent")
    s.section("A").voice("m").bars("c4w |")
    s.arrange("A")
    mid = s._midifile()
    names = [m.name for m in mid.tracks[0] if m.type == "track_name"]
    assert names == ["Evening"]
    ly = s.to_lilypond()
    assert 'title = "Evening"' in ly and 'composer = "An Agent"' in ly


def test_program_changes_per_section():
    s = Song()
    s.section("A").voice("m", program=0).bars("c4w |")
    s.section("B").voice("m", program=40).bars("c4w |")
    s.arrange("A B")
    progs = []
    t = 0
    for msg in jukebox.mido.merge_tracks(s._midifile().tracks):
        t += msg.time
        if msg.type == "program_change":
            progs.append((t, msg.program))
    assert progs == [(0, 0), (1920, 40)]


def test_strict_lint_flags_unreachable_chords():
    s = Song()
    sec = s.section("W")
    sec.voice("lh").bars("[c3 e4]q [c3 g4]q [c3 g4]h& |")   # 10th ok, 12th not
    s.arrange("W")
    wide = [f for f in s.lint(quiet=True, mode="strict") if "wide chord" in f]
    assert len(wide) == 1                         # the rolled one is fine


def test_septuplets_do_not_drift():
    s = Song()
    sec = s.section("S")
    sec.voice("m").bars("{c4 d4 e4 f4 g4 a4 b4}q*4 | c5w |")
    s.arrange("S")
    ons = sorted(t for (t, k, _c, _p, _b) in s.events() if k == "on")
    assert 1920 in ons                            # bar 2 lands exactly


def test_lilypond_engraves_expression():
    s = Song(tempo=80, time="4/4", key="C")
    sec = s.section("E")
    sec.voice("rh").bars("!p ped c5q> d5q_ cresc e5q' f5q | !f g5h% lift"
                         " c6h^ |")
    s.ritardando("E", 2, 3, 60)
    s.arrange("E")
    ly = s.to_lilypond()
    for mark in ("\\p", "\\<", "\\f", "->", "--", "-.", "\\trill",
                 "\\fermata", "\\sustainOn", "\\sustainOff", 'tempo "rit."'):
        assert mark in ly, mark


def test_lilypond_ramp_word_follows_the_prevailing_tempo():
    s = Song(tempo=100)
    s.section("R").voice("m").bars("c4w | c4w | c4w | c4w |")
    s.tempo_change("R", 1, 60)
    s.ritardando("R", 2, 4, 90)                    # 60 rising to 90
    s.arrange("R")
    ly = s.to_lilypond()
    assert 'tempo "accel."' in ly and "rit." not in ly


def test_lilypond_keeps_written_spelling():
    s = Song(key="C")
    s.section("S").voice("m").bars("c4q eb4q d#4q +bb4 cb5q |")
    s.arrange("S")
    ly = s.to_lilypond()
    assert "ef'4" in ly and "ds'4" in ly and "bf'8" in ly and "cf''4" in ly
    s.transpose(2)                        # respelled by the interval
    ly = s.to_lilypond()
    assert "f'4" in ly and "es'4" in ly and "df''4" in ly


def test_lilypond_piano_staff_and_bass_clef():
    s = Song(key="C")
    a = s.section("A")
    a.voice("rh").bars("e5q g5q c6h |")
    a.voice("lh").harmony("C", octave=2, pattern="0 2 4 2", unit=0.5)
    s.arrange("A")
    ly = s.to_lilypond()
    assert "\\new PianoStaff" in ly
    assert ly.count("\\clef bass") == 1            # the left hand only


def test_lilypond_lifts_pedal_at_each_repeat_but_the_last():
    # a section that ends pedaled engraves its lift wherever it recurs
    # before the end, whatever the length of its name
    for a, b in (("A", "B"), ("Aa", "Bb")):
        s = Song()
        s.section(a).voice("m").bars("ped c4w |")
        s.section(b).voice("m").bars("e4w |")
        s.arrange(f"{a} {b} {a}")
        assert s.to_lilypond().count("s1*0\\sustainOff") == 1, a


def test_section_swing_overrides_the_song():
    s = Song(swing=0.5, expressive=False, humanize=0)
    s.section("STRAIGHT").voice("m").bars("c4e d4e e4e f4e g4h |")
    s.section("SWUNG").voice("m").bars("c4e d4e e4e f4e g4h |")
    s.sections["SWUNG"].swing(0.66)
    s.arrange("STRAIGHT SWUNG")
    ons = [t for (t, k, _c, _p, _b) in s.events() if k == "on"]
    assert ons[1] == 240                         # straight offbeat
    assert ons[6] == 1920 + 240 + int(0.16 * 480)  # swung offbeat


def test_song_dynamics_retune_the_levels():
    voice = Song(dynamics={"p": 50, "f": 90}).section("D").voice("m")
    voice.bars("!p c4q !f d4q !mf e4q f4q |")
    assert [n.vel for n in voice.notes] == [50, 90, 58, 58]
    try:
        Song(dynamics={"loud": 99})
        raise AssertionError("dynamics check did not fire")
    except CompositionError as e:
        assert "dynamics" in str(e)


def test_meter_changes_within_a_section():
    s = Song(time="4/4")
    sec = s.section("A")
    sec.time_change(2, "3/4")
    sec.voice("rh").bars("c5w | d5h. | M:2/4 e5h | f5h |")
    lh = sec.voice("lh")
    lh.harmony("C G C F", octave=3)               # one chord per bar
    s.arrange("A")
    assert [n.beats for n in lh.notes] == [4.0, 3.0, 2.0, 2.0]
    assert sec.locate(9.0) == "bar 4 beat 1"
    sigs = [(m.numerator, m.denominator) for m in s._midifile().tracks[0]
            if m.type == "time_signature"]
    assert sigs == [(4, 4), (3, 4), (2, 4)]
    ly = s.to_lilypond()
    assert "\\time 3/4" in ly and "\\time 2/4" in ly
    for bad, word in (("c5w | M:3/4 d5w |", "over by"),
                      ("c5h M:3/4 d5h |", "must open a bar")):
        try:
            Song().section("B").voice("m").bars(bad)
            raise AssertionError("meter check did not fire")
        except CompositionError as e:
            assert word in str(e), e
    fixed = Song().section("C")
    fixed.time_change(2, "3/4")
    try:
        fixed.voice("m").bars("c5w | M:2/4 d5h |")
        raise AssertionError("meter contradiction check did not fire")
    except CompositionError as e:
        assert "already changes" in str(e)


def test_nested_tuplets_and_sixty_fourths():
    s = Song()
    v = s.section("N").voice("m")
    v.bars("{c4 {d4 e4 f4} g4}q c4x*16 c4h |")
    s.arrange("N")
    assert [round(n.beats, 6) for n in v.notes[:5]] == \
        [round(x, 6) for x in (1 / 3, 1 / 9, 1 / 9, 1 / 9, 1 / 3)]
    assert v.notes[5].beats == 0.0625 and abs(v.total_beats() - 4) < 1e-9
    ly = s.to_lilypond()
    assert "\\tuplet 3/2 { c'8 \\tuplet 3/2 { d'16 e'16 f'16 } g'8 }" in ly
    assert "c'64" in ly


def test_save_writes_a_track_per_voice_role():
    s = Song(title="Two Hands")
    a = s.section("A")
    a.voice("rh").bars("c5w |")
    a.voice("lh").bars("c3w |")
    s.arrange("A")
    multi, single = s._midifile(), s._midifile(tracks=False)
    assert multi.type == 1
    assert [t.name for t in multi.tracks] == ["Two Hands", "rh", "lh"]
    assert all(any(m.type == "note_on" for m in t) for t in multi.tracks[1:])
    assert single.type == 0 and len(single.tracks) == 1


def test_pattern_steps_carry_their_lengths():
    v = Song(key="Am").section("H").voice("lh")
    v.harmony("Am E7", octave=2, pattern="0:e. 2:s 3+4:e 3+4:e")
    assert [n.beats for n in v.notes] == [0.75, 0.25, 0.5, 0.5] * 4
    assert v.notes[0].pitches == [45] and len(v.notes[2].pitches) == 2
    mixed = Song(time="3/4").section("M").voice("x")
    mixed.harmony("C C", pattern="0:q 2 4 r:q", unit=0.5)   # q e e q a bar
    assert [n.beats for n in mixed.notes] == [1.0, 0.5, 0.5, 1.0] * 2
    for bad, word in (("0:q. 1:q", "overrun"), ("0:z", "length")):
        try:
            Song().section("E").voice("x").harmony("C C", slots="half",
                                                   pattern=bad)
            raise AssertionError("pattern check did not fire")
        except CompositionError as e:
            assert word in str(e), e


def test_map_notes_rewrites_each_note():
    tune = "a4q b4 {c5 d5 e5}q +g4 a4q |"
    out = map_notes(tune, lambda n: [chord_tone_below(n.pitch, "Am"),
                                     n.pitch])
    assert out == ("[en4 an4]q [en4 bn4] {[an4 cn5] [an4 dn5] [cn5 en5]}q"
                   " +g4 [en4 an4]q |")
    v = Song().section("V").voice("m")
    v.bars(out)                                   # it parses as written
    assert v.notes[0].pitches == [64, 69]
    seen = []
    map_notes("c4e d4 e4 f4 | g4h a4h |", lambda n: seen.append(n) or None)
    assert [(n.pitch, n.beats, n.at, n.bar) for n in seen][4:] == \
        [(67, 2.0, 2.0, 1), (69, 2.0, 4.0, 1)]
    # sticky octaves are written out; an empty list is a rest
    assert map_notes("c5q d e", lambda n: None) == "c5q d5 e5"
    assert map_notes("c4q d e f", lambda n: [] if n.pitch == 62 else None) \
        == "c4q r e4 f4"
    try:
        map_notes("c5h% c5h", lambda n: [n.pitch - 12, n.pitch])
        raise AssertionError("trill check did not fire")
    except CompositionError as e:
        assert "trill" in str(e)


def test_chord_tone_below():
    assert chord_tone_below(72, "C") == 67             # G under C, a fourth
    assert chord_tone_below(72, "C", gap=6) == 64      # E, at least a tritone
    assert chord_tone_below(69, "Dm7") == 65           # F under A
    assert chord_tone_below(60, "C/G") == 55           # the slash bass counts


def test_same_shape_and_find_a_motif():
    hook = "a4e. g#4s a4e. b4s a4e. g4s e4e. g4s"
    assert same_shape(hook, "b4e. a#4s b4e. c#5s b4e. a4s f#4e. a4s")
    assert not same_shape(hook, "b4e. a4s b4e. c5s b4e. a4s f4e. a4s")
    assert not same_shape(hook, "a4e. g#4s a4e. b4s a4q e4e. g4s")
    # the same onsets with shorter notes: articulation, not a new motif
    assert same_shape(hook, "a4e rs g#4s a4s re b4s a4e. g4s e4e. g4s")
    s = Song()
    a = s.section("A")
    a.voice("rh").bars(hook + " | " + transpose(hook, 5) + " |")
    a.voice("lh").bars("c3w | f2w |")
    b = s.section("B")
    b.voice("rh").bars(double(hook, 7) + " | c5w |")     # in octaves
    b.voice("lh").bars("c3w | c3w |")
    s.arrange("A B")
    got = [(f["section"], f["voice"], f["at"], f["semitones"])
           for f in s.find(hook)]
    assert got == [("A", "rh", "bar 1 beat 1", 0),
                   ("A", "rh", "bar 2 beat 1", 5),
                   ("B", "rh", "bar 1 beat 1", 12)]
    assert s.find(hook, only="A") == s.find(hook)[:2]


def test_rubs_follow_the_pedal():
    def song(pedal=None, rh="b4q rq rh |", lh="rh c4h |"):
        s = Song(expressive=False, humanize=0)
        sec = s.section("A")
        sec.voice("rh").bars(rh)
        sec.voice("lh").bars(lh)
        if pedal:
            sec.pedal(pedal)
        s.arrange("A")
        return s
    assert song().rubs(quiet=True) == []            # released before c4
    held = song("bar").rubs(quiet=True)             # the pedal holds b4 on
    assert held == ["[A] rub lh/rh at bar 1 beat 3: cn4 against bn4 "
                    "(major seventh), ringing together 2 beats"]
    assert song("half").rubs(quiet=True) == []      # changed at beat 3
    notated = song(rh="ped b4q rq rh |")            # a notated pedal too
    assert len(notated.rubs(quiet=True)) == 1
    grace = song("bar", rh="+c#5 d5q rq rh |", lh="c5h rh |")
    assert any("cn5 against c#5 (minor second)" in f
               for f in grace.rubs(quiet=True))     # the grace rings on
    assert song("bar").report()["rubs"] == held


def test_from_midi_reads_a_song_back():
    import shutil
    import tempfile
    s = Song(tempo=96, time="3/4", key="F", title="Round Trip")
    a = s.section("A")
    a.voice("rh", vel=70).bars("ped f5q a5q c6q | {bb5 a5 g5}q f5h lift |"
                               " [a4 c5 f5]h. |")
    a.voice("lh", vel=50).bars("f3h. | c3h. | f2h. |")
    a.drums("kit", vel=60).bars("bdq hh hh | bdq hh hh | bdh. |")
    s.ritardando("A", 3, 3, 72)
    s.arrange("A")
    d = tempfile.mkdtemp()
    try:
        back = Song.from_midi(s.save(os.path.join(d, "round.mid")))
    finally:
        shutil.rmtree(d, ignore_errors=True)
    sec = back.sections["MIDI"]
    assert (back.title, back.tempo, back.time_sig, back.key) == \
        ("Round Trip", 96.0, "3/4", "F")
    assert back.chords(per="bar") == [dict(c, section="MIDI")
                                      for c in s.chords(per="bar")]
    roles = {v.name.split(".")[1]: v for v in sec.voices}
    assert set(roles) == {"rh", "lh", "kit"} and roles["kit"].drums
    struck, t = [], 0.0
    for n in roles["rh"].notes:          # rendered notes release early,
        if n.pitches:                    # so short rests sit between them
            struck.append((round(t, 4), n.pitches))
        t += n.beats
    assert struck[:6] == [(0.0, [77]), (1.0, [81]), (2.0, [84]),
                          (3.0, [82]), (3.3333, [81]), (3.6667, [79])]
    assert [k for _b, k in roles["rh"].pedal_marks] == ["ped", "lift"]
    assert sec.bar_count() == 3 and back._tempo_changes


def test_from_midi_reads_files_it_did_not_write():
    import shutil
    import tempfile

    import mido
    meta, msg = mido.MetaMessage, mido.Message
    mid = mido.MidiFile(type=1, ticks_per_beat=96)
    mid.tracks.append(mido.MidiTrack([          # untitled conductor track
        meta("set_tempo", tempo=mido.bpm2tempo(176), time=0),
        meta("set_tempo", tempo=mido.bpm2tempo(120), time=0),   # in force
        meta("time_signature", numerator=4, denominator=4, time=0),
        meta("set_tempo", tempo=mido.bpm2tempo(60), time=240),  # beat 3.5
        meta("time_signature", numerator=4, denominator=4, time=144)]))
    mid.tracks.append(mido.MidiTrack([
        meta("track_name", name="Grand Piano", time=0),
        msg("note_on", note=60, velocity=80, time=0),
        msg("note_off", note=60, time=374),     # released before bar 2
        msg("note_on", note=64, velocity=70, time=10),
        msg("note_off", note=64, time=96),
        msg("note_on", note=67, velocity=60, time=284),  # 4 ticks at the end
        msg("note_off", note=67, time=4)]))
    d = tempfile.mkdtemp()
    try:
        path = os.path.join(d, "outside.mid")
        mid.save(path)
        back = Song.from_midi(path)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    sec = back.sections["MIDI"]
    assert back.title is None and back.tempo == 120.0 and sec.meters == {}
    assert [v.name for v in sec.voices] == ["MIDI.grand_piano"]
    assert sec.length_beats() == 8.0          # the short note stays inside
    tempos = [(tk, round(a)) for tk, kind, _ch, a, _b in back.events()
              if kind == "tempo"]
    assert (1200, 60) in tempos and all(b == 120 for tk, b in tempos
                                        if tk < 1200)


def test_harmonize_writes_no_parallels_among_its_voices():
    # Three voices over chords that leave a choice: no two of them move
    # in consecutive fifths or octaves, whichever of the two is the upper.
    import random
    rng = random.Random(7)
    for _trial in range(40):
        prog = [rng.choice(["C", "F", "G", "Am", "Dm", "Em", "G7", "Dm7"])
                for _ in range(4)]
        tune = []
        for sym in prog:
            pcs = {p % 12 for p in chord_pitches(sym)}
            pool = [p for p in range(67, 86) if p % 12 in pcs]
            tune.append(" ".join(note_name(rng.choice(pool)) + "q"
                                 for _ in range(4)))
        v = Song(pitch_range=(0, 127)).section("H").voice("m")
        v.bars(harmonize(" | ".join(tune) + " |", " ".join(prog)))
        chords = [sorted(n.pitches) for n in v.notes]
        for a, b in zip(chords, chords[1:]):
            for i in range(3):
                for j in range(i + 1, 3):
                    if a[i] != b[i] and a[j] != b[j]:
                        was, now = (a[j] - a[i]) % 12, (b[j] - b[i]) % 12
                        assert not (was == now and was in (0, 7)), (prog, a, b)


def test_transpose_leaves_drum_voices_alone():
    s = Song()
    sec = s.section("A")
    sec.voice("m").bars("c4q d4q e4q f4q |")
    sec.drums("kit").bars("bdq sn bd sn |")
    s.arrange("A")
    s.transpose(2)
    assert [n.pitches for n in sec.voices[0].notes][:2] == [[62], [64]]
    assert [n.pitches for n in sec.voices[1].notes] == [[36], [38], [36], [38]]
    for bad in (1.5, None, "2", float("inf")):
        try:
            s.transpose(bad)
            raise AssertionError(f"whole-number check did not fire: {bad!r}")
        except CompositionError as e:
            assert "whole number" in str(e)
    assert [n.pitches for n in sec.voices[0].notes][:2] == [[62], [64]]


def test_a_failed_call_leaves_the_voice_as_it_was():
    s = Song()
    sec = s.section("A")
    v = sec.voice("m", vel=40)
    v.bars("cresc c4w |")
    before = [(n.pitches, n.beats, n.vel) for n in v.notes]
    for bad in ("d4w | !f e4h |",                # a short bar, after a ramp
                "M:3/4 d4h. | e4h. | f4w |",     # a meter declared, then a
                "d4w | zz4q |"):                 # wrong bar; a stray token
        try:
            v.bars(bad)
            raise AssertionError("bar check did not fire")
        except CompositionError:
            pass
        assert [(n.pitches, n.beats, n.vel) for n in v.notes] == before
        assert sec.meters == {} and v._cresc_from is not None
    v.bars("d4w | !f e4w |")                     # the corrected text
    assert abs(v.total_beats() - 12.0) < 1e-9
    h = sec.voice("lh")
    try:
        h.harmony("C G7 Xq")
        raise AssertionError("chord check did not fire")
    except CompositionError:
        pass
    assert h.notes == []


def test_voice_names_are_used_once_in_a_section():
    s = Song()
    sec = s.section("A")
    rh = sec.voice("rh")
    rh.bars("c5w |")
    for again in (lambda: sec.voice("rh"), lambda: sec.drums("rh")):
        try:
            again()
            raise AssertionError("duplicate voice check did not fire")
        except CompositionError as e:
            assert "already has a voice 'rh'" in str(e)
    rh.bars("e5w |")                             # the way to continue it
    assert s.section("B").voice("rh") is not rh  # another section is free
    assert len(sec.voices) == 1 and rh.total_beats() == 8.0


def test_transforms_read_onset_anchors():
    frag = "c5e@0 d5e@1 e5q"
    assert shift(frag, 2) == "e5e@0 f5e@1 g5q"
    assert transpose(frag, 2) == "dn5e@0 en5e@1 f#5q"
    assert invert(frag, "c5") == "c5e@0 b4e@1 a4q"
    assert stretch(frag, 2) == "c5q@0 d5q@2 e5h"   # the onsets stretch too
    v = Song(time="8/4").section("A").voice("m").absolute_onsets()
    v.bars(stretch("c5e@0 d5e@1 e5q@3 |", 2))
    assert [n.beats for n in v.notes if n.pitches] == [1.0, 1.0, 2.0]
    assert abs(v.total_beats() - 8.0) < 1e-9
    for fn, word in ((lambda: retro(frag), "anchors"),
                     (lambda: rebar(frag, 4), "anchors"),
                     (lambda: shift("c5q zzz", 1), "unrecognized"),
                     (lambda: stretch("c5q zzz", 2), "unrecognized"),
                     (lambda: shift("c5q@x", 1), "onset anchor"),
                     (lambda: map_notes("c5q@x", lambda n: None),
                      "onset anchor"),
                     (lambda: same_shape("[c4 zz]q", "c4q"), "unreadable")):
        try:
            fn()
            raise AssertionError("check did not fire: " + word)
        except CompositionError as e:
            assert word in str(e), e


def test_stretch_follows_sticky_durations():
    # a note that leans on the duration before it is stretched with it,
    # and a fragment opens on a quarter, as a new voice does
    assert stretch("c4 d4 e4h", 2) == "c4h d4 e4w"
    assert stretch("c4e d4 e4 f4q g4", 2) == "c4q d4 e4 f4h g4"
    assert stretch("{c4 d4 e4} f4h", 0.5) == "{c4 d4 e4}e f4q"
    assert stretch("+d5 c5 e5", 2) == "+d5 c5h e5"
    for factor in (0, -2, "2", None, float("nan")):
        try:
            stretch("c4q", factor)
            raise AssertionError(f"factor check did not fire: {factor!r}")
        except CompositionError as e:
            assert "positive number" in str(e)
    a = Song().section("A").voice("m")
    a.bars("c4 d4 e4h |")
    b = Song(time="8/4").section("B").voice("m")
    b.bars(stretch("c4 d4 e4h", 2) + " |")
    assert [n.beats * 2 for n in a.notes] == [n.beats for n in b.notes]


def test_tempo_plans_are_checked():
    s = Song(tempo=120)
    s.section("A").voice("m").bars("c4w | c4w |")
    for fn, word in ((lambda: s.tempo_change("Z", 1, 60), "unknown section"),
                     (lambda: s.ritardando("Z", 1, 2, 60), "unknown section"),
                     (lambda: s.tempo_change(["A"], 1, 60), "unknown section"),
                     (lambda: s.tempo_change("A", 1, 0), "positive"),
                     (lambda: s.tempo_change("A", 1, float("inf")), "positive"),
                     (lambda: s.ritardando("A", 1, 2, -5), "positive"),
                     (lambda: s.tempo_change("A", 0, 60), "count from 1"),
                     (lambda: s.ritardando("A", 2, 1, 60), "before it")):
        try:
            fn()
            raise AssertionError("tempo plan check did not fire: " + word)
        except CompositionError as e:
            assert word in str(e), e
    assert s._tempo_changes == {} and s._ramps == []
    assert s.report()["duration_s"] == 4.0


def test_song_settings_are_checked():
    for bad in ({"tempo": 0}, {"tempo": -60}, {"tempo": "fast"},
                {"tempo": float("inf")}, {"tempo": float("nan")},
                {"fermata": 0}, {"trill_rate": 0}, {"swing": 1.5},
                {"pickup": -1}, {"humanize": 1.5},
                {"humanize": float("inf")}, {"pitch_range": (60, 20)}):
        try:
            Song(**bad)
            raise AssertionError(f"setting check did not fire: {bad}")
        except CompositionError as e:
            assert list(bad)[0].split("_")[0] in str(e), e
    s = Song()
    sec = s.section("A")
    sec.voice("m").bars("c4w |")
    s.tempo = 0                                    # assigned afterwards
    for render in (s.events, s.report, lambda: s.save(os.devnull)):
        try:
            render()
            raise AssertionError("render check did not fire")
        except CompositionError as e:
            assert "tempo" in str(e)
    for fn, word in ((lambda: sec.pedal("beat"), "pedal"),
                     (lambda: sec.pedal(True), "pedal"),
                     (lambda: sec.swing("hard"), "swing"),
                     (lambda: sec.rubato(0.05, phrase=0), "phrase"),
                     (lambda: sec.rubato(2), "depth")):
        try:
            fn()
            raise AssertionError("section check did not fire: " + word)
        except CompositionError as e:
            assert word in str(e), e
    assert sec.pedal(None).pedal_mode is None      # None takes it off


def test_bass_styles_stay_inside_the_chord():
    for sym in ("C/E", "Bdim", "Caug", "Bm7b5", "F/A", "G7"):
        tones = {p % 12 for p in chord_pitches(sym)}
        for style in ("fifth", "broken", "stride", "waltz", "alberti"):
            for voicing in ("plain", "rootless"):
                v = Song().section("A").voice("x")
                v.harmony(sym, style=style, voicing=voicing)
                played = {p % 12 for n in v.notes for p in n.pitches}
                assert played <= tones, (sym, style, voicing, played)
    v = Song().section("B").voice("x")
    v.harmony("C", style="stride")                 # root, then the fifth
    assert [n.pitches for n in v.notes][::2] == [[36], [43]]
    w = Song().section("C").voice("x")
    w.harmony("C/E", style="stride")               # the bass, then the root
    assert [n.pitches for n in w.notes][::2] == [[28], [36]]


def test_render_follows_assigned_settings():
    def song():
        s = Song(tempo=100, humanize=0, expressive=False)
        sec = s.section("A")
        sec.voice("m").bars("c4e d4e e4e f4e g4h^ |")
        sec.rubato(0.05)
        s.arrange("A")
        return s, sec
    for change in (lambda s, sec: setattr(s, "swing", 0.66),
                   lambda s, sec: setattr(s, "tempo", 50),
                   lambda s, sec: setattr(s, "fermata", 3.0),
                   lambda s, sec: setattr(s, "expressive", True),
                   lambda s, sec: setattr(sec, "pedal_mode", "bar"),
                   lambda s, sec: setattr(sec, "rubato_depth", 0.2),
                   lambda s, sec: setattr(sec.voices[0], "channel", 3)):
        s, sec = song()
        before = s.events()
        change(s, sec)
        assert s.events() != before
    s, sec = song()
    s.events()
    s.tempo = 50
    fresh, _sec = song()
    fresh.tempo = 50
    assert s.report()["duration_s"] == fresh.report()["duration_s"]


def test_lilypond_escapes_names():
    s = Song(title='A "quoted" title')
    s.section("A").voice('rh" } #(display "x") { "').bars("c4w |")
    s.arrange("A")
    ly = s.to_lilypond()
    assert 'instrumentName = "rh\\" } #(display \\"x\\") { \\"" }' in ly
    assert 'title = "A \\"quoted\\" title"' in ly
    assert ly.count("{") == ly.count("}")
    assert "#(display \"x\")" not in ly


def test_lilypond_marks_each_tempo_once():
    s = Song(tempo=100)
    a = s.section("A")
    a.voice("rh").bars("c5w | c5w |")
    a.voice("lh").bars("c3w | c3w |")
    s.section("B").voice("rh").bars("e5w |")
    s.sections["B"].voice("lh").bars("e3w |")
    s.arrange("A B A")
    assert s.to_lilypond().count("\\tempo") == 1      # one, in one staff
    s.tempo_change("A", 2, 60)
    ly = s.to_lilypond()
    # B opens back at the song tempo; the second A follows it there
    assert ly.count("\\tempo 4 = 100") == 2 and ly.count("\\tempo 4 = 60") == 2
    t = Song(tempo=100)
    t.section("A").voice("m").bars("+d4 c4w | {c4 d4 e4}h c4h |")
    t.tempo_change("A", 1, 72)                        # the opening tempo
    t.tempo_change("A", 2, 90)
    t.arrange("A")
    ly = t.to_lilypond()
    assert ly.count("\\tempo") == 2
    # a mark stands ahead of the grace note or the tuplet it falls on
    assert "\\tempo 4 = 72 \\grace { d'8 } c'1" in ly
    assert "\\tempo 4 = 90 \\tuplet 3/2 {" in ly


def test_lilypond_closes_a_hairpin_that_ends_with_the_voice():
    s = Song()
    s.section("A").voice("m").bars("!p cresc c4q d4q e4q f4q !f |")
    s.arrange("A")
    ly = s.to_lilypond()
    assert "\\<" in ly and "s1*0\\!" in ly
    t = Song()
    t.section("A").voice("m").bars("!p cresc c4q d4q !f e4q f4q |")
    t.arrange("A")
    assert "s1*0\\!" not in t.to_lilypond()           # closed by its dynamic


def test_lint_walks_two_voices_side_by_side():
    # The walk reports exactly the collisions that comparing every note
    # of one voice with every note of the other would.
    import random
    from scoremill import Note
    rng = random.Random(3)
    for _trial in range(25):
        s = Song(pitch_range=(0, 127))
        sec = s.section("A")
        spans = []
        for name in ("a", "b"):
            v, t, mine = sec.voice(name), 0.0, []
            while t < 24 - 1e-9:
                beats = rng.choice([b for b in (0.5, 1.0, 2.0, 3.0)
                                    if t + b <= 24 + 1e-9])
                ps = rng.sample(range(60, 65), rng.randint(0, 2))
                v.notes.append(Note(ps, beats, 60))
                if ps:
                    mine.append((t, t + beats, set(ps)))
                t += beats
            spans.append(mine)
        want = set()
        for s1, e1, p1 in spans[0]:
            for s2, e2, p2 in spans[1]:
                lo = max(s1, s2)
                if min(e1, e2) - lo > 1e-6 and p1 & p2:
                    want.add((round(lo, 6), frozenset(p1 & p2)))
        got = s.lint(quiet=True, mode="homophonic")
        assert len(got) == len(want), (len(got), len(want))
        full = s.lint(quiet=True, mode="strict")       # every pass runs
        assert len(full) >= len(got)
        assert s.chords() == s.chords()


def test_chords_reads_long_notes_across_windows():
    s = Song()
    sec = s.section("A")
    sec.voice("rh").bars("e5q g5q c6h | d5q f5q b5h | c5w |")
    sec.voice("lh").bars("[c3 g3]w~ | [c3 g3]h [g2 d3]h | [c3 g3]w |")
    s.arrange("A")
    assert [c["chord"] for c in s.chords(per="bar")] == ["C", "G7", "C"]
    # the tied fifth still sounds under the first half of bar 2
    assert [c["chord"] for c in s.chords(per="half")] == \
        ["C", "G7sus4/C", "G", "C"]
    beats = sum(c["beats"] for c in s.chords(per="beat"))
    assert beats == 12.0                               # every window counted


def test_jukebox_keeps_the_scores_tempo():
    # A player that waits a score interval after each send falls behind
    # by every sleep's overshoot; one that keeps the score's own clock
    # does not, however coarse the sleep.
    import shutil
    import tempfile
    import threading
    import time
    import mido
    mid = mido.MidiFile(ticks_per_beat=480)
    track = mido.MidiTrack()
    mid.tracks.append(track)
    for k in range(100):                               # about a second
        track.append(mido.Message("note_on", note=60, velocity=40, time=5))
        track.append(mido.Message("note_off", note=60, time=5))
    d = tempfile.mkdtemp()
    real = (jukebox.mido.get_output_names, jukebox.mido.open_output,
            jukebox.time)

    class Coarse:
        monotonic = staticmethod(time.monotonic)

        @staticmethod
        def sleep(seconds):
            time.sleep(seconds + 0.004)

    jukebox.mido.get_output_names = lambda: ["Fake Piano"]
    jukebox.mido.open_output = lambda name: _FakeOut(name)
    jukebox.time = Coarse
    try:
        path = os.path.join(d, "ticks.mid")
        mid.save(path)
        length = mido.MidiFile(path).length
        done = threading.Event()
        player = jukebox.Player(on_finish=done.set)
        start = time.monotonic()
        player.play(path)
        assert done.wait(10.0)
        took = time.monotonic() - start
        player.close()
        assert took < length + 0.4, (took, length)     # 0.8 s late before
    finally:
        (jukebox.mido.get_output_names, jukebox.mido.open_output,
         jukebox.time) = real
        shutil.rmtree(d, ignore_errors=True)


def test_titles_and_names_in_any_script_survive_a_file():
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        for title, voice, raw in (
                ("Prélude", "rh", b"Pr\xe9lude"),             # Latin-1
                ("Prelude — Bells", "main — haute", None),
                ("夜曲", "rh", None)):
            s = Song(title=title, composer="Élise")
            s.section("A").voice(voice).bars("c4w |")
            s.arrange("A")
            path = s.save(os.path.join(d, "t.mid"))
            back = Song.from_midi(path)
            assert back.title == title
            assert jukebox.midi_title(path) == title
            if raw:                       # written as it always was
                with open(path, "rb") as fh:
                    assert raw in fh.read()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_bars_count_on_after_harmony():
    # written after a figured stretch, bars() knows which bar it is in:
    # the meter of that bar applies, and no bar passes for a pickup
    s = Song(time="4/4")
    sec = s.section("A")
    sec.time_change(3, "3/4")
    lh = sec.voice("lh")
    lh.harmony("C G")                              # bars 1 and 2
    lh.bars("c3h. | g2h. |")                       # bars 3 and 4, in 3/4
    assert abs(lh.total_beats() - 14.0) < 1e-9
    v = Song(pickup=1).section("P").voice("lh")
    v.harmony("C")                                 # the pickup rest, a bar
    try:
        v.bars("c3q |")                            # one beat is no bar here
        raise AssertionError("bar check did not fire")
    except CompositionError as e:
        assert "expected 4.0" in str(e) and "bar 2" in str(e)


def test_harmony_avoid_dodges_held_notes():
    # a figure tone that would land on a pitch the avoided voice is
    # holding moves away, as one struck with it does
    for style in ("alberti", "arp", "broken", "block"):
        s = Song()
        sec = s.section("A")
        rh = sec.voice("rh")
        rh.bars("[a3 c4 e4]w | [g3 b3 d4]h [e4 g4]h |")
        sec.voice("lh").harmony("Am G", style=style, avoid=rh)
        s.arrange("A")
        assert s.lint(quiet=True, mode="homophonic") == [], style


def test_the_readme_opening_song_passes_its_own_checks():
    from scoremill import GUIDE
    s = Song(tempo=96, time="4/4", key="Am", humanize=1)
    motif = "a4e c5e e5q d5e c5e"
    a = s.section("A")
    a.voice("rh", vel=52).bars(
        f"!mp {motif} b4q | {shift(motif, -1)} a4q |"
        "  e5q {d5 c5 b4}q g#4h |"
        "  [a3 c4 e4]w^& |")
    a.voice("lh", vel=36).harmony(
        "Am G E7 Am", style="alberti", voicing="smooth", octave=2)
    a.pedal("bar")
    s.ritardando("A", 3, 4, 70)
    s.arrange("A")
    report = s.report()
    assert not report["lint"] and not report["rubs"]
    assert [c["chord"] for c in s.chords(per="bar")] == \
        ["Am9", "G9", "E7", "Am"]
    readme = os.path.join(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))), "README.md")
    with open(readme, encoding="utf-8") as fh:
        text = fh.read()
    for line in ('"  e5q {d5 c5 b4}q g#4h |"',
                 '"Am G E7 Am", style="alberti", voicing="smooth", octave=2'):
        assert line in text, line                 # the song the README shows
    assert 'lh.harmony("Am G E7 Am", style="alberti"' in GUIDE


def test_random_songs_through_every_path():
    # Seeded random songs mixing tuplets, chords, graces, trills, ties,
    # fermatas, pedal marks, pickups, swing, rubato, ramps, and figured
    # harmony must render, analyze, lint, engrave, and transpose, with
    # every key's note-ons and note-offs alternating.
    import random
    rng = random.Random(11)
    durs = [("q", 1.0), ("e", 0.5), ("h", 2.0), ("s", 0.25), ("q.", 1.5),
            ("e.", 0.75), ("q..", 1.75)]

    def pitch():
        return (rng.choice("cdefgab") + rng.choice(["", "", "#", "b", "n"])
                + str(rng.randint(3, 5)))

    def bar(beats):
        out, left = [], beats
        while left > 1e-9:
            d, v = rng.choice([x for x in durs if x[1] <= left + 1e-9])
            r = rng.random()
            if r < 0.08 and left >= 1:
                out.append("{" + " ".join(pitch() for _ in range(3)) + "}q")
                left -= 1
                continue
            mark = rng.choice(["", "", ">", "'", "_", "^", "&"])
            if r < 0.25:
                tok = "[" + " ".join(pitch() for _ in range(3)) + "]"
            elif r < 0.32:
                tok, mark = "r", rng.choice(["", "^"])
            else:
                tok = pitch()
                if v >= 1 and rng.random() < 0.1:
                    mark = "%"
                if rng.random() < 0.08:
                    out.append("+" + pitch())
            if rng.random() < 0.05:
                out.append(rng.choice(["!p", "!f", "ped", "lift"]))
            out.append(f"{tok}{d}{mark}")
            left -= v
        return " ".join(out)

    for _trial in range(40):
        bpb = rng.choice([2, 3, 4])
        s = Song(time=f"{bpb}/4", key=rng.choice(["C", "F", "Am", "E"]),
                 humanize=rng.choice([0, 1]), swing=rng.choice([0.5, 0.62]),
                 pickup=rng.choice([0, 1]))
        names = []
        for k in range(rng.randint(1, 3)):
            sec = s.section(f"S{k}")
            nbars = rng.randint(1, 3)
            for vname in ("rh", "lh")[:rng.randint(1, 2)]:
                if rng.random() < 0.3:
                    sec.voice(vname).harmony(
                        " ".join(rng.choice(["C", "Am", "F/A", "G7"])
                                 for _ in range(nbars)), octave=2,
                        pattern=rng.choice([None, "0 2 4 2"]),
                        unit=rng.choice([0.5, 1 / 3]))
                else:
                    sec.voice(vname).bars(
                        " | ".join(bar(bpb) for _ in range(nbars)) + " |")
            if rng.random() < 0.3:
                s.ritardando(f"S{k}", 1, nbars + 1, 50)
            names.append(f"S{k}")
        s.arrange(" ".join(names))
        s.report()
        s.lint(quiet=True, mode="strict")
        s.chords()
        s.to_lilypond()
        s.transpose(rng.choice([-3, 2]))
        s.to_lilypond()
        _key_notes(s)


class _FakeOut:
    """A stand-in MIDI output that records what it is sent."""

    def __init__(self, name="Fake Piano"):
        self.name = name
        self.sent = []

    def send(self, msg):
        self.sent.append(msg)

    def close(self):
        pass


def _start_forwarder(outs, **options):
    """Run a forwarder on a free loopback port whose instrument is a
    fresh _FakeOut per connection, appended to `outs`. Returns the port
    and a function that restores mido. `options` go to run_forwarder."""
    import socket
    import threading
    import time
    real = (jukebox.mido.get_output_names, jukebox.mido.open_output)

    def fake_open(name):
        outs.append(_FakeOut(name))
        return outs[-1]

    jukebox.mido.get_output_names = lambda: ["Fake Piano"]
    jukebox.mido.open_output = fake_open
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    threading.Thread(target=jukebox.run_forwarder,
                     args=("127.0.0.1", port), kwargs=options,
                     daemon=True).start()
    time.sleep(0.3)

    def restore():
        jukebox.mido.get_output_names, jukebox.mido.open_output = real
    return port, restore


def test_jukebox_title_from_track_name():
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        s = Song(title="Evening Song")
        s.section("A").voice("m").bars("c4w |")
        s.arrange("A")
        titled = s.save(os.path.join(d, "07_evening.mid"))
        plain = Song()
        plain.section("A").voice("m").bars("c4w |")
        plain.arrange("A")
        untitled = plain.save(os.path.join(d, "08_quiet_night.mid"))
        assert jukebox.midi_title(titled) == "Evening Song"
        assert jukebox.midi_title(untitled) == "Quiet Night"
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_jukebox_release_lifts_soft_pedal():
    out = _FakeOut()
    jukebox.release_all(out)
    assert {(m.channel, m.control, m.value) for m in out.sent} == \
        {(ch, cc, 0) for ch in range(16) for cc in (64, 67, 123)}


def test_jukebox_voice_leaves_drum_channel():
    real = (jukebox.mido.get_output_names, jukebox.mido.open_output)
    out = _FakeOut()
    jukebox.mido.get_output_names = lambda: ["Fake Piano"]
    jukebox.mido.open_output = lambda name: out
    try:
        jukebox.Player().set_voice(40)
        chans = {m.channel for m in out.sent if m.type == "program_change"}
        assert 9 not in chans and len(chans) == 15
    finally:
        jukebox.mido.get_output_names, jukebox.mido.open_output = real


def test_render_stamp_rerenders_missing_output():
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "one.py"), "w") as fh:
            fh.write("open('one.mid','wb').write(b'x')\n"
                     "open('count.txt','a').write('.')\n")
        jukebox.render_scores(d)
        os.remove(os.path.join(d, "one.mid"))
        midis, _errors = jukebox.render_scores(d)     # output gone: re-run
        with open(os.path.join(d, "count.txt")) as fh:
            assert len(fh.read()) == 2
        assert midis
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_render_reports_the_script_error():
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        with open(os.path.join(d, "bad.py"), "w") as fh:
            fh.write("raise SystemExit('bar 3: short by 1.0 beats')\n")
        _midis, errors = jukebox.render_scores(d)
        assert errors and "short by 1.0 beats" in errors[0], errors
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_forwarder_keepalive_option():
    import socket
    s = socket.socket()
    try:
        jukebox._keepalive(s)
        assert s.getsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE)
    finally:
        s.close()


def test_forwarder_newest_client_takes_instrument():
    import socket
    import time
    outs = []
    port, restore = _start_forwarder(outs)
    try:
        idle = socket.create_connection(("127.0.0.1", port))
        time.sleep(0.3)
        live = socket.create_connection(("127.0.0.1", port))
        live.sendall(bytes([0x90, 60, 64]))           # note_on C4
        time.sleep(0.5)
        assert len(outs) == 2
        released = {(m.channel, m.control) for m in outs[0].sent
                    if m.type == "control_change"}
        assert {(ch, cc) for ch in range(16) for cc in (64, 67, 123)} \
            <= released                               # idle client let go
        assert any(m.type == "note_on" for m in outs[1].sent)
        idle.close()
        live.close()
    finally:
        restore()


def test_network_output_reconnects_after_displacement():
    import time
    outs = []
    port, restore = _start_forwarder(outs)
    try:
        a = jukebox.NetworkOutput("127.0.0.1", port)
        time.sleep(0.3)
        b = jukebox.NetworkOutput("127.0.0.1", port)  # displaces a
        time.sleep(0.3)
        a.reconnect()                                 # a takes it back
        time.sleep(0.3)
        a.send(jukebox.mido.Message("note_on", note=62, velocity=50))
        time.sleep(0.3)
        assert len(outs) == 3
        assert any(m.type == "note_on" and m.note == 62
                   for m in outs[2].sent)
        a.close()
        b.close()
    finally:
        restore()


def test_player_reports_a_lost_forwarder():
    import shutil
    import tempfile
    import threading
    import time
    outs = []
    port, restore = _start_forwarder(outs)
    d = tempfile.mkdtemp()
    try:
        song = Song(tempo=120)
        song.section("A").voice("m").bars(
            "c4q d4q e4q f4q | g4q a4q b4q c5q |")
        song.arrange("A")
        path = song.save(os.path.join(d, "t.mid"))
        lost = threading.Event()
        player = jukebox.Player(remote=("127.0.0.1", port),
                                on_lost=lost.set)
        player.play(path)
        time.sleep(0.6)
        other = jukebox.NetworkOutput("127.0.0.1", port)   # takes over
        assert lost.wait(4.0)
        player.close()
        other.close()
    finally:
        restore()
        shutil.rmtree(d, ignore_errors=True)


def test_forwarder_admits_only_the_addresses_it_is_given():
    import socket
    import time
    nets = jukebox.parse_allow("192.0.2.0/24, 198.51.100.5")
    assert jukebox._allowed("192.0.2.77", nets)
    assert jukebox._allowed("198.51.100.5", nets)
    assert not jukebox._allowed("192.0.3.77", nets)
    assert not jukebox._allowed("198.51.100.6", nets)
    assert not jukebox._allowed("not an address", nets)
    outs = []
    port, restore = _start_forwarder(outs, allow=nets)
    try:
        c = socket.create_connection(("127.0.0.1", port))
        try:
            c.sendall(bytes([0x90, 60, 64]))
        except OSError:
            pass                                  # already turned away
        time.sleep(0.4)
        assert outs == []                         # the instrument unopened
        c.close()
    finally:
        restore()
    outs = []
    port, restore = _start_forwarder(
        outs, allow=jukebox.parse_allow("198.51.100.5,127.0.0.1"))
    try:
        c = socket.create_connection(("127.0.0.1", port))
        c.sendall(bytes([0x90, 60, 64]))
        time.sleep(0.4)
        assert len(outs) == 1
        assert any(m.type == "note_on" for m in outs[0].sent)
        c.close()
    finally:
        restore()


def test_forwarder_holds_back_system_exclusive():
    import socket
    import time
    gm_reset_then_a_note = bytes([0xF0, 0x7E, 0x7F, 0x09, 0x01, 0xF7,
                                  0x90, 60, 64])
    for sysex, want in ((False, 0), (True, 1)):
        outs = []
        port, restore = _start_forwarder(outs, sysex=sysex)
        try:
            c = socket.create_connection(("127.0.0.1", port))
            c.sendall(gm_reset_then_a_note)
            time.sleep(0.4)
            kinds = [m.type for m in outs[0].sent]
            assert kinds.count("sysex") == want and "note_on" in kinds
            c.close()
        finally:
            restore()


def test_mcp_builds_a_song_and_names_what_a_spec_lacks():
    import mcp_server

    def call(tool, *args, **kwargs):
        return getattr(tool, "fn", tool)(*args, **kwargs)

    spec = {"tempo": 96, "key": "Am", "sections": [
        {"name": "A", "pedal": "bar", "voices": [
            {"name": "rh", "bars": "a4e c5e e5q d5e c5e b4q | a4w |"},
            {"name": "lh", "harmony": {"symbols": "Am E7", "style": "broken",
                                       "avoid": "rh"}}]}],
        "tempo_changes": [{"section": "A", "bar": 2, "bpm": 80}],
        "arrange": "A"}
    song = mcp_server.build_song(spec)
    assert song.sections["A"].pedal_mode == "bar"
    assert [v.name for v in song.sections["A"].voices] == ["A.rh", "A.lh"]
    report = call(mcp_server.report, spec)
    assert "error" not in report and report["duration_s"] > 0
    assert call(mcp_server.transform, "transpose", "c4q e4q", semitones=3) \
        == {"result": "eb4q gn4q"}
    one = {"name": "A", "voices": [{"name": "rh", "bars": "c4w |"}]}
    for bad, word in (
            ({"sections": [{"voices": []}]}, '"name"'),
            ({"sections": "A"}, "spec"),
            ("not an object", "JSON object"),
            (dict(spec, tempo=0), "tempo"),
            (dict(spec, tempo_changes=[{"section": "Z", "bar": 1,
                                        "bpm": 60}]), "unknown section"),
            (dict(spec, tempo_changes=[{"section": "A", "bar": 1}]), '"bpm"'),
            ({"sections": [dict(one, voices=one["voices"] * 2)]},
             "already has a voice"),
            ({"sections": [{"name": "A", "voices": [
                {"name": "lh", "harmony": {"symbols": "C", "avoid": "rh"}}]}]},
             "avoids voice"),
            ({"sections": [{"name": "A", "voices": [
                {"name": "lh", "harmony": {"style": "block"}}]}]},
             '"symbols"'),
            ({"sections": [dict(one, voices=[{"name": "rh",
                                              "bars": "c4q d4q e4q |"}])]},
             "short by 1.0")):
        out = call(mcp_server.report, bad)
        assert "error" in out and word in out["error"], (bad, out)


def test_from_midi_engraves_to_lilypond_and_keeps_key_changes():
    import shutil
    import tempfile
    from scoremill import Note
    s = Song(tempo=108, time="4/4", key="Am", title="Roundtrip Engrave",
             humanize=1)
    a = s.section("A")
    a.voice("rh").bars("a4q c5q' e5e. d5s c5q | {c5 b4 a4}q e5h. |")
    a.voice("lh").bars("a2w | e2w |")
    b = s.section("B", key="A", time="3/4")
    b.voice("rh").bars("c5q e5q a5q | [c#5 e5 a5]h. |")
    b.voice("lh").bars("a2h. | a1h. |")
    s.arrange("A B")
    d = tempfile.mkdtemp()
    try:
        mid_path = s.save(os.path.join(d, "rt.mid"))
        back = Song.from_midi(mid_path)
        ly = back.to_lilypond()
    finally:
        shutil.rmtree(d, ignore_errors=True)
    sec = back.sections["MIDI"]
    assert sec.keys == {3: "A"} and sec.meters == {3: "3/4"}
    assert "\\key a \\major" in ly and "\\time 3/4" in ly
    assert "a'4" in ly and "-." in ly
    # Raw compound grid=12 lengths also decompose cleanly in LilyPond,
    # while unnotatable irrational lengths still raise.
    raw = Song()
    rv = raw.section("R").voice("m")
    rv.notes.extend([Note([60], 11 / 12, 60), Note([], 1 / 12, 0),
                     Note([62], 5 / 12, 60), Note([64], 7 / 12, 60),
                     Note([65], 2.0, 60)])
    raw.arrange("R")
    rly = raw.to_lilypond()
    assert "c'8.~" in rly and "\\tuplet 3/2" in rly
    bad_raw = Song()
    bad_raw.section("B").voice("m").notes.append(Note([60], 1.20856, 60))
    bad_raw.arrange("B")
    try:
        bad_raw.to_lilypond()
        raise AssertionError("irrational raw Note check did not fire")
    except CompositionError as e:
        assert "no written" in str(e)


def test_trill_fermata_stretches_whole_note_and_engraves_marks():
    s = Song(tempo=60, fermata=2.0)
    s.section("A").voice("rh").bars("c5h c5h%^> |")
    s.arrange("A")
    assert s.report()["duration_s"] == 6.0
    ly = s.to_lilypond()
    assert "->\\trill\\fermata" in ly


def test_key_changes_within_a_section():
    s = Song(key="C")
    sec = s.section("A")
    sec.key_change(2, "F")
    v = sec.voice("rh")
    v.bars("b4w | b4w | K:G f4w |")
    s.arrange("A")
    assert [n.pitches for n in v.notes] == [[71], [70], [66]]
    sigs = [m.key for m in s._midifile().tracks[0]
            if m.type == "key_signature"]
    assert sigs == ["C", "F", "G"]
    ly = s.to_lilypond()
    assert "\\key f \\major" in ly and "\\key g \\major" in ly
    s.transpose(2)
    assert sec.keys == {2: "G", 3: "A"}
    # Contradiction and failed-call rollback on inline K:...
    csec = Song().section("C")
    csec.key_change(2, "F")
    try:
        csec.voice("m").bars("c4w | K:G c4w |")
        raise AssertionError("key contradiction check did not fire")
    except CompositionError as e:
        assert "already changes" in str(e)
    rsec = Song().section("R")
    rv = rsec.voice("m")
    rv.bars("c4w |")
    try:
        rv.bars("K:F b4h |")              # short bar rolls K:F back too
        raise AssertionError("short bar check did not fire")
    except CompositionError:
        pass
    assert rsec.keys == {} and rv.key == "C"


def test_report_integrates_section_tempo_for_density():
    s = Song(tempo=60)
    s.section("SLOW").voice("rh").bars("c5q d5q e5q f5q |")
    s.section("FAST").voice("rh").bars("c5q d5q e5q f5q |")
    s.tempo_change("FAST", 1, 180)
    s.arrange("SLOW FAST")
    rep = s.report()
    assert rep["sections"][0]["duration_s"] == 4.0
    assert rep["sections"][0]["voices"][0]["density_nps"] == 1.0
    assert rep["sections"][1]["duration_s"] == 1.3
    assert rep["sections"][1]["voices"][0]["density_nps"] == 3.0


def test_harmony_avoid_tries_both_octaves():
    s = Song()
    sec = s.section("A")
    rh = sec.voice("rh").bars("[c3 c4]w |")
    sec.voice("lh").harmony("C", style="alberti", octave=4, avoid=rh)
    s.arrange("A")
    assert s.lint(quiet=True, mode="homophonic") == []
    assert 72 in sec.voices[1].notes[0].pitches


def test_harmonize_half_slots_min_beats_and_close_bass():
    out = harmonize("e3q g3q c4q e4q |", "C", voices=4, bass="c3w |")
    v = Song().section("A").voice("rh").bars(out)
    assert [len(n.pitches) for n in v.notes] == [1, 2, 3, 4]
    selective = harmonize("c5q~ c5e d5e e5h |", "C G7", slots="half",
                          min_beats=1.0)
    sv = Song().section("S").voice("rh").bars(selective)
    # c5q~ and its tied c5e keep the 3-note chord; d5e stays single; e5h chords
    assert [len(n.pitches) for n in sv.notes] == [3, 3, 1, 3]


def test_bars_sequence_and_dynamics_map():
    s = Song()
    v = s.section("A").voice("rh")
    v.bars(["c5w", "d5w", "e5w", "f5w"],
           dynamics={1: "!p", 2: "cresc", 4: "!f"})
    assert len(v.notes) == 4 and v.notes[0].vel < v.notes[3].vel
    for bad_args, word in (
            ((["c5w"], {2: "!f"}), "outside 1-1"),
            ((["c5w"], {1: "mp"}), "!mp"),
            (([123], None), "bar strings")):
        before = len(v.notes)
        try:
            v.bars(*bad_args)
            raise AssertionError("bars check did not fire: " + word)
        except CompositionError as e:
            assert word in str(e), e
        assert len(v.notes) == before


def test_tokenize_bounds_nested_group_expansion():
    try:
        Song().section("A").voice("m").bars("(((c4e)*999)*999)*999 |")
        raise AssertionError("group bound check did not fire")
    except CompositionError as e:
        assert "100000" in str(e)


def test_jukebox_preserves_score_programs_until_overridden():
    import shutil
    import tempfile
    import threading
    s = Song(tempo=240)
    s.section("A").voice("lead", program=40, channel=1).bars("c5q d5q e5h |")
    s.arrange("A")
    d = tempfile.mkdtemp()
    real = (jukebox.mido.get_output_names, jukebox.mido.open_output)
    outs = []
    jukebox.mido.get_output_names = lambda: ["Fake Synth"]
    jukebox.mido.open_output = lambda name: outs.append(_FakeOut(name)) or outs[-1]
    try:
        path = s.save(os.path.join(d, "prog.mid"))
        done = threading.Event()
        player = jukebox.Player(on_finish=done.set)
        assert player.voice is None
        player.play(path)
        assert done.wait(5.0)
        assert any(m.type == "program_change" and m.channel == 1
                   and m.program == 40 for m in outs[-1].sent)
        done.clear()
        player.set_voice(73)                      # explicit Flute override
        outs[-1].sent.clear()
        player.play(path)
        assert done.wait(5.0)
        ch1_progs = [m.program for m in outs[-1].sent
                     if m.type == "program_change" and m.channel == 1]
        assert ch1_progs and set(ch1_progs) == {73}
        player.close()
        # _helper.py is ignored by render_scores
        with open(os.path.join(d, "_helper.py"), "w") as fh:
            fh.write("raise SystemExit('helper should not run')\n")
        _midis, errors = jukebox.render_scores(d, force=True)
        assert not errors
    finally:
        jukebox.mido.get_output_names, jukebox.mido.open_output = real
        shutil.rmtree(d, ignore_errors=True)


def test_mcp_variants_key_changes_transpose_and_note_helpers():
    import mcp_server

    def call(tool, *args, **kwargs):
        return getattr(tool, "fn", tool)(*args, **kwargs)

    spec = {
        "tempo": 120, "key": "C",
        "sections": [
            {"name": "A", "key_changes": [{"bar": 2, "key": "F"}],
             "voices": [{"name": "rh", "bars": ["b4w", "b4w"],
                         "dynamics": {"1": "!mf", "2": "!f"}}]},
            {"name": "A2", "variant_of": "A", "vel_scale": 0.5},
        ],
        "arrange": "A A2",
        "transpose": 2,
    }
    rep = call(mcp_server.report, spec)
    assert "error" not in rep and rep["key"] == "D"
    assert len(rep["sections"]) == 2
    assert call(mcp_server.note_pitch, "c#5") == {"pitch": 73}
    assert call(mcp_server.note_name, 61, "Dm") == {"name": "c#4"}
    assert call(mcp_server.chord_tone_below, 72, "C") == {"pitch": 67}
    hm = call(mcp_server.harmonize_melody, "c5q d5e e5e f5h |", "C G7",
              slots="half", min_beats=1.0)
    assert "error" not in hm and "[" in hm["result"]


def test_seven_sharp_and_seven_flat_keys():
    import shutil
    import tempfile
    assert scale_pitches("C#") == [61, 63, 65, 66, 68, 70, 72]
    assert scale_pitches("Cb") == [59, 61, 63, 64, 66, 68, 70]
    assert note_pitch("b4", key="Cb") == 70
    assert note_pitch("e4", key="C#") == 65
    assert note_pitch("b4", key="Abm") == 70
    assert note_pitch("e4", key="A#m") == 65
    assert note_pitch("c5", key="D#m") == 73
    d = tempfile.mkdtemp()
    try:
        for k, ly_k in (("C#", "\\key cs \\major"),
                        ("Cb", "\\key cf \\major"),
                        ("A#m", "\\key as \\minor"),
                        ("Abm", "\\key af \\minor"),
                        ("D#m", "\\key ds \\minor")):
            s = Song(key=k)
            s.section("A").voice("rh").bars("c5w |")
            s.arrange("A")
            assert ly_k in s.to_lilypond()
            mid = s.save(os.path.join(d, "k.mid"))
            assert Song.from_midi(mid).key == k
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_chromatic_trill_neighbors():
    s = Song(key="C", humanize=0, expressive=False)
    v = s.section("A").voice("rh")
    v.bars("c5h%b f#4h%# | K:F a4h%n c5h |")
    s.arrange("A")
    # c5h%b alternates 72 and 73 (Db5); f#4h%# alternates 66 and 68 (G#4);
    # a4h%n in F major alternates 69 and 71 (Bn4 instead of Bb4).
    pitches = [n.pitches[0] for n in v.notes]
    assert 72 in pitches and 73 in pitches
    assert 66 in pitches and 68 in pitches
    assert 69 in pitches and 71 in pitches
    ly = s.to_lilypond()
    assert "\\pitchedTrill" in ly and "\\startTrillSpan df''" in ly
    assert "\\stopTrillSpan" in ly
    assert transpose("c5h%b", 2, key="C") == "dn5h%b"
    for bad, word in (("f#4h%bb c5h |", "above principal"),
                      ("c5h%% c5h |", "duplicate trill")):
        try:
            Song().section("B").voice("m").bars(bad)
            raise AssertionError("trill validation did not fire: " + bad)
        except CompositionError as e:
            assert word in str(e), e


def test_harmonize_four_voice_triads_and_transform_octave():
    out = harmonize("c5h d5h | e5h c5h |", "C G | Am F |",
                    voices=4, slots="half")
    v = Song().section("H").voice("rh").bars(out)
    chords = [sorted(n.pitches) for n in v.notes]
    assert all(len(c) == 4 and c[-1] - c[0] <= 16 for c in chords)
    for a, b in zip(chords, chords[1:]):
        for i in range(4):
            for j in range(i + 1, 4):
                if a[i] != b[i] and a[j] != b[j]:
                    iv0, iv1 = (a[j] - a[i]) % 12, (b[j] - b[i]) % 12
                    assert not (iv0 == iv1 and iv0 in (0, 7)), (a, b)
    assert shift("c d e f |", 2, octave=6) == "e6 f6 g6 a6 |"
    assert double("c d |", 7, octave=5) == "[c5 c6] [d5 d6] |"
    assert transpose("c d |", 2, octave=6) == "dn6 en6 |"
    assert invert("c d |", axis="c6", octave=6) == "c6 b5 |"


def test_from_midi_sixty_fourths_quintuplets_and_gate_recovery():
    import shutil
    import tempfile
    d = tempfile.mkdtemp()
    try:
        s = Song(key="C", tempo=120, humanize=0, expressive=False)
        s.section("A").voice("rh").bars(
            "c4x d4x e4x f4x g4x a4x b4x c5x d5x e5x f5x g5x a5x b5x c6x d6x"
            " c5t*8 {c5 d5 e5 f5 g5}q c5q |")
        s.arrange("A")
        p = s.save(os.path.join(d, "fine.mid"))
        rt48 = Song.from_midi(p)                  # default grid=48
        notes48 = [n for n in rt48.sections["MIDI"].voices[0].notes
                   if n.pitches]
        assert [round(n.beats, 6) for n in notes48[:16]] == [0.0625] * 16
        assert [round(n.beats, 6) for n in notes48[16:24]] == [0.125] * 8
        assert all(len(n.pitches) == 1 for n in notes48[:24])
        assert "64" in rt48.to_lilypond() and "32" in rt48.to_lilypond()
        rt_exact = Song.from_midi(p, grid=None)   # exact tick resolution
        ly_exact = rt_exact.to_lilypond()
        assert "\\tuplet 5/4" in ly_exact and "64" in ly_exact
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_lilypond_multivoice_pianostaff_folding():
    s = Song(tempo=84, key="Cm")
    a = s.section("A")
    a.voice("rh").bars("g5h c6h |")
    a.voice("alto").bars("eb5q d5q eb5h |")
    a.voice("lh").bars("c2h ab1h |")
    b = s.section("B")
    b.voice("soprano").bars("g5w |")
    b.voice("tenor").bars("g3h f3h |")
    b.voice("bass").bars("c2w |")
    s.arrange("A B")
    ly = s.to_lilypond()
    assert "\\new PianoStaff" in ly
    assert "\\voiceOne" in ly and "\\voiceTwo" in ly
    assert ly.count("\\tempo") == 1
    open_ly = s.to_lilypond(piano=False)
    assert "\\new PianoStaff" not in open_ly
    assert open_ly.count("\\new Staff") == 6


def test_mcp_variant_key_transposition_and_playback_tools():
    import mcp_server

    def call(tool, *args, **kwargs):
        return getattr(tool, "fn", tool)(*args, **kwargs)

    spec = {
        "tempo": 240, "key": "Am",
        "sections": [
            {"name": "A", "voices": [{"name": "rh", "bars": "a4h c5h |"},
                                     {"name": "lh", "bars": "a2w |"}]},
            {"name": "A_C", "variant_of": "A", "key": "C"},
        ],
        "arrange": "A A_C",
    }
    song = mcp_server.build_song(spec)
    assert song.sections["A"].voices[0].notes[0].pitches == [69]
    assert song.sections["A_C"].voices[0].notes[0].pitches == [72]
    ly = call(mcp_server.lilypond, spec, piano="false")
    assert "error" not in ly and "\\new PianoStaff" not in ly["lilypond"]
    assert call(mcp_server.transform, "shift", "c d |", degrees=1,
                octave=6) == {"result": "d6 e6 |"}
    outs = []
    port, restore = _start_forwarder(outs)
    try:
        res = call(mcp_server.play_song, spec, remote=f"127.0.0.1:{port}")
        assert res.get("playing") is True
        stop_res = call(mcp_server.stop_playback)
        assert stop_res == {"stopped": True}
    finally:
        call(mcp_server.stop_playback)
        restore()


def test_inline_split_voice_polyphony_and_rollback():
    s = Song(key="C", tempo=96)
    a = s.section("A")
    rh = a.voice("rh")
    rh.bars("c5w | g5h f5h // c5q b4q a4q g4q | e5w |")
    a.voice("lh").bars("c3w | g2h g2h | c3w |")
    s.arrange("A")
    assert abs(a.length_beats() - 12.0) < 1e-9
    assert s.lint(quiet=True, mode="homophonic") == []
    # Multi-track MIDI merges rh and rh__2 onto one 'rh' track after conductor.
    mid = s._midifile(tracks=True)
    assert [t.name for t in mid.tracks[1:]] == ["rh", "lh"]
    ly = s.to_lilypond()
    assert "\\new PianoStaff" in ly and "\\voiceOne" in ly
    # Failed second branch rolls back atomically without leaving rh__2 behind.
    v_fail = Song().section("F").voice("rh")
    v_fail.bars("c5w |")
    try:
        v_fail.bars("g5h f5h // c5q b4q |")
        raise AssertionError("split-voice bar check did not fire")
    except CompositionError as e:
        assert "short by 2.0" in str(e)
    assert abs(v_fail.total_beats() - 4.0) < 1e-9
    assert len(v_fail.section.voices) == 1
    # Counterpoint lint catches parallel fifths between inline '//' layers.
    p_song = Song()
    p_song.section("P").voice("rh").bars("g4h a4h // c4h d4h |")
    p_song.arrange("P")
    assert any("parallel fifths" in f for f in p_song.lint(quiet=True))


def test_ornaments_slurs_half_pedal_and_controllers():
    import shutil
    import tempfile
    s = Song(key="C", tempo=120, humanize=0, expressive=False)
    sec = s.section("A")
    v = sec.voice("lead", program=40, channel=1)
    v.bars(
        "halfped expr:90 mod:40 slur c5q%m d5q%w e5q%t f5q endslur |"
        " bend:+50 g5h bend:0 touch:75 c5h lift |"
    )
    v.cc_ramp(11, 0.0, 4.0, 60, 110, steps=4)
    v.bend_ramp(4.0, 6.0, 0.0, -50.0, steps=4)
    sec.pedal("bar", depth=64)
    s.arrange("A")
    evs = s.events()
    kinds = {e[1] for e in evs}
    assert {"on", "off", "cc64", "cc", "bend", "touch"} <= kinds
    assert any(e[1] == "cc64" and e[3] == 64 for e in evs)
    ly = s.to_lilypond(piano=False)
    for token in ("\\prall", "\\mordent", "\\turn", "(", ")", "1/2 ped."):
        assert token in ly, token
    d = tempfile.mkdtemp()
    try:
        p = s.save(os.path.join(d, "ctrl.mid"))
        rt = Song.from_midi(p)
        rt_v = rt.sections["MIDI"].voices[0]
        assert any(ck == "cc" and ca == 11 for _b, ck, ca, _cv in rt_v.controls)
        assert any(ck == "bend" for _b, ck, _ca, _cv in rt_v.controls)
        assert any(pk == "halfped" for _b, pk in rt_v.pedal_marks)
    finally:
        shutil.rmtree(d, ignore_errors=True)
    # Unclosed slur raises at validation.
    bad = Song()
    bad.section("B").voice("m").bars("slur c5h d5h |")
    try:
        bad.report()
        raise AssertionError("unclosed slur check did not fire")
    except CompositionError as e:
        assert "endslur" in str(e)


def test_functional_harmony_modulations_and_non_tertian():
    # Secondary dominant V7/V, Neapolitan bII, and modulation C -> G major.
    s = Song(key="C", tempo=100)
    a = s.section("A")
    a.voice("lh").harmony(
        "C D7 G7 C | Db G7 C C | G C D7 G | Am7 D7 G G",
        style="block", octave=3,
    )
    s.arrange("A")
    rn = s.roman_numerals(per="bar", modulations=True)
    by_bar = {r["at"]: r for r in rn}
    assert by_bar["bar 1 beat 1"]["roman"] == "I"
    assert by_bar["bar 2 beat 1"]["roman"] == "V7/V"
    assert by_bar["bar 2 beat 1"]["function"] == "sec-D"
    assert by_bar["bar 5 beat 1"]["roman"] == "bII"
    # Second half establishes and cadences in G major.
    assert any(r["key"] == "G" and r["modulated"] for r in rn[6:])
    assert s.chords(per="bar", functional=True) == rn
    # Non-tertian cluster and 5-note quartal stacks.
    nt = Song(key="C")
    nt.section("N").voice("x").bars(
        "[c4 c#4 d4]w | [c3 f3 bb3 eb4 ab4]w |"
    )
    nt.arrange("N")
    ch = [c["chord"] for c in nt.chords(per="bar")]
    assert "cluster" in ch[0] and "quartal" in ch[1]


def test_musicxml_and_mxl_roundtrip():
    import shutil
    import tempfile
    s = Song(tempo=92, time="3/4", key="Eb", title="Nocturne XML",
             composer="Test Suite")
    a = s.section("A")
    a.voice("rh").bars(
        "!p slur +d5 eb5q.%m f5e g5q | ab5h. // c5q bb4q g4q endslur |"
        " M:4/4 K:Cm [c5 eb5 g5 c6]w&^ |"
    )
    a.voice("lh").bars("eb2h. | ab1h. | M:4/4 K:Cm [c2 g2]w^ |")
    s.arrange("A")
    d = tempfile.mkdtemp()
    try:
        xml_path = os.path.join(d, "score.musicxml")
        mxl_path = os.path.join(d, "score.mxl")
        xml_text = s.to_musicxml(xml_path)
        s.to_musicxml(mxl_path)
        assert '<score-partwise version="4.0">' in xml_text
        assert "<staves>2</staves>" in xml_text
        assert "<inverted-mordent" in xml_text and "<arpeggiate" in xml_text
        for src in (xml_path, mxl_path, xml_text):
            back = Song.from_musicxml(src)
            assert back.title == "Nocturne XML"
            assert back.composer == "Test Suite"
            assert back.key == "Eb" and back.time_sig == "3/4"
            sec = back.sections["MusicXML"]
            assert sec.meters == {3: "4/4"} and sec.keys == {3: "Cm"}
            assert abs(sec.length_beats() - 10.0) < 1e-6
            assert "\\new PianoStaff" in back.to_lilypond()
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_from_midi_split_sections_rolls_ties_and_quintuplets():
    import shutil
    import tempfile
    s = Song(tempo=108, time="4/4", key="Dm", humanize=0, expressive=False)
    a = s.section("A")
    a.voice("rh").bars(
        "[d4 f4 a4 d5]h& {d5 e5 f5 g5 a5}q {d5 e5 f5 g5 a5 bb5 c#6}q |"
        " d5h a4h~ | a4h d5h |"
    )
    a.voice("lh").bars("d2w | a1w | d2w |")
    b = s.section("B", key="F", time="3/4")
    b.voice("rh").bars("[f4 a4 c5 f5]h.& |")
    b.voice("lh").bars("f2h. |")
    s.arrange("A B A")
    d = tempfile.mkdtemp()
    try:
        p = s.save(os.path.join(d, "multi.mid"))
        # Default grid=48 recovers rolled chords, 5-tuplets, and 7-tuplets!
        rt = Song.from_midi(p, split_sections=True, split_bars=True)
        assert rt.order == ["A", "B", "A"]
        assert set(rt.sections) == {"A", "B"}
        assert rt.sections["B"].key == "F"
        assert rt.sections["B"].time_sig == "3/4"
        a_rh = next(v for v in rt.sections["A"].voices if v.name.endswith(".rh"))
        assert a_rh.notes[0].roll is True and len(a_rh.notes[0].pitches) == 4
        # Cross-bar tied a4w (split across bar 2 -> bar 3) carries tie=True.
        assert any(n.tie and n.pitches == [69] for n in a_rh.notes)
        ly = rt.to_lilypond()
        assert "\\arpeggio" in ly
        assert "\\tuplet 5/4" in ly and "\\tuplet 7/4" in ly
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_jukebox_hmac_auth_and_player_seek():
    import shutil
    import socket
    import tempfile
    import threading
    import time
    outs = []
    port, restore = _start_forwarder(outs, token="s3cr3t-key")
    d = tempfile.mkdtemp()
    try:
        # Unauthenticated raw client is rejected without opening MIDI output.
        bad_sock = socket.create_connection(("127.0.0.1", port), timeout=3)
        _challenge = bad_sock.recv(24)
        bad_sock.sendall(b"\x00" * 32)
        time.sleep(0.25)
        bad_sock.close()
        assert outs == []

        # Wrong token raises or disconnects without opening output.
        try:
            wrong = jukebox.NetworkOutput("127.0.0.1", port, token="wrong")
            wrong.send(jukebox.mido.Message("note_on", note=60, velocity=64))
            time.sleep(0.25)
            wrong.close()
        except OSError:
            pass
        assert outs == []

        # Valid token authenticates and streams MIDI; wrong newcomer does not displace it.
        good = jukebox.NetworkOutput("127.0.0.1", port, token="s3cr3t-key")
        time.sleep(0.25)
        good.send(jukebox.mido.Message("note_on", note=64, velocity=70))
        time.sleep(0.25)
        assert len(outs) == 1
        intruder = socket.create_connection(("127.0.0.1", port), timeout=3)
        _ = intruder.recv(24)
        intruder.sendall(b"\xff" * 32)
        time.sleep(0.25)
        intruder.close()
        good.send(jukebox.mido.Message("note_on", note=67, velocity=70))
        time.sleep(0.25)
        assert len(outs) == 1
        assert [m.note for m in outs[0].sent if m.type == "note_on"] == [64, 67]
        good.close()

        # Player.seek() jumps mid-piece while replaying channel program & CC state.
        s = Song(tempo=120)
        a = s.section("A")
        v = a.voice("lead", program=73, channel=2)
        v.bars("expr:88 c4w | e4w | g4w |")
        s.arrange("A")
        mid_p = s.save(os.path.join(d, "seek.mid"))
        done = threading.Event()
        player = jukebox.Player(remote=("127.0.0.1", port),
                                on_finish=done.set, token="s3cr3t-key")
        player.play(mid_p, start_s=3.9)    # jump past bars 1-2 right before bar 3 (g4=67 at 4.0s)
        assert done.wait(5.0)
        player.close()
        played_notes = [m.note for m in outs[-1].sent if m.type == "note_on"]
        progs = [m.program for m in outs[-1].sent
                 if m.type == "program_change" and m.channel == 2]
        cc11 = [m.value for m in outs[-1].sent
                if m.type == "control_change" and m.channel == 2 and m.control == 11]
        assert 60 not in played_notes and 64 not in played_notes
        assert 67 in played_notes
        assert 73 in progs and 88 in cc11
    finally:
        restore()
        shutil.rmtree(d, ignore_errors=True)


def test_mcp_musicxml_functional_harmony_and_package_cleanliness():
    import shutil
    import tempfile
    import zipfile
    import mcp_server

    def call(tool, *args, **kwargs):
        return getattr(tool, "fn", tool)(*args, **kwargs)

    spec = {
        "title": "MCP Suite", "tempo": 120, "key": "C",
        "sections": [{
            "name": "A", "pedal": "bar", "pedal_depth": 64,
            "voices": [{
                "name": "rh",
                "bars": "slur c5h%m d5h // e4w endslur | g5w |",
                "controls": [{"kind": "cc", "control": 11, "beat": 0, "value": 95}],
            }, {
                "name": "lh",
                "bars": "c3w | d3h g2h |",
            }],
        }],
        "arrange": "A",
    }
    fh = call(mcp_server.functional_harmony, spec, per="half")
    assert "error" not in fh and fh["harmony"][0]["roman"] == "I"
    d = tempfile.mkdtemp()
    try:
        mxl_p = os.path.join(d, "mcp.mxl")
        mx = call(mcp_server.musicxml, spec, path=mxl_p)
        assert "error" not in mx and os.path.exists(mxl_p)
        an = call(mcp_server.analyze_musicxml, mxl_p, per="bar")
        assert "error" not in an and an["report"]["duration_s"] > 0
    finally:
        shutil.rmtree(d, ignore_errors=True)

    # Verify package cleanliness (`py.typed` and single `scoremill` package;
    # also build a wheel when setuptools>=77 is installed in the active env).
    repo_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    assert os.path.exists(os.path.join(repo_root, "scoremill", "py.typed"))
    with open(os.path.join(repo_root, "pyproject.toml"), encoding="utf-8") as fh:
        pt_txt = fh.read()
    assert 'packages = ["scoremill"]' in pt_txt and "py-modules" not in pt_txt
    try:
        import setuptools.build_meta as bm
    except ImportError:
        bm = None
    if bm is not None:
        wd = tempfile.mkdtemp()
        old_cwd = os.getcwd()
        try:
            src_cp = os.path.join(wd, "src")
            out_cp = os.path.join(wd, "dist")
            os.makedirs(out_cp)
            shutil.copytree(
                repo_root, src_cp,
                ignore=shutil.ignore_patterns(".git", "__pycache__", "sketches",
                                              "dist", "build", "*.egg-info"),
            )
            os.chdir(src_cp)
            whl_name = bm.build_wheel(out_cp)
            with zipfile.ZipFile(os.path.join(out_cp, whl_name)) as zf:
                names = set(zf.namelist())
            assert "jukebox.py" not in names and "mcp_server.py" not in names
            assert "scoremill.py" not in names
            assert {"scoremill/__init__.py", "scoremill/jukebox.py",
                    "scoremill/mcp_server.py", "scoremill/py.typed",
                    "scoremill/_decompile.py", "scoremill/_synth.py"} <= names
        finally:
            os.chdir(old_cwd)
            shutil.rmtree(wd, ignore_errors=True)


def test_decompile_to_notation_and_script_roundtrip():
    import shutil
    import tempfile
    s = Song(tempo=108, time="4/4", key="Dm", humanize=0, expressive=False,
             title="Roundtrip", composer="Tester")
    a = s.section("A")
    a.time_change(2, "3/4")
    a.key_change(2, "F")
    a.voice("rh", vel=60).bars(
        "!mf slur d5q. e5e f5q%m a4q endslur // f4h e4h |"
        " M:3/4 K:F !f {c6 b5 a5}q g5h^ // c5h. |"
    )
    a.voice("lh", vel=44).bars("d2h a2h | f2h. |")
    a.pedal("bar", depth=64)
    s.arrange("A")

    nota = s.to_notation()
    assert "A" in nota and "//" in nota["A"]["rh"]
    assert "M:3/4" in nota["A"]["rh"] and "K:F" in nota["A"]["rh"]

    scr = s.to_script()
    ns = {}
    exec(scr, ns)
    rebuilt = ns["s"]
    assert rebuilt.events() == s.events()

    d = tempfile.mkdtemp()
    try:
        mid_p = s.save(os.path.join(d, "rt.mid"))
        from_m = Song.from_midi(mid_p, split_sections=True, split_bars=True)
        m_nota = from_m.to_notation()
        assert "A" in m_nota and m_nota["A"]["rh"].endswith("|")

        xml_p = os.path.join(d, "rt.musicxml")
        s.to_musicxml(xml_p)
        from_x = Song.from_musicxml(xml_p)
        x_nota = from_x.to_notation()
        re_s = Song(tempo=108, time="4/4", key="Dm", expressive=False)
        re_sec = re_s.section("X")
        for r_name, r_bars in x_nota["MusicXML"].items():
            re_sec.voice(r_name).bars(r_bars)
        re_s.arrange("X")
        assert abs(re_s.sections["X"].length_beats() - 7.0) < 1e-6
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_wav_synthesizer_and_audio_report():
    import math
    import shutil
    import tempfile
    import wave
    from scoremill import _synth

    s = Song(tempo=120, key="C")
    a = s.section("A")
    a.voice("rh", vel=32).bars("!pp c4q e4q g4q c5q | cresc d5h e5h | !fff [c5 e5 g5 c6]w |")
    a.voice("lh", vel=30).bars("!pp c2w | g1w | !fff [c1 c2]w |")
    a.drums("kit", vel=70).bars("bdq snq hhq hoq | bdq snq crh | bdw |")
    a.pedal("bar", depth=64)
    s.arrange("A")

    rep = s.audio_report(sample_rate=22050)
    assert rep["clipping_samples"] == 0
    assert rep["dynamic_range_db"] > 6.0, rep
    assert rep["notes_synthesized"] >= 16
    assert rep["spectral_centroid_hz"] > 100.0

    d = tempfile.mkdtemp()
    try:
        wav_p = os.path.join(d, "piece.wav")
        s.to_wav(wav_p, sample_rate=22050)
        with wave.open(wav_p, "rb") as wf:
            assert wf.getnchannels() == 2
            assert wf.getsampwidth() == 2
            assert wf.getframerate() == 22050
            assert wf.getnframes() > 22050 * 5

        # Also exercise the pure-stdlib fallback when numpy is absent.
        orig_np = sys.modules.get("numpy", "<absent>")
        sys.modules["numpy"] = None
        try:
            pcm_fb, sr_fb, rep_fb = _synth.synthesize_pcm(s, sample_rate=11025)
            assert sr_fb == 11025 and len(pcm_fb) > 11025 * 2
            assert rep_fb["clipping_samples"] == 0
        finally:
            if orig_np == "<absent>":
                sys.modules.pop("numpy", None)
            else:
                sys.modules["numpy"] = orig_np

        # Verify microtonal frequency accuracy: A4 (440 Hz) vs A4+50c (~452.89 Hz).
        for cents_s, target_hz in (("", 440.0), ("+50c", 440.0 * (2.0 ** (0.5 / 12.0)))):
            st = Song(tempo=60, key="C", expressive=False)
            st.section("T").voice("v", program=73).bars(f"a4{cents_s}w |")
            st.arrange("T")
            pcm, sr, _m = _synth.synthesize_pcm(st, sample_rate=22050, normalize=True)
            # Measure DFT power around 440 Hz vs 452.89 Hz on left channel [0.2s..1.2s].
            s0, s1 = int(0.2 * sr), int(1.2 * sr)
            samples = [pcm[2 * k] / 32768.0 for k in range(s0, s1)]

            def dft_mag(f_hz):
                re_v = sum(x * math.cos(2.0 * math.pi * f_hz * idx / sr)
                           for idx, x in enumerate(samples))
                im_v = sum(x * math.sin(2.0 * math.pi * f_hz * idx / sr)
                           for idx, x in enumerate(samples))
                return math.hypot(re_v, im_v)

            other_hz = 440.0 if cents_s else 440.0 * (2.0 ** (0.5 / 12.0))
            assert dft_mag(target_hz) > 5.0 * dft_mag(other_hz)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_microtonal_cents_and_automatic_mpe():
    from scoremill import double, invert, rebar, retro, shift, stretch, transpose

    assert shift("e4-14cq", 1) == "f4-14cq"
    assert invert("e4-14cq", axis="e4") == "e4+14cq"
    assert transpose("e4-14cq", 2, key="C") == "f#4-14cq"
    assert double("e4-14cq", 7) == "[e4-14c e5-14c]q"
    assert retro("c4q e4-14ce g4+2ce") == "g4+2ce e4-14ce c4q"
    assert stretch("e4-14cq", 2) == "e4-14ch"
    assert rebar("c4q e4-14cq g4+2ch", 4) == "c4q e4-14cq g4+2ch |"

    # Out-of-bounds cent offsets and microtonal rests raise clear errors.
    for bad in ("c4+250cw |", "r+50cw |"):
        try:
            Song().section("B").voice("v").bars(bad)
            raise AssertionError(f"expected error for {bad}")
        except CompositionError:
            pass

    # Polyphonic just-intonation chord + quarter-tone unison dyad over unbent LH on channel 0.
    s = Song(tempo=120, key="C", expressive=False)
    sec = s.section("MPE")
    sec.voice("rh", channel=0).bars("[c4 e4-14c g4+2c]h [c4 c4+50c]h |")
    sec.voice("lh", channel=0).bars("c2w |")
    s.arrange("MPE")
    evs = s.events()

    # Channel 0 stays unbent (no pitch bend emitted on channel 0!), while bent chord tones use spare MPE channels.
    ch0_bends = [a for (_t, k, ch, a, _b) in evs if k == "bend" and ch == 0]
    mpe_bends = [(ch, a) for (_t, k, ch, a, _b) in evs if k == "bend" and ch != 0]
    assert ch0_bends == [], ch0_bends
    assert len(mpe_bends) == 3, mpe_bends
    # In bar beat 3 ([c4 c4+50c]h), two distinct channels strike MIDI 60 simultaneously.
    beat3_ons = [(ch, p) for (tk, k, ch, p, _v) in evs if k == "on" and tk == 960 and p == 60]
    assert len(beat3_ons) == 2 and beat3_ons[0][0] != beat3_ons[1][0], beat3_ons

    # MusicXML fractional <alter> round-trip and LilyPond quarter-tone / cent markup.
    xml = s.to_musicxml()
    assert "<alter>-0.14</alter>" in xml and "<alter>0.5</alter>" in xml
    back = Song.from_musicxml(xml)
    rh_back = next(v for v in back.sections["MusicXML"].voices if "rh" in v.name)
    assert rh_back.notes[0].cents == [0.0, -14.0, 2.0]
    assert rh_back.notes[1].cents == [0.0, 50.0]
    ly = s.to_lilypond()
    assert "cqs'" in ly and "-14c/+2c" in ly, ly


def test_orchestral_vocal_and_engraving_mechanics():
    # Transposing instruments, StaffGroup/ChoirStaff, ottava, repeat+endings, lyrics.
    s = Song(tempo=120, key="C", title="Symphonic", composer="Agent")
    a = s.section("A")
    a.voice("flute", program=73, channel=0).bars("8va c6q d6q e6q loco g5q |")
    a.voice("clarinet", program=71, channel=1, transpose=-2).bars("c4q d4q e4q f4q |")
    a.voice("horn", program=60, channel=2, transpose=-7).bars("g3h c4h |")
    a.voice("soprano", program=52, channel=3).bars(
        "g4q a4q slur b4q c5q endslur |"
    ).lyrics("Ky - ri - e _")
    e1 = s.section("E1")
    e1.voice("flute", program=73, channel=0).bars("g5w |")
    e1.voice("clarinet", program=71, channel=1, transpose=-2).bars("g4w |")
    e1.voice("horn", program=60, channel=2, transpose=-7).bars("d4w |")
    e1.voice("soprano", program=52, channel=3).bars("d5w |").lyrics("e -")
    e2 = s.section("E2")
    e2.voice("flute", program=73, channel=0).bars("c6w |")
    e2.voice("clarinet", program=71, channel=1, transpose=-2).bars("c5w |")
    e2.voice("horn", program=60, channel=2, transpose=-7).bars("c4w |")
    e2.voice("soprano", program=52, channel=3).bars("c5w |").lyrics("lei-son")
    a.repeat(2, endings=["E1", "E2"])
    s.staff_group("Woodwinds", ["flute", "clarinet"], bracket="bracket")
    s.staff_group("Voices", ["soprano"], bracket="choir")
    s.arrange("A")

    # Expanded playback: A (4b) + E1 (4b) + A (4b) + E2 (4b) = 16 beats = 8.0s at 120 bpm.
    assert s.report()["duration_s"] == 8.0

    ly = s.to_lilypond()
    assert "\\new StaffGroup" in ly and "\\new ChoirStaff" in ly
    assert "\\transposition bf " in ly and "\\key d \\major" in ly
    assert "\\transposition f " in ly and "\\key g \\major" in ly
    assert "\\ottava #1" in ly and "\\ottava #0" in ly
    assert "\\repeat volta 2" in ly and "\\alternative" in ly
    assert "\\addlyrics { Ky -- ri -- e _ e -- lei -- son }" in ly, ly

    xml = s.to_musicxml()
    assert "<part-group" in xml
    assert "<chromatic>-2</chromatic>" in xml and "<diatonic>-1</diatonic>" in xml
    assert "<chromatic>-7</chromatic>" in xml and "<diatonic>-4</diatonic>" in xml
    assert '<octave-shift type="down" size="8"' in xml
    assert '<repeat direction="forward"' in xml and '<ending number="1" type="start"' in xml
    assert "<syllabic>begin</syllabic>" in xml and "<text>Ky</text>" in xml

    # MusicXML import recovers concert pitch, written_transpose, ottavas, and lyrics.
    # Test single-section MusicXML round-trip for transposing + lyrics:
    sub = Song(tempo=100, key="F")
    sc = sub.section("S")
    sc.voice("clar", program=71, channel=1, transpose=-2).bars("f4q g4q a4q c5q |")
    sc.voice("sop", program=52, channel=2).bars("slur f4q a4q endslur c5q d5q |").lyrics("Ky - _ ri - e")
    sub.arrange("S")
    sub_back = Song.from_musicxml(sub.to_musicxml())
    clar_b = next(v for v in sub_back.sections["MusicXML"].voices if "clar" in v.name)
    sop_b = next(v for v in sub_back.sections["MusicXML"].voices if "sop" in v.name)
    assert clar_b.written_transpose == -2
    assert [n.pitches[0] for n in clar_b.notes if n.pitches] == [65, 67, 69, 72]
    assert sop_b._lyrics_text() == "Ky - _ ri - e"

    # Cross-staff switching & auto_ottava on PianoStaff.
    pno = Song(tempo=100, key="C")
    psec = pno.section("P")
    psec.voice("rh").bars("c6q d6q staff:down g3q staff:up e6q |")
    psec.voice("lh").bars("c2h c3h |")
    pno.arrange("P")
    ly_p = pno.to_lilypond(auto_ottava=True)
    assert '\\change Staff = "lh"' in ly_p and "\\ottava #1" in ly_p
    xml_p = pno.to_musicxml(auto_ottava=True)
    assert "<staff>2</staff>" in xml_p and "<octave-shift" in xml_p


def test_mcp_and_cli_v1_tools():
    import io
    import json
    import shutil
    import tempfile
    import scoremill
    import mcp_server

    def call(tool, *args, **kwargs):
        return getattr(tool, "fn", tool)(*args, **kwargs)

    spec = {
        "title": "MCP v1", "tempo": 120, "key": "C",
        "staff_groups": [{"name": "Winds", "roles": ["flute", "clar"], "bracket": "bracket"}],
        "sections": [
            {
                "name": "A",
                "repeat": {"times": 2, "endings": ["E1", "E2"]},
                "voices": [
                    {"name": "flute", "program": 73, "channel": 0, "bars": "8va c6h loco g5h |"},
                    {"name": "clar", "program": 71, "channel": 1, "transpose": -2, "bars": "c4h e4h |"},
                    {"name": "sop", "program": 52, "channel": 2, "bars": "e4q f4q g4h |", "lyrics": "Sing a song"},
                ],
            },
            {
                "name": "E1",
                "voices": [
                    {"name": "flute", "program": 73, "channel": 0, "bars": "d5w |"},
                    {"name": "clar", "program": 71, "channel": 1, "transpose": -2, "bars": "b3w |"},
                    {"name": "sop", "program": 52, "channel": 2, "bars": "d4w |", "lyrics": "now"},
                ],
            },
            {
                "name": "E2",
                "voices": [
                    {"name": "flute", "program": 73, "channel": 0, "bars": "c6w |"},
                    {"name": "clar", "program": 71, "channel": 1, "transpose": -2, "bars": "c4w |"},
                    {"name": "sop", "program": 52, "channel": 2, "bars": "c5w |", "lyrics": "done"},
                ],
            },
        ],
        "arrange": "A",
    }

    nt = call(mcp_server.to_notation, spec)
    assert "error" not in nt and "8va" in nt["notation"]["A"]["flute"]
    ac = call(mcp_server.audio_check, spec)
    assert "error" not in ac and ac["clipping_samples"] == 0 and ac["duration_s"] >= 8.0

    d = tempfile.mkdtemp()
    try:
        scr_p = os.path.join(d, "gen.py")
        sc = call(mcp_server.to_script, spec, path=scr_p)
        assert "error" not in sc and os.path.exists(scr_p)
        wav_p = os.path.join(d, "gen.wav")
        rw = call(mcp_server.render_wav, spec, path=wav_p, sample_rate=11025)
        assert "error" not in rw and os.path.exists(wav_p)

        mid_p = os.path.join(d, "gen.mid")
        call(mcp_server.save_midi, spec, mid_p)
        dm = call(mcp_server.decompile_midi, mid_p, as_script=True)
        assert "error" not in dm and "notation" in dm and "script" in dm

        mxl_p = os.path.join(d, "gen.mxl")
        call(mcp_server.musicxml, spec, path=mxl_p)
        dx = call(mcp_server.decompile_musicxml, mxl_p, as_script=True)
        assert "error" not in dx and "notation" in dx and "script" in dx

        # CLI flags: --decompile, --audio-report, --wav
        buf = io.StringIO()
        old_out = sys.stdout
        try:
            sys.stdout = buf
            scoremill.main(["--audio-report", mid_p])
        finally:
            sys.stdout = old_out
        cli_ar = json.loads(buf.getvalue())
        assert cli_ar["clipping_samples"] == 0

        buf2 = io.StringIO()
        try:
            sys.stdout = buf2
            scoremill.main(["--decompile", mxl_p])
        finally:
            sys.stdout = old_out
        cli_dec = json.loads(buf2.getvalue())
        assert "MusicXML" in cli_dec
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == "__main__":
    failures = 0
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn()
                print(f"{name}: ok")
            except Exception as e:          # an error fails the test too
                failures += 1
                print(f"{name}: FAILED {type(e).__name__}: {e}")
    sys.exit(1 if failures else 0)
