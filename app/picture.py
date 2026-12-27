"""Brings in a picture the person wants to know about: one they copied, or a file; from a video, a few moments.
Run by server.py as a program of its own, because the clipboard needs a window system connection."""
import json, os, shutil, subprocess, sys

SIDE = 1400
def small(file, out, SIDE=SIDE):
    if os.name == "nt":
        from PIL import Image
        im = Image.open(file) if isinstance(file, str) else file
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB"); im.thumbnail((SIDE, SIDE)); im.save(out, "PNG"); return
    import gi; gi.require_version("GdkPixbuf", "2.0"); from gi.repository import GdkPixbuf
    p = GdkPixbuf.Pixbuf.new_from_file(file) if isinstance(file, str) else file; k = min(1, SIDE / max(p.get_width(), p.get_height()))
    if k < 1: p = p.scale_simple(max(1, int(p.get_width() * k)), max(1, int(p.get_height() * k)), GdkPixbuf.InterpType.BILINEAR)
    p.savev(out, "png", [], [])

def copied():
    """What is on the clipboard: a picture, or the path of a copied file."""
    if os.name == "nt":
        from PIL import ImageGrab
        c = ImageGrab.grabclipboard(); return c[0] if isinstance(c, list) and c else c
    import gi; gi.require_version("Gtk", "3.0"); gi.require_version("Gdk", "3.0"); from gi.repository import Gdk, Gio, Gtk
    c = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD); u = c.wait_for_uris()
    return Gio.File.new_for_uri(u[0]).get_path() if u else c.wait_for_image()

def main():
    a = json.loads(sys.argv[1]); f = a.get("file") or copied(); out = a["out"]
    if not f: return {"error": "There is no picture on the clipboard. Ask them to copy one, or to give the path of the file."}
    if isinstance(f, str) and not os.path.isfile(f): return {"error": f"There is no file {f}."}
    if isinstance(f, str) and f.lower().rsplit(".", 1)[-1] in ("mp4", "mov", "webm", "mkv", "avi", "gif", "m4v"):
        if not shutil.which("ffmpeg"): return {"error": "Videos need ffmpeg, which is not on this computer. Ask for a still: a screenshot of the moment they mean, copied, is enough."}
        at = [float(t) for t in (a.get("at") or [0, 0.5, 1])][:6]; made = []
        for i, t in enumerate(at):
            o = f"{out}{i}.png"; subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(t), "-i", f, "-frames:v", "1", "-vf", f"scale='min({SIDE},iw)':-2", o], capture_output=True, stdin=subprocess.DEVNULL, timeout=30)
            if os.path.exists(o): made.append([o, t])
        return {"pictures": made, "from": os.path.basename(f)} if made else {"error": "No picture could be taken from that video at those times."}
    if a.get("exact"): small(f, a["exact"], 2400); return {"pictures": []}
    small(f, out + "0.png"); return {"pictures": [[out + "0.png", None]], "from": os.path.basename(f) if isinstance(f, str) else "the clipboard"}

if __name__ == "__main__":
    try: r = main()
    except Exception as e: r = {"error": f"That could not be opened as a picture ({type(e).__name__})."}
    print(json.dumps(r))
