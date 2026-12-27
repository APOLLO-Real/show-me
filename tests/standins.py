"""Headless fixtures for `python3 -m unittest discover -s tests`: no apps, windows or accounts. All writes go to a temporary directory.

Most cases here were found by letting an agent look for wrong turns that ordinary people take."""
import sys
sys.dont_write_bytecode = True
import json
import os
from pathlib import Path
import queue
import tempfile
from types import SimpleNamespace as NS
import unittest
from unittest.mock import patch

APP = Path(__file__).resolve().parents[1] / "app"
sys.path.insert(0, str(APP))
root = tempfile.TemporaryDirectory()
desk = NS(DATA=root.name, RUN=root.name, Screen=NS, OVERLAY=[], VOICE=[],
          buttons=lambda *a: [], PYTHON=sys.executable, QUIET={}, documents=lambda: root.name, program=lambda app: None)
sys.modules["win" if os.name == "nt" else "lin"] = desk
sys.modules["winview" if os.name == "nt" else "linview"] = NS()
os.environ.update(SHOW_ME_CHATS=root.name, SHOW_ME_CHAT_PID="99",
                  SHOW_ME_NOW=str(Path(root.name) / "now"), SHOW_ME_TEST="1")
import server as s
import agents, chat, talk, handover, demo


class Desktop:
    """A clock advanced by the overlay queue. Events can happen during real pause()."""
    def __init__(self):
        self.t = 1000.
        self.focus = 7
        self.x = 0
        self.mouse = (0, 0, False)
        self.cards = []
        self.title = "drawing"
        self.p = None
        self.q = self
        self.events = []
        self.timers = {}

    def time(self): return self.t
    def active_pid(self): return self.focus
    def pointer(self): return self.mouse
    def over(self, x, y, skip=None): return self.focus
    def find(self, app): return (1, 7, [self.x, 0, 800, 600], self.title)
    need = find
    def ended(self, app, pid): return not self.find(app)
    def of_pid(self, pid): return None
    def empty(self): return not self.events
    def send(self, op, **kw):
        if op == "step":
            self.cards.append(kw)
            self.events.append({"ev": "arrived"})

    def during(self, t): pass
    def get(self, timeout):
        if self.events: return self.events.pop(0)
        self.t += timeout
        self.during(self.t - 1000)
        if self.events: return self.events.pop(0)
        raise queue.Empty

    def every(self, ms, fn): self.timers.setdefault(ms, []).append(fn)
    def later(self, fn, *a, **kw): fn(*a, **kw)


class Drawing:
    """Each edit adds one undo entry and a layer. History includes the initial state."""
    def __init__(self):
        self.edits = []
        self.undone = []
        self.calls = []

    def edit(self, label):
        self.edits.append(label)
        self.undone.clear()

    def call(self, app, tool, args):
        self.calls.append(tool)
        if tool == "inspect_document":
            result = dict(history=["Open", *self.edits],
                          layers=[dict(id=i, name=name) for i, name in enumerate(self.edits)])
        elif tool == "undo": result = self.undone.append(self.edits.pop())
        elif tool == "redo": result = self.edits.append(self.undone.pop())
        else: result = self.edit(tool)
        return [{"type": "text", "text": json.dumps(result)}]


class Case(unittest.TestCase):
    def setUp(self):
        self.ui, self.doc = Desktop(), Drawing()
        work = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.work = work
        self.enterContext(patch.multiple(s, time=self.ui, screen=self.ui, layer=self.ui,
            # Enable real away() behavior. All I/O is replaced before show runs.
            TEST=False, PREFS=str(work / "settings"), STEPS=str(work / "steps"),
            NOW=str(work / "vectorcraft.now.json"), SAID=str(work / "vectorcraft.said.json"), shared=lambda: str(work / "shared"),
            grab=lambda *a, **kw: ("", {}), listening=lambda port: False,
            craft_call=self.doc.call, tool_list=lambda app: ["inspect_document","undo","redo"]))
        self.enterContext(patch.multiple(talk, CHATS=str(work), RUN=str(work)))
        self.enterContext(patch.multiple(chat, RUN=str(work), ui=self.ui))
        self.enterContext(patch.object(talk.Talk, "all", []))
        s.set_pref("speak", False)
        s.set_pref("agent", "claude")
        s.halt.clear()
        s.off["s"] = 0
        s.watched.update(pid=None, next=0, gone=False)

    def show(self, steps, items=None, app="vectorcraft"):
        plan = {"title": "Test", "items": items} if items else None
        result = s.show(app, steps, plan)
        self.done = json.loads(Path(s.NOW).read_text())["done"]
        return json.loads(result[0]["text"])

    def report(self, *args):
        if os.environ.get("TELL"): print(self._testMethodName, *args, flush=True)
