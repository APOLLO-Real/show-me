"""The chat window on Windows, made of Windows' own text fields."""
import ctypes as C, ctypes.wintypes as W, os, re
import server, win, winui
from win import P, user
from winui import every, gdi, later, quit
from agents import AGENTS
from handover import START
from talk import NAMES

def rgb(h): return int(h[4:6] + h[2:4] + h[:2], 16)
GROUND, TEXT, FAINT, LIME, FIELD, KEY = "11141b", "f1f0ea", "aeb4bf", "ccff33", "1f2430", "262b36"
class NMHDR(C.Structure): _fields_ = [("h", W.HWND), ("id", C.c_size_t), ("code", W.UINT)]
class FILTER(C.Structure): _pack_ = 4; _fields_ = [("head", NMHDR), ("msg", W.UINT), ("w", W.WPARAM), ("l", W.LPARAM)]  # richedit.h packs this one
class SETTEXT(C.Structure): _fields_ = [("flags", W.DWORD), ("page", W.UINT)]
class DRAW(C.Structure): _fields_ = [("type", W.UINT), ("id", W.UINT), ("item", W.UINT), ("act", W.UINT), ("state", W.UINT), ("h", W.HWND), ("dc", P), ("rc", W.RECT), ("data", C.c_size_t)]
class MONITOR(C.Structure): _fields_ = [("size", W.DWORD), ("all", W.RECT), ("work", W.RECT), ("flags", W.DWORD)]
shell = C.WinDLL("shell32"); win.sig(shell, "DragAcceptFiles", None, W.HWND, W.BOOL); win.sig(shell, "DragQueryFileW", W.UINT, P, W.UINT, P, W.UINT); win.sig(shell, "DragFinish", None, P); win.sig(user, "IsClipboardFormatAvailable", W.BOOL, W.UINT)
win.sig(user, "MonitorFromWindow", P, W.HWND, W.DWORD); win.sig(user, "GetMonitorInfoW", W.BOOL, P, P)

def area(hwnd=None):
    m = MONITOR(size=C.sizeof(MONITOR)); user.GetMonitorInfoW(P(user.MonitorFromWindow(hwnd, 1)), C.byref(m)); r = m.work; return r.left, r.top, r.right - r.left, r.bottom - r.top

class Rtf:
    """Text with colours for a rich text field, counting characters as the field does."""
    def __init__(self, k): self.k = k; self.out = []; self.n = 0
    def esc(self, t):
        b = t.encode("utf-16-le")
        for i in range(0, len(b), 2):
            u = b[i] | b[i + 1] << 8; c = chr(u); yield "\\par\n" if c == "\n" else "\\" + c if c in "\\{}" else c if 32 <= u < 127 else f"\\u{u if u < 32768 else u - 65536}?"
    def put(self, t, col=1, size=14, bold=False, on=0, font=0): self.n += len(t.encode("utf-16-le")) // 2; self.out.append(f"{{\\cf{col}\\highlight{on}\\fs{round(size * 1.5)}{chr(92) + ('b' if bold else 'b0')}{chr(92)}f{font} {''.join(self.esc(t))}}}")
    def rich(self, t, **k):
        t = re.sub(r"^#+ *(.+)$", r"**\1**", t.strip(), flags=re.M); t = re.sub(r"^[-*] ", "•  ", t, flags=re.M)
        for i, part in enumerate(re.split(r"\*\*(.+?)\*\*|`([^`]+)`", t)):
            if part: self.put(part, bold=i % 3 != 0, **k)
    def text(self):
        table = "".join(f"\\red{int(c[:2], 16)}\\green{int(c[2:4], 16)}\\blue{int(c[4:], 16)};" for c in (TEXT, FAINT, LIME, "303a14", KEY))
        return "{\\rtf1\\ansi\\deff0{\\fonttbl{\\f0 Segoe UI;}{\\f1 Segoe UI Symbol;}}{\\colortbl ;" + table + "}\\f0\\sl264\\slmult1 " + "".join(self.out) + "}"

class View:
    """The chat as a window. Where it stands is Dock's business."""
    def __init__(self, away):
        self.away = away; self.talk = None; self.rows = []; self.shown = False; self.host = None; self.size = (340, 600); self.k = 1; self.hot = None
        C.WinDLL("msftedit.dll"); self.brush = gdi.CreateSolidBrush(rgb(GROUND))
        self.h = winui.window("show-me-chat", self.proc, 0x82000000, 0x80, title="Show Me", brush=self.brush)  # a popup, not on the task bar
        def child(cls, style, id, text=""): return user.CreateWindowExW(0, cls, text, 0x50000000 | style, 0, 0, 1, 1, self.h, P(id), None, None)
        self.log = child("RICHEDIT50W", 0x00200004 | 0x0800 | 0x0100, 1); self.entry = child("RICHEDIT50W", 0x00010004 | 0x0040, 2, "")
        self.b = {n: child("BUTTON", 0x0001000B, 10 + i, t) for i, (n, t) in enumerate((("new", "New"), ("voice", "Voice on"), ("close", "Close"), ("go", "Ask"), ("signin", "Sign in"), ("human", "Human mode"), ("slop", "Slop mode"), ("mark", "Highlight a part…"), ("browse", "Attach…"), ("detach", ""), *((a.key, a.name) for a in AGENTS.values())))}; self.names = {10 + i: n for i, n in enumerate(self.b)}
        for h, c in ((self.log, GROUND), (self.entry, FIELD)): self.msg(h, 0x0443, 0, rgb(c))
        self.msg(self.log, 0x0445, 0, 0x00020000); self.msg(self.entry, 0x0445, 0, 0x00010001); every(150, self.keep_near)
        ole = C.WinDLL("ole32"); [ole.RevokeDragDrop(W.HWND(h)) for h in (self.log, self.entry)]; shell.DragAcceptFiles(self.h, True)  # the whole panel takes files
        self.fonts()

    def msg(self, h, m, w=0, l=0): return user.SendMessageW(h, m, w, l)
    def fonts(self):
        f = lambda px, bold=400: gdi.CreateFontW(-round(px * self.k), 0, 0, 0, bold, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI"); self.f, self.fb = f(13), f(13, 700); self.fe = f(14)
        self.msg(self.entry, 0x30, self.fe or 0, 1); self.colour()
    def colour(self):
        class FORMAT(C.Structure): _fields_ = [("size", W.UINT), ("mask", W.DWORD), ("fx", W.DWORD), ("h", W.LONG), ("off", W.LONG), ("col", W.DWORD), ("set", C.c_ubyte), ("pitch", C.c_ubyte), ("face", W.WCHAR * 32), ("rest", C.c_ubyte * 24)]
        f = FORMAT(size=116, mask=0x40000000, col=rgb(TEXT)); self.msg(self.entry, 0x0444, 4, C.addressof(f)); self.msg(self.entry, 0x0444, 0, C.addressof(f))

    # ---- what the person does
    drew = None
    def words(self): b = C.create_unicode_buffer(8192); user.GetWindowTextW.argtypes = [W.HWND, W.LPWSTR, C.c_int]; user.GetWindowTextW(self.entry, b, 8192); return b.value.replace("\r\n", "\n").replace("\r", "\n")
    def send(self):
        t = self.words()
        if self.talk.busy and not t.strip() and not self.talk.files: return self.talk.do("stop")
        if t.strip() or self.talk.files or self.talk.next: self.msg(self.entry, 0x0C, 0, 0); self.colour(); self.talk.do("ask", text=t)
    def act(self, t): return ("Next" if t.next and not self.words().strip() and not t.files else "Ask") if not t.busy else "Send" if self.words().strip() or t.files else "Stop"
    def label(self):
        """The button says Send as soon as there is something to send."""
        if not self.talk: return
        t = self.act(self.talk); w = C.create_unicode_buffer(64); user.GetWindowTextW(self.b["go"], w, 64)
        if w.value != t: new = C.create_unicode_buffer(t); self.msg(self.b["go"], 0x0C, 0, C.addressof(new)); user.InvalidateRect(self.b["go"], None, True)
    def point(self):
        if self.talk.busy: return
        self.drew = (self.talk, self.talk.took, self.words()); self.talk.do("point", text=self.drew[2])  # the draft stays until a part was chosen
    def press(self, name): {"mark": self.point, "close": self.away, "go": self.send, "human": lambda: self.talk.do("mode", mode="human"), "slop": lambda: self.talk.do("mode", mode="slop"), **{a: lambda a=a: self.talk.do("agent", agent=a) for a in AGENTS}}.get(name, lambda: self.talk.do(name))()

    def proc(self, h, m, w, l):
        if m == 0x111 and (w >> 16) == 0 and (w & 0xFFFF) in self.names: later(self.press, self.names[w & 0xFFFF]); return 0
        if m == 0x2B: self.paint_button(C.cast(l, C.POINTER(DRAW)).contents); return 1
        if m == 0x4E:
            n = C.cast(l, C.POINTER(FILTER)).contents
            if n.head.code != 0x0700: return 0
            if n.head.h == self.entry and n.msg in (0x101, 0x102): later(self.label)
            if n.head.h == self.entry and n.msg == 0x100 and n.w == 13 and not user.GetAsyncKeyState(0x10) & 0x8000:
                if self.words().strip() or self.talk.files: later(self.send)
                return 1
            if n.head.h == self.entry and n.msg == 0x100 and n.w == 0x56 and user.GetKeyState(0x11) & 0x8000 and not user.GetKeyState(0x12) & 0x8000:
                has = user.IsClipboardFormatAvailable  # copied files, or a picture without words, become an attachment
                if has(15) or (has(8) or has(17)) and not has(13): later(self.talk.do, "paste"); return 1
            if n.msg == 0x100 and n.w == 27: later(self.away); return 1
            if n.head.h == self.log and n.msg == 0x202:
                at = W.POINT(C.c_short(n.l & 0xFFFF).value, C.c_short(n.l >> 16 & 0xFFFF).value); i = self.msg(self.log, 0x00D7, 0, C.addressof(at))
                for a, b, entry, item in self.rows:
                    if a <= i < b: later(self.talk.tick, item, entry); break
            return 0
        if m == 0x233:
            got = []
            for i in range(shell.DragQueryFileW(P(w), 0xFFFFFFFF, None, 0)): b = C.create_unicode_buffer(1024); shell.DragQueryFileW(P(w), i, C.addressof(b), 1024); got.append(b.value)
            shell.DragFinish(P(w)); later(self.talk.do, "attach", files=got); return 0
        if m == 0x10: later(self.away); return 0
        if m == 0x14:
            r = W.RECT(); user.GetClientRect(h, C.byref(r)); user.FillRect(P(w), C.byref(r), P(self.brush)); return 1
        if m == 0x05 and l and hasattr(self, "b"): self.lay(l & 0xFFFF, l >> 16 & 0xFFFF)

    def held(self, t):
        names = [f["name"] for f in t.files]; n = names[0] if names else ""; n = n if len(n) < 27 else n[:14] + "…" + n[-11:]
        return "×  " + n + (f"  and {len(names) - 1} more" if len(names) > 1 else "") if names else ""
    def paint_button(self, d):
        n = self.names[d.id]; main = n in ("go", "signin"); chosen = n == server.prefs()["mode"] or bool(self.talk) and n == self.talk.kind.key; down = d.state & 1; dead = n == "go" and not self.talk
        user.FillRect(P(d.dc), C.byref(d.rc), P(self.brush)); col = LIME if main else "3a4150" if chosen else KEY if down or d.state & 0x10 or n in ("detach", "mark", "browse") else GROUND
        b = gdi.CreateSolidBrush(rgb("dcff70" if main and (down or d.state & 0x10) else col)); old = gdi.SelectObject(P(d.dc), P(b)); pen = gdi.SelectObject(P(d.dc), P(gdi.GetStockObject(8)))
        r = d.rc; q = round(14 * self.k); gdi.RoundRect(P(d.dc), r.left, r.top, r.right + 1, r.bottom + 1, q, q); gdi.SelectObject(P(d.dc), P(old)); gdi.DeleteObject(P(b)); gdi.SelectObject(P(d.dc), P(pen))
        t = C.create_unicode_buffer(64); user.GetWindowTextW(d.h, t, 64); f = gdi.SelectObject(P(d.dc), P(self.fb if main or chosen else self.f)); gdi.SetBkMode(P(d.dc), 1); gdi.SetTextColor(P(d.dc), rgb(GROUND if main else LIME if chosen else FAINT)); user.DrawTextW(P(d.dc), t.value, -1, C.byref(r), 0x825); gdi.SelectObject(P(d.dc), P(f))

    def lay(self, w, h):
        k = self.k; z = lambda c, x, y, a, b: user.SetWindowPos(c, None, round(x), round(y), round(a), round(b), 0x14); sign = bool(self.talk and self.talk.signin); foot = 118 * k; held = 38 * k if self.talk and self.talk.files else 0; extra = held + (42 * k if sign else 0)
        x = w - 8 * k
        for n, wide in (("close", 50), ("voice", 72), ("new", 46)): x -= wide * k; z(self.b[n], x, 6 * k, wide * k, 28 * k)
        half = (w - 24 * k) / 2; z(self.b["human"], 12 * k, 38 * k, half, 30 * k); z(self.b["slop"], 12 * k + half, 38 * k, half, 30 * k)
        third = (w - 24 * k) / 3
        for i, a in enumerate(AGENTS): z(self.b[a], 12 * k + i * third, 72 * k, third, 30 * k)
        user.ShowWindow(self.b["mark"], 0 if self.talk and self.talk.app == START else 5)
        z(self.log, 12 * k, 110 * k, w - 14 * k, h - 110 * k - foot - extra - 12 * k); z(self.b["mark"], 12 * k, h - foot - 4 * k, 140 * k, 32 * k); z(self.b["browse"], (12 if self.talk and self.talk.app == START else 158) * k, h - foot - 4 * k, 84 * k, 32 * k); z(self.b["detach"], 12 * k, h - foot - 38 * k, w - 24 * k, 30 * k); user.ShowWindow(self.b["detach"], 5 if held else 0); z(self.entry, 12 * k, h - 82 * k, w - 24 * k - 62 * k, 70 * k); z(self.b["go"], w - 68 * k, h - 12 * k - 34 * k, 56 * k, 34 * k)
        z(self.b["signin"], 12 * k, h - foot - extra - 4 * k, 150 * k, 32 * k); user.ShowWindow(self.b["signin"], 5 if sign else 0)

    # ---- what it shows
    def draw(self, t):
        if self.drew and self.drew[0] is t and t.took != self.drew[1]:
            if self.words() == self.drew[2]: self.msg(self.entry, 0x0C, 0, 0); self.colour()
            self.drew = None
        self.talk = t; r = Rtf(self.k); self.rows = []; last = max((n for n, (kind, _) in enumerate(t.log) if kind == "plan"), default=-1)
        r.put(NAMES[t.app] + "\n\n", 2, 13)
        if not t.log: r.put(t.hello, 2)
        for n, (kind, what) in enumerate(t.log):
            if kind == "me": r.put("You  ", 2, 12); [(i and r.put("▣", on=5, font=1), r.put(x, on=5)) for i, x in enumerate(what.split("▣"))]
            elif kind == "claude": r.rich(what)
            else:
                r.put(what.get("title", "") + "\n", 3, 16, True); r.put("What you do. Click a line to tick it.", 2, 12)
                for i, s in enumerate(what.get("items", []), 1):
                    a = r.n; now = n == last and i in t.on; r.put("\n"); look = dict(col=3 if now or i in what.get("ticks", []) else 1, on=4 if now else 0); r.put("▶" if now else "☑" if i in what.get("ticks", []) else "☐", font=1, **look); r.put("  " + s, 3 if now else 1, bold=now, on=4 if now else 0); self.rows.append((a + 1, r.n + 1, n, i))
            r.put("\n\n", size=9)
        if t.partial.strip(): r.rich(t.partial); r.put("\n\n", size=9)
        if t.status: r.put(t.status, 2, 13)
        b = r.text().encode("ascii"); s = SETTEXT(0, 0); self.msg(self.log, 0x0461, C.addressof(s), C.cast(C.c_char_p(b), P).value); self.msg(self.log, 0x0115, 7, 0)
        for n, text in (("voice", "Voice on" if server.prefs()["speak"] else "Voice off"), ("go", self.act(t)), ("signin", t.sign_label), ("detach", self.held(t))):
            w = C.create_unicode_buffer(64); user.GetWindowTextW(self.b[n], w, 64)
            if w.value != text: new = C.create_unicode_buffer(text); self.msg(self.b[n], 0x0C, 0, C.addressof(new)); user.InvalidateRect(self.b[n], None, True)
        for n in ("human", "slop", *AGENTS): user.InvalidateRect(self.b[n], None, True)
        self.lay(*self.size)

    # ---- what Dock asks for
    def put(self, x, y, w, h):
        new = self.size != (w, h); self.size = (w, h); user.SetWindowPos(self.h, None, x, y, w, h, 0x14)
        if new: self.lay(w, h); user.RedrawWindow(self.h, None, None, 0x85)  # with everything in it
    def open(self, xid, focus=True):
        self.host = xid
        try: k = max(1, user.GetDpiForWindow(W.HWND(xid or self.h)) / 96)
        except AttributeError: k = 1
        if k != self.k: self.k = k; self.fonts()
        self.shown = True; user.ShowWindow(self.h, 5 if focus else 8)
        if focus: user.SetForegroundWindow(self.h); user.SetFocus(self.entry)
        elif user.GetForegroundWindow() == xid: user.SetWindowPos(self.h, None, 0, 0, 0, 0, 0x13)
    def close(self):
        mine = self.in_front(); self.shown = False; user.ShowWindow(self.h, 0)
        if mine and self.host and user.IsWindow(self.host): user.SetForegroundWindow(self.host)
    def in_front(self): return user.GetForegroundWindow() == self.h
    def keep_near(self):
        """Come forward and go down together with the app."""
        if not self.shown or not self.host: return
        if user.IsIconic(self.host): user.ShowWindow(self.h, 0)
        else:
            if not user.IsWindowVisible(self.h): user.ShowWindow(self.h, 8)
            f = user.GetForegroundWindow()
            if f == self.host and self.hot != f: user.SetWindowPos(self.h, None, 0, 0, 0, 0, 0x13)
            if f == self.h and self.hot != f: user.SetWindowPos(self.host, W.HWND(self.h), 0, 0, 0, 0, 0x13)
            self.hot = f

class PAINT(C.Structure): _fields_ = [("dc", P), ("erase", W.BOOL), ("rc", W.RECT), ("a", W.BOOL), ("b", W.BOOL), ("rest", C.c_ubyte * 32)]
class Pick:
    """Lies over the app for one drag: the window as it is now, dimmed except for the box being drawn."""
    def __init__(self, hwnd, done):
        self.done = done; self.a = self.b = None; self.im = winui.picture(hwnd)
        if not self.im: return later(done, None, None, None)
        from PIL import Image
        x, y, w, h = win.client(hwnd); self.size = (w, h); self.dcs = []
        for im in (self.im, Image.blend(self.im, Image.new("RGB", self.im.size, (13, 15, 23)), .45)): dc, hb, bits = winui.bitmap(w, h); data = im.convert("RGBA").tobytes("raw", "BGRA"); C.memmove(bits, data, len(data)); self.dcs.append((dc, hb))
        dc, hb, _ = winui.bitmap(w, h); self.dcs.append((dc, hb))  # put together here, then shown at once
        Pick.now = self  # Windows keeps the first handler it was given for this kind of window
        self.h = winui.window("show-me-pick", lambda *a: Pick.now.proc(*a), 0x80000000, 0x80, owner=hwnd, title="Highlight a part"); user.SetWindowPos(self.h, None, x, y, w, h, 0x04); user.ShowWindow(self.h, 5); user.SetForegroundWindow(self.h); user.SetFocus(self.h)
    def box(self): (a, b), (c, d) = self.a, self.b; return [min(a, c), min(b, d), abs(a - c), abs(b - d)]
    def proc(self, h, m, w, l):
        at = (C.c_short(l & 0xFFFF).value, C.c_short(l >> 16 & 0xFFFF).value)
        if m == 0x14: return 1
        if m == 0x20: user.SetCursor(P(user.LoadCursorW(None, P(32515)))); return 1
        if m == 0x201: self.a = self.b = at; user.SetCapture(h); return 0
        if m == 0x200 and self.a: self.b = at; user.InvalidateRect(h, None, False); return 0
        if m == 0x202 and self.a:
            self.b = at; x, y, bw, bh = self.box(); user.ReleaseCapture(); W_, H_ = self.size
            if bw < 8 and bh < 8: x, y, bw, bh = x - 60, y - 60, 120, 120  # a click instead of a drag
            x, y = max(0, x), max(0, y); later(self.end, [x, y, max(4, min(bw, W_ - x)), max(4, min(bh, H_ - y))]); return 0
        if m == 0x100 and w == 27 or m == 0x08 and not self.a: later(self.end); return 0
        if m == 0x0F: self.paint(h); return 0
    def paint(self, h):
        p = PAINT(); dc = user.BeginPaint(h, C.byref(p)); w, hh = self.size; bright, dim, both = (d for d, _ in self.dcs); gdi.BitBlt(P(both), 0, 0, w, hh, P(dim), 0, 0, 0xCC0020)
        if self.a:
            x, y, bw, bh = self.box(); gdi.BitBlt(P(both), x, y, bw, bh, P(bright), x, y, 0xCC0020)
            for out, col in ((4, GROUND), (2, LIME)):
                b = gdi.CreateSolidBrush(rgb(col))
                for r in ((x - out, y - out, x + bw + out, y), (x - out, y + bh, x + bw + out, y + bh + out), (x - out, y, x, y + bh), (x + bw, y, x + bw + out, y + bh)): q = W.RECT(*r); user.FillRect(P(both), C.byref(q), P(b))
                gdi.DeleteObject(P(b))
        gdi.BitBlt(P(dc), 0, 0, w, hh, P(both), 0, 0, 0xCC0020); user.EndPaint(h, C.byref(p))
    def end(self, box=None):
        done, self.done = self.done, None
        if not done: return
        user.DestroyWindow(self.h)
        for dc, hb in self.dcs: gdi.DeleteDC(P(dc)); gdi.DeleteObject(P(hb))
        if not box: return later(done, None, None, None)
        import io; from PIL import ImageDraw
        def png(im, side, most=1): k = min(most, side / max(im.size)); f = io.BytesIO(); im.resize((max(1, int(im.width * k)), max(1, int(im.height * k)))).save(f, "PNG"); return f.getvalue()
        x, y, w, h = box; part = png(self.im.crop((x, y, x + w, y + h)), 1000, 3); ImageDraw.Draw(self.im).rectangle((x - 4, y - 4, x + w + 3, y + h + 3), outline=(204, 255, 51), width=4); later(done, box, part, png(self.im, 1300))
win.sig(gdi, "BitBlt", W.BOOL, P, C.c_int, C.c_int, C.c_int, C.c_int, P, C.c_int, C.c_int, W.DWORD); win.sig(user, "SetCursor", P, P); win.sig(user, "SetCapture", W.HWND, W.HWND); win.sig(user, "ReleaseCapture", W.BOOL); win.sig(user, "DestroyWindow", W.BOOL, W.HWND)
picks = []
def pick(hwnd, done): picks[:] = [Pick(hwnd, done)]

def run(): winui.run(lambda e: print(f"{type(e).__name__}: {e}"))
def message(title, text): user.MessageBoxW(None, C.c_wchar_p(text), C.c_wchar_p(title), 0x40040)
