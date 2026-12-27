"""Prints the buttons, fields and labels a window describes to screen readers, in screen pixels."""
import json, sys
import pyatspi

pid, out = int(sys.argv[1]), []

FIELDS = ("spin button", "entry", "text", "slider", "check box", "radio button", "toggle button", "combo box")
PRESS = (*FIELDS, "push button", "menu item")
def value(node, role):
    """What a field reads now, or None."""
    if role in ("check box", "radio button", "toggle button"):
        s = node.getState(); return "on" if s.contains(pyatspi.STATE_CHECKED) or s.contains(pyatspi.STATE_PRESSED) else "off"
    try:
        t = node.queryText().getText(0, 200)
        if t: return t
    except Exception: pass
    try: v = node.queryValue().currentValue; return f"choice {v + 1:g}" if role == "combo box" else f"{v:g}"
    except Exception: return None

def walk(node):
    if len(out) > 1500:
        return
    try:
        e = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
        if e.width > 0 and e.height > 0:
            role = node.getRoleName(); q = {"role": role, "name": node.name or "", "box": [e.x, e.y, e.width, e.height]}
            if role in FIELDS: q["value"] = value(node, role)
            if role in PRESS and not (s := node.getState()).contains(pyatspi.STATE_ENABLED) and not s.contains(pyatspi.STATE_SENSITIVE): q["off"] = True
            out.append(q)
    except Exception:
        pass
    for child in node:
        if child:
            walk(child)

for app in pyatspi.Registry.getDesktop(0):
    try:
        if app and app.get_process_id() == pid:
            walk(app)
    except Exception:
        pass
print(json.dumps(out))
