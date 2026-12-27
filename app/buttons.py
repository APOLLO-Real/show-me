"""Prints the buttons, fields and labels a window describes to screen readers, in screen pixels."""
import json, sys
import pyatspi

pid, out = int(sys.argv[1]), []

def walk(node):
    if len(out) > 1500:
        return
    try:
        e = node.queryComponent().getExtents(pyatspi.DESKTOP_COORDS)
        if e.width > 0 and e.height > 0:
            out.append({"role": node.getRoleName(), "name": node.name or "", "box": [e.x, e.y, e.width, e.height]})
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
