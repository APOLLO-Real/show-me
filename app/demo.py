"""Human mode: Claude may look and demonstrate, and what a demo changed is taken back.

only_reads() decides which code and tools are looking; Demo notes the project before a demo and
returns it to that. If the person changed something in between, nothing is undone: their work goes first."""
import ast, hashlib, json, re

HARMLESS = re.compile(r"^(list_|get_|inspect_|query_|find_|describe_|read_|evaluate_|command_list$|doc_inspect$|project_inspect$|sequence_inspect$|session_list$|jobs_list$|ui_inspect$|ui_elements$|menu_list$|screenshot$|ui_screenshot$|render_frame$|render_page$|render_slide$|render_preview$|doc_render_preview$|parity$)")
CHANGES = {"new", "remove", "link", "unlink", "clear", "add", "insert", "delete", "move", "extend", "update", "pop", "setattr", "foreach_set", "apply_transform", "keyframe_insert", "keyframe_delete", "driver_add", "driver_remove", "from_pydata", "write", "save", "save_render", "load", "copy", "user_remap", "transform", "animation_data_create", "animation_data_clear", "load_new", "pack", "unpack", "make_local", "shade_smooth", "shade_flat"}

CALLS = {"print", "len", "range", "enumerate", "zip", "sorted", "reversed", "list", "dict", "set", "tuple", "str", "int", "float", "bool", "round", "min", "max", "sum", "abs", "any", "all", "repr", "isinstance", "issubclass", "hasattr", "getattr", "type", "dir", "map", "filter", "next", "iter", "id", "format", "divmod", "pow", "ord", "chr"}

LISTS = re.compile(r"[\w.]+\.(list|get|info|describe|status|query|count)")
SWITCH = re.compile(r"(document|doc|tab|scene|workbook|sequence|comp|page|slide|sheet)s?[._](activate|select|switch|focus|goto)")
SCENE = re.compile(r"\s*(import bpy\s*[\n;]\s*)?bpy\.context\.window\.scene\s*=\s*bpy\.data\.scenes\[(['\"])[^'\"\n]+\2\]\s*")
def other_document(code, tool, args):
    """A demo that goes to another document halfway could not be taken back there."""
    if code: return bool(re.search(r"window\.scene\s*=", code))
    s = json.dumps([tool, args or {}]); return any(m[1] in ("document", "doc", "tab", "scene", "workbook") for m in SWITCH.finditer(s)) or bool(re.search(r"[\"'](document|file)\.(open|new|close)[\"']", s))
def asks_only(tool, args):
    """An ArtCraft call that changes nothing: a reading tool, or a command that only lists."""
    a = args or {}
    if tool == "history": return not a
    if SWITCH.fullmatch(tool) or tool in ("run_command", "execute_command", "command_run") and SWITCH.fullmatch(str(a.get("command") or a.get("id") or "")): return True
    if HARMLESS.match(tool): return True
    return tool in ("run_command", "execute_command", "command_run") and bool(LISTS.fullmatch(str(a.get("command") or a.get("id") or "")))

def only_reads(code):
    """True when Blender code just looks. Errs on the side of no."""
    if SCENE.fullmatch(code): return True  # going to another scene changes neither
    try: tree = ast.parse(code)
    except SyntaxError: return True  # it cannot run either; Blender will say what is wrong
    mine = {t.id for n in ast.walk(tree) if isinstance(n, (ast.Assign, ast.AugAssign, ast.For, ast.comprehension)) for t in ast.walk(n.targets[0] if isinstance(n, ast.Assign) else n.target) if isinstance(t, ast.Name)
            and (not isinstance(n, ast.Assign) or isinstance(n.value, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)))}
    mine -= {t.id for n in ast.walk(tree) if isinstance(n, ast.Assign) and not isinstance(n.value, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)) for t in n.targets if isinstance(t, ast.Name)}
    known = CALLS | {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)} | {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) for a in n.names}
    local = lambda x: isinstance(x, ast.Name) and x.id in mine
    for n in ast.walk(tree):
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            if any(a.name.split(".")[0] not in ("bpy", "math", "json", "re", "mathutils") for a in n.names) and getattr(n, "module", None) not in ("math", "json", "re", "mathutils"): return False
        elif isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete, ast.For)):
            for t in n.targets if hasattr(n, "targets") else [n.target]:
                for x in ast.walk(t):
                    if isinstance(x, ast.Attribute) and isinstance(x.ctx, (ast.Store, ast.Del)): return False
                    if isinstance(x, ast.Subscript) and isinstance(x.ctx, (ast.Store, ast.Del)) and not local(x.value): return False
        elif isinstance(n, ast.Attribute) and (n.attr in ("ops", "app", "msgbus", "utils") or n.attr.startswith("__") or n.attr in CHANGES and not local(n.value)): return False
        elif isinstance(n, ast.Call):
            f = n.func
            if not isinstance(f, (ast.Name, ast.Attribute)) or isinstance(f, ast.Name) and f.id not in known: return False
            if isinstance(f, ast.Name) and f.id == "getattr" and (len(n.args) < 2 or isinstance(n.args[0], ast.Name) and n.args[0].id == "bpy" or isinstance(n.args[1], ast.Constant) and (n.args[1].value in CHANGES or n.args[1].value == "ops")): return False
            if isinstance(f, ast.Attribute) and (f.attr in CHANGES or f.attr in ("append", "sort", "reverse")) and not local(f.value) and not isinstance(f.value, ast.Constant): return False
    return True

# A summary of what a demo could touch in Blender, to tell whether anything changed.
STATE = r'''
import hashlib
def plain(v):
    if isinstance(v, (int, float, str, bool, type(None))): return round(v, 5) if isinstance(v, float) else v
    try: return [plain(x) for x in list(v)[:32]]
    except TypeError: return getattr(v, "name", "")
def props(x, skip=("rna_type", "is_active", "show_expanded", "select", "execution_time", "dimensions", "warning_propagation", "persistent_uid")):
    return [(p.identifier, plain(getattr(x, p.identifier, None))) for p in x.bl_rna.properties if p.identifier not in skip and p.type in {"BOOLEAN", "INT", "FLOAT", "STRING", "ENUM"}]
def tree(t):
    return t and [[(n.name, n.bl_idname, props(n), [plain(getattr(i, "default_value", None)) for i in n.inputs]) for n in t.nodes], [(l.from_node.name, l.from_socket.identifier, l.to_node.name, l.to_socket.identifier) for l in t.links]]
out = []
def shape(d):  # where its points are; counts alone do not show that something was reshaped
    try:
        import numpy as np
        if getattr(d, "is_editmode", False) and hasattr(d, "vertices"):
            import bmesh; b = bmesh.from_edit_mesh(d); return hashlib.sha1(repr([tuple(round(c, 5) for c in v.co) for v in b.verts]).encode()).hexdigest() if len(b.verts) < 60000 else len(b.verts)
        h = hashlib.sha1()
        for pts in [d.vertices] if hasattr(d, "vertices") else [q for s in d.splines for q in (s.points, s.bezier_points)] if hasattr(d, "splines") else []:
            if len(pts): k = 4 if pts.bl_rna.identifier == "SplinePoints" or type(pts[0]).__name__ == "SplinePoint" else 3; a = np.empty(len(pts) * k, np.float32); pts.foreach_get("co", a); h.update(a.tobytes())
        if hasattr(d, "body"): h.update(d.body.encode())
        return h.hexdigest()
    except Exception: return ""
for o in list(bpy.data.objects)[:400]:
    d = o.data; out.append((o.name, plain([c for r in o.matrix_basis for c in r]), o.hide_viewport, o.hide_render, [(m.name, props(m)) for m in o.modifiers], [(c.name, props(c)) for c in o.constraints], [s.name for s in o.material_slots], d and d.name, d and [len(getattr(d, k)) for k in ("vertices", "splines", "polygons") if hasattr(d, k)], d and o.type in {"LIGHT", "CAMERA", "FONT"} and props(d)))
for o in list(bpy.data.objects)[:400]:
    if o.data: out.append((o.name, shape(o.data)))
for m in bpy.data.materials: out.append((m.name, props(m), tree(m.node_tree)))
for g in bpy.data.node_groups: out.append((g.name, tree(g)))
for s in bpy.data.scenes: out.append((s.name, s.world and (s.world.name, tree(s.world.node_tree)), tree(getattr(s, "node_tree", None)), props(s.render), sorted(s.collection.all_objects.keys())))
for a in bpy.data.actions: out.append((a.name, [(f.data_path, f.array_index, len(f.keyframe_points)) for f in getattr(a, "fcurves", [])]))
print(hashlib.sha1(repr(out).encode()).hexdigest())
'''

NOISE = {"revision", "dirty", "modified", "canUndo", "canRedo", "undo", "redo", "history", "selection", "selected", "selectedIds", "activeCell", "scroll", "zoom", "view", "cursor", "caret"}
def content(x):
    """What is in the document, without where they are in it."""
    if isinstance(x, dict): return {k: content(v) for k, v in x.items() if k not in NOISE}
    return [content(v) for v in x] if isinstance(x, list) else x

class Lost(Exception): pass

class Demo:
    """One demonstration in one app. begin() before the first change, note() after each, back() at the end."""
    def __init__(self, app, blender, call, tools, where=lambda: ""): self.where = where; self.app = app; self.blender = blender; self.call = call; self.tools = tools; self.on = False

    # ---- how each app tells its state and undoes
    def state(self):
        if self.app == "blender": return self.blender(STATE).strip().splitlines()[-1]
        if self.app == "effectcraft":
            h = json.loads(self.call("history", {})[0]["text"]); return next(str(q["id"]) for q in h["states"] if q["current"])
        t = self.tools(); name = next((n for n in ("doc_inspect", "inspect_document", "inspect_workbook", "inspect_session", "inspect_drawing") if n in t), None)
        if not name: raise Lost("this app does not tell what is in the document")
        t = self.call(name, {})[0]["text"]
        try:
            d = json.loads(t); own = {k: v for k, v in d.items() if k not in ("paint", "selectionBounds")} if isinstance(d, dict) else d; t = json.dumps(content(own))  # the colour in hand is not part of the drawing
            if self.app == "photocraft": t += json.dumps(d.get("history"))  # pixels are not in the summary, but every change has its line here
        except ValueError: pass
        return t + self.more()

    def more(self):
        """What the summary leaves out: a photo's develop settings."""
        if self.app != "lightcraft": return ""
        try: return self.call("get_develop", {})[0]["text"]
        except Exception: return ""  # no photo open

    def undo(self, word="undo"):
        if self.app == "blender": return self.blender(f"with bpy.context.temp_override(window=bpy.context.window_manager.windows[0]): bpy.ops.ed.{word}()")
        if self.app == "effectcraft": return self.call("history", {"goto": self.first if word == "undo" else self.last})
        if self.app == "cadcraft": return self.call("command_line", {"text": "U" if word == "undo" else "REDO"})
        for tool, key in (("command_run", "id"), ("run_command", "command"), ("execute", "command"), ("execute_command", "command")):
            if word in self.tools(): return self.call(word, {})
            if tool in self.tools(): return self.call(tool, {key: "edit." + word})
        raise Lost("this app has no undo that can be reached")

    def begin(self):
        """Before each change. False when the person did something since the last one: then a demo must not go on, nor be undone over their work."""
        if self.on: return not self.mixed()
        if self.app == "blender": self.blender("bpy.ops.ed.undo_push(message='Claude: before the demo')")
        self.hand = self.paint(); self.first = self.last = self.state(); self.n = 0; self.place = self.where(); self.on = True; return True

    def mixed(self): return self.where() != self.place or self.state() != self.last

    def paint(self):
        """The colours in hand, which undo leaves alone, or None."""
        if self.app != "vectorcraft": return None
        try: d = json.loads(self.call("inspect_document", {"depth": 0})[0]["text"]); return None if d["selection"] else {k: str(d["paint"][k]) for k in ("fill", "stroke")}
        except Exception: return None
    def hand_back(self):
        if self.hand and self.paint() not in (None, self.hand):
            try: self.call("set_paint", {k: "none" if v == "None" else v for k, v in self.hand.items()})
            except Exception: pass  # a gradient, say: then the colour in hand stays the demo's

    def note(self): self.n += 1; self.last = self.state()

    def back(self):
        """Returns what happened, in words; empty when there was nothing to take back."""
        if not self.on: return ""
        self.on = False
        if self.where() != self.place: return "The person went to another document during the demo, so nothing was undone. What the demo added is still in the document it was shown in; tell them what that is, so that they can remove it there."
        if self.state() != self.last: return "The person changed something after the demo, so the demo was left in place. Tell them which parts are the demo's; they can remove those."
        if self.last == self.first: return "The app reports no change from the demo. If the picture shows one, tell them which, and that Ctrl+Z removes it."
        steps = 0
        try:
            for _ in range(self.n if self.app == "blender" else 1 if self.app == "effectcraft" else self.n * 4 + 2):
                self.undo(); steps += 1
                if self.state() == self.first: self.hand_back(); return "The demo was taken back; the project is as it was before it."
        except Exception: pass  # nothing more to undo
        # It cannot be told apart from their own work here (some apps join both into one undo): put everything back.
        for _ in range(steps):
            try: self.undo("redo")
            except Exception: break
        return "The demo could not be taken back without touching the person's own work, so " + ("it was left in place" if self.state() == self.last else "check with look what is there now") + ". Tell them exactly what the demo added, so that they can remove it."
