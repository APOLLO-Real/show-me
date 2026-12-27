"""What the person already does without help, so that nobody explains it to them again.

One line per event in known.log, on this computer only: which app, which kind of action, when. Names
of actions ("Add Modifier: Bevel"), never the contents of a project.
  did     they did it by themselves          helped   they did it while it was being shown
  shown   it was explained to them           knows / help / forget   they said so
"""
import json, os, time

HABIT, FADE, AGAIN = 3, 60 * 86400, 45  # times alone until it counts as known; until it may be forgotten; the same thing within this many seconds is one time

class Memory:
    def __init__(self, folder): self.file = os.path.join(folder, "known.log"); self.last = {}

    def add(self, app, kind, what, n=1, t=None):
        what = " ".join(str(what).split())[:80]; now = t or time.time(); key = (app, kind, what.lower())
        if not what or t is None and now - self.last.get(key, 0) < AGAIN: return
        self.last[key] = now
        with open(os.open(self.file, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600), "a", encoding="utf8") as f: f.write(json.dumps({"t": round(now), "app": app, "k": kind, "w": what, "n": n}, ensure_ascii=False) + "\n")

    def all(self, app=None, file=None):
        got = {}
        try: lines = open(file or self.file, encoding="utf8").read().splitlines()
        except OSError: return got
        for l in lines:
            try: e = json.loads(l); a, k, w, n, t = e["app"], e["k"], e["w"], e["n"], e["t"]
            except (ValueError, KeyError, TypeError): continue
            if app and a != app: continue
            if k == "forget":
                for x in [x for x in got if x[0] == a and w in ("*", got[x]["name"]) or x == (a, w.lower())]: del got[x]
                continue
            g = got.setdefault((a, w.lower()), {"name": w, "did": 0, "helped": 0, "shown": 0, "said": None, "last": 0, "seen": 0})
            if k in ("knows", "help"): g["said"] = k
            elif k in ("did", "helped", "shown"):
                g[k] += n; g["seen" if k == "shown" else "last"] = max(t, g["seen" if k == "shown" else "last"])
                if k == "shown" and g["said"] == "help": g["said"] = None
        return got

    def tidy(self):
        """Fold a long log into one line per action."""
        try:
            if os.path.getsize(self.file) < 200000: return
            old = self.file + ".old"; os.replace(self.file, old)
        except OSError: return
        for (a, _), g in self.all(file=old).items():
            for k, t in (("did", g["last"]), ("helped", g["last"]), ("shown", g["seen"])):
                if g[k]: self.add(a, k, g["name"], g[k], t or 1)
            if g["said"]: self.add(a, g["said"], g["name"], 1, time.time())
        os.remove(old)

    def about(self, app):
        """In words, for Claude; empty when nothing is known yet."""
        now = time.time(); g = sorted(self.all(app).values(), key=lambda x: -max(x["last"], x["seen"])); out = []
        def add(title, items): items and out.append(title + ": " + "; ".join(items[:40]) + ".")
        known = [x for x in g if x["said"] == "knows" or x["said"] != "help" and x["did"] >= HABIT]
        add("Does this without help, so give no tips on it", [x["name"] for x in known if now - max(x["last"], x["seen"]) < FADE or x["said"] == "knows"])
        add("Used to do this, not for a while; one short reminder is enough", [x["name"] for x in known if now - max(x["last"], x["seen"]) >= FADE and x["said"] != "knows"])
        add("Has done this alone once or twice", [x["name"] for x in g if x not in known and x["did"] and x["said"] != "help"])
        add("Was shown this before", [f"{x['name']} ({x['shown']}x)" for x in g if x not in known and x["shown"] and not x["did"]])
        add("Asked for more help with this", [x["name"] for x in g if x["said"] == "help"])
        return "\n".join(out)
