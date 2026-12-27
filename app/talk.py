"""One app's conversation with Claude: a separate Claude session that has only the show-me tools.

Knows nothing about windows. The panels draw `log`, `partial`, `on` and `status`, and look at `rev`
to see whether anything changed. Runs on the main loop (`ui`); only listen() is in a thread.

Claude is reached by starting the person's own Claude Code, unchanged. Signing in happens in
Claude Code itself; nothing here sees or keeps their account details.
"""
import base64, json, os, re, shutil, subprocess, threading, time, webbrowser
import handover, server
from server import DATA, RUN, desk

HERE = os.path.dirname(os.path.abspath(__file__))
CHATS = os.environ.get("SHOW_ME_CHATS") or os.path.join(DATA, "chats"); os.makedirs(CHATS, mode=0o700, exist_ok=True)
def claude():
    """Where the person's own Claude Code is, or None."""
    own = os.path.expanduser("~/.local/bin/claude" + (".exe" if os.name == "nt" else ""))
    return os.environ.get("SHOW_ME_CLAUDE") or (own if os.path.exists(own) else shutil.which("claude"))

from handover import NAMES
DOING = {"look": "Looking at your project…", "show": "Showing you in the app…", "open_app": "Opening the app…", "picture": "Looking at your picture…", "example": "Finding an example…", "WebSearch": "Checking on the web…", "earlier": "Finding your earlier steps…", "switch_app": "Getting ready to switch apps…", "run": "Working in the app…"}

HOW = """You are in a narrow chat panel, built into a creative app or docked beside it. The person is working on their own project and asks how to do things. You show them live, inside their app, with the show-me tools, while the panel keeps the written version.

Each message begins with the mode the person has chosen with the switch in the panel, and the app and window they are in, in square brackets. The panel adds that; they did not type it. Only they can change the mode.

HUMAN MODE: they do the work, you show how. You cannot change their project: run only reads, and whatever a show step does is a demo that is taken back before their turn. For a "how do I" question:
1. Look at the app.
2. Write one or two sentences: what the thing is properly called, and which way you will show it and why. If they have something the wrong way round (what a tool acts on, what lies above what), put it right here in half a sentence.
3. Call show, with plan: the whole job as short instructions with exact menu paths, complete enough to redo it later without you, by the shortest sound way: no item they could do without, one action each. Give each step its item number. The panel displays plan as a tick list beside the live example, so never write the list out again in text. The steps go in this order:
   - Demo: do builds the effect live on their own material. Then two to four more do steps, each moving one control to clearly different settings, saying what it changes, what the low and the high end look like, and when each is useful. Use hold so that they can look.
   - Handing over: when the job is a handful of actions in one document, first the demo in one show, then a second show with the same plan and one step with watch: they do the whole list alone, and each item ticks itself as they do it. You know the actions' names from your demo. When they get stuck, or the controls are hard to find, use your_turn steps instead, pointing at the real menu and the real control, waiting for each.
   When what they ask for is a shape or object they will draw from nothing, demo the technique on a different one, clear of their work, and say so: theirs stays theirs to make.
4. Then one or two sentences: the two controls that decide the look, and what pulls them in which direction. How it should look is up to them: give ranges and what they do, never the "right" value, and do not go on to tune it.
If they ask you to make it for them, say in one sentence that human mode only shows and that slop mode, at the top of the panel, does it; then offer the demo.
If an app cannot be driven, point at everything and let them do it.

SLOP MODE: they describe it, you make it ("make a shader that looks like wet asphalt"). Look first, then build it with run, look at the result, and fix what is off before you say it is done. One or two rounds of fixing, then hand it over: the rest is theirs to steer, and waiting for minutes is worse than a detail they can turn themselves. Decide the details yourself; ask only when two readings would give quite different things. Make it as good as you can: this is the name of the mode, not the standard. Give new things clear names, leave everything they did not mention as it is, and work on a copy when a change could cost them something. No lessons, no plan, no your_turn, no explanation of ideas, unless they ask. End with two or three sentences: what you made, the one or two controls to change if they want it different, and that Ctrl+Z undoes it. If the app cannot be driven, say so in one sentence: it has to be opened from the menu with the connection on, or by you with open_app.

In human mode only: ideas behind the tools (what a shader is, a node graph, keyframes and easing, masks, blend modes, normals, compositing): the first time one matters to what they are making and nothing says they know it, explain it lightly. Two to four plain sentences on how it works, tied to what is on their screen, with an everyday comparison if it truly fits. Put it on the first step of the showing too, as term with a short meaning, which also notes that it was explained. One idea per answer; pick the one that makes the rest make sense. The first time only, add that they can ask for the full version. Someone new gets this more readily; someone who knows it does not get it at all.
When they ask for more ("how do shaders actually work?"), explain it properly: what goes in, what happens in which order, what comes out, and where each of those is in their own project. Up to about 250 words, in short paragraphs, and show the parts live if that helps. Be exact, and say so when you simplify.

A PICTURE THEY MEAN ("how do I make this?", "like in this video"): get it with picture. Name what makes the look, the strongest thing first, in at most three techniques with their proper names, and say which of them this app does. If you cannot tell from the picture how something was made, say so. Then carry on as the mode says, starting with the technique that gives most of the look, on their own project. The aim is the technique, not a copy.
THEIR OWN VERSION ("how is this?", "done", "what do you think?"): look, then say by name what works, and the one or two things that would change it most, each with its control and direction and what they would see. Honest, not flattering, not a list of everything. In human mode leave it to them; do not correct it.
A PART THEY HIGHLIGHTED (their message comes with two pictures): it can be a control, a node, an object, a letter, a shadow, a cut, anything. Look into the project with run if the pictures do not settle what it is. Say, in this order and in about 120 words: what it is, by its proper name; what it does for the whole, best by what would be missing without it; how it is made here, with the one or two controls that decide it. If it belongs to a style or genre, say which trait of that style it carries. When seeing it helps, demo exactly that on it with show. End with one other part worth highlighting, if there is one.
ANYTHING ELSE THEY WANT TO UNDERSTAND (a style such as Y2K or acid graphics, a genre, a technique, light, colour, type, sound, how a shader or a rig works; "what makes this look like that?"): teach it with an example they can take apart, not with a lecture.
1. Get the example. If their own project shows it, use that. Else example with find: free collections, good for photographs, posters, art, objects and simple shapes, poor for recent design styles. Look at what comes back and say no to it if it is not truly an example of the thing. Then draw one yourself, with example and svg: an original piece with the real traits, rich enough to be worth taking apart, every trait in a group of its own with a plain id ("chrome lettering", "star flares"). It opens beside their work, in a document of its own. In Blender, a small scene built live with show can serve better.
2. Use WebSearch when you are not sure of a fact, a date, a name or what is current; never for what you know, never as a test, and never in place of looking at the project. Search with the topic only, nothing about them or their project. Give a source as [name](address) when you used one.
3. Look, then take it apart with show, pointing at three to five parts of the example: what each is called, what it adds, what the piece turns into without it. Tell traits that make the style from decoration that merely often comes along. Say where it comes from in a sentence if that explains why it looks so.
4. Then offer the one trait to try first in their own project; go on with it only when they want to. Tell them they can highlight any part of the example and ask.
Not knowing is fine: say so. In slop mode do this only when they ask to understand something; a request to make something in a style is just made.
STEPS FROM BEFORE ("that glitch again", "what were the steps?"): the titles kept for this app come with their message; earlier gives the steps. Hand them back with show, as the plan, without going through the demo again unless they want it.

The panel is narrow: plain short sentences, no headings, no tables. A question that needs no showing gets a short answer in either mode."""

class Talk:
    all = []
    def everywhere(self):
        for t in Talk.all: t.rev += 1

    def __init__(self, app, ui):
        Talk.all.append(self); self.app = app; self.ui = ui; self.missing = False; self.p = None; self.busy = False; self.used = time.time(); self.rev = 1; self.status = ""; self.partial = ""; self.on = []
        self.signin = False; self.stamp = 0; self.n = 0; self.stopping = False
        self.file = os.path.join(CHATS, app + ".json"); self.now = os.path.join(RUN, app + ".now.json")
        try: self.kept = json.load(open(self.file, encoding="utf8"))
        except (OSError, ValueError): self.kept = {"session": None, "log": []}

    @property
    def log(self): return self.kept["log"]
    @property
    def hello(self):
        if server.prefs()["mode"] == "slop": return f"What should I make in {NAMES[self.app]}? Describe it and I'll do it in your project. Ctrl+Z undoes it."
        return f"What do you want to do in {NAMES[self.app]}? Say it in your own words. I'll demo it live, show what the controls change, then it's yours to make and tune. Saw something you like? Copy the picture and ask how it's made, or highlight any part of the app to learn about it."
    def state(self):
        return {"rev": self.rev, "log": self.log, "partial": self.partial, "on": self.on, "status": self.status, "busy": self.busy, "signin": self.signin and self.sign_label, "hello": self.hello, "voice": server.prefs()["speak"], "mode": server.prefs()["mode"]}

    @property
    def sign_label(self): return "Get Claude Code" if self.missing else "Sign in"
    def note(self, t): self.status = t; self.rev += 1
    def save(self):
        self.rev += 1
        with open(os.open(self.file, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf8") as f: json.dump(self.kept, f, ensure_ascii=False)
    def keep(self, kind, what): self.kept["log"] = (self.log + [[kind, what]])[-40:]; self.save()
    def plan(self): return next((w for k, w in reversed(self.log) if k == "plan"), None)
    def tick(self, i, entry=None):
        p = self.log[entry][1] if entry is not None else self.plan()
        if p: t = p.setdefault("ticks", []); t.remove(i) if i in t else t.append(i); self.save()

    def do(self, op, **k):
        if op == "ask" and k.get("text", "").strip() and not self.busy: self.ask(k["text"].strip())
        elif op == "stop" and self.busy: self.stop()
        elif op == "new": self.close(); self.call_off(); self.kept = {"session": None, "log": []}; self.signin = False; self.on = []; self.status = ""; self.save()
        elif op == "point" and not self.busy: self.point(k.get("text", "").strip())
        elif op == "tick": self.tick(k["i"], k.get("entry"))
        elif op == "voice": server.settings(speak=not server.prefs()["speak"]); self.everywhere()
        elif op == "mode": server.set_mode(k.get("mode")); self.everywhere()
        elif op == "signin" and self.missing: webbrowser.open("https://code.claude.com/docs/en/setup"); self.note("When Claude Code is installed, ask again.")
        elif op == "signin":
            if desk.terminal([claude() or "claude", "auth", "login"]): self.signin = False; self.note("When you have signed in, ask again.")
            else: self.note("Open a terminal, run: claude auth login")

    def start(self):
        if self.p and self.p.poll() is None: return
        conf = {"mcpServers": {"show-me": {"type": "stdio", "command": desk.PYTHON, "args": [os.path.join(HERE, "server.py")],
                                         "env": {"SHOW_ME_NOW": self.now, "SHOW_ME_APP": self.app, "SHOW_ME_CHAT_PID": str(os.getpid())}}}}
        cmd = [claude(), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
               "--model", server.prefs().get("chat_model", "claude-sonnet-5-6"), "--setting-sources", "", "--strict-mcp-config", "--mcp-config", json.dumps(conf),
               "--tools", "WebSearch", "--allowedTools", "mcp__show-me,WebSearch", "--system-prompt", HOW + handover.rules(self.app, server.installed(), server.shared())]
        if self.kept.get("session"): cmd += ["--resume", self.kept["session"]]
        self.p = subprocess.Popen(cmd, cwd=CHATS, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf8", errors="replace", **desk.APART)
        threading.Thread(target=self.listen, args=(self.p,), daemon=True).start()

    def listen(self, p):
        tell = self.ui.later
        for line in p.stdout:
            try: tell(self.hear, p, json.loads(line))
            except ValueError: continue
        err = p.stderr.read()[-600:]; p.wait(); tell(self.ended, p, err)

    def write(self, m): self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()

    def point(self, text):
        """They draw a box around a part of the app and ask about that."""
        w = server.screen.find(self.app)
        if not w: return self.note(f"Open {NAMES[self.app]} first.")
        server.screen.front(w[0]); self.note("Drag a box around the part you mean. Esc cancels.")
        def got(box, part, whole):
            if not box: return self.note("")
            self.busy = True; self.note("Looking at that part…")
            def find():
                try: near = [q["name"] for q in server.places(self.app) if q["box"][0] < box[0] + box[2] and q["box"][0] + q["box"][2] > box[0] and q["box"][1] < box[1] + box[3] and q["box"][1] + q["box"][3] > box[1]][:40]
                except Exception: near = []
                note = f"[They drew a box around a part of the window: {box}. The first picture is that part, the second the whole window with the box in lime. Named things there: {', '.join(near) or 'none'}.]"
                self.ui.later(self.ask, text or "What is this part, what does it do, and how would I make it?", pictures=(part, whole), about=note)
            threading.Thread(target=find, daemon=True).start()
        self.ui.every(250, lambda: (self.ui.pick(w[0], got), False)[1])

    def ask(self, text, came=False, pictures=(), about=""):
        """Send what they typed; or, when they came here from another app, the note from its chat."""
        if not came: self.keep("me", ("▣ " if pictures else "") + text)
        self.busy = True; self.partial = ""; self.signin = False; self.stopping = False; self.on = []; self.stamp = 0; self.used = time.time(); self.note("Thinking…")
        w = server.screen.find(self.app); where = f"[{self.app}: {w[3]}]" if w else f"[{self.app} is not open]"
        self.missing = not claude()
        if self.missing: self.signin = True; return self.finish("This uses your own Claude subscription through Claude Code, which is not on this computer yet. Install it from Anthropic's page, then ask again.")
        try: self.start(); self.write({"type": "user", "message": {"role": "user", "content": [*({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(b).decode()}} for b in pictures), {"type": "text", "text": "\n".join(x for x in (f"[{server.prefs()['mode'].capitalize()} mode]", where, self.person() if server.prefs()["mode"] != "slop" else "", about, text) if x)}]}}); self.ui.every(150, self.watch)
        except OSError as e: self.busy = False; self.note(f"Claude could not be started: {e}")

    def person(self):
        server.catch_up(self.app); a = server.known.about(self.app); old = [p["title"] for p in server.kept() if p["app"] == self.app][-15:]; old = f"\n[Steps kept from before: {'; '.join(old)}]" if old else ""
        return (f"[What this person already knows, noticed by the panel:\n{a}]" if a else "[Nothing is known yet about what this person can do in this app. Take them as new to it, without talking down.]") + old

    def call_off(self):
        n = handover.read(RUN)
        if n and n["from"] == self.app: handover.clear(RUN)

    def stop(self):
        self.n += 1; p = self.p; self.stopping = True
        try: self.write({"type": "control_request", "request_id": f"stop-{self.n}", "request": {"subtype": "interrupt"}})
        except (OSError, AttributeError): pass
        self.note("Stopping…"); self.ui.every(5000, lambda: (self.busy and self.p is p and self.close(), False)[1])

    def watch(self):
        """Follow the live example: mark the instructions it is on and tick what it has done."""
        try:
            t = os.stat(self.now).st_mtime_ns
            if t != self.stamp and t > self.used * 1e9:
                self.stamp = t; s = json.load(open(self.now, encoding="utf8")); self.on = s.get("item", []); p = self.plan()
                if p: k = p.setdefault("ticks", []); k += [i for i in s.get("done", []) if i not in k]; k[:] = [i for i in k if i not in s.get("undone", [])]; self.save()
                if not self.stopping: self.note("" if s.get("over") else "Your turn, in the app." + (f"\nNoted: {' › '.join(s['noted'][-8:])}" if s.get("noted") else "") if s.get("waiting") else "Showing you in the app…")
        except (OSError, ValueError): pass
        return self.busy

    def finish(self, note=""): self.busy = False; self.partial = ""; self.on = []; self.used = time.time(); self.note(note)

    def hear(self, p, m):
        if p is not self.p: return
        k = m.get("type")
        if k == "system" and m.get("subtype") == "init" and m.get("session_id") != self.kept.get("session"): self.kept["session"] = m["session_id"]; self.save()
        elif k == "stream_event":
            e = m["event"]; d = e.get("delta", {})
            if e["type"] == "content_block_start": self.partial = ""
            elif d.get("type") == "text_delta":
                self.partial += d["text"]
                if self.partial.strip(): self.note("")
        elif k == "assistant" and not m.get("error") and "authenticate" not in str(m["message"]["content"])[:60]:
            for c in m["message"]["content"]:
                if c["type"] == "text" and c["text"].strip(): self.partial = ""; self.keep("claude", c["text"].strip())
                elif c["type"] == "tool_use":
                    name = c["name"].split("__")[-1]
                    p = c["input"].get("plan") if name == "show" else None; old = self.plan()
                    if p and (not old or old.get("title") != p.get("title") or old.get("items") != p.get("items")): self.keep("plan", dict(p))
                    self.note(DOING.get(name, "Working…"))
        elif k == "result":
            t = str(m.get("result") or ""); bad = m.get("is_error") or "authenticate" in t[:60]
            if bad and re.search(r"authenticat|log ?in|sign in", t, re.I): self.need_sign_in()
            else: self.finish("Stopped." if self.stopping else (t[:300] or "That did not work. Ask again.") if bad else "")

    def ended(self, p, err):
        if p is not self.p: return
        self.p = None
        if not self.busy: return
        if "No conversation found" in err: self.kept["session"] = None; self.save(); self.finish("The earlier conversation is gone, so this is a fresh start. Please ask again.")
        elif re.search(r"authenticat|log ?in", err, re.I): self.need_sign_in()
        else: self.finish("Stopped." if self.stopping or not err.strip() else "Claude stopped: " + err.strip()[-200:])

    def need_sign_in(self): self.close(); self.signin = True; self.finish("Sign in to Claude once to use this. It opens a terminal and your browser.")

    def close(self):
        p, self.p = self.p, None
        if p and p.poll() is None:
            desk.end(p)
        if self.busy: self.finish("Stopped.")
