bl_info = {"name": "Show Me", "author": "show-me", "version": (1, 0, 0), "blender": (4, 2, 0), "location": "Sidebar (N) > Show Me", "category": "Interface",
           "description": "Ask how to do something and be shown in your own scene"}
import contextlib, hmac, io, json, os, queue, secrets, socket, subprocess, sys, threading, time
import blf, bpy

WHERE = json.loads("""@WHERE@""")  # filled in when this file is put into Blender: how to start the chat, and its private folder
DOOR, BRIDGE = os.path.join(WHERE["run"], "chat.json"), os.path.join(WHERE["run"], "blender.json")
TAB = "Show Me"
S = {"rev": 0, "next": False, "log": [], "partial": "", "on": [], "status": "", "busy": False, "signin": False, "voice": True, "mode": "human", "agent": "claude", "files": [], "hello": "What do you want to do? Say it in your own words."}
NAME = {"claude": "Claude", "codex": "Codex", "openclaw": "OpenClaw"}
raised, tries = None, 0

def send(op, **k):
    """One request to the chat process; None when it is not running."""
    try:
        with open(DOOR) as f: d = json.load(f)
        with socket.create_connection(("127.0.0.1", d["port"]), 0.4) as c:
            c.settimeout(0.6); c.sendall((json.dumps({"token": d["token"], "op": op, "rev": S["rev"], **k}) + "\n").encode()); r = json.loads(c.makefile(encoding="utf8").readline() or "{}")
    except (OSError, ValueError, KeyError): return None
    if r and len(r) > 2: S.update(r); redraw()
    return r or None

# Claude's way into this Blender: only from this computer, and only with the key in BRIDGE.
jobs = queue.Queue(); bridge = None

# Which tools the person uses by themselves, so Claude stops explaining those. Names only.
sys.path.append(WHERE["code"]); import learn; sys.path.remove(WHERE["code"])
known = learn.Memory(WHERE["data"]); newest = None
def notice():
    global newest
    ops = list(bpy.context.window_manager.operators); ids = [o.as_pointer() for o in ops]
    if newest is not None:
        for o in ops[ids.index(newest) + 1 if newest in ids else 0:]:
            if o.bl_idname.startswith(("VIEW", "SCREEN_", "WM_", "SHOW_ME", "OUTLINER_OT_item")) or "_OT_select" in o.bl_idname: continue
            name = o.name; p = o.properties.bl_rna.properties.get("type")
            if p:
                kind = getattr(o.properties, "type", "")
                try: name += ": " + (p.enum_items[kind].name if p.type == "ENUM" else getattr(bpy.types, kind).bl_rna.name)
                except (KeyError, AttributeError, TypeError): pass
            known.add("blender", "helped" if S["busy"] else "did", name)
    newest = ids[-1] if ids else 0

def watch():
    try: notice()
    except (OSError, AttributeError, RuntimeError): pass
    return 2.0
def listen():
    global bridge
    bridge = socket.socket(); bridge.bind(("127.0.0.1", 0)); bridge.listen(4); key = secrets.token_hex(24)
    try:
        with open(os.open(BRIDGE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f: json.dump({"port": bridge.getsockname()[1], "token": key}, f)
    except OSError: bridge.close(); return
    def one(c):
        with c:
            try:
                c.settimeout(5); m = json.loads(c.makefile(encoding="utf8").readline(4000000))
                if not hmac.compare_digest(str(m.get("token", "")).encode(), key.encode()): return
                done = queue.Queue(); jobs.put((m["params"]["code"], done)); c.settimeout(None); c.sendall(json.dumps(done.get(timeout=60)).encode())
            except (OSError, ValueError, KeyError, queue.Empty): pass
    def door(s):
        while True:
            try: c, _ = s.accept()
            except OSError: return
            threading.Thread(target=one, args=(c,), daemon=True).start()
    threading.Thread(target=door, args=(bridge,), daemon=True).start()

def work():
    while not jobs.empty():
        code, done = jobs.get(); out = io.StringIO()
        try:
            with contextlib.redirect_stdout(out): exec(compile(code, "<claude>", "exec"), {"bpy": bpy})
            done.put({"status": "success", "result": {"result": out.getvalue()}})
        except Exception as e: done.put({"status": "error", "message": f"{type(e).__name__}: {e}"})
    return 0.05 if S["busy"] else 0.2

def redraw():
    for w in bpy.context.window_manager.windows:
        for a in w.screen.areas:
            for r in a.regions:
                if r.type == "UI": r.tag_redraw()

def open_tab():
    w = bpy.context.window_manager.windows[0]; able = [a for a in w.screen.areas if a.type in SPACES]
    if not able: return
    a = max(able, key=lambda a: a.width * a.height); a.spaces.active.show_region_ui = True
    def pick():
        r = next(r for r in a.regions if r.type == "UI")
        try: r.active_panel_category = TAB
        except (TypeError, AttributeError): pass
        r.tag_redraw()
    bpy.app.timers.register(pick, first_interval=0.15)

def poll():
    global raised
    r = send("state")
    if r is None: return 2.0
    if raised is not None and r.get("raise", raised) > raised or raised is None and r.get("raise"): open_tab()
    raised = r.get("raise", 0); return 0.25 if S["busy"] else 0.7

def tell(op, **k):
    """Reach the chat; start it first if it is not running."""
    if send(op, **k) is not None: return
    subprocess.Popen([*WHERE["chat"], "--serve"], **({"creationflags": 0x08000200} if os.name == "nt" else {"start_new_session": True}), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    S["status"] = "Starting…"; end = time.time() + 8
    def again(): return None if send(op, **k) is not None or time.time() > end else 0.3
    bpy.app.timers.register(again, first_interval=0.5)

def ask(wm, _):
    text = wm.show_me_question.strip()
    if text: wm["show_me_question"] = ""; tell("ask", text=text)

TIPS = {"browse": "Pictures, videos or other files to go with your question", "paste": "Attach the picture or file you copied", "detach": "Remove this file", "ask": "Go on: ask about the attached files, or have the next step shown"}
class SHOWME_OT_do(bpy.types.Operator):
    bl_idname = "show_me.do"; bl_label = "Show Me"; bl_options = {"INTERNAL"}
    op: bpy.props.StringProperty(); mode: bpy.props.StringProperty(); agent: bpy.props.StringProperty(); i: bpy.props.IntProperty(); entry: bpy.props.IntProperty()
    @classmethod
    def description(cls, context, p): return TIPS[p.op] if p.op in TIPS else "Drag a box around anything in Blender to be told what it is, what it does and how to make it" if p.op == "point" else f"{NAME[p.agent]} answers, from your own {NAME[p.agent]}" if p.agent else {"human": "You are shown how. You make it and tune it", "slop": "It is made for you"}.get(p.mode, "Show Me")
    def execute(self, context):
        if self.op in ("point", "browse", "paste"): tell(self.op); return {"FINISHED"}
        send(self.op, **({"i": self.i, "entry": self.entry} if self.op == "tick" else {"i": self.i} if self.op == "detach" else {"mode": self.mode} if self.op == "mode" else {"agent": self.agent} if self.op == "agent" else {})); return {"FINISHED"}

def wrap(text, wide, size):
    blf.size(0, size)
    for para in text.replace("**", "").replace("`", "").split("\n"):
        line = ""
        for word in para.split():
            if line and blf.dimensions(0, line + " " + word)[0] > wide: yield line; line = word
            else: line = (line + " " + word).strip()
        yield line

class Tab:
    bl_label = "Show Me"; bl_category = TAB; bl_region_type = "UI"
    def draw(self, context):
        k = context.preferences.system.ui_scale; size = 11.5 * k; wide = context.region.width - 62 * k; col = self.layout.column(); wm = context.window_manager
        def text(where, s, room=0):
            c = where.column(align=True); c.scale_y = 0.75
            for l in wrap(s, wide - room, size): c.label(text=l)
        row = col.row(align=True); row.operator("show_me.do", text="New").op = "new"; row.operator("show_me.do", text="Voice on" if S["voice"] else "Voice off").op = "voice"
        row = col.row(align=True)
        for m, name in (("human", "Human mode"), ("slop", "Slop mode")): o = row.operator("show_me.do", text=name, depress=S["mode"] == m); o.op = "mode"; o.mode = m
        row = col.row(align=True)
        for a, name in NAME.items(): o = row.operator("show_me.do", text=name, depress=S["agent"] == a); o.op = "agent"; o.agent = a
        col.separator()
        log = S["log"][-8:]; first = len(S["log"]) - len(log); last = max((n for n, (kind, _) in enumerate(S["log"]) if kind == "plan"), default=-1)
        if not log: text(col, S["hello"])
        for n, (kind, what) in enumerate(log, first):
            if kind == "me": text(col.box(), what, 10 * k)
            elif kind == "claude": text(col, what)
            else:
                b = col.box(); text(b, what.get("title", ""), 10 * k); c = b.column(align=True)
                for i, s in enumerate(what.get("items", []), 1):
                    lines = list(wrap(s, wide - 40 * k, size)); on = n == last and i in S["on"]; done = i in what.get("ticks", [])
                    r = c.row(align=True); r.alignment = "LEFT"; o = r.operator("show_me.do", text=lines[0], icon="PLAY" if on else "CHECKBOX_HLT" if done else "CHECKBOX_DEHLT", emboss=on, depress=on); o.op = "tick"; o.i = i; o.entry = n
                    for l in lines[1:]: c.label(text="       " + l)
            col.separator()
        if S["partial"].strip(): text(col, S["partial"])
        if S["status"]: text(col, S["status"]); col.separator()
        if S["signin"]: col.operator("show_me.do", text=S["signin"]).op = "signin"
        if S["busy"]:
            col.operator("show_me.do", text="Stop", icon="X").op = "stop"
            r = col.row(); r.scale_y = 1.3; r.prop(wm, "show_me_question", text="", placeholder="Not what you see? Say so here")
        else:
            col.operator("show_me.do", text="Highlight a part…", icon="SELECT_SET").op = "point"
            row = col.row(align=True); row.operator("show_me.do", text="Attach…", icon="FILE_IMAGE").op = "browse"; row.operator("show_me.do", text="Paste", icon="PASTEDOWN").op = "paste"
            for i, name in enumerate(S["files"]):
                r = col.box().row(); r.label(text=name, icon="FILE"); o = r.operator("show_me.do", text="", icon="X", emboss=False); o.op = "detach"; o.i = i
            if S["files"]: col.operator("show_me.do", text="Ask about this").op = "ask"
            elif S["next"]: r = col.row(); r.scale_y = 1.3; r.operator("show_me.do", text="Next", icon="PLAY").op = "ask"
            r = col.row(); r.scale_y = 1.3; r.prop(wm, "show_me_question", text="", placeholder="Make me… Press Enter" if S["mode"] == "slop" else "How do I…? Press Enter to ask")

SPACES = ("VIEW_3D", "NODE_EDITOR", "IMAGE_EDITOR", "SEQUENCE_EDITOR", "CLIP_EDITOR", "GRAPH_EDITOR")
PANELS = [type(f"SHOWME_PT_{s.lower()}", (Tab, bpy.types.Panel), {"bl_idname": f"SHOWME_PT_{s.lower()}", "bl_space_type": s}) for s in SPACES]

def register():
    bpy.types.WindowManager.show_me_question = bpy.props.StringProperty(name="Question", update=ask, options={"SKIP_SAVE"})
    for c in (SHOWME_OT_do, *PANELS): bpy.utils.register_class(c)
    if bpy.app.background: return
    bpy.app.timers.register(poll, first_interval=1, persistent=True); bpy.app.timers.register(work, first_interval=1, persistent=True); bpy.app.timers.register(watch, first_interval=1, persistent=True); listen()

def unregister():
    for t in (poll, work, watch):
        if bpy.app.timers.is_registered(t): bpy.app.timers.unregister(t)
    if bridge: bridge.close()
    for c in (*reversed(PANELS), SHOWME_OT_do): bpy.utils.unregister_class(c)
    del bpy.types.WindowManager.show_me_question
