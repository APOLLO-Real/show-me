"""The chat window and the main loop on Linux (GTK 3)."""
import html, os, re, signal, time, traceback
import gi
gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); gi.require_version("GdkX11", "3.0")
from gi.repository import Gdk, GdkPixbuf, GdkX11, Gio, GLib, Gtk, Pango
import server
from agents import AGENTS
from handover import START
from talk import NAMES

CSS = b"""
window { background: #11141b; color: #f1f0ea; border-left: 1px solid #2c323e; }
.top { padding: 6px 8px 2px 14px; } .top label { font-weight: bold; }
.top button { background: none; border: none; box-shadow: none; color: #aeb4bf; padding: 4px 8px; text-shadow: none; }
.top button:hover, .top button:focus { background: #262b36; color: #f1f0ea; }
scrolledwindow, viewport { background: transparent; border: none; }
.said label { font-size: 14px; } .mine { background: #262b36; border-radius: 10px; padding: 8px 12px; }
.faint { color: #aeb4bf; font-size: 13px; }
.plan { background: #191d26; border-radius: 10px; padding: 12px 14px; } .plan .name { color: #ccff33; font-weight: bold; font-size: 16px; }
.item { padding: 5px 6px; border-radius: 6px; } .item label { font-size: 14px; }
.item check { background: #11141b; background-image: none; border: 1px solid #6a7282; border-radius: 4px; box-shadow: none; outline: none; min-width: 16px; min-height: 16px; margin: 0 9px 0 0; }
.item check:checked { background: #ccff33; background-image: none; color: #11141b; border-color: #ccff33; }
.item.on { background: #303a14; } .item.on label { color: #ccff33; font-weight: bold; }
.modes { background: #1f2430; border-radius: 8px; padding: 3px; } .modes button { background: none; border: none; box-shadow: none; text-shadow: none; color: #aeb4bf; border-radius: 6px; padding: 4px 8px; }
.modes button:hover, .modes button:focus { color: #f1f0ea; } .modes button.chosen { background: #3a4150; color: #ccff33; font-weight: bold; }
.ask { background: #1f2430; border-radius: 10px; border: 1px solid #3a4150; padding: 6px 10px; }
textview, textview text { background: transparent; color: #f1f0ea; font-size: 14px; caret-color: #ccff33; }
button.mark { background: none; border: 1px solid #3a4150; box-shadow: none; text-shadow: none; color: #f1f0ea; border-radius: 8px; padding: 4px 10px; margin: 4px 0 6px 0; }
.files { margin: 0 12px 6px 12px; } .file { background: #262b36; border-radius: 8px; padding: 4px; } .file button { background: none; border: none; box-shadow: none; text-shadow: none; color: #aeb4bf; padding: 2px 7px; min-width: 0; } .file button:hover, .file button:focus { color: #ccff33; }
button.mark:hover, button.mark:focus { background: #262b36; color: #ccff33; } button.mark:disabled { color: #6a7282; }
button.go { background: #ccff33; color: #11141b; border: none; border-radius: 8px; font-weight: bold; padding: 5px 14px; box-shadow: none; text-shadow: none; }
button.go:hover, button.go:focus { background: #dcff70; } button.go:disabled { background: #3a4150; color: #9aa1ad; }
"""

def markup(t):
    t = html.escape(t.strip(), quote=False); t = re.sub(r"\*\*(.+?)\*\*|`([^`]+)`", lambda m: f"<b>{m[1] or m[2]}</b>", t)
    t = re.sub(r"^#+ *(.+)$", r"<b>\1</b>", t, flags=re.M); t = re.sub(r"^[-*] ", "•  ", t, flags=re.M)
    return re.sub(r"\[([^\]\n]+)\]\((https://[^\s()\"<>]+)\)", r'<a href="\2">\1</a>', t)

def label(text="", css=None):
    l = Gtk.Label(xalign=0, wrap=True, selectable=True, wrap_mode=Pango.WrapMode.WORD_CHAR); l.set_can_focus(False); l.set_markup(markup(text))
    if css: l.get_style_context().add_class(css)
    return l

def button(text, do, css=None):
    b = Gtk.Button(label=text); b.connect("clicked", lambda *_: do())
    if css: b.get_style_context().add_class(css)
    return b

class View(Gtk.Window):
    """The chat as a window. Where it stands is Dock's business."""
    def __init__(self, away):
        super().__init__(title="Show Me", decorated=False, default_width=340, default_height=600)
        self.away = away; self.talk = None; self.set_type_hint(Gdk.WindowTypeHint.UTILITY); self.set_skip_taskbar_hint(True)
        top = Gtk.Box(); top.get_style_context().add_class("top"); self.name = Gtk.Label(xalign=0); top.pack_start(self.name, True, True, 0)
        self.voice = button("Voice on", lambda: self.do("voice"))
        for b in (button("New", lambda: self.do("new")), self.voice, button("Close", self.away)): top.pack_start(b, False, False, 0)
        self.modes = {}; pick = Gtk.Box(homogeneous=True, margin=12, margin_top=4, margin_bottom=0); pick.get_style_context().add_class("modes")
        for m, name, tip in (("human", "Human mode", "You are shown how. You make it and tune it."), ("slop", "Slop mode", "It is made for you.")):
            b = self.modes[m] = button(name, lambda m=m: self.do("mode", mode=m)); b.set_tooltip_text(tip); pick.pack_start(b, True, True, 0)
        self.agents = {}; who = Gtk.Box(homogeneous=True, margin=12, margin_top=4, margin_bottom=0); who.get_style_context().add_class("modes")
        for a in AGENTS.values(): b = self.agents[a.key] = button(a.name, lambda a=a: self.do("agent", agent=a.key)); b.set_tooltip_text(f"{a.name} answers, from your own {a.name}."); who.pack_start(b, True, True, 0)
        self.page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12, margin=14); self.live = label(); self.status = label(css="faint")
        self.signin = button("Sign in", lambda: self.do("signin"), "go"); self.signin.set_halign(Gtk.Align.START)
        self.logs = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        for w in (self.logs, self.live, self.status, self.signin): self.page.pack_start(w, False, False, 0)
        self.scroll = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True); self.scroll.add(self.page)
        self.entry = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD_CHAR, accepts_tab=False, hexpand=True, valign=Gtk.Align.CENTER); self.entry.connect("key-press-event", self.key)
        self.entry.get_accessible().set_name("Your question"); self.entry.get_buffer().connect("changed", lambda *_: self.ready())
        hold = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True, max_content_height=110); hold.add(self.entry)
        self.go = button("Ask", self.send, "go"); self.go.set_valign(Gtk.Align.END)
        self.mark = button("Highlight a part…", self.point, "mark"); self.mark.set_tooltip_text("Drag a box around anything in the app to be told what it is, what it does and how to make it. Type a question first if you have one.")
        self.clip = button("Attach…", lambda: self.do("browse"), "mark"); self.clip.set_tooltip_text("Pictures, videos or other files to go with your question. You can also paste one with Ctrl+V, or drop it anywhere on this panel.")
        tools = Gtk.Box(spacing=8, margin_start=12); tools.pack_start(self.mark, False, False, 0); tools.pack_start(self.clip, False, False, 0)
        self.held = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4); self.held.get_style_context().add_class("files"); self.shown = self.drew = None
        self.entry.connect("paste-clipboard", self.paste); self.entry.drag_dest_unset()  # the whole panel takes files instead
        self.drag_dest_set(Gtk.DestDefaults.ALL, [], Gdk.DragAction.COPY); self.drag_dest_add_uri_targets(); self.drag_dest_add_image_targets(); self.connect("drag-data-received", self.dropped)
        row = Gtk.Box(spacing=8, margin=12, margin_top=4); row.get_style_context().add_class("ask"); row.pack_start(hold, True, True, 0); row.pack_start(self.go, False, False, 0)
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        for w, grow in ((top, False), (pick, False), (who, False), (self.scroll, True), (tools, False), (self.held, False), (row, False)): col.pack_start(w, grow, grow, 0)
        self.add(col); col.show_all(); self.connect("delete-event", lambda *_: self.away() or True)
        self.connect("key-press-event", lambda _, e: e.keyval == Gdk.KEY_Escape and (self.away() or True)); self.xid = None

    def do(self, op, **k): self.talk.do(op, **k)
    def something(self): return self.entry.get_buffer().get_char_count() > 0 or bool(self.talk.files)
    def ready(self): self.go.set_label(("Ask" if self.something() or not self.talk.next else "Next") if not self.talk.busy else "Send" if self.something() else "Stop"); self.mark.set_sensitive(not self.talk.busy); self.go.set_sensitive(self.talk.busy or self.something() or self.talk.next); self.go.set_tooltip_text("Done with this step, or want the next one? No need to type it." if self.go.get_label() == "Next" else None)
    def send(self):
        if self.talk.busy and not self.something(): return self.do("stop")
        b = self.entry.get_buffer(); t = b.get_text(*b.get_bounds(), False); b.set_text(""); self.do("ask", text=t)
    def paste(self, w):
        """A copied picture or file becomes an attachment; words are pasted as always."""
        c = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        if c.wait_is_uris_available() or c.wait_is_image_available() and not c.wait_is_text_available(): w.stop_emission_by_name("paste-clipboard"); self.do("paste")
    def dropped(self, _, ctx, x, y, data, info, when):
        here = [p for p in (Gio.File.new_for_uri(u).get_path() for u in data.get_uris() or []) if p]; p = None if here else data.get_pixbuf()
        if here: self.do("attach", files=here)
        elif p: f = os.path.join(server.shared(), "Pasted", time.strftime("Dropped %Y-%m-%d %H.%M.%S.png")); os.makedirs(os.path.dirname(f), exist_ok=True); p.savev(f, "png", [], []); self.talk.attach([f], True)
        else: self.talk.note("That could not be taken from there. Copy the picture and paste it here instead.")
    def files(self, t):
        """What will go with the next question, each with a small picture and a button to take it off."""
        now = [(f["file"], f["seen"] is not None) for f in t.files]
        if now == self.shown: return
        self.shown = now
        for w in self.held.get_children(): w.destroy()
        for i, f in enumerate(t.files):
            b = Gtk.Box(spacing=8); b.get_style_context().add_class("file")
            if f["seen"]:
                try: l = GdkPixbuf.PixbufLoader(); l.write(f["seen"][len(f["seen"]) // 2][0]); l.close(); p = l.get_pixbuf(); k = min(56 / p.get_width(), 36 / p.get_height()); b.pack_start(Gtk.Image.new_from_pixbuf(p.scale_simple(max(1, int(p.get_width() * k)), max(1, int(p.get_height() * k)), GdkPixbuf.InterpType.BILINEAR)), False, False, 0)
                except GLib.Error: pass
            name = Gtk.Label(label=f["name"], xalign=0, ellipsize=Pango.EllipsizeMode.MIDDLE, margin_start=4); name.set_tooltip_text(f["file"]); b.pack_start(name, True, True, 0)
            off = button("✕", lambda i=i: self.do("detach", i=i)); off.get_accessible().set_name(f"Remove {f['name']}"); off.set_tooltip_text("Remove"); b.pack_start(off, False, False, 0); self.held.pack_start(b, False, False, 0)
        self.held.show_all()
    def words(self): b = self.entry.get_buffer(); return b.get_text(*b.get_bounds(), False)
    def point(self): self.drew = (self.talk, self.talk.took, self.words()); self.do("point", text=self.drew[2])  # the draft stays until a part was chosen
    def key(self, _, e):
        if e.keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not e.state & Gdk.ModifierType.SHIFT_MASK:
            if self.something(): self.send()
            return True

    def draw(self, t):
        self.talk = t; self.files(t)
        if self.drew and self.drew[0] is t and t.took != self.drew[1]:
            if self.words() == self.drew[2]: self.entry.get_buffer().set_text("")
            self.drew = None
        for w in self.logs.get_children(): w.destroy()
        if not t.log: self.logs.pack_start(label(t.hello, "faint"), False, False, 0)
        last = max((n for n, (k, _) in enumerate(t.log) if k == "plan"), default=-1)
        for n, (kind, what) in enumerate(t.log):
            if kind != "plan":
                b = Gtk.Box(); b.pack_start(label(what), True, True, 0); b.get_style_context().add_class("said")
                if kind == "me": b.get_style_context().add_class("mine"); b.set_margin_start(40)
            else:
                b = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2); b.get_style_context().add_class("plan")
                b.pack_start(label(what.get("title", ""), "name"), False, False, 0); b.pack_start(label("What you do", "faint"), False, False, 0)
                for i, s in enumerate(what.get("items", []), 1):
                    c = Gtk.CheckButton(active=i in what.get("ticks", [])); c.add(Gtk.Label(label=s, xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)); c.get_style_context().add_class("item")
                    if n == last and i in t.on: c.get_style_context().add_class("on")
                    c.connect("toggled", lambda _, i=i, n=n: t.tick(i, n)); b.pack_start(c, False, False, 0)
            self.logs.pack_start(b, False, False, 0)
        self.logs.show_all(); self.live.set_markup(markup(t.partial)); self.live.set_visible(bool(t.partial.strip())); self.status.set_text(t.status); self.status.set_visible(bool(t.status))
        for m, b in self.modes.items(): (b.get_style_context().add_class if m == server.prefs()["mode"] else b.get_style_context().remove_class)("chosen")
        for a, b in self.agents.items(): (b.get_style_context().add_class if a == t.kind.key else b.get_style_context().remove_class)("chosen")
        self.mark.set_visible(t.app != START); self.signin.set_visible(t.signin); self.signin.set_label(t.sign_label); self.name.set_text(NAMES[t.app]); self.voice.set_label("Voice on" if server.prefs()["speak"] else "Voice off"); self.ready()
        def down(): a = self.scroll.get_vadjustment(); a.set_value(a.get_upper())
        GLib.timeout_add(40, lambda: (down(), False)[1])

    # what Dock asks for
    def put(self, x, y, w, h): self.move(x, y); self.resize(w, h)
    def open(self, xid, focus=True):
        """It belongs to the app's window: above it, away with it, back with it. Without focus the person stays in the app."""
        self.realize(); w = self.get_window(); host = GdkX11.X11Window.foreign_new_for_display(Gdk.Display.get_default(), xid) if xid else None
        w.set_transient_for(host) if host else Gdk.property_delete(w, Gdk.Atom.intern("WM_TRANSIENT_FOR", False))  # no app open: a window of its own
        self.set_focus_on_map(focus); self.show()
        if focus: w.focus(GdkX11.x11_get_server_time(w)); self.entry.grab_focus()
    def close(self): self.hide()
    def in_front(self): return self.is_active()

def area(xid=None):
    """The part of the app's screen that windows may use."""
    d = Gdk.Display.get_default(); m = None
    if xid:
        w = GdkX11.X11Window.foreign_new_for_display(d, xid); m = w and d.get_monitor_at_window(w)
    a = (m or d.get_primary_monitor() or d.get_monitor(0)).get_workarea(); return a.x, a.y, a.width, a.height

class Pick(Gtk.Window):
    """Lies over the app for one drag: the window as it is now, dimmed except for the box being drawn."""
    def __init__(self, xid, done):
        super().__init__(type=Gtk.WindowType.TOPLEVEL, decorated=False, title="Highlight a part"); self.done = done; self.a = self.b = None; d = Gdk.Display.get_default()
        host = GdkX11.X11Window.foreign_new_for_display(d, xid); _, x, y = host.get_origin(); w, h = host.get_width(), host.get_height(); self.pic = Gdk.pixbuf_get_from_window(host, 0, 0, w, h)
        if not self.pic: return later(done, None, None, None)
        self.set_type_hint(Gdk.WindowTypeHint.UTILITY); self.set_skip_taskbar_hint(True); self.set_app_paintable(True); self.set_default_size(w, h); self.set_resizable(True); self.move(x, y)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.POINTER_MOTION_MASK)
        self.connect("draw", self.paint); self.connect("button-press-event", self.press); self.connect("motion-notify-event", self.drag); self.connect("button-release-event", self.release)
        self.connect("key-press-event", lambda _, e: e.keyval == Gdk.KEY_Escape and (self.end() or True)); self.connect("focus-out-event", self.left); self.born = time.monotonic()
        self.realize(); g = self.get_window(); g.set_transient_for(host); self.show_all(); g.move_resize(x, y, w, h); g.focus(GdkX11.x11_get_server_time(g)); g.set_cursor(Gdk.Cursor.new_from_name(d, "crosshair"))
    def left(self, *_):
        """They went elsewhere: give up. Right at the start it is only the app taking the focus back."""
        if self.a or not self.done: return
        if time.monotonic() - self.born > 1.5: return self.end()
        GLib.timeout_add(80, lambda: (self.done and (self.get_window().raise_(), self.get_window().focus(GdkX11.x11_get_server_time(self.get_window()))), False)[1])
    def box(self): (a, b), (c, d) = self.a, self.b; return [min(a, c), min(b, d), abs(a - c), abs(b - d)]
    def press(self, _, e): self.a = self.b = (e.x, e.y); return True
    def drag(self, _, e):
        if self.a: self.b = (e.x, e.y); self.queue_draw()
    def release(self, _, e):
        if not self.a: return
        self.b = (e.x, e.y); x, y, w, h = self.box(); W, H = self.pic.get_width(), self.pic.get_height()
        if w < 8 and h < 8: x, y, w, h = x - 60, y - 60, 120, 120  # a click instead of a drag
        x, y = max(0, int(x)), max(0, int(y)); w, h = int(max(4, min(w, W - x))), int(max(4, min(h, H - y))); self.end([x, y, w, h])
    def paint(self, _, c):
        Gdk.cairo_set_source_pixbuf(c, self.pic, 0, 0); c.paint(); c.set_source_rgba(.05, .06, .09, .45); c.paint()
        if self.a:
            x, y, w, h = self.box(); c.rectangle(x, y, w, h); Gdk.cairo_set_source_pixbuf(c, self.pic, 0, 0); c.fill()
            for wide, col in ((6, (.05, .06, .09)), (2.5, (.8, 1, .2))): c.rectangle(x, y, w, h); c.set_line_width(wide); c.set_source_rgb(*col); c.stroke()
        return True
    def end(self, box=None):
        done, self.done = self.done, None
        if not done: return
        self.destroy()
        if not box: return later(done, None, None, None)
        from gi.repository import GdkPixbuf; x, y, w, h = box
        def png(p, side, most=1):
            k = min(most, side / max(p.get_width(), p.get_height())); return p.scale_simple(max(1, int(p.get_width() * k)), max(1, int(p.get_height() * k)), GdkPixbuf.InterpType.BILINEAR).save_to_bufferv("png", [], [])[1]
        part = png(self.pic.new_subpixbuf(x, y, w, h), 1000, 3); s = Gdk.cairo_surface_create_from_pixbuf(self.pic, 1, None); import cairo; c = cairo.Context(s); c.set_source_rgb(.8, 1, .2); c.set_line_width(4); c.rectangle(x - 2, y - 2, w + 4, h + 4); c.stroke()
        later(done, box, part, png(Gdk.pixbuf_get_from_surface(s, 0, 0, self.pic.get_width(), self.pic.get_height()), 1300))
picks = []
def pick(xid, done): picks[:] = [Pick(xid, done)]

def later(f, *a, **k): GLib.idle_add(lambda: (f(*a, **k), False)[1])
def every(ms, f):
    def go():
        try: return f() is not False
        except Exception: traceback.print_exc(); return True  # one bad moment must not stop it for good
    GLib.timeout_add(ms, go)
def run():
    c = Gtk.CssProvider(); c.load_from_data(CSS); Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), c, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM, Gtk.main_quit); Gtk.main()
def quit(): Gtk.main_quit()
def message(title, text):
    d = Gtk.MessageDialog(message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK, text=title, secondary_text=text); d.run(); d.destroy()
