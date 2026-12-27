"""Brings in a picture the person wants to know about: one they copied, or a file; from a video, a few moments.
Run by server.py and talk.py as a program of its own, because the clipboard and the file window need a
window system connection. attach() reads what goes with a question; choose() and pasted() say which files."""
import json, os, shutil, subprocess, sys

SIDE = 1400
def small(file, out, SIDE=SIDE, light=False):
    """Smaller, as PNG. light: as JPEG unless it is see-through, and the ending is added; a photo is ten times smaller that way."""
    if os.name == "nt":
        from PIL import Image
        from PIL import ImageOps
        im = ImageOps.exif_transpose(Image.open(file) if isinstance(file, str) else file); clear = im.mode in ("RGBA", "LA", "P")
        im = im.convert("RGBA" if clear else "RGB"); im.thumbnail((SIDE, SIDE))
        if light and not clear: out += ".jpg"; im.save(out, "JPEG", quality=88)
        else: out += ".png" * light; im.save(out, "PNG")
        return out
    import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf
    p = GdkPixbuf.Pixbuf.new_from_file(file) if isinstance(file, str) else file; p = p.apply_embedded_orientation() or p; k = min(1, SIDE / max(p.get_width(), p.get_height()))
    if k < 1: p = p.scale_simple(max(1, int(p.get_width() * k)), max(1, int(p.get_height() * k)), GdkPixbuf.InterpType.BILINEAR)
    if light and not p.get_has_alpha(): out += ".jpg"; p.savev(out, "jpeg", ["quality"], ["88"])
    else: out += ".png" * light; p.savev(out, "png", [], [])
    return out

def copied():
    """What is on the clipboard: a picture, or the path of a copied file."""
    if os.name == "nt":
        from PIL import ImageGrab
        c = ImageGrab.grabclipboard(); return c[0] if isinstance(c, list) and c else c
    import gi; gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); from gi.repository import Gdk, Gio, Gtk
    c = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD); u = c.wait_for_uris()
    return Gio.File.new_for_uri(u[0]).get_path() if u else c.wait_for_image()

MOVES = ("mp4", "mov", "webm", "mkv", "avi", "gif", "m4v"); STILLS = ("png", "jpg", "jpeg", "webp", "bmp", "tif", "tiff", "ico", "svg", "avif", "heic", "jxl", "tga")
QUIET = {"capture_output": True, "stdin": subprocess.DEVNULL, "timeout": 30, **({"creationflags": 0x08000000} if os.name == "nt" else {})}

def attach(f, out, most):
    """What the agent gets to see of a file that goes with a question. Any file may go along; of most only the name and place are told."""
    if not os.path.isfile(f): return {"error": f"{os.path.basename(f) or f} is not a file that can be attached."}
    end = f.lower().rsplit(".", 1)[-1]; r = {"kind": "file", "pictures": []}
    if end in MOVES:
        r["kind"] = "video"
        if shutil.which("ffmpeg") and shutil.which("ffprobe"):
            try: long = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f], text=True, **QUIET).stdout)
            except ValueError: long = 0
            r["length"] = round(long, 2)
            for i in range(most if long else 1):
                t = round(long * (i + .5) / most, 2); o = f"{out}{i}.jpg"; subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", f, "-frames:v", "1", "-vf", "scale='min(1100,iw)':-2", "-q:v", "3", o], **QUIET)
                if os.path.exists(o): r["pictures"].append([o, t])
        elif end == "gif" and os.name == "nt":
            from PIL import Image
            im = Image.open(f); n = getattr(im, "n_frames", 1)
            for i in range(min(most, n)): im.seek(i * n // min(most, n)); r["pictures"].append([small(im.convert("RGB"), out + str(i), light=True), None])
        else: r["blind"] = "Videos need ffmpeg to be looked at, and it is not on this computer. A screenshot of the moment you mean works too."
    elif end in STILLS:
        try: r["pictures"].append([small(f, out + "0", light=True), None]); r["kind"] = "picture"
        except Exception: r["blind"] = f"{os.path.basename(f)} could not be opened as a picture, so only its name goes along."
    return r

def pasted(keep):
    c = copied()
    if not c: return {"error": "There is no picture or file on the clipboard. Copy one first."}
    if isinstance(c, str): return {"files": [c]}
    os.makedirs(os.path.dirname(keep), exist_ok=True); small(c, keep, 8000); return {"files": [keep], "made": True}

def choose(host):
    """The system's own window for picking files."""
    ask = "Attach to your question"; ends = sorted({*MOVES, *STILLS})
    if os.name == "nt":
        import ctypes as C, ctypes.wintypes as W
        class OPEN(C.Structure): _fields_ = [("size", W.DWORD), ("owner", W.HWND), ("inst", W.HANDLE), ("filter", C.c_void_p), ("custom", W.LPWSTR), ("ncustom", W.DWORD), ("nfilter", W.DWORD), ("file", C.c_void_p), ("nfile", W.DWORD), ("title", W.LPWSTR), ("ntitle", W.DWORD), ("dir", W.LPCWSTR), ("caption", W.LPCWSTR),
                                             ("flags", W.DWORD), ("off", W.WORD), ("ext", W.WORD), ("defext", W.LPCWSTR), ("data", W.LPARAM), ("hook", C.c_void_p), ("template", W.LPCWSTR), ("a", C.c_void_p), ("b", W.DWORD), ("more", W.DWORD)]
        kinds = C.create_unicode_buffer("Pictures and videos\0" + ";".join("*." + e for e in ends) + "\0All files\0*.*\0"); got = C.create_unicode_buffer(32768)
        o = OPEN(size=C.sizeof(OPEN), owner=host, filter=C.addressof(kinds), nfilter=1, file=C.addressof(got), nfile=32768, caption=ask, flags=0x00081A0C)  # several, must exist, stay in this folder
        fn = C.WinDLL("comdlg32").GetOpenFileNameW; fn.argtypes = [C.c_void_p]
        if not fn(C.byref(o)): return {"files": []}
        p = [x for x in got[:].split("\0\0")[0].split("\0") if x]; return {"files": p if len(p) == 1 else [os.path.join(p[0], x) for x in p[1:]]}
    import gi; gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); gi.require_version("GdkX11", "3.0"); from gi.repository import Gdk, GdkX11, Gtk
    d = Gtk.FileChooserDialog(title=ask, action=Gtk.FileChooserAction.OPEN, select_multiple=True); d.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Attach", Gtk.ResponseType.OK); d.set_default_response(Gtk.ResponseType.OK)
    for name, pats in (("Pictures and videos", [q for e in ends for q in ("*." + e, "*." + e.upper())]), ("All files", ["*"])):
        q = Gtk.FileFilter(); q.set_name(name); [q.add_pattern(p) for p in pats]; d.add_filter(q)
    from gi.repository import GLib; d.set_current_folder(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES) or os.path.expanduser("~"))
    d.realize(); w = host and GdkX11.X11Window.foreign_new_for_display(Gdk.Display.get_default(), host)
    if w: d.get_window().set_transient_for(w)
    r = d.run(); return {"files": d.get_filenames() if r == Gtk.ResponseType.OK else []}

def main():
    a = json.loads(sys.argv[1])
    if "attach" in a: return attach(a["attach"], a["out"], a["most"])
    if "pasted" in a: return pasted(a["pasted"])
    if "choose" in a: return choose(a["choose"])
    f = a.get("file") or copied(); out = a["out"]
    if not f: return {"error": "There is no picture on the clipboard. Ask them to copy one, or to give the path of the file."}
    if isinstance(f, str) and not os.path.isfile(f): return {"error": f"There is no file {f}."}
    if isinstance(f, str) and f.lower().rsplit(".", 1)[-1] in MOVES:
        if not shutil.which("ffmpeg"): return {"error": "Videos need ffmpeg, which is not on this computer. Ask for a still: a screenshot of the moment they mean, copied, is enough."}
        at = [float(t) for t in (a.get("at") or [0, 0.5, 1])][:6]; made = []
        for i, t in enumerate(at):
            o = f"{out}{i}.png"; subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", f, "-frames:v", "1", "-vf", f"scale='min({SIDE},iw)':-2", o], **QUIET)
            if os.path.exists(o): made.append([o, t])
        return {"pictures": made, "from": os.path.basename(f)} if made else {"error": "No picture could be taken from that video at those times."}
    if a.get("exact"): small(f, a["exact"], 2400); return {"pictures": []}
    small(f, out + "0.png"); return {"pictures": [[out + "0.png", None]], "from": os.path.basename(f) if isinstance(f, str) else "the clipboard"}

if __name__ == "__main__":
    try: r = main()
    except Exception as e: r = {"error": f"That could not be opened as a picture ({type(e).__name__})."}
    print(json.dumps(r))
