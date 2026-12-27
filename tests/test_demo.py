"""Exercise the actual show / run / Demo.back chain, including the Blender state script."""
from contextlib import nullcontext
import json, queue, sys
from types import SimpleNamespace as NS
from unittest.mock import patch

from standins import APP, Case, Drawing, agents, s, talk

TWO = [{"do": {"tool": "Rectangle"}}, {"do": {"tool": "Ellipse"}}]


class Cleanup(Case):
    def test_01_between_steps(self):
        def person(t):
            if self.doc.edits == ["Rectangle"] and t < 2:
                self.doc.edit("my handwriting")
        self.ui.during = person
        end = self.show(TWO)[-1]
        self.report("undo order", self.doc.undone, "remaining", self.doc.edits, end)
        self.assertEqual((self.doc.undone, self.doc.edits), ([], ["Rectangle", "my handwriting"]))
        self.assertIn("ended_early", end)

    def test_01_change_tab(self):
        second = Drawing()
        def person(t):
            if self.doc.edits: s.craft_call = second.call; self.ui.title = "another"
        self.ui.during = person
        end = self.show(TWO)[-1]
        self.report("A", self.doc.edits, "B calls", second.calls, end)
        self.assertNotIn("Ellipse", second.calls)
        self.assertNotIn("undo", second.calls)
        self.assertIn("ended_early", end)

    def test_02_mode(self):
        other = talk.Talk("photocraft", self.ui)
        other.do("mode", mode="slop")
        (self.work / "vectorcraft.mode").write_text("slop")
        def person(t):
            if self.doc.edits and not s.human(): other.do("mode", mode="human")
        self.ui.during = person
        self.show(TWO)
        self.report("mode at end", other.state()["mode"], "kept", self.doc.edits)
        self.assertEqual(self.doc.edits, ["Rectangle", "Ellipse"])  # asked for in slop mode, and finished in it

    def test_02_other_chat(self):
        here = talk.Talk("vectorcraft", self.ui)
        other = talk.Talk("photocraft", self.ui)
        with patch.object(agents.Claude, "where", return_value="stand-in"), \
             patch.object(agents.Claude, "ask") as ask:
            here.do("ask", text="How do I draw a rectangle?")
            prompt = ask.call_args.args[0].splitlines()[0]
            other.do("mode", mode="slop")
            self.show(TWO[:1])
        self.report("prompt", prompt, "demo kept", self.doc.edits)
        self.assertEqual(prompt, "[Human mode]")
        self.assertEqual(self.doc.edits, [])

    def test_03_mesh(self):
        # Stand in for bpy. Keep vertex count constant while moving one vertex.
        vertex = NS(co=[0., 0., 0.])
        obj = NS(name="Cube", type="MESH", matrix_basis=[], hide_viewport=False,
                 hide_render=False, modifiers=[], constraints=[], material_slots=[],
                 data=NS(name="Cube", vertices=[vertex], polygons=[]))
        history = []
        def undo(): history.pop(); vertex.co[0] = history[-1]
        ed = NS(undo=undo, undo_push=lambda message: history.append(vertex.co[0]))
        bpy = NS(data=NS(objects=[obj], materials=[], node_groups=[], scenes=[], actions=[]),
                 context=NS(temp_override=lambda **kw: nullcontext(), window_manager=NS(windows=[1])),
                 ops=NS(ed=ed), types=NS(Operator=object, Panel=object),
                 props=NS(StringProperty=str, IntProperty=int))
        # Fill the install-time path marker, but do not register or start Blender.
        where = {"code": str(APP), "run": str(self.work), "data": str(self.work)}
        addon = {}
        with patch.dict(sys.modules, bpy=bpy, blf=NS()), patch.object(sys, "path", sys.path[:]):
            source = (APP / "blender_addon.py").read_text()
            exec(source.replace("@WHERE@", json.dumps(where).replace(chr(92), chr(92)*2)), addon)
        # Connect server.blender to the real add-on job queue without opening a socket.
        done = queue.Queue()
        def send(data):
            addon["jobs"].put((json.loads(data)["params"]["code"], done))
            addon["work"]()
        wire = NS(sendall=send, recv=lambda n: json.dumps(done.get_nowait()).encode(),
                  settimeout=lambda t: None)
        def person(t):
            if history == [0, 1]:
                vertex.co[0] = 2
                history.append(2)
        self.ui.during = person
        self.ui.of_pid = lambda pid: [800, 0, 300, 600]
        code = "bpy.data.objects[0].data.vertices[0].co[0] = 1"
        with patch.object(s, "bridge", return_value=(1, "fake")), \
             patch.object(s.socket, "create_connection", return_value=nullcontext(wire)):
            result = self.show([{"do": {"code": code}}], app="blender")[-1]["after"]
        self.report("vertex x before 0, demo 1, mine 2, after cleanup", vertex.co[0], result)
        self.assertEqual(vertex.co[0], 2)
        self.assertNotIn("taken back", result)

    def test_safe_visible_change_after_last_step(self):
        def person(t):
            if self.doc.edits == ["Rectangle"]: self.doc.edit("mine")
        self.ui.during = person
        end = self.show(TWO[:1])[-1]
        self.assertIn("left in place", end["after"])
        self.assertEqual(self.doc.edits, ["Rectangle", "mine"])
