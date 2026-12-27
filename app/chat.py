#!/usr/bin/python3
"""Ask how to do something, from inside the app you are in. Claude, Codex or OpenClaw answers (agents.py).

One process keeps the conversations (talk.py) and feeds the panels: a sidebar tab in Blender
(blender_addon.py), a docked panel in EffectCraft (Claude.jsx, filled in over the app's own control
connection), and for the other apps a strip that stands beside the window, never on top of it.
Beside the ArtCraft launcher, or when no app is open, the chat helps to choose an app.
Started by the shortcut; --start opens the launcher with it, --serve starts it without showing anything, --setup prepares Blender.
"""
import hmac, json, os, secrets, socket, subprocess, sys, textwrap, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import handover, server
from server import desk
from handover import START
from talk import NAMES, RUN, Talk
if os.name == "nt": import winview as ui
else: import linview as ui

IDLE, WIDE = 600, 340
DOOR = os.path.join(RUN, "chat.json")

# ---------------------------------------------------------------- beside the other apps
class Dock:
    """Stands the chat next to the app's window. The app is made narrower if there is no room, and put back after."""
    def __init__(self, main):
        self.main = main; self.view = ui.View(self.away); self.talk = self.drawn = self.was = self.xid = self.at = None; self.on = False
        ui.every(120, self.draw_new); ui.every(300, self.follow)

    def draw_new(self):
        t = self.talk
        if self.on and t and (t, t.rev) != self.drawn: self.view.draw(t); self.drawn = (t, t.rev)

    def beside(self, app):
        self.away(); self.talk = self.main.talk(app); s = server.screen; w = s.find(app); self.xid = w and w[0]; ax, ay, aw, ah = ui.area(self.xid)
        if w:
            big, (x, y, ww, h) = s.state(self.xid)
            if big or x + ww > ax + aw - WIDE:
                nw = min(ww, aw - WIDE); nx = max(ax, min(x, ax + aw - WIDE - nw)); ny = max(ay, y); self.was = (self.xid, big, [x, y, ww, h])
                if big: s.maximise(self.xid, False)
                s.place(self.xid, nx, ny, nw, min(h, ay + ah - ny))
        self.at = self.drawn = None; self.on = True; self.draw_new(); self.follow(); self.view.open(self.xid); self.at = None; self.follow()

    def follow(self):
        if not self.on: return
        w = server.screen.find(self.talk.app); ax, ay, aw, ah = ui.area(self.xid if w else None)
        if self.xid and (not w or w[0] != self.xid): self.was = None; return self.away()  # the app was closed
        if w: x, y, ww, h = server.screen.state(self.xid)[1]; y0 = max(ay, y); at = [min(x + ww, ax + aw - WIDE), y0, WIDE, max(320, min(y + h, ay + ah) - y0)]
        else: at = [ax + aw - WIDE, ay, WIDE, ah]
        if at != self.at: self.at = at; self.view.put(*at)

    def away(self):
        if not self.on: return
        self.on = False; self.view.close(); was, self.was = self.was, None
        if was: server.screen.place(was[0], *was[2]); was[1] and server.screen.maximise(was[0], True)

# ---------------------------------------------------------------- inside EffectCraft
class EffectPanel(threading.Thread):
    """Fills the docked panel and picks up what was asked, through the app's control connection."""
    FILE = "Claude.jsx"
    def __init__(self, main): super().__init__(daemon=True); self.main = main; self.want = threading.Event(); self.sent = None; self.seen = 0; self.watched = 0; self.fresh = None; self.start()

    def call(self, tool, **a): return json.loads(server.craft_call("effectcraft", tool, a)[0]["text"] or "null")
    def find(self): return next((w["window"] for w in self.call("script_ui", action="list") if w.get("script") == self.FILE), None)

    def open(self):
        """True when the panel can be used here."""
        if not server.listening(server.CRAFT["effectcraft"][0]): return False
        self.want.set(); return True

    def run(self):
        while True:
            self.want.wait()
            try:
                old = self.find()
                if old and self.fresh != server.screen.find("effectcraft")[1]: self.call("script_ui", action="close", window=old); old = None  # the app reopened its own, maybe older, copy
                if not old:
                    self.call("execute_command", command="file.installScriptUIPanel", params={"path": os.path.join(HERE, self.FILE)})
                    self.call("execute_command", command="window.scriptPanel", params={"name": self.FILE}); self.seen = 0; time.sleep(0.4); self.fresh = server.screen.find("effectcraft")[1]
                self.sent = None; miss = 0
                while miss < 3:
                    w = self.find()
                    if not w: miss += 1; time.sleep(0.4); continue
                    miss = 0; self.turn(w)
                    if time.time() - self.watched > 40 and not self.main.talk("effectcraft").busy: self.watched = time.time(); server.catch_up("effectcraft")
                    time.sleep(0.25 if self.main.talk("effectcraft").busy else 0.5)
            except (server.Oops, ValueError, KeyError, OSError, TypeError): pass
            self.want.clear()

    def turn(self, w):
        kids = {c["name"]: c for c in self.call("script_ui", action="get", window=w)["root"]["children"]}; got = kids["out"]["text"]; t = self.main.talk("effectcraft")
        sent = json.loads(got) if got else []; sent = sent if isinstance(sent, list) else [sent]; new = [m for m in sent if m["n"] > self.seen]
        for m in new: self.seen = m.pop("n"); ui.later(t.do, **m)
        if sent: self.sent = None  # tell the panel how far it was read
        wide = int(kids["page"]["bounds"][2] or 224)
        if (w, t.rev, wide) != self.sent:
            self.sent = (w, t.rev, wide); s = t.state(); lines = []; fit = max(20, int(wide / 6.6)); last = max((n for n, (k, _) in enumerate(t.log) if k == "plan"), default=-1); plan = None
            def put(x, mark="", then=""):
                for part in x.replace("**", "").replace("`", "").split("\n"): lines.extend(textwrap.wrap(part, fit, initial_indent=mark, subsequent_indent=then or " " * len(mark)) or [""])
            since = max((n for n, (k, _) in enumerate(s["log"]) if k == "me"), default=0)  # the panel is small: the latest question and its answer
            for n, (k, x) in enumerate(s["log"][since:], since):
                if k == "plan":
                    if n == last: plan = x
                    continue
                if lines: lines.append("")
                put(x, "You:  " if k == "me" else "", "      " if k == "me" else "")
            if s["partial"].strip(): lines.append(""); put(s["partial"])
            if not lines: put(s["hello"])
            if s["status"]: lines += ["", ""]; lines.pop(); put(s["status"])
            items = [{"t": ("▸ " if i in s["on"] else "") + x, "v": i in plan.get("ticks", [])} for i, x in enumerate(plan["items"], 1)] if plan else []
            self.call("script_ui", action="set", window=w, widget="in", value=json.dumps({"text": "\n".join(lines[-26:]), "title": plan["title"] if plan else "", "items": items, "busy": s["busy"], "next": s["next"], "voice": s["voice"], "mode": s["mode"], "agent": s["agent"], "files": s["files"], "signin": s["signin"], "ack": self.seen, "took": s["took"]}, ensure_ascii=False))

# ---------------------------------------------------------------- Blender and the shortcut ask here
class Door(threading.Thread):
    """One JSON request, one JSON answer, on this computer only and only for those who can read DOOR."""
    def __init__(self, main):
        super().__init__(daemon=True); self.main = main; self.raise_tab = 0; self.seen = 0; self.key = secrets.token_hex(24)
        self.s = socket.socket(); self.s.bind(("127.0.0.1", 0)); self.s.listen(8)
        with open(os.open(DOOR, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: json.dump({"port": self.s.getsockname()[1], "token": self.key}, f)
        self.start()

    def run(self):
        while True:
            c, _ = self.s.accept(); threading.Thread(target=self.serve, args=(c,), daemon=True).start()

    def serve(self, c):
        with c:
            try:
                c.settimeout(3); m = json.loads(c.makefile(encoding="utf8").readline(200000))
                if not hmac.compare_digest(str(m.pop("token", "")).encode(), self.key.encode()): return
                op = m.pop("op"); done = threading.Event(); out = {}
                def work():
                    try:
                        if op == "quit": ui.later(ui.quit)
                        elif op == "shortcut": self.main.shortcut(m.get("app"))
                        elif op == "start": self.main.start()
                        elif op != "serve":
                            self.seen = time.time(); t = self.main.talk("blender"); rev = m.pop("rev", None)
                            if op != "state": t.do(op, **m)
                            out.update(t.state() if rev != t.rev else {"rev": t.rev}); out["raise"] = self.raise_tab
                    finally: done.set()
                ui.later(work); done.wait(2.5); c.sendall((json.dumps(out) + "\n").encode())
            except (OSError, ValueError, KeyError): pass

def knock(op, **k):
    """Tell the process that is already running; False when there is none."""
    try:
        with open(DOOR) as f: d = json.load(f)
        with socket.create_connection(("127.0.0.1", d["port"]), 1) as c:
            c.settimeout(4); c.sendall((json.dumps({"token": d["token"], "op": op, **k}) + "\n").encode()); return bool(c.makefile().readline())
    except (OSError, ValueError, KeyError): return False

class Main:
    def __init__(self): self.talks = {}; self.left = time.time(); self.dock = Dock(self); self.panel = EffectPanel(self); self.door = Door(self); self.met = None; self.tried = None; self.since = 0; ui.every(30000, self.tidy); ui.every(400, self.meet)
    def talk(self, app):
        if app not in self.talks: self.talks[app] = Talk(app, ui)
        return self.talks[app]

    def shortcut(self, app=None):
        self.left = time.time()
        if self.dock.on and self.dock.view.in_front(): return self.dock.away()
        app = app or front()
        if app == "blender":  # its tab checks in every second or two; without the tab the chat stands beside the window
            self.door.raise_tab += 1; asked = time.time(); tried = []
            if asked - self.door.seen < 4: return
            def there():
                tried.append(1)
                if self.door.seen > asked: return False
                if len(tried) > 8: self.dock.beside("blender"); return False
            return ui.every(400, there)
        if app == "effectcraft" and self.panel.open(): return
        self.dock.beside(app or START)

    def start(self):
        """The launcher with the chat beside it. Without a launcher the chat stands alone."""
        self.left = time.time(); path = None if server.screen.find(START) else desk.program(START); end = time.time() + 20
        if path: subprocess.Popen([path], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **desk.APART)
        def there():
            w = server.screen.find(START)
            if path and not w and time.time() < end: return
            if w: server.screen.front(w[0])
            self.dock.beside(START); return False
        ui.every(300, there)

    def meet(self):
        """One chat sent the person to another app: wait until its window is in front, then let the chat there carry on."""
        n = handover.read(RUN)
        if not n or n["from"] not in NAMES or n["app"] not in NAMES:
            if self.met: self.talk(self.met[0]).note(""); self.met = None  # called off, or they never went
            return
        a, b = n["from"], n["app"]; t, u = self.talk(a), self.talk(b); w = server.screen.find(b); self.left = time.time()
        if t.busy: return
        if self.met != (a, n["t"]) and not self.tried:
            self.met = (a, n["t"]); self.since = 0
            t.keep("claude", f"I'll meet you in **{NAMES[b]}** once you've got the window in focus." if w else f"Open **{NAMES[b]}**, or say \"open it\" and I will. I'll meet you there once its window is in focus.")
            t.note(f"Waiting for you in {NAMES[b]}.")
        if not w or server.screen.active_pid() != w[1]: self.since = 0; return
        self.since = self.since or time.time()  # a window can be there before the app answers
        ready = server.bridge() if b == "blender" else server.listening(server.CRAFT[b][0]) if server.CRAFT[b][0] else True
        if u.busy or time.time() - self.since < (0.8 if ready else 6): return
        if self.tried == (n["t"], u.kind.key): return  # it did not work with this agent; another one, or a sign-in, starts it again
        self.met = None; t.note("")
        if not (self.dock.on and self.dock.talk is u): self.shortcut(b)
        u.ask(handover.told(n), came=True)
        if u.busy: handover.clear(RUN); self.tried = None; u.note(f"Picking up from {NAMES[a]}…")
        else: self.tried = (n["t"], u.kind.key); u.note(f"{u.status}\nThen I'll carry on from {NAMES[a]}." if u.status else f"I could not carry on from {NAMES[a]} yet.")

    def tidy(self):
        """Leave memory when nobody is using it; conversations are kept."""
        server.known.tidy()
        for t in self.talks.values():
            if t.agent and not t.busy and time.time() - t.used > IDLE: t.close()
        if self.dock.on or any(t.agent or t.busy for t in self.talks.values()) or self.panel.want.is_set() or time.time() - self.door.seen < 5: self.left = time.time()
        elif time.time() - self.left > IDLE: ui.quit()

    def end(self):
        self.dock.away()
        for t in self.talks.values(): t.close()
        try: os.remove(DOOR)
        except OSError: pass

def front():
    """The app in front, or else the topmost one that is open. The launcher only when it is in front itself, or nothing else is open."""
    s = server.screen; pid = s.active_pid(); found = []; order = s.order(); w = s.find(START)
    if w and w[1] == pid: return START
    for a in server.APPS:
        w = s.find(a)
        if w and w[1] == pid: return a
        if w: found.append((order.index(w[0]) if w[0] in order else -1, a))
    return max(found)[1] if found else None

def main():
    import setup_apps
    if "--remove" in sys.argv: knock("quit"); return setup_apps.remove()
    if "--welcome" in sys.argv: knock("quit")  # after an update: the old version may still be running
    setup_apps.prepare(); first = setup_apps.shortcut()
    if "--setup" in sys.argv: return
    if "--welcome" in sys.argv or first: return ui.message("Show Me is ready", setup_apps.WELCOME)
    op = "serve" if "--serve" in sys.argv else "start" if "--start" in sys.argv else "shortcut"
    app = front() if op == "shortcut" else None  # asked before anything of ours can take the front
    if os.name == "nt": desk.let_others_raise()
    if knock(op, app=app): return
    m = Main()
    if op == "shortcut": ui.later(m.shortcut, app)
    if op == "start": ui.later(m.start)
    try: ui.run()
    finally: m.end()

if __name__ == "__main__": main()
