"""Says where the menus and pick lists are that a window has open now, as soon as that changes.

One line of JSON each time: a list of [x, y, w, h] on screen. The apps built with ArtCraft's kit hang an open
menu directly under their window, so looking there takes a few milliseconds. Arguments: process id."""
import json, os, sys, time
import pyatspi
from place import columns

OPEN = ("menu", "list box", "popup menu"); pid = int(sys.argv[1]); parent = os.getppid()

def app():
    for a in pyatspi.Registry.getDesktop(0):
        try:
            if a and a.get_process_id() == pid: return a
        except Exception: pass

def extents(n):
    try: e = n.queryComponent().getExtents(pyatspi.DESKTOP_COORDS); return [e.x, e.y, e.x + e.width, e.y + e.height] if e.width > 0 and e.height > 0 else None
    except Exception: return None

def whole(n, left=400):
    """The menu and everything in it, submenus too."""
    out = []; todo = [n]
    while todo and left:
        q = todo.pop(); left -= 1; e = extents(q)
        if e: out.append(e)
        try: todo += [c for c in q if c]
        except Exception: pass
    return out

seen = {}  # EffectCraft: loose parts of the window and since when they are there
def stacks(parts):
    """EffectCraft puts the entries of a pick list loose at the end of the window. What turned up just now, one under the other and equally wide, is one."""
    now = time.time(); first = not seen
    for q in [q for q in seen if q not in parts]: del seen[q]
    for q in parts: seen.setdefault(q, 0 if first else now)
    new = [q for q in parts if now - seen[q] < 20]; out = []
    for x, wide in {(q[0], q[2]) for q in new}:
        rows = sorted((q for q in new if (q[0], q[2]) == (x, wide)), key=lambda q: q[1])
        if len(rows) > 1 and all(0 <= b[1] - a[3] <= 12 for a, b in zip(rows, rows[1:])): out += [list(q) for q in rows]
    return out

def held(kids):
    """SoundCraft, CADCraft, GridCraft: a part of a panel whose list is open holds that list."""
    return [e for c in kids if c.getRoleName() == "panel" for q in c if q and q.childCount for m in q if m and m.getRoleName() in OPEN for e in whole(m)]

def look(a):
    got = []
    for win in a:
        if not win: continue
        parts = []; loose = False; kids = []
        for c in win:
            if c: kids += [q for q in c if q] if c.getRoleName() == "panel" and c.childCount == 1 else [c]  # SoundCraft and CADCraft wrap their menu bar in a panel
        for c in kids:
            role = c.getRoleName()
            if role in OPEN + ("menu bar",):
                row = [q for q in (extents(b) for b in c if b) if q] if role != "list box" else []
                bar = role == "menu bar" or len(row) > 1 and row[0][1] == row[1][1] and row[0][0] != row[1][0]  # its entries stand side by side; each holds its menu
                if not bar: got += whole(c); continue
                loose = role == "menu"
                for b in c:
                    if b and b.childCount: got += [e for m in b if m for e in whole(m)]
            elif role == "menu item": e = extents(c); got += [e] if e else []  # FigCraft's main menu lies loose in the window
            elif loose: e = extents(c); e and parts.append(tuple(e))
        got += held(kids) + (stacks(parts) if loose else [])
    return columns(got)

a, last = app(), None
while os.getppid() == parent:
    t = time.time()
    try: now = look(a) if a else []
    except Exception: now, a = [], None; time.sleep(0.5); a = app()
    if now != last: print(json.dumps(now), flush=True); last = now
    time.sleep(max(0.1, (time.time() - t) * 8))
