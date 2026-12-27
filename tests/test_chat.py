"""Real chat state, panel handlers and agent decoding, with no GUI or agent processes."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from types import SimpleNamespace as NS
from unittest.mock import patch

from standins import Case, APP, agents, chat, handover, s, talk


class Recorder(agents.Agent):
    running = True
    key, name = "claude", "Claude"
    @classmethod
    def where(cls): return "stand-in"
    def close(self): pass
    def ask(self, text, pictures=()): self.chat.sent.append((text.splitlines()[-1], pictures))


class Conversation(Case):
    def setUp(self):
        super().setUp()
        self.enterContext(patch.dict(agents.AGENTS, claude=Recorder))
        self.t = talk.Talk("photocraft", self.ui)
        self.t.sent = []

    def test_04_new_before_read(self):
        t = self.t
        pending = []
        t.helper = lambda got, **kw: pending.append((got, kw))
        f = self.work / "mine.psd"
        f.touch()
        t.do("attach", files=[str(f)])
        t.do("ask", text="old private question")
        self.assertTrue(t.busy)
        t.do("new")
        self.assertEqual(t.log, [])
        f.unlink()
        import picture
        got, args = pending.pop()
        got(picture.attach(args["attach"], args["out"], args["most"]))
        self.report("new chat sent", t.sent, "status", t.status)
        self.assertEqual((t.sent, t.log, t.busy), ([], [], False))

    def test_04_stop_before_highlight_lookup(self):
        t = self.t
        self.ui.front = lambda xid: None
        self.ui.pick = lambda xid, got: got([0,0,50,50], b"part", b"whole")
        deferred = []
        with patch.object(talk, "threading", NS(Thread=lambda target, daemon:
                NS(start=lambda: deferred.append(target)))), patch.object(s, "places", return_value=[]):
            t.do("point", text="explain this")
            self.ui.timers[250][0]()
            t.do("stop")
            deferred.pop()()
        self.report("sent after Stop", t.sent)
        self.assertEqual((t.sent, t.busy), ([], False))

    def test_05_stop_timer(self):
        t = self.t
        t.pick("codex")
        t.kept["by"] = "codex"
        a = t.agent = agents.Codex(t)
        a.p = NS(poll=lambda: None)
        a.thread = "thread"
        messages = []
        a.write = messages.append
        with patch.object(agents.Codex, "where", return_value="stand-in"), \
             patch.object(s.desk, "end", create=True) as kill:
            def begin(text, turn):
                t.do("ask", text=text)
                a.hear({"id": messages[-1]["id"], "result":{"turn":{"id":turn}}})
                self.assertEqual(a.turn, turn)
            begin("first", "A")
            t.do("stop")
            self.assertEqual(messages[-1]["method"], "turn/interrupt")
            a.hear({"method":"turn/completed","params":{"turn":{"status":"interrupted"}}})
            self.assertFalse(t.busy)
            begin("second", "B")
            self.ui.timers[5000][0]()  # first request's deadline
            self.report("turn", a.turn, "process closed", a.closed, "status", t.status)
            kill.assert_not_called()
            self.assertTrue(t.busy)

    def test_11_replay_after_undo(self):
        t = self.t
        t.now = s.NOW
        t.agent = Recorder(t)
        plan = {"title":"Test", "items":["Draw a rectangle"]}
        def run(n):
            t.busy = t.new_try = True
            t.used = 1000 + n
            t.event(t.agent, "tool", ("show", {"plan": plan}))
            result = self.show([dict(watch=[dict(item=1,action="Rectangle")],seconds=3)],
                               plan["items"], "photocraft")
            os.utime(t.now, (2000+n, 2000+n))
            t.watch()
            t.event(t.agent, "done", "")
            return result
        def person(t):
            if 1 < t < 2 and not self.doc.edits: self.doc.edit("Rectangle")
        self.ui.during = person
        run(1)
        self.assertEqual(t.plan()["ticks"], [1])
        self.doc.call("photocraft", "undo", {})
        t.keep("me", "I undid it, show me again")
        result = run(2)
        self.report("on retry", result, "panel ticks", t.plan()["ticks"])
        self.assertEqual(self.done, [])
        self.assertEqual(t.plan()["ticks"], [])

    def test_12_escape(self):
        # Import the real GTK handlers without constructing a native window.
        gi = NS(require_version=lambda *a: None)
        repo = NS(Gdk=NS(KEY_Escape=27, KEY_Return=13, KEY_KP_Enter=14,
                         ModifierType=NS(SHIFT_MASK=1)), Gtk=NS(Window=object),
                  GdkPixbuf=None, GdkX11=None, Gio=None, GLib=None, Pango=None)
        spec = importlib.util.spec_from_file_location("gtk_handlers", APP / "linview.py")
        gtk = importlib.util.module_from_spec(spec)
        with patch.dict(sys.modules, {"gi":gi,"gi.repository":repo}):
            spec.loader.exec_module(gtk)
        buf = NS(text="What does this control do?", get_bounds=lambda: (0,26), get_char_count=lambda: len(buf.text))
        buf.get_text = lambda *a: buf.text
        buf.set_text = lambda x: setattr(buf, "text", x)
        v = object.__new__(gtk.View)
        v.talk = self.t
        v.entry = NS(get_buffer=lambda: buf)
        self.ui.front = lambda xid: None
        def cancel(xid, done):
            pick = object.__new__(gtk.Pick)
            pick.done, pick.destroy = done, lambda: None
            with patch.object(gtk, "later", self.ui.later): pick.end()  # Escape
        self.ui.pick = cancel
        v.point()
        self.ui.timers[250][0]()
        self.report("draft", repr(buf.text), "log", self.t.log, "sent", self.t.sent)
        self.assertEqual((buf.text, self.t.log, self.t.sent), ("What does this control do?", [], []))

    @unittest.skipUnless(shutil.which("node"), "Node needed for the ScriptUI handlers")
    def test_13_effect_panel(self):
        first, last, draft = json.loads(subprocess.check_output(
            ["node", str(Path(__file__).with_name("effect.js"))]))
        t = talk.Talk("effectcraft", self.ui)
        t.sent = []
        p = object.__new__(chat.EffectPanel)
        p.main, p.seen, p.sent = NS(talk=lambda app: t), 0, None
        def call(tool, action, **kw):
            if action == "get":
                return {"root":{"children":[{"name":"out","text":last},
                                            {"name":"page","bounds":[0,0,224]}]}}
        p.call = call
        p.turn("panel")
        self.report("Ask wrote", first, "poll got", last, "draft", repr(draft), "log", t.log)
        self.assertEqual((t.kind.key, draft, t.log), ("codex", "", [["me", "How do I mask this layer?"]]))
        self.assertEqual(p.seen, 2)

    def test_15_old_conversation_gone(self):
        t = self.t
        t.kept = {"session": "1442dca6", "by": "claude", "log": [["me", "a pink box"], ["claude", "Press U."]]}
        self.ui.later = lambda f, *a, **k: f(*a, **k)
        t.ask("and now?")
        a = agents.Claude.__new__(agents.Claude); a.chat = t; a.closed = False; t.agent = a; a.close = lambda: None
        a.hear({"type": "result", "is_error": True, "errors": ["No conversation found with session ID: 1442dca6"]})
        self.report("sent", t.sent, "session", t.session, "log", t.log)
        self.assertEqual([q for q, _ in t.sent], ["and now?", "and now?"])
        self.assertTrue(t.busy)
        self.assertIsNone(t.session)
        self.assertEqual([w for k, w in t.log if k == "me"], ["a pink box", "and now?"])

    def arrivals(self, chats, **more):
        """Main.arrive with a pretend desktop; gives the chats that were opened."""
        m = object.__new__(chat.Main); m.talks = {}; m.docks = {}; m.coming = {}; m.here = {}; m.left = 0; out = []; have = {}
        m.appear = lambda app, focus=False: out.append(app); m.beside = lambda app: app == handover.START and more.get("launcher", False); m.ready = lambda app: more.get("ready", True)
        self.enterContext(patch.object(s, "screen", NS(there=lambda names: dict(have)))); self.enterContext(patch.object(s, "prefs", return_value={"chats": chats}))
        return m, have, out

    def test_16_agent_opens_app(self):
        m, have, out = self.arrivals({"photocraft": False})
        m.opening("photocraft"); m.arrive(); self.assertEqual(out, [])
        have["photocraft"] = 7; m.arrive(); m.arrive(); self.assertEqual(out, ["photocraft"])

    def test_16_person_opens_app(self):
        m, have, out = self.arrivals({"photocraft": True, "vectorcraft": False})
        have.update(photocraft=7, vectorcraft=8, deckcraft=9); m.arrive(); m.arrive(); self.assertEqual(out, ["photocraft"])

    def test_16_from_the_launcher(self):
        m, have, out = self.arrivals({"vectorcraft": False}, launcher=True)
        have.update(vectorcraft=8, deckcraft=9); m.arrive(); self.assertEqual(out, ["deckcraft"])

    def test_16_blender_not_ready(self):
        m, have, out = self.arrivals({}, ready=False)
        m.opening("blender"); have["blender"] = 5; m.arrive(); self.assertEqual(out, [])
        m.ready = lambda app: True; m.arrive(); self.assertEqual(out, ["blender"])

    def test_17_launcher_has_one_way(self):
        """Its agent cannot open an app without handing the work over."""
        env = {**os.environ, "SHOW_ME_APP": handover.START}
        r = subprocess.run([sys.executable, "-B", "-c", f"import sys; sys.path.insert(0, {str(APP)!r}); import server; print(sorted(server.DO))"], env=env, capture_output=True, text=True).stdout
        self.assertIn("switch_app", r); self.assertNotIn("open_app", r)

    def test_14_handover(self):
        m = object.__new__(chat.Main)
        t = self.t
        m.talks = {t.app: t}
        m.met = m.tried = None
        m.docks = {t.app: NS(on=True, view=NS(in_front=lambda: False))}
        with patch.dict(os.environ, SHOW_ME_APP="vectorcraft"), \
             patch.object(s, "installed", return_value=[t.app]), \
             patch.object(s, "RUN", str(self.work)), \
             patch.object(agents.Codex, "where", return_value=None):
            s.switch_app(t.app, making="poster", next="place the skyline")
            m.meet()
            m.talk("vectorcraft").pick("codex")
            m.since -= 7
            m.meet()
            m.meet()
        note = handover.read(str(self.work))
        self.report("pending", note, "destination", t.status, "busy", t.busy, "log", t.log)
        self.assertIsNotNone(note)
        self.assertEqual(t.need, "get")
        self.assertFalse(t.busy)
        self.assertNotIn("Picking up", t.status)
        self.assertEqual(t.log, [])

    def test_words_while_busy(self):
        """Written while an answer is under way: read by the showing, or sent when the answer is done."""
        t = self.t
        t.agent = Recorder(t)
        t.do("ask", text="first")
        t.do("ask", text="wait, it made the canvas already")
        with patch.object(s, "SAID", t.said): self.assertEqual(s.they_wrote(), "wait, it made the canvas already")
        t.event(t.agent, "done", "")
        self.assertEqual(t.sent, [("first", ())])  # the showing had it
        t.do("ask", text="second")
        t.do("ask", text="and this")
        t.event(t.agent, "done", "")
        self.assertEqual([x for x, _ in t.sent], ["first", "second", "and this"])
        self.assertEqual([x for k, x in t.log if k == "me"], ["first", "wait, it made the canvas already", "second", "and this"])
        t.do("new")
        self.assertFalse(os.path.exists(t.said))

    def test_safe_stop_pending_file(self):
        pending = []
        self.t.helper = lambda got, **kw: pending.append(got)
        self.t.do("attach", files=["video.mp4"])
        self.t.do("ask", text="what is this?")
        self.t.do("stop")
        pending.pop()({"kind":"video"})
        self.assertEqual(self.t.sent, [])
        self.assertFalse(self.t.busy)

    def test_safe_agent_death_and_quota(self):
        t = self.t
        t.agent, t.busy = agents.Claude(t), True
        t.agent.ended("process crashed")
        self.assertFalse(t.busy)
        self.assertIn("process crashed", t.status)
        t.agent, t.busy = agents.Codex(t), True
        t.agent.hear({"method":"turn/completed", "params":{"turn":{
            "status":"failed","error":{"message":"quota exhausted"}}}})
        self.assertIn("quota exhausted", t.status)
        self.assertFalse(t.busy)

    def test_safe_signin_and_stale_events(self):
        t = self.t
        previous = t.agent = agents.Claude(t)
        t.busy = True
        previous.hear({"type":"result", "is_error":True, "result":"Please log in"})
        self.assertFalse(t.busy)
        self.assertEqual(t.need, "signin")
        t.agent, t.busy = Recorder(t), True
        t.event(previous, "done", "stale")
        self.assertTrue(t.busy)

    def test_safe_missing_handover_file(self):
        n = dict(making="poster", next="place image", file=str(self.work / "moved.png"))
        n["from"] = "photocraft"
        self.assertIn("not there", handover.told(n))
