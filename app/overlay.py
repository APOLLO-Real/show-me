"""The see-through layer show-me draws on: a second cursor, highlights and captions.

It belongs to the app's window: same place and size, moves and minimises with it, and goes behind
whatever covers it. Clicks pass straight through, except on the caption's Stop button. It redraws only while
something moves. JSON lines in on stdin, events out on stdout.
"""
import json, math, os, sys, time
import cairo, gi
gi.require_version("Gtk", "3.0"); gi.require_version("PangoCairo", "1.0"); gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkPixbuf, GdkX11, GLib, Gtk, Pango, PangoCairo

LIME, INK, PAPER = (0.80, 1.0, 0.20), (0.05, 0.06, 0.09), (0.96, 0.96, 0.94)
CARD = 360
TEST = bool(os.environ.get("SHOW_ME_TEST")); WHO = os.environ.get("SHOW_ME_AGENT") or "Claude"

def say(**k):
    print(json.dumps(k), flush=True)

def ease(t):
    return 0 if t <= 0 else 1 if t >= 1 else t * t * t * (t * (6 * t - 15) + 10)

def rounded(c, x, y, w, h, r):
    r = max(0, min(r, w / 2, h / 2))
    c.new_sub_path()
    c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
    c.close_path()

def text(c, s, x, y, size, width=None, bold=False, color=PAPER, paint=True):
    lay = PangoCairo.create_layout(c)
    d = Pango.FontDescription("Ubuntu"); d.set_absolute_size(size * Pango.SCALE)
    d.set_weight(Pango.Weight.BOLD if bold else Pango.Weight.NORMAL)
    lay.set_font_description(d); lay.set_text(s, -1); lay.set_spacing(2 * Pango.SCALE)
    if width:
        lay.set_width(int(width * Pango.SCALE)); lay.set_wrap(Pango.WrapMode.WORD_CHAR)
    if paint:
        c.set_source_rgb(*color); c.move_to(x, y); PangoCairo.show_layout(c, lay)
    return lay.get_pixel_size()

ANSWERS = (("done", "Done", 16, 70), ("lost", "I don't see this", 94, 130))  # what they can press on their turn: event, words, place, width
class Layer(Gtk.Window):
    def __init__(self):
        super().__init__(type=Gtk.WindowType.TOPLEVEL, decorated=False, resizable=True, title="show-me", focus_on_map=False)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY); self.set_skip_taskbar_hint(True); self.set_skip_pager_hint(True)
        self.set_visual(self.get_screen().get_rgba_visual()); self.set_app_paintable(True); self.set_accept_focus(False)
        self.at = [0, 0, 1, 1]; self.over = None; self.host = None; self.watch = None  # its place now, and when the step was drawn
        self.connect("draw", self.on_draw); self.connect("button-press-event", self.on_press)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK)
        self.cur = None; self.path = None; self.s = None; self.card = None
        self.stop = None; self.click_t = None; self.box_t = None; self.tick = None

    # what is shown
    def step(self, s):
        self.s = s; box = s.get("box"); aim = s.get("cursor"); f = s["frame"]; self.over = f[:2]
        if not self.cur or not (f[0] <= self.cur[0] <= f[0] + f[2] and f[1] <= self.cur[1] <= f[1] + f[3]): self.cur = (f[0] + f[2] * 0.5, f[1] + f[3] * 0.6)
        self.card = self.place(box, f) if s.get("caption") or s.get("term") else None
        self.box_t = None; self.click_t = None
        now = time.monotonic()
        if aim:
            d = math.dist(self.cur, aim); self.path = (self.cur, tuple(aim), now, 0.3 + min(0.6, d / 1600))
        else:
            self.path = None; self.box_t = now; say(ev="arrived")
        self.shape()
        if TEST: self.cur = tuple(aim or self.cur); self.path = None; return
        self.attach(s["xid"], f); self.run()

    def attach(self, xid, f):
        """Become a part of that window, as its dialogs are."""
        if self.host != xid:
            self.hide(); self.realize(); self.host = xid; self.win = GdkX11.X11Window.foreign_new_for_display(Gdk.Display.get_default(), xid)
            if not self.win: self.host = None; return say(ev="stop", why="closed")
            self.win.set_events(self.win.get_events() | Gdk.EventMask.STRUCTURE_MASK)  # to hear when it is closed
            self.get_window().set_transient_for(self.win)
        self.stay(f)
        if not self.get_visible(): self.show_all(); self.get_window().set_transient_for(self.win); self.at = None; self.stay(f)
        if not self.watch: self.watch = GLib.timeout_add(100, self.stick)

    def stay(self, f):
        f = [int(v) for v in f]
        if f != self.at: self.at = f; self.resize(max(1, f[2]), max(1, f[3])); self.move(f[0], f[1]); self.get_window().move_resize(*f[:2], max(1, f[2]), max(1, f[3]))

    def stick(self):
        """The window was moved: go along."""
        if not self.s: self.watch = None; return False
        if self.win.is_destroyed(): self.s = None; self.watch = None; self.hide(); say(ev="stop", why="closed"); return False
        _, x, y = self.win.get_origin(); self.stay([x, y, self.win.get_width(), self.win.get_height()]); return True

    def follow(self, box, aim, size=None):
        """The thing pointed at moved (the view was scrolled): stay on it."""
        if self.s and not self.path:
            self.s["box"], self.s["cursor"] = box, aim; self.cur = tuple(aim)
            if size: self.s["frame"] = [*self.s["frame"][:2], *size]
            if self.card: self.card = self.place(box, self.s["frame"])
            self.shape(); self.run()

    def shape(self):
        self.stop = None; r = cairo.Region()
        if self.card:
            x, y, w, h = self.card; x -= self.over[0]; y -= self.over[1]; self.stop = [("stop", (x + w - 58, y + 8, 50, 22))]
            if self.s.get("ask"): self.stop += [(ev, (x + px, y + h - 42, pw, 28)) for ev, _, px, pw in ANSWERS]
            r = cairo.Region([cairo.RectangleInt(*[int(v) for v in q]) for _, q in self.stop])
        self.realize(); self.input_shape_combine_region(r)

    def card_size(self):
        c = cairo.Context(cairo.ImageSurface(cairo.Format.ARGB32, 8, 8)); return self.draw_card(c, 0, 0, False)

    def place(self, box, f):
        w, h = CARD, self.card_size(); fx, fy, fw, fh = f; gap = 26
        x0, y0 = max(0, fx), max(0, fy); fw, fh = min(fx + fw, self.get_screen().get_width()) - x0, min(fy + fh, self.get_screen().get_height()) - y0; fx, fy = x0, y0
        if not box:
            return (fx + fw / 2 - w / 2, fy + fh - h - 40, w, h)
        x, y, bw, bh = box
        cy = min(max(y + bh / 2 - h / 2, fy + 8), fy + fh - h - 8); cx = min(max(x + bw / 2 - w / 2, fx + 8), fx + fw - w - 8)
        tx, ty = self.s.get("cursor") or (x, y)  # keep clear of the cursor and its name tag too
        for px, py in ((max(x + bw + gap, tx + 88), cy), (x - gap - w, cy), (cx, max(y + bh + gap, ty + 60)), (cx, y - gap - h)):
            a = self.s.get("avoid")  # the chat window
            if a and px < a[0] + a[2] + 10 and a[0] < px + w + 10 and py < a[1] + a[3] + 10 and a[1] < py + h + 10: continue
            if px >= fx + 4 and py >= fy + 4 and px + w <= fx + fw - 4 and py + h <= fy + fh - 4:
                return (px, py, w, h)
        return (x + bw - w - 16, max(fy + 8, y + bh - h - 16), w, h)  # as big as the window: inside it

    # drawing
    def run(self):
        self.queue_draw()
        if not self.tick: self.tick = self.add_tick_callback(self.on_tick)

    def on_tick(self, *_):
        now = time.monotonic()
        if self.path:
            a, b, t0, dur = self.path; t = ease((now - t0) / dur)
            bend = math.dist(a, b) * 0.08 * math.sin(math.pi * t); d = math.dist(a, b) or 1
            self.cur = (a[0] + (b[0] - a[0]) * t - (b[1] - a[1]) / d * bend, a[1] + (b[1] - a[1]) * t + (b[0] - a[0]) / d * bend)
            if now - t0 >= dur:
                self.cur = b; self.path = None; self.box_t = now; say(ev="arrived")
        busy = self.path or (self.box_t and now - self.box_t < 0.45) or (self.click_t and now - self.click_t < 0.6)
        self.queue_draw()
        if busy: return True
        self.tick = None; return False

    def on_draw(self, _, c):
        c.set_operator(cairo.Operator.SOURCE); c.set_source_rgba(0, 0, 0, 0); c.paint()
        c.set_operator(cairo.Operator.OVER)
        if self.s: c.translate(-self.over[0], -self.over[1]); self.paint(c)

    def paint(self, c, still=False):
        if not self.s: return
        now = time.monotonic(); box = self.s.get("box")
        if box and (self.box_t or still):
            x, y, w, h = box[0] - 5, box[1] - 5, box[2] + 10, box[3] + 10
            t = 1 if still else ease((now - self.box_t) / 0.4); length = 2 * (w + h)
            for width, col, a in ((7, INK, 0.75), (3, LIME, 1)):
                rounded(c, x, y, w, h, 8); c.set_dash([length * t, length * 2]); c.set_line_width(width)
                c.set_source_rgba(*col, a); c.stroke()
            c.set_dash([])
        if self.click_t:
            t = (now - self.click_t) / 0.55
            if t < 1:
                c.arc(*self.cur, 6 + 30 * ease(t), 0, 7); c.set_line_width(4 * (1 - t) + 0.5)
                c.set_source_rgba(*LIME, 1 - t); c.stroke()
        if self.card: self.draw_card(c, self.card[0], self.card[1], True)
        if self.s.get("cursor") or self.path: self.draw_cursor(c, now)

    def draw_cursor(self, c, now):
        x, y = self.cur; k = 1.0
        if self.click_t and now - self.click_t < 0.18: k = 0.84
        c.save(); c.translate(x, y); c.scale(1.25 * k, 1.25 * k)
        c.move_to(0, 0); c.line_to(0, 19); c.line_to(4.6, 14.9); c.line_to(7.7, 21.6); c.line_to(10.9, 20.1)
        c.line_to(7.9, 13.6); c.line_to(13.8, 13.2); c.close_path(); c.set_line_join(cairo.LineJoin.ROUND)
        c.set_line_width(4); c.set_source_rgba(*INK, 0.9); c.stroke_preserve(); c.set_source_rgb(*LIME); c.fill(); c.restore()
        w, h = text(c, WHO, 0, 0, 12, bold=True, paint=False)
        rounded(c, x + 14, y + 27, w + 14, h + 6, 6); c.set_source_rgba(*INK, 0.92); c.fill()
        text(c, WHO, x + 21, y + 30, 12, bold=True, color=LIME)

    def draw_card(self, c, x, y, paint):
        s, term, pad = self.s, self.s.get("term") or {}, 16; top = pad; blocks = []
        if s.get("count"): blocks.append((s["count"], 12, False, (0.65, 0.68, 0.72), 6))
        if term.get("name"):
            if term.get("you_said"): blocks.append((f"You said “{term['you_said']}”. It is called:", 13, False, (0.75, 0.78, 0.82), 2))
            blocks.append((term["name"], 21, True, LIME, 4))
            if term.get("meaning"): blocks.append((term["meaning"], 14, False, PAPER, 8))
        if s.get("caption"): blocks.append((s["caption"], 15, False, PAPER, 6))
        if s.get("yours"): blocks.append((s["yours"], 15, True, LIME, 0))
        if not blocks: return 0
        def lay(show):
            yy = y + top
            for i, (t, size, bold, col, after) in enumerate(blocks):
                _, h = text(c, t, x + pad, yy, size, CARD - 2 * pad - (50 if i == 0 else 0), bold, col, show); yy += h + after
            return yy - y + pad - 4 + (38 if s.get("ask") else 0)
        h = lay(False)
        if paint:
            rounded(c, x, y, CARD, h, 12); c.set_source_rgba(*INK, 0.95); c.fill_preserve()
            c.set_source_rgba(1, 1, 1, 0.16); c.set_line_width(1); c.stroke(); lay(True)
            bx, by, bw, bh = x + CARD - 58, y + 8, 50, 22
            rounded(c, bx, by, bw, bh, 6); c.set_source_rgba(1, 1, 1, 0.12); c.fill()
            tw, th = text(c, "Stop", 0, 0, 12, paint=False); text(c, "Stop", bx + (bw - tw) / 2, by + (bh - th) / 2, 12)
            for _, t, px, pw in ANSWERS if s.get("ask") else ():
                rounded(c, x + px, y + h - 42, pw, 28, 7); c.set_source_rgba(1, 1, 1, 0.12); c.fill(); tw, th = text(c, t, 0, 0, 13, paint=False); text(c, t, x + px + (pw - tw) / 2, y + h - 42 + (28 - th) / 2, 13)
        return h

    def on_press(self, _, e):
        say(ev=next((ev for ev, (x, y, w, h) in self.stop or [] if x <= e.x <= x + w and y <= e.y <= y + h), "stop")); return True

    def grab(self, a):
        """A picture of one window only, even when others cover it."""
        d = GdkX11.X11Display.get_default(); w = GdkX11.X11Window.foreign_new_for_display(d, a["xid"])
        pb = Gdk.pixbuf_get_from_window(w, 0, 0, w.get_width(), w.get_height()) if w else None
        if not pb: return say(ev="grabbed", error="the window could not be read; is it minimised?")
        sf = cairo.ImageSurface(cairo.Format.RGB24, pb.get_width(), pb.get_height()); c = cairo.Context(sf)
        Gdk.cairo_set_source_pixbuf(c, pb, 0, 0); c.paint()
        if a.get("marks"):
            c.save(); c.translate(-a["at"][0], -a["at"][1]); self.paint(c, True); c.restore()
        x, y, w2, h2 = a.get("crop") or [0, 0, pb.get_width(), pb.get_height()]
        x, y = max(0, int(x)), max(0, int(y)); w2, h2 = int(min(w2, pb.get_width() - x)), int(min(h2, pb.get_height() - y))
        if w2 < 1 or h2 < 1: return say(ev="grabbed", error="that part lies outside the window")
        k = a.get("scale") or 1; out = cairo.ImageSurface(cairo.Format.RGB24, int(w2 * k), int(h2 * k)); o = cairo.Context(out)
        o.scale(k, k); o.set_source_surface(sf, -x, -y); o.paint(); out.write_to_png(a["file"])
        say(ev="grabbed", file=a["file"], crop=[x, y, w2, h2], size=[pb.get_width(), pb.get_height()])

layer = Layer()

def order(a):
    op = a["op"]
    if op == "step": layer.step(a)
    elif op == "follow": layer.follow(a["box"], a["cursor"], a.get("size"))
    elif op == "click": layer.click_t = time.monotonic(); layer.run()
    elif op == "clear": layer.s = layer.card = layer.path = None; layer.hide()
    elif op == "grab": layer.grab(a)

def read(ch, _):
    line = ch.readline()
    if not line: Gtk.main_quit(); return False
    try: order(json.loads(line))
    except Exception as e: say(ev="error", error=f"{type(e).__name__}: {e}")
    return True

import threading
def reader():
    for line in sys.stdin:
        GLib.idle_add(lambda l=line: (read(type("L", (), {"readline": lambda s: l})(), None), False)[1])
    GLib.idle_add(Gtk.main_quit)
threading.Thread(target=reader, daemon=True).start()
Gtk.main()
