"""What show-me needs from the desktop, on Windows 10 and 11: windows, buttons, sound, where programs are."""
import ctypes as C, ctypes.wintypes as W, glob, os, re, shutil, subprocess, sys, threading, time, winreg, winsound

HERE = os.path.dirname(os.path.abspath(__file__))
LOCAL = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
DATA = os.environ.get("SHOW_ME_DATA") or os.path.join(LOCAL, "show-me")
RUN = os.path.join(DATA, "run")
exe = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
PYTHON = exe if os.path.exists(exe) else sys.executable
OVERLAY = [PYTHON, os.path.join(HERE, "winoverlay.py")]
VOICE = [PYTHON, "-W", "ignore", os.path.join(HERE, "voice.py")]
QUIET = {"creationflags": 0x08000000}                # no console window flashing up
APART = {"creationflags": 0x08000000 | 0x00000200}
BLENDER_CONFIG = os.path.join(os.environ.get("APPDATA", LOCAL), "Blender Foundation", "Blender")
TEST = bool(os.environ.get("SHOW_ME_TEST"))

user, kernel, dwm = C.WinDLL("user32", use_last_error=True), C.WinDLL("kernel32", use_last_error=True), C.WinDLL("dwmapi")
P, I, U, B = C.c_void_p, C.c_int, W.UINT, W.BOOL
def sig(lib, name, res, *args): f = getattr(lib, name); f.restype = res; f.argtypes = args; return f
EACH = C.WINFUNCTYPE(B, W.HWND, W.LPARAM)
for a in (("EnumWindows", B, EACH, W.LPARAM), ("IsWindowVisible", B, W.HWND), ("IsIconic", B, W.HWND), ("IsZoomed", B, W.HWND), ("IsWindow", B, W.HWND), ("GetWindowThreadProcessId", W.DWORD, W.HWND, P),
          ("GetClientRect", B, W.HWND, P), ("GetWindowRect", B, W.HWND, P), ("ClientToScreen", B, W.HWND, P), ("GetWindowTextW", I, W.HWND, W.LPWSTR, I), ("GetForegroundWindow", W.HWND), ("SetForegroundWindow", B, W.HWND),
          ("ShowWindow", B, W.HWND, I), ("SetWindowPos", B, W.HWND, W.HWND, I, I, I, I, U), ("GetCursorPos", B, P), ("GetAsyncKeyState", C.c_short, I), ("AllowSetForegroundWindow", B, W.DWORD), ("GetWindow", W.HWND, W.HWND, U)): sig(user, *a)
sig(kernel, "OpenProcess", W.HANDLE, W.DWORD, B, W.DWORD); sig(kernel, "CloseHandle", B, W.HANDLE); sig(kernel, "QueryFullProcessImageNameW", B, W.HANDLE, W.DWORD, W.LPWSTR, P)
sig(dwm, "DwmGetWindowAttribute", C.c_long, W.HWND, W.DWORD, P, W.DWORD)

def sharp():
    """Count in real pixels on every screen, as the apps do."""
    try: user.SetProcessDpiAwarenessContext.argtypes = [P]; user.SetProcessDpiAwarenessContext(P(-4))
    except AttributeError: user.SetProcessDPIAware()
sharp()
def let_others_raise(): user.AllowSetForegroundWindow(0xFFFFFFFF)

def exe_of(pid):
    h = kernel.OpenProcess(0x1000, False, pid)
    if not h: return ""
    try: b = C.create_unicode_buffer(1024); n = W.DWORD(1024); return b.value if kernel.QueryFullProcessImageNameW(h, 0, b, C.byref(n)) else ""
    finally: kernel.CloseHandle(h)

def client(hwnd):
    r, p = W.RECT(), W.POINT(0, 0); user.GetClientRect(hwnd, C.byref(r)); user.ClientToScreen(hwnd, C.byref(p)); return [p.x, p.y, r.right, r.bottom]
def pid_of(hwnd): d = W.DWORD(); user.GetWindowThreadProcessId(hwnd, C.byref(d)); return d.value

class Screen:
    def __init__(self): self.names = {}

    def windows(self):
        """Visible top-level windows, topmost first."""
        got = []
        def one(h, _):
            hidden = W.DWORD()
            if user.IsWindowVisible(h) and not (dwm.DwmGetWindowAttribute(h, 14, C.byref(hidden), 4) == 0 and hidden.value): got.append(h)
            return True
        user.EnumWindows(EACH(one), 0); return got

    def find(self, app):
        """The app's biggest window: (id, pid, [x, y, w, h] on screen, title)."""
        best = None
        for h in self.windows():
            pid = pid_of(h)
            if pid not in self.names:
                if len(self.names) > 400: self.names.clear()
                self.names[pid] = os.path.basename(exe_of(pid)).lower().removesuffix(".exe").replace(" ", "-")
            if self.names[pid] != app: continue
            b = client(h); t = C.create_unicode_buffer(512); user.GetWindowTextW(h, t, 512)
            if (t.value or not best) and (not best or b[2] * b[3] > best[2][2] * best[2][3]): best = (h, pid, b, t.value)
        return best

    def of_pid(self, pid):
        return next((client(h) for h in self.windows() if pid_of(h) == pid), None) if pid else None

    def need(self, app):
        from server import Oops
        w = self.find(app)
        if not w: raise Oops(f"{app} has no open window. Use open_app first.")
        if user.IsIconic(w[0]):
            user.ShowWindow(w[0], 4); w = self.find(app)  # minimised windows have no picture and no places
        return w

    def front(self, h):
        if TEST: return
        if user.IsIconic(h): user.ShowWindow(h, 9)
        user.SetForegroundWindow(h)

    def active_pid(self): h = user.GetForegroundWindow(); return pid_of(h) if h else None
    def pointer(self): p = W.POINT(); user.GetCursorPos(C.byref(p)); return p.x, p.y, bool(user.GetAsyncKeyState(1) & 0x8000)

    def ended(self, app, pid): return not exe_of(pid)  # its window may only be on another desktop

    def over(self, x, y, skip=None):
        """Whose window is there: the process, or None when that cannot be told. skip: our own drawing."""
        for h in self.windows():
            pid = pid_of(h); r = W.RECT(); user.GetWindowRect(h, C.byref(r))
            if pid != skip and r.left <= x < r.right and r.top <= y < r.bottom: return pid

    # moving the app aside to make room for the chat
    def slack(self, h):
        """Windows counts an invisible border as part of a window; this is how wide it is on each side."""
        o, v = W.RECT(), W.RECT(); user.GetWindowRect(h, C.byref(o))
        if dwm.DwmGetWindowAttribute(h, 9, C.byref(v), C.sizeof(v)) or v.right <= v.left: v = o
        return o, v
    def state(self, h): o, v = self.slack(h); return bool(user.IsZoomed(h)), [v.left, v.top, v.right - v.left, v.bottom - v.top]
    def place(self, h, x, y, w, ht):
        o, v = self.slack(h); user.SetWindowPos(h, None, int(x - (v.left - o.left)), int(y - (v.top - o.top)), int(w + (o.right - o.left) - (v.right - v.left)), int(ht + (o.bottom - o.top) - (v.bottom - v.top)), 0x0014)
    def maximise(self, h, on): user.ShowWindow(h, 3 if on else 9)
    def order(self): return self.windows()[::-1]
    def full(self, h, off=False):
        """Whether it fills the whole screen, with nothing beside it. Making it smaller ends that."""
        r = W.RECT(); user.GetWindowRect(h, C.byref(r)); m = (W.DWORD * 10)(40); user.GetMonitorInfoW(P(user.MonitorFromWindow(h, 2)), m); s = [C.c_int32(n).value for n in m[1:5]]
        return not user.IsZoomed(h) and [r.left, r.top, r.right, r.bottom] == s

    def there(self, names):
        """The apps that have a window: {app: process}."""
        out = {}
        for h in self.windows():
            pid = pid_of(h)
            if pid not in self.names: self.names[pid] = os.path.basename(exe_of(pid)).lower().removesuffix(".exe").replace(" ", "-")
            if self.names[pid] in names: out[self.names[pid]] = pid
        return out

HOOK = C.WINFUNCTYPE(None, W.HANDLE, W.DWORD, W.HWND, W.LONG, W.LONG, W.DWORD, W.DWORD)
sig(user, "SetWinEventHook", W.HANDLE, W.DWORD, W.DWORD, P, HOOK, W.DWORD, W.DWORD, W.DWORD)
class Watch:
    """Tells at once when one of the watched windows moves or changes size, so that what stands beside it can keep up. To be used from the thread that has the windows."""
    def __init__(self, tell): self.tell = tell; self.wins = set(); self.hooks = {}; self.f = HOOK(self.moved)
    def add(self, h):
        self.wins.add(h); pid = pid_of(h)
        if pid not in self.hooks: self.hooks[pid] = user.SetWinEventHook(0x800B, 0x800B, None, self.f, pid, 0, 0)
    def moved(self, hook, event, h, thing, child, thread, when):
        if thing == 0 and h in self.wins: self.tell()

ROLES = {50000: "push button", 50002: "check box", 50003: "combo box", 50004: "text", 50005: "link", 50007: "list item", 50011: "menu item", 50013: "radio button", 50015: "slider", 50016: "spin button", 50019: "page tab", 50020: "label", 50024: "tree item", 50032: "dialog"}
def buttons(hwnd, pid, box):
    """Named controls, their boxes counted from the window's inner corner, from what the app tells screen readers."""
    import comtypes, comtypes.client
    comtypes.CoInitialize()
    try:
        comtypes.client.GetModule(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "UIAutomationCore.dll")); from comtypes.gen import UIAutomationClient as A
        a = comtypes.client.CreateObject(A.CUIAutomation, interface=A.IUIAutomation); ask = a.CreateCacheRequest()
        for p in (30001, 30003, 30005, 30022, 30045, 30047, 30079, 30086, 30010): ask.AddProperty(p)  # where, what kind, name, out of sight; then what a field reads: words, number, chosen, ticked
        found = a.ElementFromHandle(hwnd).FindAllBuildCache(4, a.ControlViewCondition, ask); out = []
        for i in range(min(found.Length, 1500)):
            e = found.GetElement(i); r = e.CachedBoundingRectangle; role = ROLES.get(e.CachedControlType)
            if role and not e.CachedIsOffscreen and r.right > r.left and r.bottom > r.top:
                q = {"role": role, "name": e.CachedName or "", "box": [r.left - box[0], r.top - box[1], r.right - r.left, r.bottom - r.top]}
                try:
                    if role in ("check box", "radio button"): q["value"] = "on" if e.GetCachedPropertyValue(30086 if role == "check box" else 30079) else "off"
                    elif role in ("text", "spin button", "slider", "combo box"): q["value"] = str(e.GetCachedPropertyValue(30045) or (f"{e.GetCachedPropertyValue(30047):g}" if role in ("spin button", "slider") else ""))
                except Exception: pass  # it has none
                try:
                    if role in ("push button", "menu item", "text", "spin button", "combo box", "check box", "radio button", "slider") and not e.GetCachedPropertyValue(30010): q["off"] = True
                except Exception: pass
                out.append(q)
        return out
    except Exception: return []  # names are a help, not a must: pointing by position still works
    finally: comtypes.CoUninitialize()

def menus(hwnd):
    """The open menus and pick lists of a window, [x, y, w, h] on screen, again and again."""
    import comtypes, comtypes.client
    from place import columns
    comtypes.CoInitialize()
    try:
        comtypes.client.GetModule(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "UIAutomationCore.dll")); from comtypes.gen import UIAutomationClient as A
        a = comtypes.client.CreateObject(A.CUIAutomation, interface=A.IUIAutomation); ask = a.CreateCacheRequest(); ask.AddProperty(30001); ask.AddProperty(30003); root = a.ElementFromHandle(hwnd)
        kind = lambda n: a.CreatePropertyCondition(30003, n)
        def rects(e, scope, what=None): f = e.FindAllBuildCache(scope, what or a.ControlViewCondition, ask); return [(f.GetElement(i), [r.left, r.top, r.right, r.bottom]) for i in range(min(f.Length, 400)) for r in [f.GetElement(i).CachedBoundingRectangle]]
        while user.IsWindow(hwnd):
            t = time.time(); got = []
            for e, r in rects(root, 4, kind(50009)) + rects(root, 2, kind(50008)):  # menus anywhere, lists directly under the window
                row = [q for _, q in rects(e, 2) if q[2] > q[0]]
                if e.CachedControlType == 50009 and len(row) > 1 and row[0][1] == row[1][1] and row[0][0] != row[1][0]: continue  # the menu bar: its entries stand side by side
                got += [r] + [q for _, q in rects(e, 4)]
            yield columns([r for r in got if r[2] > r[0] and r[3] > r[1]]); time.sleep(max(0.1, (time.time() - t) * 8))
    except Exception: return  # then the card stays where it is, and can be dragged
    finally: comtypes.CoUninitialize()

class Sound:
    def __init__(self, file): winsound.PlaySound(file, winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    def stop(self): winsound.PlaySound(None, 0)

def version(p): return [int(v) for v in re.findall(r"\d+", os.path.basename(os.path.dirname(p)))]
def program(app):
    """Full path of an app, or None: where it runs from now, where it said it is installed, or the usual places."""
    w = Screen().find(app)
    if w and os.path.isfile(exe_of(w[1])): return exe_of(w[1])
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            p = winreg.QueryValue(root, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{app}.exe").strip('"')
            if os.path.isfile(p): return p
        except OSError: pass
    pf = [os.environ.get(k) for k in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")] + [os.path.join(LOCAL, "Programs"), LOCAL]
    for base in dict.fromkeys(p for p in pf if p):
        for where in ("Blender Foundation/*", "Steam/steamapps/common/Blender") if app == "blender" else (app, "ArtCraft", f"ArtCraft/{app}", f"ArtCraft/{app}/bin", f"{app}/bin", f"ArtCraft Launcher/apps/{app}", "ArtCraft Launcher"):
            hit = glob.glob(os.path.join(glob.escape(base), *where.split("/"), app.replace("-", "[- ]") + ".exe"))
            if hit: return max(hit, key=version)
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try: k = winreg.OpenKey(root, r"Software\Microsoft\Windows\CurrentVersion\Uninstall")
        except OSError: continue
        for i in range(winreg.QueryInfoKey(k)[0]):
            try:
                with winreg.OpenKey(k, winreg.EnumKey(k, i)) as s:
                    if app.replace("-", "") not in winreg.QueryValueEx(s, "DisplayName")[0].lower().replace(" ", ""): continue
                    d = winreg.QueryValueEx(s, "InstallLocation")[0].strip('"')
                    for p in (os.path.join(d, n + ".exe") for n in (app, "bin/" + app, app.replace("-", " "))):
                        if d and os.path.isfile(p): return p
            except OSError: pass
    return shutil.which(app)

def documents():
    """The person's Documents folder, also when OneDrive has moved it."""
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k: d = winreg.ExpandEnvironmentStrings(winreg.QueryValueEx(k, "Personal")[0])
        if os.path.isdir(d): return d
    except OSError: pass
    d = os.path.expanduser("~/Documents"); return d if os.path.isdir(d) else os.path.expanduser("~")

def end(p): subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, **QUIET)
def terminal(cmd): subprocess.Popen(cmd, creationflags=0x00000010); return True
