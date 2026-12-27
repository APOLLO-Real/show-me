"""What show-me needs from the desktop, on Linux with X11: windows, buttons, sound, where programs are."""
import json, os, re, select, shutil, signal, subprocess, sys, threading
from Xlib import X, display, protocol, error

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.environ.get("SHOW_ME_DATA") or os.path.expanduser("~/.local/share/show-me")
RUN = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or DATA, "show-me")
PYTHON = "/usr/bin/python3"
OVERLAY = [PYTHON, os.path.join(HERE, "overlay.py")]
venv = os.path.join(HERE, "venv/bin/python")
VOICE = [venv if os.path.exists(venv) else PYTHON, "-W", "ignore", os.path.join(HERE, "voice.py")]
APART = {"start_new_session": True}
QUIET = {}
BLENDER_CONFIG = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "blender")
TEST = bool(os.environ.get("SHOW_ME_TEST"))

class Screen:
    def __init__(self):
        self.d = display.Display(); self.root = self.d.screen().root; self.lock = threading.RLock()

    def prop(self, w, name):
        try: p = w.get_full_property(self.d.intern_atom(name), X.AnyPropertyType)
        except error.XError: return None
        return p.value if p else None

    def find(self, app):
        """The app's biggest window: (id, pid, [x, y, w, h] on screen, title)."""
        with self.lock:
            best = None
            for xid in self.prop(self.root, "_NET_CLIENT_LIST") or []:
                w = self.d.create_resource_object("window", xid)
                try:
                    cls = " ".join(w.get_wm_class() or ()).lower(); g = w.get_geometry(); t = w.translate_coords(self.root, 0, 0)
                except error.XError: continue
                pid = (self.prop(w, "_NET_WM_PID") or [0])[0]
                try: exe = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
                except OSError: exe = ""
                if exe != app and not re.search(rf"\b{app}\b", cls): continue
                title = self.prop(w, "_NET_WM_NAME") or b""
                got = (xid, pid, [-t.x, -t.y, g.width, g.height], title.decode("utf8", "replace") if isinstance(title, bytes) else str(title))
                if not best or g.width * g.height > best[2][2] * best[2][3]: best = got
            return best

    def of_pid(self, pid):
        """Where a program's visible window is, or None."""
        with self.lock:
            for xid in self.prop(self.root, "_NET_CLIENT_LIST") or []:
                w = self.d.create_resource_object("window", xid)
                try:
                    if (self.prop(w, "_NET_WM_PID") or [0])[0] == pid and w.get_attributes().map_state == X.IsViewable:
                        g = w.get_geometry(); t = w.translate_coords(self.root, 0, 0); return [-t.x, -t.y, g.width, g.height]
                except error.XError: pass

    def need(self, app):
        w = self.find(app)
        if not w: raise Oops(f"{app} has no open window. Use open_app first.")
        return w

    def front(self, xid):
        if TEST: return
        with self.lock:
            w = self.d.create_resource_object("window", xid)
            ev = protocol.event.ClientMessage(window=w, client_type=self.d.intern_atom("_NET_ACTIVE_WINDOW"), data=(32, [2, X.CurrentTime, 0, 0, 0]))
            self.root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask); self.d.flush()

    def active_pid(self):
        with self.lock:
            v = self.prop(self.root, "_NET_ACTIVE_WINDOW")
            if not v or not v[0]: return None
            return (self.prop(self.d.create_resource_object("window", v[0]), "_NET_WM_PID") or [None])[0]

    def pointer(self):
        with self.lock:
            q = self.root.query_pointer(); return q.root_x, q.root_y, bool(q.mask & X.Button1Mask)

    def ended(self, app, pid): return not self.find(app)

    def over(self, x, y, skip=None):
        """Whose window is there: the process, or None when that cannot be told. skip: our own drawing, which lets clicks through."""
        with self.lock:
            for xid in reversed(self.prop(self.root, "_NET_CLIENT_LIST_STACKING") or []):
                w = self.d.create_resource_object("window", xid)
                try:
                    pid = (self.prop(w, "_NET_WM_PID") or [None])[0]
                    if pid == skip or w.get_attributes().map_state != X.IsViewable: continue
                    g = w.get_geometry(); t = w.translate_coords(self.root, 0, 0)
                except error.XError: continue
                if -t.x <= x < -t.x + g.width and -t.y <= y < -t.y + g.height: return pid

    # moving the app aside to make room for the chat
    def state(self, xid):
        """(maximised, [x, y, w, h] with the frame, room on that screen)"""
        with self.lock:
            w = self.d.create_resource_object("window", xid); g = w.get_geometry(); t = w.translate_coords(self.root, 0, 0)
            l, r, top, b = (self.prop(w, "_NET_FRAME_EXTENTS") or [0, 0, 0, 0])[:4]; have = self.prop(w, "_NET_WM_STATE") or []
            big = any(self.d.intern_atom(f"_NET_WM_STATE_MAXIMIZED_{k}") in have for k in ("VERT", "HORZ"))
            self.edge = (l + r, top + b); return big, [-t.x - l, -t.y - top, g.width + l + r, g.height + top + b]

    def tell(self, xid, kind, *data):
        w = self.d.create_resource_object("window", xid); ev = protocol.event.ClientMessage(window=w, client_type=self.d.intern_atom(kind), data=(32, [int(n) & 0xFFFFFFFF for n in (*data, 0, 0, 0, 0, 0)][:5]))
        self.root.send_event(ev, event_mask=X.SubstructureRedirectMask | X.SubstructureNotifyMask)

    def place(self, xid, x, y, w, h):
        with self.lock: self.state(xid); self.tell(xid, "_NET_MOVERESIZE_WINDOW", 0x2F00, x, y, w - self.edge[0], h - self.edge[1]); self.d.flush()

    def maximise(self, xid, on):
        with self.lock: self.tell(xid, "_NET_WM_STATE", int(on), *(self.d.intern_atom(f"_NET_WM_STATE_MAXIMIZED_{k}") for k in ("VERT", "HORZ")), 2); self.d.flush()

    def full(self, xid, off=False):
        """Whether it fills the whole screen, with nothing beside it. off: end that."""
        with self.lock:
            on = self.d.intern_atom("_NET_WM_STATE_FULLSCREEN") in (self.prop(self.d.create_resource_object("window", xid), "_NET_WM_STATE") or [])
            if on and off: self.tell(xid, "_NET_WM_STATE", 0, self.d.intern_atom("_NET_WM_STATE_FULLSCREEN"), 0, 2); self.d.flush()
            return on

    def there(self, names):
        """The apps that have a window, found in one go: {app: pid}."""
        out = {}
        with self.lock:
            for xid in self.prop(self.root, "_NET_CLIENT_LIST") or []:
                w = self.d.create_resource_object("window", xid)
                try: cls = " ".join(w.get_wm_class() or ()).lower()
                except error.XError: continue
                pid = (self.prop(w, "_NET_WM_PID") or [0])[0]
                try: exe = os.path.basename(os.readlink(f"/proc/{pid}/exe"))
                except OSError: exe = ""
                out.update({a: pid for a in names if a == exe or re.search(rf"\b{a}\b", cls)})
        return out

    def order(self):
        """Window ids, topmost last."""
        with self.lock: return list(self.prop(self.root, "_NET_CLIENT_LIST_STACKING") or [])

class Watch(threading.Thread):
    """Tells at once when one of the watched windows moves, changes size or goes, so that what stands beside it can keep up. Costs nothing while nothing happens."""
    def __init__(self, tell):
        super().__init__(daemon=True); self.tell = tell; self.new = []; self.r, self.w = os.pipe(); self.start()
    def add(self, xid): self.new.append(xid); os.write(self.w, b".")
    def run(self):
        d = display.Display(); d.set_error_handler(lambda *_: None)
        while True:
            select.select([d.fileno(), self.r], [], []) if not d.pending_events() else None
            if select.select([self.r], [], [], 0)[0]:
                os.read(self.r, 99)
                while self.new: d.create_resource_object("window", self.new.pop()).change_attributes(event_mask=X.StructureNotifyMask | X.PropertyChangeMask)
                d.flush()
            moved = False
            while d.pending_events(): e = d.next_event(); moved |= e.type in (X.ConfigureNotify, X.DestroyNotify, X.UnmapNotify, X.MapNotify) or e.type == X.PropertyNotify and e.atom == d.intern_atom("_NET_WM_STATE")
            if moved: self.tell()

def buttons(xid, pid, box):
    """Named controls, their boxes counted from the window's corner."""
    try: r = json.loads(subprocess.run([PYTHON, os.path.join(HERE, "buttons.py"), str(pid)], capture_output=True, text=True, timeout=12).stdout or "[]")
    except (subprocess.TimeoutExpired, ValueError): return []
    frame = next((b["box"] for b in r if b["role"] in ("frame", "window")), box)
    for b in r: b["box"] = [b["box"][0] - frame[0], b["box"][1] - frame[1], *b["box"][2:]]
    return [b for b in r if b["role"] not in ("frame", "window")]

class Sound:
    def __init__(self, file):
        for cmd in (["paplay"], ["pw-play"], ["aplay", "-q"]):
            if shutil.which(cmd[0]): self.p = subprocess.Popen([*cmd, file], stderr=subprocess.DEVNULL); return
        self.p = None
    def stop(self):
        if self.p and self.p.poll() is None: self.p.terminate()

def program(app):
    """Full path of an app, or None."""
    own = os.path.expanduser(f"~/.local/bin/{app}")
    return own if os.path.exists(own) else shutil.which(app)

def documents():
    """The person's Documents folder, whatever it is called in their language."""
    try:
        with open(os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "user-dirs.dirs"), encoding="utf8") as f:
            d = next(l.split("=", 1)[1].strip().strip('"') for l in f if l.startswith("XDG_DOCUMENTS_DIR=")).replace("$HOME", os.path.expanduser("~"))
        if os.path.isdir(d): return d
    except (OSError, StopIteration): pass
    d = os.path.expanduser("~/Documents"); return d if os.path.isdir(d) else os.path.expanduser("~")

def end(p):
    try: os.killpg(p.pid, signal.SIGTERM)
    except OSError: pass

def terminal(cmd):
    """Run something the person has to answer, in a window of its own."""
    for t in (["gnome-terminal", "--"], ["konsole", "-e"], ["xfce4-terminal", "-x"], ["x-terminal-emulator", "-e"], ["xterm", "-e"]):
        if shutil.which(t[0]): subprocess.Popen([*t, *cmd], start_new_session=True); return True
    return False
