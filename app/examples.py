"""Examples to take apart: pictures and shapes from free collections on the web, or a drawing by Claude in named layers.
Opened in a document or scene of their own, so that nothing the person has made is touched. Only the search words leave the computer."""
import json, os, re, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor

AGENT = {"User-Agent": "show-me-helper"}
FREE = "cc0,pdm,by,by-sa"
SHAPES = re.compile(r"MIT|CC0|Apache|ISC|OFL|Unlicense|BSD|CC-BY(-SA)?-\d", re.I)  # nothing that forbids changes or paid work
found = {}

class Nothing(Exception): pass

def fetch(url, most=30_000_000):
    if not url.startswith("https://"): raise Nothing("Only https addresses.")
    with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=20) as r:
        b = r.read(most + 1)
    if len(b) > most: raise Nothing("That file is too large.")
    return b
def ask(url, **q): return json.loads(fetch(url + "?" + urllib.parse.urlencode(q)))
def kind(b): return "image/png" if b[:4] == b"\x89PNG" else "image/jpeg" if b[:2] == b"\xff\xd8" else "image/webp" if b[8:12] == b"WEBP" else "image/gif" if b[:3] == b"GIF" else None
def plain(s): return re.sub(r"<[^>]+>", "", s or "").strip()[:120]

def openverse(words, n):
    return [{"title": plain(r.get("title")), "by": plain(r.get("creator")), "licence": f"{r['license']} {r.get('license_version') or ''}".strip(), "page": r.get("foreign_landing_url"), "small": r.get("thumbnail"), "file": r["url"]}
            for r in ask("https://api.openverse.org/v1/images/", q=words, page_size=n, license=FREE)["results"]]
def commons(words, n, svg=False):
    r = ask("https://commons.wikimedia.org/w/api.php", action="query", format="json", generator="search", gsrnamespace=6, gsrlimit=n, gsrsearch=("filetype:drawing " if svg else "filetype:bitmap ") + words, prop="imageinfo", iiprop="url|extmetadata", iiurlwidth=500)
    out = []
    for p in r.get("query", {}).get("pages", {}).values():
        i = p["imageinfo"][0]; m = lambda k: plain(i.get("extmetadata", {}).get(k, {}).get("value"))
        out.append({"title": p["title"][5:], "by": m("Artist"), "licence": m("LicenseShortName"), "page": i["descriptionurl"], "small": i.get("thumburl"), "file": i["url"]})
    return out
def shapes(words, n):
    r = ask("https://api.iconify.design/search", query=words, limit=48); out = []
    for name in r.get("icons", []):
        s, i = name.split(":"); c = r["collections"].get(s, {}); l = (c.get("license") or {}).get("spdx") or ""
        if SHAPES.fullmatch(l) or SHAPES.match(l) and "NC" not in l and "ND" not in l: out.append({"title": name, "by": plain((c.get("author") or {}).get("name")), "licence": l, "page": f"https://icon-sets.iconify.design/{s}/{i}/", "small": None, "file": f"https://api.iconify.design/{s}/{i}.svg"})
    return out[:n]

def find(words, what="picture"):
    """Up to six examples with small pictures: [(name, about, picture or None)]."""
    words = " ".join(words.split())[:80]; got = []; busy = False
    for source in ((lambda: shapes(words, 8), lambda: commons(words, 4, True)) if what == "shape" else (lambda: openverse(words, 6), lambda: commons(words, 6))):
        try: got += source()
        except (OSError, ValueError, KeyError): busy = True
        if what != "shape" and len(got) >= 4: break
    if not got: raise Nothing("The free collections did not answer just now." if busy else "Nothing under a free licence was found for those words.")
    def small(e):
        """A small picture; of a shape, its drawing as text, which says as much."""
        try: b = fetch(e["small"] or e["file"], 3_000_000); return b if kind(b) or not e["small"] and len(b) < 1500 else None
        except (OSError, Nothing): return None
    got = got[:8] if what == "shape" else got[:6]
    with ThreadPoolExecutor(6) as pool: pics = list(pool.map(small, got))
    out = []
    for e, b in zip(got, pics):
        if what != "shape" and not b: continue
        name = f"e{len(found) + 1}"; found[name] = e; out.append((name, f"{name}: \"{e['title']}\", {e['by'] or 'maker not named'}, {e['licence']}, {e['page']}", b))
    if not out: raise Nothing("The collections have entries for that, but the pictures could not be loaded.")
    return out

def clean(svg):
    """A drawing and nothing but a drawing."""
    if len(svg) > 2_000_000: raise Nothing("The drawing is too large.")
    m = re.search(r"<svg\b.*</svg>", svg, re.S)
    if not m: raise Nothing("That is not an SVG drawing.")
    s = m[0]
    if re.search(r"<!ENTITY|<script|<foreignObject|\son\w+\s*=|(?:href|src)\s*=\s*[\"'](?!#|data:image/)|url\(\s*[\"']?(?!#)|@import", s, re.I): raise Nothing("The drawing refers to things outside itself. Draw it with shapes, gradients and text only.")
    return s if "xmlns=" in s[:s.index(">")] else s.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)

def save(folder, title=None, svg=None, name=None, shrink=None):
    """Puts one example into the folder and returns its path."""
    e = found.get(name) if name else None
    if name and not e: raise Nothing(f"There is no example {name}. Search first.")
    title = title or (e and e["title"]) or "Example"; base = " ".join(re.sub(r"[^\w \-]+", " ", title.rsplit(".", 1)[0] if e else title).split())[:60] or "Example"
    folder = os.path.join(folder, "Examples"); os.makedirs(folder, exist_ok=True)
    if e: raw = fetch(e["file"]); drawn = b"<svg" in raw[:4000]; svg = raw.decode("utf8", "replace") if drawn else None
    end = ".svg" if svg else ".png"; path = os.path.join(folder, base + end); i = 2
    while os.path.exists(path): path = os.path.join(folder, f"{base} {i}{end}"); i += 1
    if svg:
        s = clean(svg)
        with open(path, "w", encoding="utf8") as f: f.write(s)
    else:
        if not kind(raw): raise Nothing("That file is not a picture.")
        t = path + ".part"
        with open(t, "wb") as f: f.write(raw)
        try: shrink(t, path)
        finally: os.remove(t)
    with open(os.path.join(folder, "Credits.txt"), "a", encoding="utf8") as f:
        f.write(f"{os.path.basename(path)}: " + (f"\"{e['title']}\" by {e['by'] or 'unknown'}, {e['licence']}, {e['page']}" if e else f"drawn by {os.environ.get('SHOW_ME_AGENT') or 'Claude'} for you") + "\n")
    return path

# ---- each in its own document, so the person's work stays as it is
BLENDER = """import bpy
home = bpy.context.window.scene; home = next((x for x in bpy.data.scenes if not x.name.startswith("Example: ")), home) if home.name.startswith("Example: ") else home; s = bpy.data.scenes.new("Example: " + {title!r}); bpy.context.window.scene = s; f = {path!r}
if f.endswith(".svg"):
    bpy.ops.import_curve.svg(filepath=f); obs = list(s.objects)
    if obs:
        bpy.context.view_layer.update(); from mathutils import Vector
        c = [o.matrix_world @ Vector(p) for o in obs for p in o.bound_box]; lo = [min(p[i] for p in c) for i in range(3)]; hi = [max(p[i] for p in c) for i in range(3)]; k = 4 / (max(hi[0] - lo[0], hi[1] - lo[1]) or 1)
        for n, o in enumerate(obs): o.location = ((o.location.x - (lo[0] + hi[0]) / 2) * k, (o.location.y - (lo[1] + hi[1]) / 2) * k, n * .002); o.scale = [v * k for v in o.scale]
else:
    im = bpy.data.images.load(f); o = bpy.data.objects.new("Example picture", None); o.empty_display_type = "IMAGE"; o.data = im; o.empty_display_size = 4; s.collection.objects.link(o)
for a in bpy.context.window.screen.areas:
    if a.type == "VIEW_3D":
        v = a.spaces.active; v.region_3d.view_perspective = "ORTHO"; v.region_3d.view_rotation = (1, 0, 0, 0); v.region_3d.view_location = (0, 0, 0); v.region_3d.view_distance = 7
        if v.shading.type in ("SOLID", "WIREFRAME"): v.shading.type = "MATERIAL"
print("Their own scene is still there: " + home.name + ". They go back to it with the scene menu at the top right.")"""

def open_in(app, path, title, call, blender):
    """Opens the file beside the person's work; returns a sentence about where it is, or None when this app cannot."""
    if app == "blender": return blender(BLENDER.format(title=title, path=path))
    if app == "vectorcraft": call(app, "run_command", {"command": "document.open", "params": {"path": path}}); return "It has a tab of its own; their document is the other tab."
    if app == "photocraft": call(app, "doc_open", {"path": path}); return "It has a tab of its own; their document is the other tab."
    if app == "effectcraft":
        call(app, "execute_command", {"command": "file.import", "params": {"paths": [path]}})
        call(app, "execute_command", {"command": "file.newCompFromSelection", "params": {}}); return "It is in a composition of its own; theirs is in the Project panel."
    return None
