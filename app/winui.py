"""Plain Windows windows for show-me: a main loop, and see-through windows drawn with Pillow."""
import ctypes as C, ctypes.wintypes as W, heapq, itertools, threading, time
import win
from win import B, I, P, U, sig, user, kernel

gdi = C.WinDLL("gdi32", use_last_error=True); L = C.c_ssize_t
PROC = C.WINFUNCTYPE(L, W.HWND, U, W.WPARAM, W.LPARAM)
class CLASS(C.Structure): _fields_ = [("style", U), ("proc", PROC), ("a", I), ("b", I), ("inst", P), ("icon", P), ("cursor", P), ("brush", P), ("menu", W.LPCWSTR), ("name", W.LPCWSTR)]
class BLEND(C.Structure): _fields_ = [("op", C.c_ubyte), ("flags", C.c_ubyte), ("alpha", C.c_ubyte), ("fmt", C.c_ubyte)]
class BITMAP(C.Structure): _fields_ = [("size", W.DWORD), ("w", W.LONG), ("h", W.LONG), ("planes", W.WORD), ("bits", W.WORD), ("comp", W.DWORD), ("n", W.DWORD), ("x", W.LONG), ("y", W.LONG), ("used", W.DWORD), ("imp", W.DWORD)]
for a in (("RegisterClassW", W.ATOM, P), ("CreateWindowExW", W.HWND, W.DWORD, W.LPCWSTR, W.LPCWSTR, W.DWORD, I, I, I, I, W.HWND, P, P, P), ("DefWindowProcW", L, W.HWND, U, W.WPARAM, W.LPARAM), ("LoadCursorW", P, P, P),
          ("SendMessageW", L, W.HWND, U, W.WPARAM, W.LPARAM), ("SetWindowLongPtrW", L, W.HWND, I, L), ("GetDC", P, W.HWND), ("ReleaseDC", I, W.HWND, P), ("UpdateLayeredWindow", B, W.HWND, P, P, P, P, P, W.COLORREF, P, W.DWORD),
          ("PeekMessageW", B, P, W.HWND, U, U, U), ("TranslateMessage", B, P), ("DispatchMessageW", L, P), ("PostThreadMessageW", B, W.DWORD, U, W.WPARAM, W.LPARAM), ("MsgWaitForMultipleObjectsEx", W.DWORD, W.DWORD, P, W.DWORD, W.DWORD, W.DWORD),
          ("SetFocus", W.HWND, W.HWND), ("InvalidateRect", B, W.HWND, P, B), ("PrintWindow", B, W.HWND, P, U), ("FillRect", I, P, P, P), ("DrawTextW", I, P, W.LPCWSTR, I, P, U), ("BeginPaint", P, W.HWND, P), ("EndPaint", B, W.HWND, P), ("DestroyWindow", B, W.HWND)): sig(user, *a)
for a in (("CreateCompatibleDC", P, P), ("CreateDIBSection", P, P, P, U, P, P, W.DWORD), ("SelectObject", P, P, P), ("DeleteObject", B, P), ("DeleteDC", B, P), ("CreateSolidBrush", P, W.COLORREF), ("SetTextColor", W.COLORREF, P, W.COLORREF), ("SetBkMode", I, P, I),
          ("CreateFontW", P, I, I, I, I, I, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.DWORD, W.LPCWSTR), ("RoundRect", B, P, I, I, I, I, I, I), ("GetStockObject", P, I)): sig(gdi, *a)

# ---- main loop: jobs from any thread, timers, and Windows' messages
jobs, lock, count, me, on = [], threading.Lock(), itertools.count(), kernel.GetCurrentThreadId(), [True]
def after(ms, f):
    with lock: heapq.heappush(jobs, (time.monotonic() + ms / 1000, next(count), f))
    user.PostThreadMessageW(me, 0, 0, 0)
def later(f, *a, **k): after(0, lambda: f(*a, **k))
def every(ms, f):
    def go():
        more = True
        try: more = f() is not False
        finally: more and after(ms, go)
    after(ms, go)
def quit(): on[0] = False; user.PostThreadMessageW(me, 0, 0, 0)
def run(problem=None):
    m = W.MSG()
    while on[0]:
        now = time.monotonic(); due = []
        with lock:
            while jobs and jobs[0][0] <= now: due.append(heapq.heappop(jobs)[2])
            wait = 0 if due else min(1000, int((jobs[0][0] - now) * 1000) + 1) if jobs else 1000
        for f in due:
            try: f()
            except Exception as e:
                if not problem: raise
                problem(e)
        if not due: user.MsgWaitForMultipleObjectsEx(0, None, wait, 0x04FF, 4)
        while user.PeekMessageW(C.byref(m), None, 0, 0, 1): user.TranslateMessage(C.byref(m)); user.DispatchMessageW(C.byref(m))

kept = []  # Windows holds on to these; Python must not let go
def window(name, proc, style, ex, owner=None, title="", brush=None):
    def handle(h, msg, w, l):
        r = proc(h, msg, w, l); return user.DefWindowProcW(h, msg, w, l) if r is None else r
    p = PROC(handle); c = CLASS(proc=p, name=name, cursor=user.LoadCursorW(None, P(32512)), brush=brush); kept.extend((p, c)); user.RegisterClassW(C.byref(c))
    return user.CreateWindowExW(ex, name, title, style, 0, 0, 10, 10, owner, None, None, None)

def bitmap(w, h):
    """A picture both Windows and Python can write to: (dc, handle, memory)."""
    dc = gdi.CreateCompatibleDC(None); bits = P(); b = BITMAP(size=C.sizeof(BITMAP), w=w, h=-h, planes=1, bits=32)
    hb = gdi.CreateDIBSection(dc, C.byref(b), 0, C.byref(bits), None, 0); gdi.SelectObject(dc, hb); return dc, hb, bits

class Glass:
    """A see-through window showing one Pillow picture. Clicks fall through it unless press or drag is given."""
    def __init__(self, name, press=None, drag=None):
        self.press = press; self.drag = drag; self.down = False; self.shown = False; self.size = None
        self.h = window("show-me-" + name, self.proc, 0x80000000, 0x00080000 | 0x08000000 | 0x80 | (0 if press or drag else 0x20))
    def proc(self, h, msg, w, l):
        if msg == 0x21: return 3  # clicking never takes the front from the app
        if msg == 0x0202 and self.press: self.press(); return 0
        if self.drag and msg in (0x0200, 0x0201, 0x0202) and (self.down or msg == 0x0201):
            p = W.POINT(); user.GetCursorPos(C.byref(p)); self.down = msg != 0x0202
            if msg == 0x0201: user.SetCapture(self.h)
            if msg == 0x0202: user.ReleaseCapture()
            self.drag(p.x, p.y, {0x0201: "down", 0x0202: "up"}.get(msg, "move")); return 0
    def own(self, hwnd): user.SetWindowLongPtrW(self.h, -8, hwnd or 0)  # above that window, and behind whatever covers it
    def draw(self, im, x, y):
        w, h = im.size; dc, hb, bits = bitmap(w, h); r, g, b, a = im.split()
        from PIL import Image, ImageChops as IC
        data = Image.merge("RGBA", (IC.multiply(b, a), IC.multiply(g, a), IC.multiply(r, a), a)).tobytes(); C.memmove(bits, data, len(data))
        user.UpdateLayeredWindow(self.h, None, C.byref(W.POINT(int(x), int(y))), C.byref(W.SIZE(w, h)), dc, C.byref(W.POINT(0, 0)), 0, C.byref(BLEND(0, 0, 255, 1)), 2)
        gdi.DeleteDC(dc); gdi.DeleteObject(hb); self.show()
    def show(self):
        if not self.shown: self.shown = True; user.ShowWindow(self.h, 8)
    def move(self, x, y): user.SetWindowPos(self.h, None, int(x), int(y), 0, 0, 0x0015)
    def hide(self):
        if self.shown: self.shown = False; user.ShowWindow(self.h, 0)

def picture(hwnd):
    """What a window shows, even when others cover it."""
    from PIL import Image
    x, y, w, h = win.client(hwnd)
    if w < 1 or h < 1: return None
    dc, hb, bits = bitmap(w, h); ok = user.PrintWindow(hwnd, dc, 3); gdi.GdiFlush(); im = Image.frombytes("RGB", (w, h), C.string_at(bits, w * h * 4), "raw", "BGRX") if ok else None
    gdi.DeleteDC(dc); gdi.DeleteObject(hb); return im
