"""Puts the Show Me tab into the Blender versions that are there, and takes it out again.

It goes into Blender's own startup folder for scripts, so no Blender setting is changed."""
import ast, glob, json, os, shutil, subprocess
from server import DATA, RUN, desk
HERE = os.path.dirname(os.path.abspath(__file__)); FILE = "ask_claude_tab.py"

def versions():
    return [d for d in glob.glob(os.path.join(desk.BLENDER_CONFIG, "[0-9]*.[0-9]*")) if tuple(map(int, os.path.basename(d).split("."))) >= (4, 2)]

def prepare():
    chat = [desk.PYTHON, os.path.join(HERE, "chat.py")]
    with open(os.path.join(HERE, "blender_addon.py"), encoding="utf8") as f: code = f.read().replace("@WHERE@", json.dumps({"chat": chat, "run": RUN, "data": DATA, "code": HERE}).replace("\\", "\\\\"))
    for d in versions():
        to = os.path.join(d, "scripts", "startup", FILE)
        try:
            if os.path.exists(to) and open(to, encoding="utf8").read() == code: continue
            os.makedirs(os.path.dirname(to), exist_ok=True)
            with open(to, "w", encoding="utf8") as f: f.write(code)
        except OSError: pass

def remove():
    if os.name == "nt":  # what a library wrote into its own folder while in use
        shutil.rmtree(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lib", "comtypes", "gen"), True)
    for d in versions():
        try: os.remove(os.path.join(d, "scripts", "startup", FILE))
        except OSError: pass

WELCOME = ("Open Blender or an ArtCraft app and press Ctrl+Alt+C, then say what you want, in your own words.\n\n"
           "Not sure which app you need? Choose \"Where do I start\" in the menu and say what you want to make.\n\n"
           "Claude, Codex or OpenClaw answers: whichever you have, with your own account. You pick it at the top of the chat. If it is not on this computer yet, the chat has a button that leads to it.\n\n"
           "There you also pick the mode: human mode shows you how and you make it, slop mode makes it for you.\n\n"
           "If Blender is open now, restart it once to get its Show Me tab.")

def shortcut():
    """Linux package only: gives Ctrl+Alt+C to the chat, once. True when it did. (On Windows the Start menu entry carries the key.)"""
    mark = os.path.join(DATA, "shortcut-set")
    if os.name == "nt" or not HERE.startswith("/usr/") or os.path.exists(mark) or not shutil.which("gsettings"): return False
    def g(*a): return subprocess.run(["gsettings", *a], capture_output=True, text=True).stdout.strip()
    key, cmd = "<Primary><Alt>c", f"{desk.PYTHON} {os.path.join(HERE, 'chat.py')}"; d = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "cinnamon" in d: top, name, path, item = "org.cinnamon.desktop.keybindings", "custom-list", "/org/cinnamon/desktop/keybindings/custom-keybindings/{}/", "org.cinnamon.desktop.keybindings.custom-keybinding"
    elif "gnome" in d or "unity" in d: top, name, path, item = "org.gnome.settings-daemon.plugins.media-keys", "custom-keybindings", "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/{}/", "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
    else: open(mark, "w").close(); return False
    try: have = ast.literal_eval(g("get", top, name).removeprefix("@as "))
    except Exception: return False
    at = path.format("show-me"); entry = "show-me" if "cinnamon" in d else at; k = f"{item}:{at}"
    g("set", k, "name", "Show Me"); g("set", k, "command", cmd); g("set", k, "binding", f"['{key}']" if "cinnamon" in d else key)
    if entry not in have: g("set", top, name, str([*have, entry]))
    open(mark, "w").close(); return True
