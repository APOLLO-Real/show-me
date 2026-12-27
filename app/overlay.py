"""The see-through layer show-me draws on: a second cursor, highlights and captions.

It belongs to the app's window: same place and size, moves and minimises with it, and goes behind
whatever covers it. Clicks pass straight through, except on the card. It redraws only while
something moves. The card makes room for open menus and can be dragged. JSON lines in on stdin, events out on stdout.
"""
import json, math, os, subprocess, sys, time
import cairo, gi
gi.require_version("Gtk", "3.0"); gi.require_version("PangoCairo", "1.0"); gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkPixbuf, GdkX11, GLib, Gtk, Pango, PangoCairo
import place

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
        self.connect("motion-notify-event", self.on_drag); self.connect("button-release-event", self.on_release)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.BUTTON_MOTION_MASK)
        self.menus = []; self.known = None; self.eye = None; self.ears = None; self.glide = None; self.held = None; self.pin = None  # open menus; those that were open when the step began; how they are noticed; the card on its way; held by hand; where they put it
        self.cur = None; self.path = None; self.s = None; self.card = None
        self.stop = None; self.click_t = None; self.box_t = None; self.tick = None

    # what is shown
    def step(self, s):
        self.s = s; box = s.get("box"); aim = s.get("cursor"); f = s["frame"]; self.over = f[:2]
        if not self.cur or not (f[0] <= self.cur[0] <= f[0] + f[2] and f[1] <= self.cur[1] <= f[1] + f[3]): self.cur = (f[0] + f[2] * 0.5, f[1] + f[3] * 0.6)
        if TEST or self.host != s["xid"]: self.menus = []; self.pin = None
        self.known = list(self.menus) if self.ears or self.eye else None; self.glide = self.held = None
        self.card = self.place(box, f) if s.get("caption") or s.get("term") else None
        self.box_t = None; self.click_t = None
        now = time.monotonic()
        if aim:
            d = math.dist(self.cur, aim); self.path = (self.cur, tuple(aim), now, 0.3 + min(0.6, d / 1600))
        else:
            self.path = None; self.box_t = now; say(ev="arrived", card=self.card and [round(v) for v in self.card])
        self.shape()
        if TEST: self.cur = tuple(aim or self.cur); self.path = None; return
        self.attach(s["xid"], f); self.listen(); self.run()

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
        if self.win.is_destroyed(): self.deaf(); self.s = None; self.watch = None; self.hide(); say(ev="stop", why="closed"); return False
        _, x, y = self.win.get_origin(); self.stay([x, y, self.win.get_width(), self.win.get_height()]); return True

    def listen(self):
        """Notice open menus. The apps tell; Blender does not, so there its picture is compared."""
        if self.s.get("menu") and not self.eye: self.eye = GLib.timeout_add(200, self.compare); self.before = None
        elif self.s.get("pid") and not self.ears and not self.s.get("menu"):
            self.ears = subprocess.Popen([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "popups.py"), str(self.s["pid"])], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
            GLib.io_add_watch(self.ears.stdout, GLib.PRIORITY_DEFAULT, GLib.IOCondition.IN | GLib.IOCondition.HUP, self.heard, self.ears)

    def deaf(self):
        if self.ears: self.ears.terminate(); self.ears.wait(); self.ears = None
        if self.eye: GLib.source_remove(self.eye); self.eye = None
        self.menus = []

    def heard(self, f, why, p):
        line = f.readline() if why & GLib.IOCondition.IN else b""
        if not line or p is not self.ears: return False
        self.opened(json.loads(line)); return True

    def compare(self):
        if not self.s or not self.s.get("menu"): self.eye = None; return False
        pb = Gdk.pixbuf_get_from_window(self.win, 0, 0, self.win.get_width(), self.win.get_height()) if not self.win.is_destroyed() else None
        if pb:
            now = place.cells(pb.get_pixels(), pb.get_rowstride(), pb.get_n_channels(), pb.get_width(), pb.get_height())
            got = place.menus_in(self.before, now, self.s["menu"])
            if not got: self.before = now
            self.opened([[x + self.at[0], y + self.at[1], w, h] for x, y, w, h in got])
        return True

    def opened(self, menus):
        """These menus are open now: keep off them."""
        if self.s and self.known is None: self.known = menus
        if menus == self.menus: return
        self.menus = menus; self.make_room()

    def here(self):
        """The open menus, counted as the step's boxes are, even when the window was moved since."""
        dx, dy = (self.at[0] - self.over[0], self.at[1] - self.over[1]) if self.at and self.over and not TEST else (0, 0)
        return [[x - dx, y - dy, w, h] for x, y, w, h in self.menus]

    def make_room(self):
        if self.s and self.card and not self.held:
            to = self.place(self.s.get("box"), self.s["frame"], tuple(self.glide[1] if self.glide else self.card[:2]))
            if to[:2] != tuple(self.glide[1] if self.glide else self.card[:2]): self.glide = (tuple(self.card[:2]), to[:2], time.monotonic()); say(ev="moved", to=[round(v) for v in to])
        self.shape(); self.run()

    def follow(self, box, aim, size=None):
        """The thing pointed at moved (the view was scrolled): stay on it."""
        if self.s and not self.path:
            self.s["box"], self.s["cursor"] = box, aim; self.cur = tuple(aim)
            if size: self.s["frame"] = [*self.s["frame"][:2], *size]
            self.make_room()

    def shape(self):
        """Clicks reach the card, to press its buttons and to move it, and nothing else of this layer."""
        self.stop = None; r = cairo.Region()
        if self.card:
            x, y = self.glide[1] if self.glide else self.card[:2]; w, h = self.card[2:]; x -= self.over[0]; y -= self.over[1]; self.stop = [("stop", (x + w - 58, y + 8, 50, 22))]
            if self.s.get("ask"): self.stop += [(ev, (x + px, y + h - 42, pw, 28)) for ev, _, px, pw in ANSWERS]
            r = cairo.Region(cairo.RectangleInt(int(x), int(y), int(w), int(h)))
        self.realize(); self.input_shape_combine_region(r)

    def card_size(self):
        c = cairo.Context(cairo.ImageSurface(cairo.Format.ARGB32, 8, 8)); return self.draw_card(c, 0, 0, False)

    def place(self, box, f, now=None):
        w, h = CARD, self.card_size(); fx, fy, fw, fh = f; x0, y0 = max(0, fx), max(0, fy)
        f = (x0, y0, min(fx + fw, self.get_screen().get_width()) - x0, min(fy + fh, self.get_screen().get_height()) - y0)
        pin = (fx + self.pin[0], fy + self.pin[1]) if self.pin else None
        x, y = place.best(w, h, f, box, self.s.get("cursor"), self.here(), self.s.get("avoid"), self.s.get("dialog"), now, pin, 1.0, self.s.get("judge")); return (x, y, w, h)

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
                self.cur = b; self.path = None; self.box_t = now; say(ev="arrived", card=self.card and [round(v) for v in self.card])
        if self.glide and self.card:
            a, b, t0 = self.glide; t = ease((now - t0) / 0.26); self.card = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, *self.card[2:])
            if t >= 1: self.glide = None
        busy = self.glide or self.path or (self.box_t and now - self.box_t < 0.45) or (self.click_t and now - self.click_t < 0.6)
        self.queue_draw()
        if busy: return True
        self.tick = None; return False

    def on_draw(self, _, c):
        c.set_operator(cairo.Operator.SOURCE); c.set_source_rgba(0, 0, 0, 0); c.paint()
        c.set_operator(cairo.Operator.OVER)
        if self.s: c.translate(-self.over[0], -self.over[1]); self.paint(c)

    def paint(self, c, still=False):
        if not self.s: return
        now = time.monotonic(); box = self.s.get("box"); c.save()
        new = [m for m in self.here() if self.known is not None and not any(place.overlap(m, k) > 0.5 * m[2] * m[3] for k in self.known)]
        if new and not still:  # a menu that opened since lies over the frame and the cursor, not under them
            c.set_fill_rule(cairo.FillRule.EVEN_ODD); c.rectangle(*self.s["frame"]); c.clip()
            for m in new: c.rectangle(*self.s["frame"]); c.rectangle(*m); c.clip()
            c.set_fill_rule(cairo.FillRule.WINDING)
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
        if self.s.get("cursor") or self.path: self.draw_cursor(c, now)
        c.restore()
        if self.card: self.draw_card(c, self.card[0], self.card[1], True)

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
                lit = s.get("ready") and t == "Done"; rounded(c, x + px, y + h - 42, pw, 28, 7); c.set_source_rgba(*(LIME if lit else (1, 1, 1)), 1 if lit else 0.12); c.fill(); tw, th = text(c, t, 0, 0, 13, bold=lit, paint=False); text(c, t, x + px + (pw - tw) / 2, y + h - 42 + (28 - th) / 2, 13, bold=lit, color=INK if lit else PAPER)
        return h

    def on_press(self, _, e):
        ev = next((ev for ev, (x, y, w, h) in self.stop or [] if x <= e.x <= x + w and y <= e.y <= y + h), None)
        if ev: say(ev=ev)
        elif self.card and e.button == 1: self.glide = None; self.held = (e.x_root - self.card[0], e.y_root - self.card[1])
        return True

    def on_drag(self, _, e):
        if self.held and self.card:
            fx, fy, fw, fh = self.s["frame"]; w, h = self.card[2:]
            self.card = (min(max(e.x_root - self.held[0], fx), max(fx, fx + fw - w)), min(max(e.y_root - self.held[1], fy), max(fy, fy + fh - h)), w, h); self.pin = (self.card[0] - fx, self.card[1] - fy); self.run()
        return True

    def on_release(self, _, e):
        if self.held: self.held = None; self.shape(); say(ev="put", to=[round(v) for v in self.card])
        return True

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
    elif op == "ready" and layer.s: layer.s["ready"] = True; layer.run()
    elif op == "clear": layer.s = layer.card = layer.path = layer.glide = layer.held = None; layer.hide(); layer.deaf()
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
