"""Is the thing a step points at still there?

People press Enter too early, press Esc, or take another way, and then the box that was pointed at is gone.
The apps tell screen readers what is on screen; from that a Spot knows its control and the dialog it is in.
Knows nothing about how the list is read."""
import re, threading, time

BOXES = ("dialog", "alert", "file chooser")
PLAIN = (*BOXES, "label", "panel", "heading", "page tab list", "list box", "scroll pane")

def middle(b): return b[0] + b[2] / 2, b[1] + b[3] / 2
def holds(b, x, y): return b[0] <= x <= b[0] + b[2] and b[1] <= y <= b[1] + b[3]
def area(b): return b[2] * b[3]
PAGE = re.compile(r"@\s*[\d.,]+\s?%")  # "Poster.psd @ 66.7% (Layer 1, RGB/8)*": a document's tab or canvas; its name changes with every zoom and layer
def near(a, b): return all(abs(p - q) < 6 for p, q in zip(a[:2], b[:2])) and abs(a[3] - b[3]) < 6
def dialogs(all_): return [q["name"] or "a box" for q in all_ if q["role"] in BOXES]

def values(all_, within=None):
    """What the fields read, by name; with within, only those inside that box."""
    out = {}
    for q in all_:
        if q.get("value") is None or not q["name"] or within and not holds(within, *middle(q["box"])): continue
        n = q["name"]; k = 2
        while n in out: n = f"{q['name']}#{k}"; k += 1
        out[n] = str(q["value"])
    return out

def alike(a, b):
    a, b = str(a).strip().lower(), str(b).strip().lower()
    if a == b: return True
    try: return abs(float(a.replace(",", ".").rstrip("%° pxcminmpt")) - float(b.replace(",", ".").rstrip("%° pxcminmpt"))) < 0.005
    except ValueError: return False
def filled(want, have):
    low = {k.lower(): v for k, v in have.items()}; return bool(want) and all(k.lower() in low and alike(v, low[k.lower()]) for k, v in want.items())
def told(v): return ", ".join(f"{k} {x}" for k, x in [i for i in v.items() if i[1] not in ("off", "None", "")][:8])

class Spot:
    """What was under box b when it was pointed at."""
    def __init__(self, all_, b):
        x, y = middle(b); self.box = list(b); self.key = self.dialog = None; self.nth = self.many = 0; self.open = dialogs(all_)
        d = [q for q in all_ if q["role"] in BOXES and holds(q["box"], x, y)]
        if d: self.dialog = min(d, key=lambda q: area(q["box"]))["name"]
        hit = [q for q in all_ if q["role"] not in PLAIN and q["name"] and not PAGE.search(q["name"]) and holds(q["box"], x, y) and area(q["box"]) <= 4 * area(b) + 400]
        if hit:
            q = min(hit, key=lambda q: area(q["box"])); self.key = q["role"], q["name"]; same = self.same(all_); self.nth = next(i for i, p in enumerate(same) if p is q); self.many = len(same); self.at = list(q["box"])

    def same(self, all_): return [q for q in all_ if (q["role"], q["name"]) == self.key]
    def frame(self, all_): return next((q["box"] for q in all_ if q["role"] in BOXES and q["name"] == self.dialog), None) if self.dialog is not None else None

    def there(self, all_):
        """False when it is certainly gone. An app that tells nothing gets the benefit of the doubt."""
        if not all_: return True
        if self.dialog is not None and not self.frame(all_): return False
        if not self.key or self.same(all_): return True
        twin = next((q for q in all_ if q["role"] == self.key[0] and q["name"] and near(q["box"], self.at)), None)  # the same thing under a new name: they renamed the layer, say
        if twin: self.key = twin["role"], twin["name"]; same = self.same(all_); self.nth = next(i for i, q in enumerate(same) if q is twin); self.many = len(same)
        return bool(twin)

    def off(self, all_):
        """It is there, but greyed out."""
        same = self.same(all_) if self.key else []; return len(same) == self.many and bool(same) and bool(same[self.nth].get("off"))

    def moved(self, all_):
        """Its box now, when it is somewhere else than it was; else None."""
        same = self.same(all_) if self.key else []
        if len(same) != self.many or not same: return None
        q = same[self.nth]["box"]
        if all(abs(a - b) < 3 for a, b in zip(q, self.at)): return None
        self.box = [self.box[0] + q[0] - self.at[0], self.box[1] + q[1] - self.at[1], *(q[2:] if [round(v) for v in self.box[2:]] == [round(v) for v in self.at[2:]] else self.box[2:])]; self.at = list(q); return self.box

    def reads(self, all_):
        """The fields that matter here: all of its dialog, or itself."""
        f = self.frame(all_)
        if f: return values(all_, f)
        same = self.same(all_) if self.key else []
        return {self.key[1]: str(same[self.nth]["value"])} if len(same) == self.many and same and same[self.nth].get("value") is not None else {}

class Reader:
    """Reads the list again and again without holding anything up."""
    def __init__(self, read): self.read = read; self.t = None; self.got = None; self.next = time.time() + 0.4
    def poll(self):
        """A new list, or None."""
        if self.t and not self.t.is_alive(): self.t = None; g, self.got = self.got, None; return g
        if not self.t and time.time() >= self.next: self.t = threading.Thread(target=self.work, daemon=True); self.t.start()
    def work(self):
        t = time.time()
        try: self.got = self.read()
        except Exception: self.got = None
        self.next = time.time() + max(0.5, (time.time() - t) * 5)
