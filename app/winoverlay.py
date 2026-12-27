"""The see-through layer show-me draws on, for Windows: a second cursor, highlights and a card.

A few small windows owned by the app's window, so they move, minimise and go behind other windows
with it. The card makes room for open menus and can be dragged. Same JSON lines in and out as overlay.py."""
import json, math, os, sys, threading, time
from PIL import Image, ImageDraw, ImageFont
import place, win, winui
from win import user

LIME, INK, PAPER = (204, 255, 51), (13, 15, 23), (245, 245, 240)
TEST = bool(os.environ.get("SHOW_ME_TEST")); WHO = os.environ.get("SHOW_ME_AGENT") or "Claude"
def say(**k): print(json.dumps(k), flush=True)
def ease(t): return 0 if t <= 0 else 1 if t >= 1 else t * t * t * (t * (6 * t - 15) + 10)
def scale(hwnd):
    try: return max(1, user.GetDpiForWindow(win.W.HWND(hwnd)) / 96)
    except AttributeError: return 1

fonts = {}
def font(size, bold=False):
    size = round(size)
    if (size, bold) not in fonts:
        for f in ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf"):
            try: fonts[size, bold] = ImageFont.truetype(f, size); break
            except OSError: continue
        else: fonts[size, bold] = ImageFont.load_default(size)
    return fonts[size, bold]

def wrap(s, f, wide):
    for para in s.split("\n"):
        line = ""
        for word in para.split(" "):
            if line and f.getlength(line + " " + word) > wide: yield line; line = word
            else: line = (line + " " + word) if line else word
        yield line

def outline(w, h, t, k):
    """The box round a thing, drawn as far as t (0 to 1)."""
    m = Image.new("RGBA", (w, h)); d = ImageDraw.Draw(m); r = min(8 * k, w / 2, h / 2)
    if t >= 1:
        for wide, col in ((7, (*INK, 190)), (3, (*LIME, 255))): o = (7 - wide) / 2 * k; d.rounded_rectangle((o, o, w - 1 - o, h - 1 - o), r, outline=col, width=round(wide * k))
        return m
    a = 3.5 * k; pts = [(a, a), (w - a, a), (w - a, h - a), (a, h - a), (a, a)]; left = 2 * (w + h - 4 * a) * t; path = [pts[0]]
    for p, q in zip(pts, pts[1:]):
        n = math.dist(p, q); f = min(1, left / n) if n else 1; path.append((p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f)); left -= n
        if left <= 0: break
    for wide, col in ((7, (*INK, 190)), (3, (*LIME, 255))): d.line(path, col, round(wide * k), "curve")
    return m

ARROW = ((0, 0), (0, 19), (4.6, 14.9), (7.7, 21.6), (10.9, 20.1), (7.9, 13.6), (13.8, 13.2))
def pointer(k, press=0.0, ring=None):
    """Cursor with its name; its tip is at (40k, 40k)."""
    z = 3; s = k * z; m = Image.new("RGBA", (round(150 * s), round(96 * s))); d = ImageDraw.Draw(m); o = 40 * s
    if ring is not None and ring < 1: r = (6 + 30 * ease(ring)) * s; d.ellipse((o - r, o - r, o + r, o + r), outline=(*LIME, round(255 * (1 - ring))), width=max(1, round((4 * (1 - ring) + 0.5) * s)))
    q = [(o + x * 1.25 * s * (1 - press), o + y * 1.25 * s * (1 - press)) for x, y in ARROW]
    d.line([*q, q[0], q[1]], (*INK, 230), round(5 * s), "curve"); d.polygon(q, (*LIME, 255))
    f = font(12 * s, True); w = f.getlength(WHO); d.rounded_rectangle((o + 14 * s, o + 27 * s, o + 28 * s + w, o + 48 * s), 6 * s, (*INK, 235)); d.text((o + 21 * s, o + 37.5 * s), WHO, (*LIME, 255), f, "lm")
    return m.resize((round(150 * k), round(96 * k)), Image.LANCZOS)

def card(s, k):
    """The card with the words, or None."""
    term = s.get("term") or {}; rows = []; wide = round(360 * k); pad = round(16 * k)
    if s.get("count"): rows.append((s["count"], 12, False, (166, 173, 184), 6))
    if term.get("name"):
        if term.get("you_said"): rows.append((f"You said “{term['you_said']}”. It is called:", 13, False, (191, 199, 209), 2))
        rows.append((term["name"], 21, True, LIME, 4))
        if term.get("meaning"): rows.append((term["meaning"], 14, False, PAPER, 8))
    if s.get("caption"): rows.append((s["caption"], 15, False, PAPER, 6))
    if s.get("yours"): rows.append((s["yours"], 15, True, LIME, 0))
    if not rows: return None
    y = pad; put = []
    for i, (t, size, bold, col, gap) in enumerate(rows):
        f = font(size * k, bold); a, b = f.getmetrics()
        for line in wrap(t, f, wide - 2 * pad - (54 * k if i == 0 else 0)): put.append((y, line, f, col)); y += a + b
        y += gap * k
    if s.get("ask"): y += 38 * k
    m = Image.new("RGBA", (wide, round(y + pad - 4 * k))); d = ImageDraw.Draw(m); d.rounded_rectangle((0, 0, m.width - 1, m.height - 1), 12 * k, (*INK, 243), (70, 74, 84, 255))
    for y, line, f, col in put: d.text((pad, y), line, (*col, 255), f)
    return m

def stopper(k, t="Stop", w=50, h=24, lit=False):
    m = Image.new("RGBA", (round(w * k), round(h * k))); d = ImageDraw.Draw(m); d.rounded_rectangle((0, 0, m.width - 1, m.height - 1), 6 * k, (*LIME, 255) if lit else (42, 45, 54, 255)); d.text((m.width / 2, m.height / 2), t, (*(INK if lit else PAPER), 255), font(12 * k, lit), "mm"); return m

ANSWERS = (("done", "Done", 16, 70), ("lost", "I don't see this", 94, 130))  # what they can press on their turn: event, words, place, width
class Layer:
    def __init__(self):
        self.box, self.cardw, self.cur, self.stop = winui.Glass("box"), winui.Glass("card", drag=self.drag), winui.Glass("cursor"), winui.Glass("stop", lambda: say(ev="stop"))
        self.answers = [(winui.Glass(ev, lambda ev=ev: say(ev=ev)), t, x, w) for ev, t, x, w in ANSWERS]
        self.all = (self.box, self.cardw, self.stop, *(g for g, *_ in self.answers), self.cur); self.s = self.card = self.path = self.host = self.box_t = self.click_t = None; self.tip = None; self.k = 1; self.off = (0, 0); self.moving = self.watching = False
        self.menus = []; self.known = self.glide = self.held = self.pin = None; self.ears = self.eye = False; self.before = None; self.turn = 0

    def step(self, s):
        f = s["frame"]; self.s = s; self.k = scale(s["xid"]); aim = s.get("cursor"); self.off = (0, 0); self.home = f[:2]; self.box_t = self.click_t = None
        if not self.tip or not (f[0] <= self.tip[0] <= f[0] + f[2] and f[1] <= self.tip[1] <= f[1] + f[3]): self.tip = (f[0] + f[2] * 0.5, f[1] + f[3] * 0.6)
        if TEST or self.host != s["xid"]: self.menus = []; self.pin = None
        self.known = list(self.menus) if self.ears or self.eye else None; self.glide = self.held = None
        self.card = card(s, self.k); self.at = self.place(f) if self.card else None; now = time.monotonic()
        if aim: self.path = (self.tip, tuple(aim), now, 0.3 + min(0.6, math.dist(self.tip, aim) / 1600))
        else: self.path = None; self.box_t = now; say(ev="arrived", card=self.card and [round(v) for v in (*self.at, *self.card.size)])
        if TEST:
            self.tip = tuple(aim or self.tip); self.path = None
            if aim: say(ev="arrived", card=self.card and [round(v) for v in (*self.at, *self.card.size)])
            return
        if self.host != s["xid"]:
            self.host = s["xid"]
            for w in self.all: w.own(self.host)
        self.box.hide()
        if self.card: self.cardw.draw(self.card, *self.at); self.stop.draw(stopper(self.k), self.at[0] + self.card.width - 58 * self.k, self.at[1] + 8 * self.k)
        else: self.cardw.hide(); self.stop.hide()
        for g, t, x, w in self.answers:
            if self.card and s.get("ask"): g.draw(stopper(self.k, t, w, 28), *self.spot(x))
            else: g.hide()
        if aim: self.cur.draw(pointer(self.k), self.tip[0] - 40 * self.k, self.tip[1] - 40 * self.k)
        else: self.cur.hide()
        self.go(); self.listen()
        if not self.watching: self.watching = True; winui.every(60, self.stick)

    def ready(self):
        """Something was done: Done lights up."""
        if self.s and self.card and self.s.get("ask") and not TEST:
            self.s["ready"] = True; g, t, x, wide = self.answers[0]; g.draw(stopper(self.k, t, wide, 28, True), *self.spot(x, *self.off))
    def spot(self, x, dx=0, dy=0): return self.at[0] + x * self.k + dx, self.at[1] + self.card.height - 42 * self.k + dy
    def place(self, f, now=None):
        s = self.s; pin = (f[0] + self.pin[0], f[1] + self.pin[1]) if self.pin else None
        return place.best(*self.card.size, f, s.get("box"), s.get("cursor"), self.here(), s.get("avoid"), s.get("dialog"), now, pin, self.k, s.get("judge"))

    def here(self): return [[x - self.off[0], y - self.off[1], w, h] for x, y, w, h in self.menus]  # counted as the step's boxes are
    def put(self, p, dx=0, dy=0):
        """The card and its buttons to that corner."""
        self.at = p; self.cardw.move(p[0] + dx, p[1] + dy); self.stop.move(p[0] + self.card.width - 58 * self.k + dx, p[1] + 8 * self.k + dy); [g.move(*self.spot(x, dx, dy)) for g, _, x, _ in self.answers]

    def listen(self):
        """Notice open menus. The apps tell; Blender does not, so there its picture is compared."""
        if self.s.get("menu") and not self.eye: self.eye = True; self.before = None; winui.every(200, self.compare)
        elif self.s.get("pid") and not self.s.get("menu") and not self.ears: self.ears = True; self.turn += 1; threading.Thread(target=self.hear, args=(self.host, self.turn), daemon=True).start()
    def hear(self, host, turn):
        last = None
        for menus in win.menus(host):
            if turn != self.turn or not self.ears: return
            if menus != last: last = menus; winui.later(self.opened, menus)
    def compare(self):
        if not self.s or not self.s.get("menu"): self.eye = False; return False
        im = winui.picture(self.host) if user.IsWindow(self.host) else None
        if im:
            now = place.cells(im.tobytes(), im.width * 3, 3, im.width, im.height); got = place.menus_in(self.before, now, self.s["menu"]); x0, y0, *_ = win.client(self.host)
            if not got: self.before = now
            self.opened([[x + x0, y + y0, w, h] for x, y, w, h in got])
    def opened(self, menus):
        """These menus are open now: keep off them."""
        if self.s and self.known is None: self.known = menus
        if menus == self.menus: return
        self.menus = menus; self.make_room(); self.cover()
    def make_room(self):
        if self.s and self.card and not self.held:
            old = tuple(self.glide[1] if self.glide else self.at); to = self.place(self.s["frame"], old)
            if tuple(to) != old: self.glide = (tuple(self.at), to, time.monotonic()); say(ev="moved", to=[round(v) for v in (*to, *self.card.size)]); self.go()
    def cover(self):
        """A menu that opened since lies over the frame and the cursor, not under them."""
        if not self.s: return
        new = [m for m in self.here() if self.known is not None and not any(place.overlap(m, k) > 0.5 * m[2] * m[3] for k in self.known)]; b = self.s.get("box")
        for g, r in ((self.box, b and self.box_t and [b[0], b[1], b[2], b[3]]), (self.cur, self.s.get("cursor") and [*self.tip, 84 * self.k, 48 * self.k])):
            if r: g.hide() if any(place.overlap(r, m) > 0.1 * r[2] * r[3] for m in new) else g.show()

    def drag(self, x, y, how):
        """They moved the card by hand: it stays there as long as that is free."""
        if not self.card: return
        dx, dy = self.off
        if how == "down": self.glide = None; self.held = (x - self.at[0], y - self.at[1])
        elif self.held:
            fx, fy, fw, fh = self.s["frame"]; w, h = self.card.size; self.put((min(max(x - self.held[0], fx), max(fx, fx + fw - w)), min(max(y - self.held[1], fy), max(fy, fy + fh - h))), dx, dy); self.pin = (self.at[0] - fx, self.at[1] - fy)
            if how == "up": self.held = None; say(ev="put", to=[round(v) for v in (*self.at, *self.card.size)])

    def follow(self, box, aim, size=None):
        if self.s and not self.path and not TEST:
            self.s["box"], self.s["cursor"] = box, aim; self.tip = tuple(aim)
            if size: self.s["frame"] = [*self.s["frame"][:2], *size]
            self.paint(time.monotonic(), True); self.make_room(); self.cover()

    def stick(self):
        """The window was moved: go along. It was closed: stop."""
        if not self.s: self.watching = False; return False
        if not user.IsWindow(self.host): self.clear(); say(ev="stop", why="closed"); self.watching = False; return False
        x, y, *_ = win.client(self.host); off = (x - self.home[0], y - self.home[1])
        if off != self.off and not user.IsIconic(self.host):
            self.off = off; dx, dy = off; self.cur.move(self.tip[0] - 40 * self.k + dx, self.tip[1] - 40 * self.k + dy)
            if self.s.get("box"): self.box.move(self.s["box"][0] - 5 * self.k - 2 + dx, self.s["box"][1] - 5 * self.k - 2 + dy)
            if self.at and self.card: self.put(self.at, dx, dy)

    def go(self):
        if not self.moving: self.moving = True; winui.every(8, self.frame)
    def frame(self):
        now = time.monotonic()
        if not self.s: self.moving = False; return False
        if self.path:
            a, b, t0, dur = self.path; t = ease((now - t0) / dur); d = math.dist(a, b) or 1; bend = d * 0.08 * math.sin(math.pi * t)
            self.tip = (a[0] + (b[0] - a[0]) * t - (b[1] - a[1]) / d * bend, a[1] + (b[1] - a[1]) * t + (b[0] - a[0]) / d * bend); self.cur.move(self.tip[0] - 40 * self.k + self.off[0], self.tip[1] - 40 * self.k + self.off[1])
            if now - t0 >= dur: self.tip = b; self.path = None; self.box_t = now; say(ev="arrived", card=self.card and [round(v) for v in (*self.at, *self.card.size)])
        if self.glide and self.card:
            a, b, t0 = self.glide; t = ease((now - t0) / 0.26); self.put((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), *self.off)
            if t >= 1: self.glide = None; self.at = b
        self.paint(now)
        if self.glide or self.path or self.box_t and now - self.box_t < 0.45 or self.click_t and now - self.click_t < 0.6: return True
        self.moving = False; return False

    def paint(self, now, whole=False):
        k = self.k; dx, dy = self.off; b = self.s.get("box")
        if b and self.box_t and (whole or now - self.box_t < 0.45): self.box.draw(outline(round(b[2] + 10 * k + 4), round(b[3] + 10 * k + 4), 1 if whole else (now - self.box_t) / 0.38, k), b[0] - 5 * k - 2 + dx, b[1] - 5 * k - 2 + dy)
        if self.click_t or whole:
            t = (now - self.click_t) / 0.55 if self.click_t else 1; self.cur.draw(pointer(k, 0.16 if t < 0.33 else 0, t), self.tip[0] - 40 * k + dx, self.tip[1] - 40 * k + dy)
            if t >= 1: self.click_t = None

    def click(self):
        self.click_t = time.monotonic()
        if self.s and not TEST: self.go()
    def clear(self):
        self.s = self.card = self.path = self.glide = self.held = None; self.ears = False; self.menus = []
        for w in self.all: w.hide()

    def grab(self, a):
        im = winui.picture(a["xid"])
        if not im: return say(ev="grabbed", error="the window could not be read; is it minimised?")
        if a.get("marks") and self.s:
            k = self.k; ox, oy = a["at"]; im = im.convert("RGBA"); b = self.s.get("box")
            def on(p, x, y): im.alpha_composite(p, (max(0, round(x)), max(0, round(y))), (max(0, -round(x)), max(0, -round(y))))
            if b: on(outline(round(b[2] + 10 * k + 4), round(b[3] + 10 * k + 4), 1, k), b[0] - 5 * k - 2 - ox, b[1] - 5 * k - 2 - oy)
            if self.card: on(self.card, self.at[0] - ox, self.at[1] - oy); on(stopper(k), self.at[0] + self.card.width - 58 * k - ox, self.at[1] + 8 * k - oy); [on(stopper(k, t, w, 28), *self.spot(x, -ox, -oy)) for _, t, x, w in (self.answers if self.s.get("ask") else ())]
            if self.s.get("cursor"): on(pointer(k), self.tip[0] - 40 * k - ox, self.tip[1] - 40 * k - oy)
            im = im.convert("RGB")
        W, H = im.size; x, y, w, h = a.get("crop") or [0, 0, W, H]; x, y = max(0, int(x)), max(0, int(y)); w, h = int(min(w, W - x)), int(min(h, H - y))
        if w < 1 or h < 1: return say(ev="grabbed", error="that part lies outside the window")
        im = im.crop((x, y, x + w, y + h)); z = a.get("scale") or 1
        if z != 1: im = im.resize((int(w * z), int(h * z)), Image.BICUBIC)
        im.save(a["file"]); say(ev="grabbed", file=a["file"], crop=[x, y, w, h], size=[W, H])

def problem(e): say(ev="error", error=f"{type(e).__name__}: {e}")
def main():
    sys.stdin.reconfigure(encoding="utf8"); layer = Layer()
    def order(a):
        op = a.pop("op")
        if op == "step": layer.step(a)
        elif op == "follow": layer.follow(a["box"], a["cursor"], a.get("size"))
        elif op == "click": layer.click()
        elif op == "ready": layer.ready()
        elif op == "clear": layer.clear()
        elif op == "grab": layer.grab(a)
    def read():
        for line in sys.stdin: winui.later(order, json.loads(line))
        winui.quit()
    threading.Thread(target=read, daemon=True).start(); winui.run(problem)
if __name__ == "__main__": main()
