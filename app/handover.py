"""Going on in another app: what each app is for, which files really pass between them, and the note
that one app's chat leaves for the next. server.py writes the note, chat.py waits for the person
to bring the other window to the front and lets the chat there carry on.
"""
import json, os, re, time

FOR = {
    "blender": "3D: modelling, materials and shaders, lighting, 3D animation, simulation, rendering",
    "effectcraft": "motion graphics and compositing (like After Effects): animated type, glitch and other effects on moving pictures",
    "filmcraft": "cutting video and sound on a timeline (like Premiere Pro)",
    "photocraft": "still pictures made of pixels: retouching, painting, compositing layers (like Photoshop)",
    "vectorcraft": "drawing with paths: logos, icons, lettering, illustration (like Illustrator)",
    "lightcraft": "sorting photos and developing raw files (like Lightroom)",
    "soundcraft": "recording, editing and mixing sound and MIDI (like Pro Tools)",
    "figcraft": "designing app and website screens (like Figma)", "designcraft": "page layout for print (like InDesign)",
    "deckcraft": "slides", "wordcraft": "text documents", "gridcraft": "spreadsheets",
    "cadcraft": "measured 2D technical drawings (DXF, DWG)", "pdfcraft": "reading, joining and splitting PDFs; can only be pointed at",
}

# Tried with the real apps, 26 December 2026. Anything not here is untested: say so, or check first.
PASSES = """- VectorCraft gives svg, png, pdf, ai, dxf, psd. EffectCraft, DesignCraft take svg, pdf, ai, png; FigCraft svg, png; DeckCraft svg, png; FilmCraft png; CADCraft dxf; PhotoCraft svg, png, psd.
- VectorCraft to Blender: svg comes in as curves (Extrude gives them depth). Live text is lost on the way, so outline it first (the export has outlineText). png comes in as an image plane.
- PhotoCraft gives psd and png. EffectCraft, DesignCraft and VectorCraft take both; FilmCraft takes png, not psd. PhotoCraft does not open pdf or ai.
- FigCraft gives svg and png, for EffectCraft, VectorCraft, Blender. It does not take pdf.
- Blender gives png (with Film > Transparent on, the background is empty), numbered png frames for animation, glb, obj. For EffectCraft and FilmCraft, frames as an image sequence keep transparency.
- EffectCraft gives finished video through its render queue (h264 as mp4; prores or png keep transparency). FilmCraft takes mp4; Blender can load it as an image texture.
- FilmCraft gives mp4. It does not take svg or psd.
- SoundCraft gives wav, which EffectCraft and FilmCraft take.
- CADCraft gives dxf, svg, pdf; VectorCraft opens its dxf."""

NAMES = {**{a: a[:-5].capitalize() + "Craft" for a in FOR if a.endswith("craft")}, "blender": "Blender", "cadcraft": "CADCraft"}
NOTE = "handover.json"
KEEP = 1800  # seconds a chat waits for the person in the other app

def rules(app, here, folder, names=NAMES):
    """The part of the instructions that depends on this computer. `here` are the apps that are installed."""
    others = "\n".join(f"- {names[a]} ({a}): {FOR[a]}" for a in here if a != app)
    return f"""

OTHER APPS. You are in {names[app]}: {FOR[app]}. Also on this computer:
{others or '- none of the others'}
Suggest going to another app only when it is clearly the better place for the job, or this one cannot do it; not for something this app does well. Only those listed: if the right one is missing, say so in half a sentence and do it here as well as it goes. Say which app and why in one sentence, and name the closest way to do it here. The list above is enough to decide with: at most one quick search of the commands here, not a hunt. Go straight on, without asking, when they asked for the other app or agreed to it, or when all this app could do is an imitation of what they want (real depth, light and materials: Blender; movement over time: EffectCraft; a cut with sound: FilmCraft). They can always say "stay here", so the detour costs them one word. Only when both places do it equally well, name both in one short sentence each and let them choose. Some work goes there and back: say so at the start.
The chats of the apps do not know of each other. switch_app is what carries the work over; naming the app in text does not.
To go:
1. Get what is needed out of this app as a file, if anything is, in the format that survives the trip (below), into the folder {folder} (to them it is "Documents > Show Me"; write it that way in steps and text). Human mode: point at the export menu and let them do it, telling them the format, the options that matter, the file name and that folder. Slop mode: export it yourself with run. If a file of that name is there already, take a new name.
2. Call switch_app with what they are making, what is done, the next step there, and the file.
3. The panel then says that you will meet them there once that window is in front, and waits. Stop there: add nothing, or one short sentence if they still have to save something. The chat in the other app starts by itself with your note. In human mode they open the app and go there themselves; open it with open_app only if they ask you to. In slop mode switch_app opens it and brings it to the front.
If they decide to stay, call switch_app with {app}: that calls it off.
When a message says that they have just come from another app, do not greet or repeat what is known. Check that the file is there. Human mode: show them how to bring it in, then the next step. Slop mode: bring it in and finish the job.
What passes between the apps, tested:
{PASSES}"""

def write(run, note):
    with open(os.open(os.path.join(run, NOTE + ".new"), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8") as f: json.dump({**note, "t": time.time()}, f)
    os.replace(os.path.join(run, NOTE + ".new"), os.path.join(run, NOTE))

def read(run):
    try:
        with open(os.path.join(run, NOTE), encoding="utf8") as f: n = json.load(f)
        if time.time() - n["t"] < KEEP: return n
        clear(run)
    except (OSError, ValueError, KeyError): pass

def clear(run):
    try: os.remove(os.path.join(run, NOTE))
    except OSError: pass

def told(n, names=NAMES):
    """The note as the other chat reads it."""
    f = n.get("file"); where = f"\nFile: {f} " + ("(it is there)" if os.path.exists(f) else "(not there: they may have used another name or folder, so look or ask)") if f else ""
    return f"[They have just come here from {names[n['from']]}, as agreed there. They typed nothing; carry on.\nMaking: {n['making']}\nDone: {n.get('done') or 'nothing yet'}\nNext, here: {n['next']}{where}]"

# ---- files
WRITES = re.compile(r"export|save|bounce|render|write|output|quickExport", re.I)
OPENS = re.compile(r"^(file|document|session|media|renderQueue|render)\.|export|save|bounce|import|^open_|^doc_(open|close|new|save|place)|^new_|place_image|insert_picture", re.I)

def strings(x):
    if isinstance(x, dict): return [s for v in x.values() for s in strings(v)]
    if isinstance(x, list): return [s for v in x for s in strings(v)]
    return [x] if isinstance(x, str) else []

def would_replace(code, tool, args):
    """A file that is there already and that this would write over, or None."""
    if code: names = re.findall(r"""["']([^"'\n]{3,300})["']""", code) if re.search(r"export|save|write|render", code) else []
    else: names = strings(args or {}) if WRITES.search(" ".join([tool or "", *[str((args or {}).get(k, "")) for k in ("id", "command")]])) else []
    return next((n for n in names if os.path.isabs(n) and os.path.isfile(n)), None)

def touches_files(code, tool, args):
    if code: return bool(re.search(r"ops\.(wm|export|import|image)\w*\.|filepath|\.save|libraries|write_still", code))
    return any(OPENS.search(s) for s in [tool or "", *[str((args or {}).get(k, "")) for k in ("id", "command")]] if s)
