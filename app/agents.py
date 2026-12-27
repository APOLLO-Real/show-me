"""Who answers in the chat: Claude Code, Codex or OpenClaw, whichever the person has and picks.

Each is the person's own program, started or reached unchanged and signed in by them. Nothing here
keeps an account detail. All three are used the same way by talk.py:

    a = AGENTS[name](chat); a.ask(text, pictures); a.stop(); a.close()

and tell what happens through chat.event(a, kind, value), always on the main loop:
    session  the id to go on with later          text   a piece of an answer as it is written
    fresh    a new piece of text begins          said   a finished piece of text
    tool     (name, input) a tool is being used  done   the turn is over: "" or what went wrong
    signin   they have to sign in first          setup  something has to be set up first
    gone     the kept conversation is not there any more
"""
import base64, glob, http.client, json, os, queue, re, secrets, shutil, subprocess, threading, webbrowser
import server
from server import DATA, desk

HERE = os.path.dirname(os.path.abspath(__file__)); HOME = os.path.expanduser("~"); WIN = os.name == "nt"

def program(name, *more):
    """A command-line program. The desktop starts us without what the person's terminal adds to PATH, so look in the usual places too."""
    near = [os.path.join(HOME, *p.split("/")) for p in (".local/bin", ".npm-global/bin", ".bun/bin", ".volta/bin", f".{name}/bin")] + ["/usr/local/bin", "/opt/homebrew/bin"]
    if WIN: near += [os.path.join(os.environ.get("APPDATA", HOME), "npm"), os.path.join(HOME, ".local", "bin")]
    near += sorted(glob.glob(os.path.join(HOME, ".nvm/versions/node/*/bin")) + glob.glob(os.path.join(HOME, ".local/share/fnm/node-versions/*/installation/bin")), reverse=True)
    return shutil.which(name) or shutil.which(name, path=os.pathsep.join(near)) or next((p for m in more for p in sorted(glob.glob(m), reverse=True) if os.path.isfile(p)), None)

def mime(b): return "image/jpeg" if b[:3] == b"\xff\xd8\xff" else "image/png"

class Agent:
    """What the three have in common. `chat` gives the app, the instructions and the folder."""
    key = name = ""; link = ""; missing = ""; sign_text = ""
    def __init__(self, chat): self.chat = chat; self.closed = False
    @classmethod
    def where(cls): return None
    @property
    def running(self): return False
    def tell(self, kind, value=None): self.chat.ui.later(self.chat.event, self, kind, value)
    def tools_env(self): return {"SHOW_ME_NOW": self.chat.now, "SHOW_ME_APP": self.chat.app, "SHOW_ME_CHAT_PID": str(os.getpid()), "SHOW_ME_AGENT": self.name}
    def sign_in(self): return False
    def set_up(self): pass

class Lines(Agent):
    """An agent that is a program of its own, with one JSON message a line both ways."""
    p = None
    @property
    def running(self): return bool(self.p) and self.p.poll() is None
    def launch(self, cmd):
        self.p = subprocess.Popen(cmd, cwd=self.chat.folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf8", errors="replace", **desk.APART)
        self.err = []; t = threading.Thread(target=lambda e=self.p.stderr: self.err.extend(iter(lambda: e.read(400), "")), daemon=True); t.start()
        threading.Thread(target=self.listen, args=(self.p, t), daemon=True).start()
    def listen(self, p, errors):
        for line in p.stdout:
            try: m = json.loads(line)
            except ValueError: continue
            if isinstance(m, dict): self.chat.ui.later(self.hear, m)
        p.wait(); errors.join(1); self.chat.ui.later(self.ended, "".join(self.err)[-600:].strip())
    def write(self, m): self.p.stdin.write(json.dumps(m) + "\n"); self.p.stdin.flush()
    def hear(self, m): pass
    def ended(self, err):
        if not self.closed: self.chat.event(self, "done", f"{self.name} stopped: {err[-200:]}" if err else f"{self.name} stopped. Ask again.")
    def close(self):
        self.closed = True
        if self.running: desk.end(self.p)

# ---------------------------------------------------------------- Claude Code
class Claude(Lines):
    key, name = "claude", "Claude"; link = "https://code.claude.com/docs/en/setup"; get = "Get Claude Code"
    missing = "This uses your own Claude subscription through Claude Code, which is not on this computer yet. Install it from Anthropic's page, then ask again."
    sign_text = "Sign in to Claude once to use this. It opens a terminal and your browser."; by_hand = "claude auth login"
    @classmethod
    def where(cls): return os.environ.get("SHOW_ME_CLAUDE") or program("claude")

    def __init__(self, chat): super().__init__(chat); self.n = 0

    def ask(self, text, pictures=()):
        if not self.running: self.start()
        self.write({"type": "user", "message": {"role": "user", "content": [*({"type": "image", "source": {"type": "base64", "media_type": mime(b), "data": base64.b64encode(b).decode()}} for b in pictures), {"type": "text", "text": text}]}})

    def start(self):
        conf = {"mcpServers": {"show-me": {"type": "stdio", "command": desk.PYTHON, "args": [os.path.join(HERE, "server.py")], "env": self.tools_env()}}}
        cmd = [self.where(), "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
               "--model", server.prefs().get("chat_model", "claude-sonnet-5-6"), "--setting-sources", "", "--strict-mcp-config", "--mcp-config", json.dumps(conf),
               "--tools", "WebSearch", "--allowedTools", "mcp__show-me,WebSearch", "--system-prompt", self.chat.rules()]
        if self.chat.session: cmd += ["--resume", self.chat.session]
        self.launch(cmd)

    def stop(self):
        self.n += 1
        try: self.write({"type": "control_request", "request_id": f"stop-{self.n}", "request": {"subtype": "interrupt"}})
        except (OSError, AttributeError): pass

    @staticmethod
    def signed_out(t): return re.search(r"authenticat|log ?in|sign in", t, re.I)

    def hear(self, m):
        if self.closed: return
        k = m.get("type"); tell = lambda *a: self.chat.event(self, *a)
        if k == "system" and m.get("subtype") == "init": tell("session", m.get("session_id"))
        elif k == "stream_event":
            e = m["event"]; d = e.get("delta", {})
            if e["type"] == "content_block_start": tell("fresh")
            elif d.get("type") == "text_delta": tell("text", d["text"])
        elif k == "assistant" and not m.get("error") and "authenticate" not in str(m["message"]["content"])[:60]:
            for c in m["message"]["content"]:
                if c["type"] == "text": tell("said", c["text"])
                elif c["type"] == "tool_use": tell("tool", (c["name"].split("__")[-1], c["input"]))
        elif k == "result":
            t = str(m.get("result") or ""); bad = m.get("is_error") or "authenticate" in t[:60]
            if bad and re.search(r"No conversation found|--resume", str(m.get("errors"))): tell("gone")  # Claude Code clears old conversations away after some weeks
            elif bad and self.signed_out(t): tell("signin")
            else: tell("done", (t[:300] or "That did not work. Ask again.") if bad else "")

    def ended(self, err):
        if self.closed: return
        if "No conversation found" in err: self.chat.event(self, "gone")
        elif re.search(r"authenticat|log ?in", err, re.I): self.chat.event(self, "signin")
        else: super().ended(err)

    def sign_in(self): return desk.terminal([self.where() or "claude", "auth", "login"])

# ---------------------------------------------------------------- Codex
class Codex(Lines):
    """Codex through `codex app-server`, the way other programs are meant to use it. The person's own settings
    stay as they are: what differs here (only our tools, no shell, nothing written) goes with this one conversation."""
    key, name = "codex", "Codex"; link = "https://developers.openai.com/codex/cli"; get = "Get Codex"
    missing = "This uses your own ChatGPT plan through Codex, which is not on this computer yet. Install it from OpenAI's page, then ask again."
    sign_text = "Sign in to Codex once to use this. It opens a terminal and your browser."; by_hand = "codex login"
    OFF = ("shell_tool", "unified_exec", "apps", "plugins", "multi_agent", "image_generation", "browser_use", "computer_use", "goals", "hooks", "sleep_tool", "skill_mcp_dependency_install")
    # Codex gives a tool server hardly anything of the desktop's environment. These, by name, are what ours needs to find the screen and the apps.
    PASS = re.compile(r"(SHOW_ME_|XDG_|LC_|PHOTOCRAFT_)\w+$|(DISPLAY|XAUTHORITY|WAYLAND_DISPLAY|DBUS_SESSION_BUS_ADDRESS|AT_SPI_BUS_ADDRESS|PULSE_SERVER|DESKTOP_SESSION|BLENDER_PORT|PATH|LANG|TMPDIR|"
                      r"LOCALAPPDATA|APPDATA|PROGRAMDATA|PROGRAMFILES(\(X86\))?|PROGRAMW6432|USERPROFILE|SYSTEMROOT|WINDIR|TEMP|TMP|COMSPEC|PATHEXT)$", re.I)
    @classmethod
    def where(cls): return os.environ.get("SHOW_ME_CODEX") or program("codex", "/usr/lib/chatgpt/resources/codex", "/opt/*/resources/codex")

    def __init__(self, chat): super().__init__(chat); self.n = 0; self.wait = {}; self.thread = self.turn = None; self.next = None; self.stopping = False; self.why = ""

    def call(self, method, params, then=None):
        self.n += 1; self.wait[self.n] = then; self.write({"id": self.n, "method": method, "params": params})

    def ask(self, text, pictures=()):
        self.next = [{"type": "text", "text": text}, *({"type": "image", "url": f"data:{mime(b)};base64," + base64.b64encode(b).decode()} for b in pictures)]; self.stopping = False; self.why = ""
        if self.running and self.thread: return self.go()
        self.launch([self.where(), "app-server"])
        self.call("initialize", {"clientInfo": {"name": "show_me", "title": "Show Me", "version": server.VERSION}}, self.ready)

    def ready(self, r, bad):
        if bad: return self.fail(bad)
        self.write({"method": "initialized"}); self.call("account/read", {}, self.known)

    def known(self, r, bad):
        if not bad and r.get("requiresOpenaiAuth") and not r.get("account"): return self.chat.event(self, "signin")
        self.call("config/read", {"includeLayers": False}, self.open)

    def open(self, r, bad):
        """Start or go on. Tool servers the person has set up for Codex are switched off for this conversation only."""
        theirs = ((r or {}).get("config") or {}).get("mcp_servers") or {}
        mine = {"command": desk.PYTHON, "args": [os.path.join(HERE, "server.py")], "env": self.tools_env(), "env_vars": [k for k in os.environ if self.PASS.match(k)], "enabled": True, "required": True, "default_tools_approval_mode": "approve", "startup_timeout_sec": 30, "tool_timeout_sec": 1800}
        conf = {"mcp_servers": {**{k: {"enabled": False} for k in theirs if k != "show-me"}, "show-me": mine},
                **{f"features.{f}": False for f in self.OFF}, "web_search": "live", "project_doc_max_bytes": 0}
        p = {"cwd": self.chat.folder, "sandbox": "read-only", "approvalPolicy": "never", "baseInstructions": self.chat.rules() + "\n\nWork alone: start no other agents. You cannot change files here; the show-me tools are your only way to the person's apps.", "config": conf}
        if server.prefs().get("codex_model"): p["model"] = server.prefs()["codex_model"]
        if self.chat.session: self.call("thread/resume", {**p, "threadId": self.chat.session}, self.opened)
        else: self.call("thread/start", p, self.opened)

    def opened(self, r, bad):
        if bad and self.chat.session: return self.chat.event(self, "gone")
        if bad: return self.fail(bad)
        self.thread = r["thread"]["id"]; self.chat.event(self, "session", self.thread); self.go()

    def go(self):
        if self.stopping: return self.chat.event(self, "done", "")
        what, self.next = self.next, None
        def begun(r, bad):
            if bad: return self.fail(bad)
            self.turn = r["turn"]["id"]
            if self.stopping: self.stop()
        self.call("turn/start", {"threadId": self.thread, "input": what}, begun)

    def fail(self, bad):
        t = str(bad.get("message") or bad)
        self.chat.event(self, *(("signin",) if re.search(r"unauthori[sz]ed|\b401\b|log ?in|sign in|auth\.json", t, re.I) else ("done", "Codex: " + t[:280])))

    def stop(self):
        self.stopping = True
        if self.turn: self.call("turn/interrupt", {"threadId": self.thread, "turnId": self.turn})

    def hear(self, m):
        if self.closed: return
        tell = lambda *a: self.chat.event(self, *a); k, p = m.get("method"), m.get("params") or {}
        if k is None:  # an answer to one of ours
            then = self.wait.pop(m.get("id"), None)
            if then: then(m.get("result") or {}, m.get("error"))
        elif "id" in m:  # it asks for a permission; nothing beyond our own tools is given here
            if k == "mcpServer/elicitation/request": self.write({"id": m["id"], "result": {"action": "accept" if p.get("serverName") == "show-me" else "decline", "content": {}}})
            elif k in ("item/commandExecution/requestApproval", "item/fileChange/requestApproval"): self.write({"id": m["id"], "result": {"decision": "decline"}})
            else: self.write({"id": m["id"], "error": {"code": -32601, "message": "not available here"}})
        elif p.get("threadId") not in (None, self.thread): return
        elif k == "item/started":
            i = p["item"]
            if i["type"] == "agentMessage": tell("fresh")
            elif i["type"] == "mcpToolCall" and i.get("server") == "show-me": tell("tool", (i["tool"], i.get("arguments") or {}))
            elif i["type"] == "webSearch": tell("tool", ("WebSearch", {}))
        elif k == "item/agentMessage/delta": tell("text", p["delta"])
        elif k == "item/completed" and p["item"]["type"] == "agentMessage": tell("said", p["item"].get("text", ""))
        elif k == "error" and not p.get("willRetry"): self.why = str((p.get("error") or {}).get("message", ""))
        elif k == "turn/completed":
            self.turn = None; t = p["turn"]
            if t.get("status") == "failed": self.fail(t.get("error") or {"message": self.why or "that did not work. Ask again."})
            else: tell("done", "")

    def sign_in(self): return desk.terminal([self.where() or "codex", "login"])

# ---------------------------------------------------------------- OpenClaw
class Tools:
    """Our own tool server, for an agent that has us run the tools."""
    def __init__(self, env):
        self.p = subprocess.Popen([desk.PYTHON, os.path.join(HERE, "server.py")], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, encoding="utf8", env={**os.environ, **env}, **desk.APART)
        self.n = 0; self.wait = {}; self.lock = threading.Lock(); threading.Thread(target=self.listen, daemon=True).start()
        self.rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "show-me-chat", "version": "1"}}); self.list = self.rpc("tools/list", {})["tools"]
    def listen(self):
        for line in self.p.stdout:
            try: m = json.loads(line)
            except ValueError: continue
            q = self.wait.pop(m.get("id"), None)
            if q: q.put(m)
        for q in list(self.wait.values()): q.put({})
    def write(self, m):
        with self.lock: self.p.stdin.write(json.dumps({"jsonrpc": "2.0", **m}) + "\n"); self.p.stdin.flush()
    def rpc(self, method, params):
        self.n += 1; q = self.wait[self.n] = queue.Queue(); self.last = self.n; self.write({"id": self.n, "method": method, "params": params}); return q.get().get("result") or {"content": [{"type": "text", "text": "The tool did not answer."}]}
    def cancel(self):
        try: self.write({"method": "notifications/cancelled", "params": {"requestId": self.last}})
        except OSError: pass
    def close(self): desk.end(self.p)

class OpenClaw(Agent):
    """OpenClaw through its gateway's chat endpoint. It asks for our tools by name and we run them here, so they
    are never added to its settings and its other agents, which may talk to other people, do not have them.

    The conversation belongs to an agent of its own, `show-me`, that has none of OpenClaw's tools except web
    search. With the main agent, human mode would be a request only: that one can run programs."""
    key, name = "openclaw", "OpenClaw"; link = "https://docs.openclaw.ai/install"; get = "Get OpenClaw"
    missing = "OpenClaw is not on this computer yet. Install it from its page, then ask again."
    ID = "show-me"; DENY = ["gateway", "bundle-mcp", "group:runtime", "group:fs", "group:nodes", "group:messaging", "group:automation", "group:memory", "group:sessions", "group:ui"]
    ROUNDS = 60

    @classmethod
    def home(cls): return os.environ.get("OPENCLAW_STATE_DIR") or os.path.join(HOME, ".openclaw")
    @classmethod
    def where(cls):
        p = program("openclaw"); return p or (cls.config() is not None and "gateway") or None
    @classmethod
    def config(cls):
        """Its settings, read each time and never kept. None when there are none."""
        try:
            with open(os.environ.get("OPENCLAW_CONFIG_PATH") or os.path.join(cls.home(), "openclaw.json"), encoding="utf8") as f: t = f.read()
        except OSError: return None
        for tidy in (lambda s: s, lambda s: re.sub(r",(\s*[}\]])", r"\1", re.sub(r'("(?:\\.|[^"\\])*")|//[^\n]*|/\*.*?\*/', lambda m: m[1] or "", s, flags=re.S))):
            try: return json.loads(tidy(t))
            except ValueError: pass
        return {}
    @classmethod
    def way(cls):
        """(port, key) of the gateway on this computer. The key goes into the request and nowhere else."""
        g = (cls.config() or {}).get("gateway") or {}; a = g.get("auth") or {}; kind = "password" if a.get("mode") == "password" else "token"; k = a.get(kind)
        if isinstance(k, dict): k = os.environ.get(str(k.get("id"))) if k.get("source") == "env" else None
        if isinstance(k, str) and (m := re.fullmatch(r"\$\{(\w+)\}", k)): k = os.environ.get(m[1])
        return int(os.environ.get("OPENCLAW_GATEWAY_PORT") or g.get("port") or 18789), k or os.environ.get(f"OPENCLAW_GATEWAY_{kind.upper()}") or ""

    def __init__(self, chat): super().__init__(chat); self.tools = None; self.net = None; self.turn = 0; self.first = True
    @property
    def running(self): return self.tools is not None

    def request(self, method, path, body=None, wait=30):
        port, key = self.way(); c = http.client.HTTPConnection("127.0.0.1", port, timeout=wait)
        c.request(method, path, body and json.dumps(body), {"Content-Type": "application/json", **({"Authorization": "Bearer " + key} if key else {})}); return c, c.getresponse()

    def ready(self):
        """None, or what is still to be done: start, setup, key."""
        try: c, r = self.request("GET", "/v1/models", wait=8)
        except OSError: return "start"
        try: t = r.read().decode("utf8", "replace")
        finally: c.close()
        if r.status in (401, 403): return "key"
        if r.status == 503: raise ValueError("it is still starting up. Ask again in a moment.")
        if r.status != 200: return "setup"
        try: return None if f"openclaw/{self.ID}" in [m.get("id") for m in json.loads(t).get("data", [])] else "setup"
        except (ValueError, AttributeError): return "setup"

    def ask(self, text, pictures=()): self.turn += 1; threading.Thread(target=self.work, args=(self.turn, text, pictures), daemon=True).start()
    def on(self, turn): return turn == self.turn and not self.closed

    def work(self, turn, text, pictures):
        tell = lambda *a: self.on(turn) and self.tell(*a)
        try:
            need = self.ready()
            if need: return tell("setup", need)
            if not self.tools: self.tools = Tools(self.tools_env())
            if not self.chat.session: self.chat.session = f"show-me:{self.chat.app}:{secrets.token_hex(6)}"; tell("session", self.chat.session)
            image = lambda d, kind="image/png": {"type": "image_url", "image_url": {"url": f"data:{kind};base64,{d}"}}
            new = [{"role": "user", "content": [{"type": "text", "text": text}, *(image(base64.b64encode(b).decode(), mime(b)) for b in pictures)]}]
            for _ in range(self.ROUNDS):
                said, calls = self.once(turn, new, tell)
                if not self.on(turn): return
                if said.strip(): tell("said", said)
                if not calls: return tell("done", "")
                new = [{"role": "assistant", "content": said, "tool_calls": calls}]; seen = []
                for c in calls:
                    name = c["function"]["name"]
                    try: args = json.loads(c["function"]["arguments"] or "{}")
                    except ValueError: args = None
                    tell("tool", (name, args or {}))
                    r = self.tools.rpc("tools/call", {"name": name, "arguments": args}) if isinstance(args, dict) else {"content": [{"type": "text", "text": "The arguments were not valid JSON. Send them again."}]}
                    if not self.on(turn): return
                    new.append({"role": "tool", "tool_call_id": c["id"], "content": "\n".join(p["text"] for p in r["content"] if p["type"] == "text") or "Done."})
                    seen += [image(p["data"], p.get("mimeType", "image/png")) for p in r["content"] if p["type"] == "image"]
                # Its endpoint takes pictures only in what a user says, so those of a tool follow as such a message.
                if seen: new.append({"role": "user", "content": [{"type": "text", "text": f"[The panel: the picture{'s' if len(seen) > 1 else ''} that came with the tool's answer above. The person typed nothing. Go on.]"}, *seen[-6:]]})
            tell("done", "That took too many steps, so it was stopped here. Ask again to go on.")
        except (OSError, http.client.HTTPException, ValueError, KeyError) as e: tell("done", f"OpenClaw: {str(e)[:260] or type(e).__name__}")

    def once(self, turn, new, tell):
        """One request: (text, tool calls). The conversation itself is kept by OpenClaw."""
        offer = [{"type": "function", "function": {"name": t["name"], "description": t["description"], "parameters": t["inputSchema"]}} for t in self.tools.list]
        how = ("\n\nYOUR TOOLS here are the show-me tools below. If you see them as tools of your own, call them directly. If you only see dispatch_action, call each through it, with the tool's name as id and its input as args; "
               "they are complete below, so there is no need for tool_search or tool_describe. Pictures a tool takes reach you in the next message. You have no other way to reach the person's apps.\n" + json.dumps([o["function"] for o in offer], ensure_ascii=False))
        body = {"model": f"openclaw/{self.ID}", "user": self.chat.session, "stream": True, "tools": offer, "messages": [{"role": "system", "content": self.chat.rules() + how}, *new]}
        c, r = self.request("POST", "/v1/chat/completions", body, wait=900); self.net = c; said = ""; calls = {}
        try:
            if r.status != 200:
                t = r.read().decode("utf8", "replace")
                try: t = json.loads(t)["error"]["message"]
                except (ValueError, KeyError, TypeError): t = t or r.reason
                raise ValueError(str(t))
            tell("fresh")
            for line in r:
                if not self.on(turn): break
                line = line.decode("utf8", "replace").strip()
                if not line.startswith("data: {"): continue
                m = json.loads(line[6:])
                if m.get("error"): raise ValueError(str(m["error"].get("message") or m["error"]))
                for ch in m.get("choices") or []:
                    d = ch.get("delta") or {}
                    if d.get("content"): said += d["content"]; tell("text", d["content"])
                    for t in d.get("tool_calls") or []:
                        k = calls.setdefault(t.get("index", 0), {"id": "", "type": "function", "function": {"name": "", "arguments": ""}}); f = t.get("function") or {}
                        k["id"] = t.get("id") or k["id"]; k["function"]["name"] += f.get("name") or ""; k["function"]["arguments"] += f.get("arguments") or ""
        finally: self.net = None; c.close()
        return said, [calls[i] for i in sorted(calls)]

    def stop(self):
        """Leaving the line makes OpenClaw stop as well."""
        self.turn += 1; c = self.net
        if self.tools: self.tools.cancel()
        if c and c.sock:
            try: c.sock.shutdown(2)
            except OSError: pass
        self.chat.event(self, "done", "")

    def close(self):
        self.closed = True; self.turn += 1; c = self.net; t, self.tools = self.tools, None
        if c and c.sock:
            try: c.sock.shutdown(2)
            except OSError: pass
        if t: t.close()

    # ---- what has to be set up, once and only when they press the button
    NEED = {"start": ("OpenClaw is not running. Start it, then ask again.", "Start OpenClaw"),
            "key": ("OpenClaw did not accept the key from its own settings file. Open its settings, check the gateway's sign-in, then ask again.", "How to fix it"),
            "setup": ("One thing first. This adds an agent called Show Me to your OpenClaw and turns on its chat endpoint, for programs on this computer that have its key. The new agent gets Show Me's tools and web search, nothing else. Your other agents stay as they are.", "Add to OpenClaw")}

    def patch(self):
        d = os.path.join(DATA, "openclaw"); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, "AGENTS.md"), "w", encoding="utf8") as f: f.write("# Show Me\n\nYou answer in the chat panel of Show Me, inside a creative app. Your instructions come with each message.\nThis folder needs no upkeep: write no memory files and do no first-run introduction.\n")
        for n in ("SOUL.md", "IDENTITY.md", "USER.md"):
            if not os.path.exists(os.path.join(d, n)): open(os.path.join(d, n), "w").close()
        return {"gateway": {"http": {"endpoints": {"chatCompletions": {"enabled": True}}}},
                "agents": {"entries": {self.ID: {"name": "Show Me", "workspace": d, "skills": [], "tools": {"profile": "minimal", "alsoAllow": ["web_search"], "deny": self.DENY}}}}}

    def set_up(self, need, then):
        """then(text) is called on the main loop when it is done."""
        cli = program("openclaw")
        if need == "key": webbrowser.open("https://docs.openclaw.ai/gateway/authentication"); return then("When it is fixed, ask again.")
        if not cli: return then("The openclaw command was not found. In a terminal, run: openclaw gateway start" if need == "start" else "The openclaw command was not found, so it could not be set up from here.")
        def work():
            try:
                if need == "start": r = subprocess.run([cli, "gateway", "start"], capture_output=True, encoding="utf8", errors="replace", timeout=90, stdin=subprocess.DEVNULL, **desk.QUIET)
                else: r = subprocess.run([cli, "config", "patch", "--stdin"], input=json.dumps(self.patch()), capture_output=True, encoding="utf8", errors="replace", timeout=90, **desk.QUIET)
                said = (r.stderr or r.stdout).strip().splitlines(); why = "" if r.returncode == 0 else said[-1][:240] if said else "it did not say why"
            except (OSError, subprocess.TimeoutExpired) as e: why = str(e)[:240]
            for _ in range(20):
                try:
                    if why or self.ready() != need: break
                except ValueError: pass  # still starting
                threading.Event().wait(0.5)
            else: why = "it was set, but OpenClaw does not show it yet. Restart its gateway once"
            self.chat.ui.later(then, "Ready. Ask again." if not why else f"That did not work: {why}")
        threading.Thread(target=work, daemon=True).start()

AGENTS = {a.key: a for a in (Claude, Codex, OpenClaw)}

def chosen():
    """The one they picked, or else the first that is on this computer."""
    k = server.prefs().get("agent")
    return k if k in AGENTS else next((k for k, a in AGENTS.items() if a.where()), "claude")
