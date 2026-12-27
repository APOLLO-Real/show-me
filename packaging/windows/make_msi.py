"""Builds the Windows installer with Python's own msilib. Run with Windows Python 3.12: make_msi.py TREE OUT.msi"""
import sys, os, msilib
from msilib import schema, sequence, CAB, Directory, Feature, add_data, add_tables, init_database, gen_uuid
tree, out = map(os.path.abspath, sys.argv[1:3]); VERSION, UPGRADE = "1.6.0", "{6E4A0C52-8D0B-4C0E-9C1B-2F7C3B6A51D7}"
if os.path.exists(out): os.remove(out)
# The old version goes first. Python's own order takes it away last, and the new Start menu entries, which have the same names, with it.
sequence.InstallExecuteSequence[:] = [r for r in sequence.InstallExecuteSequence if r[0] != "RemoveExistingProducts"] + [("RemoveExistingProducts", None, 1450)]
db = init_database(out, schema, "Show Me", gen_uuid(), VERSION, "Show Me"); add_tables(db, sequence)
s = db.GetSummaryInformation(6); s.SetProperty(7, "x64;1033"); s.SetProperty(14, 500); s.SetProperty(15, 2 | 8); s.Persist()  # 64-bit, compressed, no administrator needed
add_data(db, "Property", [("UpgradeCode", UPGRADE), ("ARPPRODUCTICON", "app.ico"), ("ARPNOMODIFY", "1"), ("ARPCOMMENTS", "Ask how, inside Blender and the ArtCraft apps, and be shown"), ("SecureCustomProperties", "OLDER"), ("MSIINSTALLPERUSER", "1")])
add_data(db, "Upgrade", [(UPGRADE, None, VERSION, None, 0x001 | 0x100, None, "OLDER")])
cab = CAB("files"); root = Directory(db, cab, None, tree, "TARGETDIR", "SourceDir"); local = Directory(db, cab, root, "", "LocalAppDataFolder", "."); prog = Directory(db, cab, local, "", "PROGS", "Programs"); home = Directory(db, cab, prog, "", "HOMEDIR", "ShowMe|Show Me")
# Each version has a folder of its own: an update takes the old version away, and must not find its files among the new ones.
main = Directory(db, cab, home, "", "INSTALLDIR", "V" + VERSION.replace(".", "") + "|" + VERSION); Directory(db, cab, root, "", "ProgramMenuFolder", ".")
f = Feature(db, "Main", "Show Me", "Everything", 1, directory="INSTALLDIR"); f.set_current(); ids = {}; comps = {}
def fill(d, path):
    d.absolute = path; names = sorted(os.listdir(path)); files = [n for n in names if os.path.isfile(os.path.join(path, n))]
    if files: d.start_component(flags=256)
    for n in files: rel = os.path.relpath(os.path.join(path, n), tree).replace("\\", "/"); ids[rel] = d.add_file(n); comps[rel] = d.component
    for n in names:
        if os.path.isdir(os.path.join(path, n)): fill(Directory(db, cab, d, n, n, d.make_short(n) + "|" + n), os.path.join(path, n))
fill(main, tree); print(len(ids), "files")
pw, chat = ids["python/pythonw.exe"], ids["app/chat.py"]
add_data(db, "Icon", [("app.ico", msilib.Binary(os.path.join(tree, "app", "show-me.ico")))])
add_data(db, "Shortcut", [("ShowMe", "ProgramMenuFolder", "SHOWME~1|Show Me", comps["python/pythonw.exe"], f"[#{pw}]", f'"[#{chat}]"', "Ask how to do something in Blender or an ArtCraft app (Ctrl+Alt+C)", 0x0643, "app.ico", 0, 1, "INSTALLDIR"),
    ("Start", "ProgramMenuFolder", "WHEREDO1|Where do I start (ArtCraft)", comps["python/pythonw.exe"], f"[#{pw}]", f'"[#{chat}]" --start', "Say what you want to make: opens the ArtCraft launcher with a chat that finds the right app", None, "app.ico", 0, 1, "INSTALLDIR")])
# Welcome runs once the files are there, without holding the installer up; PutAway takes the tab out of Blender before the files go.
add_data(db, "CustomAction", [("Welcome", 18 | 0xC0, pw, f'"[#{chat}]" --welcome'), ("PutAway", 18 | 0x40, pw, f'"[#{chat}]" --remove')])
add_data(db, "InstallExecuteSequence", [("Welcome", "NOT REMOVE AND UILevel > 2", 6700), ("PutAway", 'REMOVE="ALL" AND NOT UPGRADINGPRODUCTCODE', 1700)])
cab.commit(db); db.Commit(); print("built", os.path.getsize(out) // 1048576, "MB")
