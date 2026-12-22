#!/usr/bin/env python3
"""scoremill jukebox — play a folder of scoremill scores.

Renders each scoremill script to MIDI once, then plays the results to a
MIDI output. With no flag it opens the GUI; the flags
below are headless, for agents and automation.

  python jukebox.py                 # GUI
  python jukebox.py --list          # print the playlist and exit
  python jukebox.py --track 3       # play one track to the end and exit
  python jukebox.py --all           # play the whole playlist in order
  python jukebox.py --dir myscores --port "FluidSynth"
  python jukebox.py --library DIR   # a folder of MIDI files, not scripts

Network play (jukebox on one host, instrument on another; the far host
needs no MIDI hardware or backend):

  python jukebox.py --forward       # on the host with the instrument
  python jukebox.py --remote HOST   # stream playback there
  python jukebox.py --forward --allow 192.0.2.0/24,127.0.0.1

The forwarder takes no password: --allow names the addresses or
networks that may connect (any other is turned away), and --bind the
address it listens on. It relays notes, pedals and controllers, and
holds back system-exclusive messages, which reconfigure an instrument,
unless started with --sysex.

The forwarder re-selects the instrument on each connection, so it can
start before the instrument is powered on. The newest connection takes
the instrument: a jukebox that connects while another holds it
displaces the old one, whose notes are released, and the displaced
jukebox reconnects at its next play. Keepalive probes drop a client
that vanished without closing its connection. Rendering runs each
script with the host Python; a script writes its .mid next to itself,
so one script may contribute several tracks. Requires mido, and
python-rtmidi for real output ports.
"""
from __future__ import annotations

import glob
import hashlib
import hmac
from typing import Any
import ipaddress
import json
import os
import select
import socket
import subprocess
import sys
import threading
import time

import mido

DEFAULT_FORWARD_PORT = 13949
_AUTH_HEADER = b"SMAUTH1\n"


def _recv_exact(sock, n):
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            return bytes(buf)
        buf.extend(chunk)
    return bytes(buf)

HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(HERE)
DEFAULT_DIR = (os.path.join(HERE, "examples")
               if os.path.isdir(os.path.join(HERE, "examples"))
               else os.path.join(_ROOT, "examples"))


def tempo_factor(pct):
    """Playback speed multiplier for a tempo percentage (100 = native)."""
    return max(0.1, min(4.0, pct / 100.0))


def pretty_title(path):
    """A display title from a .mid filename: underscores to spaces,
    words capitalized, a leading numeric index dropped."""
    stem = os.path.splitext(os.path.basename(path))[0]
    words = [w for w in stem.replace("-", "_").split("_") if w]
    if words and words[0].isdigit():
        words = words[1:]
    return " ".join(w.capitalize() for w in words) or stem


def midi_title(path):
    """The title a MIDI file gives in its opening track-name meta event
    (scoremill writes Song(title=) there), else pretty_title()."""
    try:
        try:                          # UTF-8 where the file is, else Latin-1
            mid = mido.MidiFile(path, charset="utf-8")
        except UnicodeDecodeError:
            mid = mido.MidiFile(path)
        for msg in mid.tracks[0]:
            if msg.type == "track_name" and msg.name.strip():
                return msg.name.strip()
            if not msg.is_meta:
                break
    except Exception:
        pass
    return pretty_title(path)


# ── rendering ────────────────────────────────────────────────
def render_scores(src_dir, log=lambda s: None, force=False):
    """Run each *.py in src_dir so it writes its MIDI (the scoremill
    contract), then return the sorted list of .mid files present.
    Rendering is idempotent: a script simply overwrites its own output,
    and one script may write several files. A stamp file remembers each
    script's mtime at its last render and the .mid files that render
    wrote, so a repeat launch renders only scripts edited since or
    whose output has gone missing; pass force=True to render
    regardless. A failed script's error is the last line it printed.
    Returns (midi_paths, errors)."""
    errors = []
    stamp_path = os.path.join(src_dir, ".render_stamp.json")
    stamps = {}
    if not force:
        try:
            with open(stamp_path, "r", encoding="utf-8") as fh:
                stamps = json.load(fh)
        except (OSError, ValueError):
            stamps = {}

    def midi_mtimes():
        return {os.path.basename(p): os.path.getmtime(p)
                for p in glob.glob(os.path.join(src_dir, "*.mid"))}

    skip = ({"scoremill.py", "jukebox.py", "mcp_server.py", "setup.py",
             "__init__.py", "__main__.py"}
            if os.path.abspath(src_dir) in (os.path.abspath(HERE),
                                            os.path.abspath(_ROOT))
            else set())
    scripts = [s for s in sorted(glob.glob(os.path.join(src_dir, "*.py")))
               if not os.path.basename(s).startswith("_")
               and os.path.basename(s) not in skip]
    names = {os.path.basename(s) for s in scripts}
    stamps = {k: v for k, v in stamps.items() if k in names}
    for script in scripts:
        name = os.path.basename(script)
        mtime = os.path.getmtime(script)
        stamp = stamps.get(name)
        if (not force and isinstance(stamp, dict)
                and stamp.get("mtime") == mtime
                and all(os.path.exists(os.path.join(src_dir, m))
                        for m in stamp.get("midi", []))):
            continue                # this exact version rendered, output intact
        log(f"rendering {name} ...")
        before = midi_mtimes()
        try:
            subprocess.run([sys.executable, script],
                           cwd=src_dir, capture_output=True, text=True,
                           timeout=120, check=True)
        except subprocess.CalledProcessError as e:
            said = (e.stderr or e.stdout or "").strip().splitlines()
            errors.append(f"{name}: {said[-1] if said else e}")
        except subprocess.TimeoutExpired as e:
            errors.append(f"{name}: {e}")
        wrote = sorted(m for m, t in midi_mtimes().items()
                       if before.get(m) != t)
        # stamped on error too: a failing script retries once it changes
        stamps[name] = {"mtime": mtime, "midi": wrote}
    try:
        with open(stamp_path, "w", encoding="utf-8") as fh:
            json.dump(stamps, fh)
    except OSError:
        pass
    midis = sorted(glob.glob(os.path.join(src_dir, "*.mid")))
    return midis, errors


# ── network transport ────────────────────────────────────────
class NetworkOutput:
    """A stand-in for a mido output port that streams each message as
    raw MIDI bytes over TCP to a forwarder (see run_forwarder). Lets the
    jukebox run on a machine with no MIDI hardware and play through an
    instrument attached to another host — the forwarder just relays.
    Once the forwarder closes the connection (another client took the
    instrument, or it restarted), `lost` is true and sends are dropped
    until reconnect() opens a new one."""

    def __init__(self, host, port, token=None):
        self.addr = (host, port)
        self.token = token
        self.port_name = f"{host}:{port} (network forwarder)"
        self.sock: socket.socket | None = None
        self.reconnect()

    @property
    def lost(self):
        return self.sock is None

    def _open(self):
        """Whether the forwarder still holds the connection. It never
        sends, so a readable socket means it closed or reset."""
        sock = self.sock
        if sock is None:
            return False
        try:
            sock.setblocking(False)
            try:
                return sock.recv(1, socket.MSG_PEEK) != b""
            finally:
                sock.settimeout(5)
        except BlockingIOError:
            return True
        except OSError:
            return False

    def reconnect(self):
        """Open a connection unless the current one is still held."""
        if self.sock is not None and not self._open():
            self.close()
        if self.sock is None:
            sock = socket.create_connection(self.addr, timeout=5)
            sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            if self.token:
                hdr = _recv_exact(sock, len(_AUTH_HEADER) + 16)
                if (len(hdr) != len(_AUTH_HEADER) + 16
                        or not hdr.startswith(_AUTH_HEADER)):
                    sock.close()
                    raise OSError("forwarder did not send auth challenge")
                nonce = hdr[len(_AUTH_HEADER):]
                digest = hmac.new(self.token.encode("utf-8"), nonce,
                                  hashlib.sha256).digest()
                sock.sendall(digest)
            self.sock = sock

    def send(self, msg):
        if self.sock is None:
            return
        try:
            self.sock.sendall(bytes(msg.bytes()))
        except OSError:
            self.close()

    def close(self):
        if self.sock is not None:
            try:
                self.sock.close()
            except OSError:
                pass
            self.sock = None


def release_all(out):
    """Lift the sustain and soft pedals and silence every note on all
    16 channels, so a stop or a departed client leaves nothing sounding."""
    for ch in range(16):
        for control in (64, 67, 123):
            out.send(mido.Message("control_change", channel=ch,
                                  control=control, value=0))


def _keepalive(conn):
    """Probe an idle connection so a client that vanished without
    closing it (a host asleep or off the network) is dropped within
    about 25 s rather than holding the instrument and its notes."""
    conn.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for name, value in (("TCP_KEEPIDLE", 10), ("TCP_KEEPINTVL", 5),
                        ("TCP_KEEPCNT", 3)):
        opt = getattr(socket, name, None)
        if opt is not None:
            try:
                conn.setsockopt(socket.IPPROTO_TCP, opt, value)
            except OSError:
                pass


class _Relay:
    """The forwarder's current client: its socket, the output it plays,
    and a parser for its byte stream."""

    def __init__(self, conn, addr, out, sysex=False):
        self.conn, self.addr, self.out = conn, addr, out
        self.parser = mido.Parser()
        self.sysex = sysex
        self.count = self.held_back = 0

    def pump(self):
        """Relay what the client sent; False once it is gone."""
        try:
            data = self.conn.recv(4096)
            if not data:
                return False
            self.parser.feed(data)
            for msg in self.parser:
                if msg.type == "sysex" and not self.sysex:
                    self.held_back += 1     # settings, not notes
                    continue
                self.out.send(msg)
                self.count += 1
            return True
        except Exception as e:      # a dead peer or a failing port
            print(f"client {self.addr[0]}: {e}", flush=True)
            return False

    def close(self):
        try:
            release_all(self.out)
            self.out.close()
        except Exception:
            pass
        self.conn.close()
        kept = (f", {self.held_back} system-exclusive held back"
                if self.held_back else "")
        print(f"client {self.addr[0]} disconnected ({self.count} messages"
              f"{kept})", flush=True)


def _allowed(host, nets):
    """Whether a client address lies in one of the allowed networks."""
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return any(ip in net for net in nets)


def parse_allow(text):
    """Networks from a comma-separated list of addresses and CIDR ranges
    ('192.0.2.0/24,198.51.100.5')."""
    return [ipaddress.ip_network(part.strip(), strict=False)
            for part in text.split(",") if part.strip()]


def _attach(conn, addr, piano_port, sysex=False):
    """Open the instrument for a new client. Returns a _Relay, or None
    after reporting why the instrument could not be opened."""
    try:
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        _keepalive(conn)
        names = mido.get_output_names()
        if not names:
            raise RuntimeError("no MIDI output ports here — is the "
                               "instrument connected?")
        target = None
        if piano_port:
            target = next((n for n in names
                           if piano_port.lower() in n.lower()), None)
            if target is None:
                print(f"client {addr[0]}: no port matching {piano_port!r}; "
                      f"available: {names}", flush=True)
        if target is None:
            target = Player._auto_select(names)
        loop = "through" in target.lower()
        print(f"client {addr[0]} -> {target}"
              + (" (loopback: silent)" if loop else ""), flush=True)
        return _Relay(conn, addr, mido.open_output(target), sysex)
    except Exception as e:
        # One bad connection or a busy/absent port must not bring the
        # forwarder down; report and keep listening.
        print(f"client {addr[0]}: {e}", flush=True)
        conn.close()
        print(f"client {addr[0]} disconnected (0 messages)", flush=True)
        return None


def _authenticate_client(conn, token):
    """Run an HMAC-SHA256 challenge-response handshake on `conn` before
    granting access to the MIDI output."""
    try:
        conn.settimeout(3.0)
        nonce = os.urandom(16)
        conn.sendall(_AUTH_HEADER + nonce)
        got = _recv_exact(conn, 32)
        if len(got) != 32:
            return False
        want = hmac.new(token.encode("utf-8"), nonce,
                        hashlib.sha256).digest()
        if not hmac.compare_digest(got, want):
            return False
        conn.settimeout(None)
        return True
    except OSError:
        return False


def run_forwarder(bind_host, bind_port, piano_port=None, allow=None,
                  sysex=False, token=None):
    """Relay MIDI bytes from a network client to a local instrument.
    Re-selects the output on every new connection, so turning the
    instrument on between sessions just works. The newest connection
    takes the instrument: one arriving while another client holds it
    displaces that client, so an idle or stale client never locks the
    others out and nothing queues up to play late. Every departure,
    whether a close, a displacement, or a peer that stops answering
    keepalive probes, releases all notes and both pedals. `allow`
    (parse_allow) names the addresses that may connect, and `token`,
    when set, requires an HMAC-SHA256 challenge-response handshake
    before displacing the active client or opening the instrument.
    System-exclusive messages, which set an instrument up where notes
    only play it, are held back unless `sysex` is true."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind((bind_host, bind_port))
    srv.listen(4)
    print(f"forwarder listening on {bind_host}:{bind_port} (Ctrl-C to stop)",
          flush=True)
    cur = None
    try:
        while True:
            watch = [srv] + ([cur.conn] if cur else [])
            ready = select.select(watch, [], [])[0]
            if srv in ready:
                conn, addr = srv.accept()
                if allow is not None and not _allowed(addr[0], allow):
                    print(f"client {addr[0]} refused: not in the allowed "
                          f"networks", flush=True)
                    conn.close()
                    continue
                if token and not _authenticate_client(conn, token):
                    print(f"client {addr[0]} refused: authentication failed",
                          flush=True)
                    conn.close()
                    continue
                if cur is not None:
                    print(f"client {cur.addr[0]} displaced by {addr[0]}",
                          flush=True)
                    cur.close()
                cur = _attach(conn, addr, piano_port, sysex)
            elif cur is not None and not cur.pump():
                cur.close()
                cur = None
    except KeyboardInterrupt:
        print("\nforwarder stopped")
    finally:
        if cur is not None:
            cur.close()
        srv.close()


# ── playback engine ──────────────────────────────────────────
class Player:
    """Streams a MIDI file to an output port in a background thread,
    applying live tempo, channel volume, and a voice override, and
    releasing every note and pedal on stop or finish. `on_finish` is
    called when a track ends by itself; `on_lost` when a network
    forwarder closes the connection mid-track."""

    HINTS = ("piano", "keyboard", "digital", "synth", "fluid", "usb")

    def __init__(self, port=None, on_finish=None, remote=None, on_lost=None,
                 token=None):
        if remote is not None:
            self.out = NetworkOutput(remote[0], remote[1], token=token)
            self.port_name = self.out.port_name
        else:
            names = mido.get_output_names()
            if not names:
                raise RuntimeError("no MIDI output ports available "
                                   "(install python-rtmidi, or start a synth)")
            if port:
                match = next((n for n in names
                              if port.lower() in n.lower()), None)
                if match is None:
                    raise RuntimeError(f"no output matching {port!r}; "
                                       f"available: {names}")
            else:
                match = self._auto_select(names)
            self.port_name = match
            if "through" in match.lower():
                print(f"warning: playing to {match!r}, a MIDI loopback: "
                      f"no sound unless a synth or instrument is chained to "
                      f"it. Connect an instrument, or pass --port.",
                      file=sys.stderr)
            self.out = mido.open_output(match)
        self.on_finish = on_finish
        self.on_lost = on_lost
        self.tempo_pct = 100
        self.volume = 100
        self.voice = None
        self._thread = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self.now = None
        self.position = 0.0
        self.duration = 0.0
        self._current_path = None
        self._current_title = None

    @classmethod
    def _auto_select(cls, names):
        """Prefer a real instrument: an output whose name hints at a
        keyboard or synth, else the first non-loopback, else whatever
        is left (a loopback, which the caller warns about)."""
        real = [n for n in names if "through" not in n.lower()]
        for n in real:
            if any(h in n.lower() for h in cls.HINTS):
                return n
        return real[0] if real else names[0]

    # -- controls --
    def set_tempo(self, pct):
        self.tempo_pct = max(25, min(400, int(pct)))

    def _send(self, msg):
        """Send one message; the lock keeps the playing thread and the
        controls from writing to the output at once."""
        with self._lock:
            self.out.send(msg)

    def set_volume(self, vol):
        self.volume = max(0, min(127, int(vol)))
        for ch in range(16):
            self._send(mido.Message("control_change", channel=ch,
                                    control=7, value=self.volume))

    def set_voice(self, program):
        """Override melodic channels with GM `program`, or pass None to
        let each score's own program_change events speak."""
        if program is None:
            self.voice = None
            return
        self.voice = max(0, min(127, int(program)))
        for ch in range(16):
            if ch == 9:
                continue                      # channel 10 holds the drum kit
            self._send(mido.Message("program_change", channel=ch,
                                    program=self.voice))

    def _panic(self):
        with self._lock:
            release_all(self.out)

    def stop(self):
        self._stop.set()
        t = self._thread
        # A natural finish calls on_finish -> play -> stop from inside the
        # player thread; never join the current thread with itself.
        if t and t.is_alive() and t is not threading.current_thread():
            t.join(timeout=2.0)
        self._panic()
        self.now = None

    def play(self, path, title=None, start_s=0.0):
        """Start a track (optionally seeking directly to `start_s`
        seconds). On a network output, first reopens a connection the
        forwarder closed; raises OSError when the forwarder cannot be
        reached."""
        self.stop()
        reconnect = getattr(self.out, "reconnect", None)
        if reconnect:
            reconnect()
        # a flag of its own for each track: a thread slow to stop still
        # finds its flag set after the next track has begun
        self._stop = threading.Event()
        self._current_path = path
        self._current_title = title or pretty_title(path)
        self.now = self._current_title
        start_at = max(0.0, float(start_s))
        self.position = start_at
        self._thread = threading.Thread(
            target=self._run, args=(path, self._stop, start_at), daemon=True)
        self._thread.start()

    def seek(self, seconds):
        """Jump to `seconds` within the loaded or playing track,
        replaying accumulated channel program/controller state cleanly."""
        if not self._current_path:
            return False
        self.play(self._current_path, self._current_title,
                  start_s=max(0.0, float(seconds)))
        return True

    def _run(self, path, stop, start_s=0.0):
        try:
            mid = mido.MidiFile(path)
        except Exception:
            self.now = None
            return
        all_msgs = list(mid)
        self.duration = sum(m.time for m in all_msgs)
        self.set_volume(self.volume)
        if self.voice is not None:
            self.set_voice(self.voice)
        else:
            for ch in range(16):
                if ch != 9:
                    self._send(mido.Message("program_change", channel=ch,
                                            program=0))
        idx_start = 0
        first_wait = 0.0
        if start_s > 1e-6:
            elapsed = 0.0
            saved_prog = {}
            saved_cc = {}
            saved_bend = {}
            while idx_start < len(all_msgs):
                m = all_msgs[idx_start]
                if elapsed + m.time > start_s + 1e-9:
                    first_wait = (elapsed + m.time) - start_s
                    break
                elapsed += m.time
                if not m.is_meta:
                    if m.type == "program_change" and self.voice is None:
                        saved_prog[m.channel] = m.program
                    elif (m.type == "control_change"
                          and m.control not in (120, 121, 123)):
                        saved_cc[(m.channel, m.control)] = m.value
                    elif m.type == "pitchwheel":
                        saved_bend[m.channel] = m.pitch
                idx_start += 1
            for ch, prog in sorted(saved_prog.items()):
                self._send(mido.Message("program_change", channel=ch,
                                        program=prog))
            for (ch, ctrl), val in sorted(saved_cc.items()):
                self._send(mido.Message("control_change", channel=ch,
                                        control=ctrl, value=val))
            for ch, pitch_v in sorted(saved_bend.items()):
                self._send(mido.Message("pitchwheel", channel=ch,
                                        pitch=pitch_v))
            self.position = min(start_s, self.duration)
        else:
            self.position = 0.0

        lost = False
        due = time.monotonic()
        score_clock = min(start_s, self.duration)
        try:
            for mi in range(idx_start, len(all_msgs)):
                msg = all_msgs[mi]
                if stop.is_set():
                    break
                dt = first_wait if (mi == idx_start and start_s > 1e-6) else msg.time
                score_clock += dt
                due += dt / tempo_factor(self.tempo_pct)
                while True:
                    remaining = due - time.monotonic()
                    if remaining <= 0 or stop.is_set():
                        break
                    time.sleep(min(remaining, 0.02))
                if remaining < -0.5:              # stalled (a sleeping host):
                    due = time.monotonic()        # resume, do not catch up
                if stop.is_set():
                    break
                self.position = score_clock
                if msg.is_meta:
                    continue
                if msg.type == "program_change" and self.voice is not None:
                    continue                      # explicit voice override wins
                self._send(msg)
                if getattr(self.out, "lost", False):
                    lost = True                   # the forwarder let us go
                    break
        finally:
            self._panic()
        if lost:
            self.now = None
            if self.on_lost:
                self.on_lost()
        elif not stop.is_set():
            self.position = self.duration
            self.now = None
            if self.on_finish:
                self.on_finish()

    def close(self):
        self.stop()
        self.out.close()


def build_tracks(src_dir, force=False):
    midis, errors = render_scores(
        src_dir, log=lambda s: print(s, file=sys.stderr), force=force)
    for e in errors:
        print(f"warning: {e}", file=sys.stderr)
    return [(midi_title(m), m) for m in midis]


def scan_library(root):
    """Grouped tracks from a directory of existing MIDI files:
    [(group, sub, title, path)]. The first folder under `root` is the
    group, the second the sub-playlist; files directly in `root` group
    under ''. No rendering, just a walk."""
    root = os.path.abspath(root)
    tracks = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        rel = os.path.relpath(dirpath, root)
        parts = [] if rel == os.curdir else rel.split(os.sep)
        group = parts[0] if parts else ""
        sub = parts[1] if len(parts) > 1 else ""
        for fn in sorted(filenames):
            if fn.lower().endswith((".mid", ".midi")):
                tracks.append((group, sub, pretty_title(fn),
                               os.path.join(dirpath, fn)))
    return tracks


def _parse_hostport(s, default_port):
    host, _, p = s.partition(":")
    return host, int(p) if p else default_port


# ── GUI (tkinter; imported lazily when the window opens) ──────
BG, BG2, BG3 = "#1e1e2e", "#282840", "#313150"
FG, DIM, ACCENT = "#e0e0e0", "#888899", "#3b5998"
GREEN, RED, YELLOW = "#4ecca3", "#e94560", "#ffd700"

# General-MIDI voices offered in the Voice picker (program, label).
VOICES = [
    (None, "Score Default"),
    (0, "Grand Piano"), (1, "Bright Piano"), (2, "Electric Grand"),
    (4, "Electric Piano 1"), (5, "Electric Piano 2"), (6, "Harpsichord"),
    (7, "Clavinet"), (8, "Celesta"), (10, "Music Box"), (11, "Vibraphone"),
    (13, "Xylophone"), (16, "Drawbar Organ"), (19, "Church Organ"),
    (21, "Accordion"), (24, "Nylon Guitar"), (25, "Steel Guitar"),
    (40, "Violin"), (42, "Cello"), (46, "Orchestral Harp"),
    (48, "String Ensemble"), (56, "Trumpet"), (68, "Oboe"),
    (71, "Clarinet"), (73, "Flute"), (80, "Synth Lead"), (88, "Synth Pad"),
]


def _midi_seconds(path):
    """Base duration of a MIDI file in seconds, or 0.0 if unreadable."""
    try:
        return mido.MidiFile(path).length
    except Exception:
        return 0.0


class ScoremillJukebox:
    def __init__(self, src_dir, local_port=None, remote=None, library=None):
        import tkinter as tk
        from tkinter import ttk
        self.tk, self.ttk = tk, ttk

        self.src_dir = src_dir
        self.library = library    # a MIDI directory to browse, or None (scripts)
        self.grouped = []         # [(group, sub, title, path)]
        self._visible = []        # [(title, path)] after filters
        self.player = None
        self._player_key = None   # marks which target the live player serves
        self.playing_path = None

        self.root = tk.Tk()
        self.root.title("Scoremill Jukebox")
        self.root.geometry("560x780")
        self.root.configure(bg=BG)
        self.root.minsize(440, 680)

        self.mode = tk.StringVar(value="remote" if remote else "local")
        self.local_port = tk.StringVar(value=local_port or "Auto")
        self.remote_host = tk.StringVar(value=(remote[0] if remote else ""))
        self.remote_port = tk.StringVar(
            value=str(remote[1] if remote else DEFAULT_FORWARD_PORT))

        self.genre = tk.StringVar(value="All")
        self.sub = tk.StringVar(value="All")
        self.search = tk.StringVar()
        self.now_playing = tk.StringVar(value="Nothing playing")
        self.status = tk.StringVar(value="Rendering scores...")
        self.duration = tk.StringVar(value="")
        self.count = tk.StringVar(value="")
        self.tempo = tk.IntVar(value=100)
        self.volume = tk.IntVar(value=100)
        self.voice = tk.StringVar(value="Score Default")
        self.autoplay = tk.BooleanVar(value=False)
        self.loop = tk.BooleanVar(value=False)
        self.seek_var = tk.DoubleVar(value=0.0)
        self._seeking = False
        self._tempo_job = self._vol_job = None

        self._build_ui()
        self.search.trace_add("write", lambda *_: self._filter())
        self.root.after(50, lambda: self._render(force=False))
        self.root.after(250, self._tick_position)

    # ── UI ───────────────────────────────────────────────────
    def _build_ui(self):
        tk, ttk = self.tk, self.ttk

        top = tk.Frame(self.root, bg=BG)
        top.pack(fill="x", padx=20, pady=(14, 0))
        tk.Label(top, text="Scoremill Jukebox", bg=BG, fg=FG,
                 font=("Segoe UI", 18, "bold")).pack(side="left")
        self.status_lbl = tk.Label(top, textvariable=self.status, bg=BG,
                                   fg=DIM, font=("Segoe UI", 9))
        self.status_lbl.pack(side="right", pady=(6, 0))

        # Output target
        trow = tk.Frame(self.root, bg=BG)
        trow.pack(fill="x", padx=20, pady=(12, 0))
        tk.Label(trow, text="Output", bg=BG, fg=DIM,
                 font=("Segoe UI", 9)).pack(anchor="w")
        radios = tk.Frame(trow, bg=BG)
        radios.pack(fill="x")
        for label, val in (("Local synth", "local"), ("Remote (network)", "remote")):
            tk.Radiobutton(
                radios, text=label, value=val, variable=self.mode,
                command=self._on_target, bg=BG, fg=FG, selectcolor=BG3,
                activebackground=BG, activeforeground=FG,
                font=("Segoe UI", 10)).pack(side="left", padx=(0, 12))

        self.local_frame = tk.Frame(self.root, bg=BG)
        self.local_combo = ttk.Combobox(
            self.local_frame, textvariable=self.local_port,
            values=["Auto"], state="readonly", width=28)
        self.local_combo.pack(side="left")
        self.local_combo.bind("<<ComboboxSelected>>", lambda _: self._invalidate())

        self.remote_frame = tk.Frame(self.root, bg=BG)
        tk.Label(self.remote_frame, text="Host", bg=BG, fg=DIM,
                 font=("Segoe UI", 9)).pack(side="left")
        e1 = tk.Entry(self.remote_frame, textvariable=self.remote_host, width=16,
                      bg=BG2, fg=FG, insertbackground=FG, relief="flat", bd=4)
        e1.pack(side="left", padx=(4, 10))
        tk.Label(self.remote_frame, text="Port", bg=BG, fg=DIM,
                 font=("Segoe UI", 9)).pack(side="left")
        e2 = tk.Entry(self.remote_frame, textvariable=self.remote_port, width=7,
                      bg=BG2, fg=FG, insertbackground=FG, relief="flat", bd=4)
        e2.pack(side="left", padx=(4, 0))
        for e in (e1, e2):
            e.bind("<FocusOut>", lambda _: self._invalidate())
            e.bind("<Return>", lambda _: self._invalidate())

        self.target_holder = tk.Frame(self.root, bg=BG)
        self.target_holder.pack(fill="x", padx=20, pady=(6, 0))
        self._on_target()

        # Playlists (folders of a --library; blank for scoremill scripts)
        grow = tk.Frame(self.root, bg=BG)
        grow.pack(fill="x", padx=20, pady=(10, 0))
        tk.Label(grow, text="Genre", bg=BG, fg=DIM,
                 font=("Segoe UI", 9)).grid(row=0, column=0, sticky="w")
        tk.Label(grow, text="Category", bg=BG, fg=DIM,
                 font=("Segoe UI", 9)).grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.genre_combo = ttk.Combobox(grow, textvariable=self.genre,
                                        values=["All"], state="readonly", width=16)
        self.genre_combo.grid(row=1, column=0, sticky="w")
        self.genre_combo.bind("<<ComboboxSelected>>", self._on_genre)
        self.sub_combo = ttk.Combobox(grow, textvariable=self.sub,
                                      values=["All"], state="readonly", width=22)
        self.sub_combo.grid(row=1, column=1, sticky="ew", padx=(14, 0))
        self.sub_combo.bind("<<ComboboxSelected>>", lambda _: self._filter())
        grow.columnconfigure(1, weight=1)

        # Search
        srow = tk.Frame(self.root, bg=BG)
        srow.pack(fill="x", padx=20, pady=(10, 0))
        tk.Label(srow, text="Search", bg=BG, fg=DIM,
                 font=("Segoe UI", 9)).pack(anchor="w")
        tk.Entry(srow, textvariable=self.search, bg=BG2, fg=FG,
                 insertbackground=FG, font=("Segoe UI", 11), relief="flat",
                 bd=4).pack(fill="x")

        # Song list
        lf = tk.Frame(self.root, bg=BG3)
        lf.pack(fill="both", expand=True, padx=20, pady=(10, 0))
        self.listbox = tk.Listbox(
            lf, bg=BG2, fg=FG, selectbackground=ACCENT, selectforeground="white",
            font=("Segoe UI", 11), relief="flat", bd=0, highlightthickness=0,
            activestyle="none", exportselection=False)
        sb = tk.Scrollbar(lf, orient="vertical", command=self.listbox.yview,
                          bg=BG2, troughcolor=BG2, bd=0)
        self.listbox.configure(yscrollcommand=sb.set)
        self.listbox.pack(side="left", fill="both", expand=True, padx=(2, 0), pady=2)
        sb.pack(side="right", fill="y", pady=2, padx=(0, 2))
        self.listbox.bind("<Double-Button-1>", lambda _: self._play())
        self.listbox.bind("<Return>", lambda _: self._play())

        crow = tk.Frame(self.root, bg=BG)
        crow.pack(fill="x", padx=20, pady=(2, 0))
        tk.Label(crow, textvariable=self.count, bg=BG, fg=DIM,
                 font=("Segoe UI", 9)).pack(side="left", padx=(2, 0))
        self.rerender_btn = tk.Button(
            crow, text="↻  Re-render", command=lambda: self._render(force=True),
            bg=BG3, fg=FG, activebackground=BG2, font=("Segoe UI", 9),
            relief="flat", padx=8, pady=1, cursor="hand2")
        self.rerender_btn.pack(side="right")

        # Now playing + Seek
        np = tk.Frame(self.root, bg=BG)
        np.pack(fill="x", padx=20, pady=(8, 0))
        tk.Label(np, text="♪", bg=BG, fg=GREEN,
                 font=("Segoe UI", 14)).pack(side="left")
        tk.Label(np, textvariable=self.now_playing, bg=BG, fg=GREEN,
                 font=("Segoe UI", 12, "bold")).pack(side="left", padx=(6, 0))
        tk.Label(np, textvariable=self.duration, bg=BG, fg=DIM,
                 font=("Segoe UI", 10)).pack(side="right")

        sk = tk.Frame(self.root, bg=BG)
        sk.pack(fill="x", padx=20, pady=(4, 0))
        self.seek_scale = tk.Scale(
            sk, from_=0.0, to=100.0, resolution=0.5, orient="horizontal",
            variable=self.seek_var, bg=BG, fg=FG, troughcolor=BG2,
            highlightthickness=0, sliderrelief="flat", showvalue=False,
            sliderlength=16)
        self.seek_scale.pack(fill="x")
        self.seek_scale.bind("<ButtonPress-1>",
                             lambda _: setattr(self, "_seeking", True))
        self.seek_scale.bind("<ButtonRelease-1>", self._on_seek_release)

        # Transport buttons
        bf = tk.Frame(self.root, bg=BG)
        bf.pack(fill="x", padx=20, pady=(12, 0))
        self.play_btn = tk.Button(
            bf, text="▶  Play", command=self._play, bg=GREEN, fg="#1a1a2e",
            activebackground="#3dbb92", font=("Segoe UI", 12, "bold"),
            relief="flat", padx=24, pady=7, cursor="hand2")
        self.play_btn.pack(side="left")
        tk.Button(bf, text="■  Stop", command=self._stop, bg=RED, fg="white",
                  activebackground="#d03050", font=("Segoe UI", 12, "bold"),
                  relief="flat", padx=24, pady=7, cursor="hand2").pack(
                      side="left", padx=(12, 0))
        self.auto_btn = tk.Button(
            bf, text="↻  Auto", command=self._toggle_auto, bg=BG3, fg=FG,
            activebackground=BG2, font=("Segoe UI", 11), relief="flat",
            padx=14, pady=7, cursor="hand2")
        self.auto_btn.pack(side="left", padx=(16, 0))
        self.loop_btn = tk.Button(
            bf, text="⟳  Loop", command=self._toggle_loop, bg=BG3, fg=FG,
            activebackground=BG2, font=("Segoe UI", 11), relief="flat",
            padx=14, pady=7, cursor="hand2")
        self.loop_btn.pack(side="left", padx=(8, 0))

        # Tempo
        tf = tk.Frame(self.root, bg=BG)
        tf.pack(fill="x", padx=20, pady=(12, 0))
        tk.Label(tf, text="Tempo", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        tr = tk.Frame(tf, bg=BG)
        tr.pack(fill="x")
        tk.Scale(tr, from_=50, to=200, orient="horizontal", variable=self.tempo,
                 command=self._on_tempo, bg=BG, fg=FG, troughcolor=BG2,
                 highlightthickness=0, sliderrelief="flat", showvalue=False,
                 sliderlength=20).pack(side="left", fill="x", expand=True)
        self.tempo_lbl = tk.Label(tr, text="100%", bg=BG, fg=FG,
                                  font=("Segoe UI", 11, "bold"), width=5)
        self.tempo_lbl.pack(side="left", padx=(6, 0))

        # Volume
        vf = tk.Frame(self.root, bg=BG)
        vf.pack(fill="x", padx=20, pady=(10, 0))
        tk.Label(vf, text="Volume", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        vr = tk.Frame(vf, bg=BG)
        vr.pack(fill="x")
        tk.Scale(vr, from_=0, to=127, orient="horizontal", variable=self.volume,
                 command=self._on_volume, bg=BG, fg=FG, troughcolor=BG2,
                 highlightthickness=0, sliderrelief="flat", showvalue=False,
                 sliderlength=20).pack(side="left", fill="x", expand=True)
        self.vol_lbl = tk.Label(vr, text="100", bg=BG, fg=FG,
                                font=("Segoe UI", 11, "bold"), width=4)
        self.vol_lbl.pack(side="left", padx=(6, 0))

        # Voice
        vcf = tk.Frame(self.root, bg=BG)
        vcf.pack(fill="x", padx=20, pady=(10, 0))
        tk.Label(vcf, text="Voice", bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w")
        vc = ttk.Combobox(vcf, textvariable=self.voice,
                          values=[n for _, n in VOICES], state="readonly", width=22)
        vc.pack(anchor="w")
        vc.bind("<<ComboboxSelected>>", self._on_voice)

        tk.Frame(self.root, bg=BG, height=14).pack(fill="x")
        self.root.bind("<Escape>", lambda _: self._stop())

    # ── target selection ─────────────────────────────────────
    def _on_target(self):
        self.local_frame.pack_forget()
        self.remote_frame.pack_forget()
        frame = self.local_frame if self.mode.get() == "local" else self.remote_frame
        frame.pack(in_=self.target_holder, anchor="w")
        if self.mode.get() == "local":
            self._refresh_local_ports()
        self._invalidate()

    def _refresh_local_ports(self):
        try:
            names = mido.get_output_names()
        except Exception:
            names = []
        self.local_combo.configure(values=["Auto"] + names)
        if self.local_port.get() not in (["Auto"] + names):
            self.local_port.set("Auto")

    def _invalidate(self):
        """Drop the live player so the next Play rebinds to the current
        target. A playing track is stopped first."""
        if self.player is not None:
            try:
                self.player.close()
            except Exception:
                pass
        self.player = None
        self._player_key = None

    def _target_key(self):
        if self.mode.get() == "local":
            return ("local", self.local_port.get())
        return ("remote", self.remote_host.get().strip(),
                self.remote_port.get().strip())

    def _ensure_player(self):
        """Return a Player bound to the current target, creating it on
        first use or after a target change. Returns None and sets the
        status on failure (no MIDI port, forwarder unreachable, ...)."""
        key = self._target_key()
        if self.player is not None and self._player_key == key:
            return self.player
        if self.player is not None:
            try:
                self.player.close()
            except Exception:
                pass
            self.player = None
        try:
            if self.mode.get() == "local":
                name = self.local_port.get()
                port = None if name in ("", "Auto") else name
                p = Player(port=port, on_finish=self._finish,
                           on_lost=self._lost)
            else:
                host = self.remote_host.get().strip()
                if not host:
                    self.status.set("Remote: enter a host")
                    return None
                try:
                    rport = int(self.remote_port.get())
                except ValueError:
                    rport = DEFAULT_FORWARD_PORT
                p = Player(remote=(host, rport), on_finish=self._finish,
                           on_lost=self._lost)
        except Exception as e:
            self.status.set(f"Output error: {e}")
            self.status_lbl.config(fg=RED)
            return None
        p.set_tempo(self.tempo.get())
        p.set_volume(self.volume.get())
        p.set_voice(self._voice_program())
        self.player = p
        self._player_key = key
        self.status.set(f"● {p.port_name}")
        self.status_lbl.config(fg=DIM)
        return p

    # ── rendering ────────────────────────────────────────────
    def _render(self, force):
        self.status.set("Scanning library..." if self.library
                        else "Rendering scores...")
        self.rerender_btn.config(state="disabled")

        def work():
            try:
                if self.library:
                    grouped = scan_library(self.library)
                else:
                    grouped = [("", "", t, p) for t, p
                               in build_tracks(self.src_dir, force=force)]
            except Exception as e:
                msg = str(e)          # bind now; e is unbound after the block
                self.root.after(0, lambda: self.status.set(f"Load failed: {msg}"))
                self.root.after(0, lambda: self.rerender_btn.config(state="normal"))
                return
            self.root.after(0, lambda: self._loaded(grouped))

        threading.Thread(target=work, daemon=True).start()

    def _loaded(self, grouped):
        self.grouped = grouped
        groups = sorted({g for g, _s, _t, _p in grouped if g})
        self.genre_combo.configure(values=["All"] + groups)
        self._update_subs()
        self.rerender_btn.config(state="normal")
        self._filter()
        if self.mode.get() == "local":
            self._refresh_local_ports()
        self.status.set(f"● {len(grouped)} tracks ready")

    # ── list + filter ────────────────────────────────────────
    def _on_genre(self, _e=None):
        self.sub.set("All")
        self._update_subs()
        self._filter()

    def _update_subs(self):
        genre = self.genre.get()
        subs = sorted({s for g, s, _t, _p in self.grouped
                       if s and (genre == "All" or g == genre)})
        self.sub_combo.configure(values=["All"] + subs)
        if self.sub.get() not in (["All"] + subs):
            self.sub.set("All")

    def _filter(self):
        genre, sub = self.genre.get(), self.sub.get()
        q = self.search.get().lower()
        self.listbox.delete(0, "end")
        self._visible = []
        for g, s, title, path in self.grouped:
            if genre != "All" and g != genre:
                continue
            if sub != "All" and s != sub:
                continue
            if q and q not in title.lower():
                continue
            self.listbox.insert("end", title)
            self._visible.append((title, path))
        self.count.set(f"{len(self._visible)} tracks")

    # ── transport ────────────────────────────────────────────
    def _play(self):
        sel = self.listbox.curselection()
        if not sel or not self._visible:
            return
        title, path = self._visible[sel[0]]
        p = self._ensure_player()
        if p is None or not self._start(p, path, title):
            return
        self.now_playing.set(title)
        secs = _midi_seconds(path)
        self.duration.set(f"{int(secs // 60)}m {int(secs % 60)}s" if secs else "")
        self.status.set("● Playing")
        self.status_lbl.config(fg=GREEN)

    def _stop(self):
        if self.player is not None:
            self.player.stop()
        self.now_playing.set("Stopped")
        self.duration.set("")
        self.status.set("● Ready")
        self.status_lbl.config(fg=DIM)

    def _start(self, p, path, title):
        """Play a track, reporting an unreachable forwarder in the status
        line. Returns whether playback started."""
        try:
            p.play(path, title)
        except OSError as e:
            self.status.set(f"Output error: {e}")
            self.status_lbl.config(fg=RED)
            return False
        self.playing_path = path
        return True

    def _finish(self):
        """Player thread signals a natural end; hop to the tk thread."""
        self.root.after(0, self._advance)

    def _lost(self):
        """Player thread signals the forwarder closed the connection;
        hop to the tk thread."""
        self.root.after(0, self._dropped)

    def _dropped(self):
        self.now_playing.set("Stopped")
        self.duration.set("")
        self.status.set("● Forwarder closed the connection; "
                        "Play takes the instrument back")
        self.status_lbl.config(fg=YELLOW)

    def _advance(self):
        if self.loop.get() and self.playing_path:
            self._play_path(self.playing_path)
            return
        if self.autoplay.get():
            for i, (_, path) in enumerate(self._visible):
                if path == self.playing_path and i + 1 < len(self._visible):
                    self.listbox.selection_clear(0, "end")
                    self.listbox.selection_set(i + 1)
                    self.listbox.see(i + 1)
                    self._play()
                    return
        self.now_playing.set("Finished")
        self.duration.set("")
        self.status.set("● Ready")
        self.status_lbl.config(fg=DIM)

    def _play_path(self, path):
        p = self._ensure_player()
        if p is None:
            return
        title = next((t for t, pp in self._visible if pp == path),
                     pretty_title(path))
        if self._start(p, path, title):
            self.now_playing.set(title)

    def _toggle_auto(self):
        self.autoplay.set(not self.autoplay.get())
        on = self.autoplay.get()
        self.auto_btn.config(bg=YELLOW if on else BG3, fg="#1a1a2e" if on else FG)

    def _toggle_loop(self):
        self.loop.set(not self.loop.get())
        on = self.loop.get()
        self.loop_btn.config(bg=GREEN if on else BG3, fg="#1a1a2e" if on else FG)

    def _on_tempo(self, val):
        v = int(float(val))
        self.tempo_lbl.config(text=f"{v}%")
        if self._tempo_job:
            self.root.after_cancel(self._tempo_job)
        self._tempo_job = self.root.after(
            60, lambda: self.player and self.player.set_tempo(v))

    def _on_volume(self, val):
        v = int(float(val))
        self.vol_lbl.config(text=str(v))
        if self._vol_job:
            self.root.after_cancel(self._vol_job)
        self._vol_job = self.root.after(
            60, lambda: self.player and self.player.set_volume(v))

    def _voice_program(self):
        name = self.voice.get()
        return next((prog for prog, n in VOICES if n == name), None)

    def _on_voice(self, _e=None):
        if self.player:
            self.player.set_voice(self._voice_program())

    # ── lifecycle ────────────────────────────────────────────
    def _on_seek_release(self, _e=None):
        self._seeking = False
        if self.player is not None and self.playing_path:
            self.player.seek(self.seek_var.get())

    def _tick_position(self):
        if (not self._seeking and self.player is not None
                and self.player.now is not None and self.player.duration > 0):
            dur = self.player.duration
            pos = min(dur, self.player.position)
            self.seek_scale.configure(to=max(1.0, dur))
            self.seek_var.set(pos)
            self.duration.set(
                f"{int(pos // 60)}:{int(pos % 60):02d} / "
                f"{int(dur // 60)}:{int(dur % 60):02d}"
            )
        self.root.after(250, self._tick_position)

    def _on_close(self):
        if self.player is not None:
            try:
                self.player.close()
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()


def launch(src_dir, local_port=None, remote=None, library=None):
    """Open the jukebox GUI. With `library` set, browse that directory of
    existing MIDI files (subfolders as named playlists); otherwise render
    and play the scoremill scripts in `src_dir`."""
    ScoremillJukebox(src_dir, local_port=local_port, remote=remote,
                     library=library).run()


def main(argv=None):
    if argv is None:
        argv = sys.argv[1:]
    src_dir = DEFAULT_DIR
    port = None
    remote = None
    library = None
    bind = ("0.0.0.0", DEFAULT_FORWARD_PORT)
    allow, sysex = None, False
    token = os.environ.get("SCOREMILL_TOKEN") or None
    start_s = 0.0
    mode = "gui"
    track_n = None
    i = 0
    try:
        while i < len(argv):
            a = argv[i]
            if a in ("-h", "--help"):
                print(__doc__.strip())
                return 0
            if a == "--dir":
                i += 1
                src_dir = argv[i]
            elif a == "--library":
                i += 1
                library = argv[i]
            elif a == "--port":
                i += 1
                port = argv[i]
            elif a == "--remote":
                i += 1
                remote = _parse_hostport(argv[i], DEFAULT_FORWARD_PORT)
            elif a == "--bind":
                i += 1
                bind = _parse_hostport(argv[i], DEFAULT_FORWARD_PORT)
            elif a == "--allow":
                i += 1
                allow = parse_allow(argv[i])
            elif a == "--token":
                i += 1
                token = argv[i]
            elif a == "--start":
                i += 1
                start_s = float(argv[i])
            elif a == "--sysex":
                sysex = True
            elif a == "--forward":
                mode = "forward"
            elif a == "--list":
                mode = "list"
            elif a == "--all":
                mode = "all"
            elif a == "--track":
                i += 1
                mode, track_n = "track", int(argv[i])
            else:
                print(f"unknown argument {a!r}", file=sys.stderr)
                return 2
            i += 1
    except (IndexError, ValueError):
        print(f"bad or missing value after {a!r} — usage: jukebox.py "
              f"[--dir D | --library D] [--port NAME] "
              f"[--remote HOST[:PORT]] [--bind HOST[:PORT]] "
              f"[--allow NET[,NET...]] [--sysex] "
              f"[--forward | --list | --track N | --all]", file=sys.stderr)
        return 2

    if mode == "forward":
        run_forwarder(bind[0], bind[1], piano_port=port, allow=allow,
                      sysex=sysex, token=token)
        return 0

    source = library if library else src_dir
    if not os.path.isdir(source):
        print(f"no such directory: {source}", file=sys.stderr)
        return 2

    if mode == "gui":
        launch(src_dir, local_port=port, remote=remote, library=library)
        return 0

    tracks = ([(t, p) for (_g, _s, t, p) in scan_library(library)] if library
              else build_tracks(src_dir))
    if not tracks:
        print(f"no tracks in {source}", file=sys.stderr)
        return 1

    if mode == "list":
        for n, (title, path) in enumerate(tracks, 1):
            print(f"{n:2d}. {title}   ({os.path.basename(path)})")
        return 0

    if mode in ("track", "all"):
        done = threading.Event()
        order = ([(track_n or 1) - 1] if mode == "track"
                 else list(range(len(tracks))))
        state: dict[str, Any] = {"k": 0, "failed": False}

        def start(title: str, path: str, offset: float = 0.0) -> None:
            print(f"> {title}")
            try:
                player.play(path, title, start_s=offset)
            except OSError as e:
                print(f"could not reach the forwarder ({e})", file=sys.stderr)
                state["failed"] = True
                done.set()

        def advance() -> None:
            state["k"] += 1
            if state["k"] < len(order):
                ti, pi = tracks[order[state["k"]]]
                start(ti, pi)
            else:
                done.set()

        def lost():
            print("the forwarder closed the connection (another client "
                  "took the instrument, or it restarted)", file=sys.stderr)
            state["failed"] = True
            done.set()

        try:
            player = Player(port=port, on_finish=advance, remote=remote,
                            on_lost=lost, token=token)
        except (OSError, RuntimeError) as e:
            if remote:
                print(f"could not reach forwarder at "
                      f"{remote[0]}:{remote[1]} ({e}); is "
                      f"'jukebox.py --forward' running there?",
                      file=sys.stderr)
            else:
                print(e, file=sys.stderr)
            return 1
        if not 0 <= order[0] < len(tracks):
            print(f"track out of range (1-{len(tracks)})", file=sys.stderr)
            return 2
        print(f"port: {player.port_name}")
        t0_title, t0_path = tracks[order[0]]
        start(t0_title, t0_path, offset=start_s)
        try:
            while not done.wait(0.2):
                pass
        except KeyboardInterrupt:
            print("\n(interrupted)")
        finally:
            player.close()
        return 1 if state["failed"] else 0

    return 0


if __name__ == "__main__":
    sys.exit(main())
