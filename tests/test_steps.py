"""The real show loop. Stand-ins supply app observations and advance wall time."""
from types import SimpleNamespace as NS
from unittest.mock import patch
import json

from standins import Case, Drawing, s

CLICK = dict(box=[30, 30, 20, 20], your_turn="click", seconds=2, item=[1])
WATCH = dict(watch=[{"item": 1, "action": "^Rectangle"}], seconds=3)


class Progress(Case):
    def test_06_quick_click(self):
        def animate(op, **kw):
            if op == "step": self.ui.cards.append(kw)  # arrival at t=.7
        def person(t):
            self.ui.mouse = (40, 40, .3 < t < .5)
            if .7 < t < .74: self.ui.events.append({"ev":"arrived"})
        self.ui.during, self.ui.send = person, animate
        result = self.show([dict(CLICK, caption="Click here")], ["Click"])
        self.report("click during flight", result)
        self.assertEqual(result[0]["person"], "clicked it")

    def test_06_head_start(self):
        s.set_pref("speak", True)
        def speak(text, i):
            s.voice.q.put({"file":"voice.wav", "seconds":4})
            return "voice.wav"
        def person(t):
            if 1 < t < 2 and not self.doc.edits:
                self.assertTrue(self.ui.cards[-1]["yours"])
                self.doc.edit("Rectangle")
        self.ui.during = person
        with patch.object(s, "speak_file", speak), patch.object(
                s.desk, "Sound", lambda f: NS(stop=lambda: None), create=True):
            result = self.show([dict(WATCH, say="Now make a rectangle")], ["Rectangle"])
        self.report(self.doc.edits, result)
        self.assertIn("did all", result[0]["person"])
        self.assertEqual(self.done, [1])

    def test_07_unrelated_edit(self):
        def person(t):
            if t > 1 and not self.doc.edits: self.doc.edit("Delete layer")
        self.ui.during = person
        result = self.show([dict(item=[1], your_turn="Draw a circle")], ["Draw a circle"])
        self.report(self.doc.edits, result, "ticks", self.done)
        self.assertEqual(self.done, [])

    def test_07_save_beats_false_until(self):
        path = self.work / "shared" / "other.txt"
        path.parent.mkdir()
        def person(t):
            if t > 1.2: path.write_text("from another app")
        self.ui.during = person
        with patch.object(s, "blender", return_value="NO") as probe:
            result = self.show([dict(item=[1], your_turn="Select Cube",
                                until="bpy.context.object.name == 'Cube'")],
                               ["Select Cube"], "blender")
        self.report("until always NO", result, "ticks", self.done)
        self.assertTrue(any("YES" in call.args[0] for call in probe.call_args_list))
        self.assertEqual(self.done, [])

    def test_07_sleep(self):
        def person(t):
            if t > .5: self.ui.t += 120; self.ui.during = lambda t: None
        self.ui.during = person
        result = self.show([dict(CLICK, seconds=90), dict(caption="Set the radius")],
                           ["Open the settings"])
        self.report("slept through click", result, "next card", self.ui.cards[-1]["caption"])
        self.assertEqual(self.done, [])
        self.assertEqual(len(self.ui.cards), 1)
        self.assertIn("ended_early", result[-1])

    def test_08_other_document(self):
        self.doc.edit("Paint")
        other = Drawing()
        other.edit("Rectangle")
        def person(t):
            if t > 1: s.craft_call = other.call; self.ui.title = "another"
        self.ui.during = person
        result = self.show([WATCH], ["Draw a rectangle"])
        self.report("only switched tabs", result, "ticks", self.done)
        self.assertEqual(self.done, [])
        self.assertIn("another document", result[0]["person"])

    def test_09_move(self):
        def person(t):
            if t > .3: self.ui.x = 200
            self.ui.mouse = (self.ui.x + 40, 40, .8 < t < 1.1)
        self.ui.during = person
        result = self.show([CLICK], ["Press the button"])
        self.report("clicked at 240,40 after moving right by 200", result)
        self.assertEqual(self.done, [1])

    def test_09_background(self):
        def person(t):
            self.ui.focus = 55 if .3 < t < 1.4 else 7
            self.ui.mouse = (40, 40, .8 < t < 1.1)
        self.ui.during = person
        result = self.show([CLICK], ["Press the button"])
        self.report("only clicked in another program", result, self.done)
        self.assertEqual(self.done, [])

    def test_15_setting_on_other_shape(self):
        def read(app, tool, args):
            # Old ellipse was already Difference. Draw a Normal rectangle, then
            # nudge the ellipse's opacity. Neither edit sets a blend mode.
            old = dict(id=1, kind="Ellipse", blend="Difference", opacity=100)
            d = dict(history=["Open"], layers=[old])
            if self.ui.t > 1001:
                d["layers"].append(dict(id=2, kind="Rectangle", blend="Normal"))
                d["history"].append("Rectangle")
            if self.ui.t > 1002:
                old["opacity"] = 80
                d["history"].append("Object Properties")
            return [{"type": "text", "text": json.dumps(d)}]
        setting = dict(item=2, action="blend Difference", state="blend Difference")
        with patch.object(s, "craft_call", read):
            result = self.show([dict(watch=WATCH["watch"] + [setting])],
                               ["Draw a rectangle", "Set its blend to Difference"])
        self.report("rectangle stays Normal", result, self.done)
        self.assertEqual(self.done, [1])

    def test_10_history_lost(self):
        def offline(*args):
            if self.ui.t > 1001: raise s.Oops("disconnected")
            return self.doc.call(*args)
        with patch.object(s, "craft_call", offline):
            result = self.show([dict(watch=WATCH["watch"])], ["Rectangle"])
        self.report("idle default 75s, elapsed", round(self.ui.t - 1000), result)
        self.assertLess(self.ui.t, 1100)
        self.assertIn("told nothing", result[0]["person"])

    def test_enter_too_early(self):
        """The case that started this: Enter in a field closed the dialog the next two steps were in."""
        fields = lambda w: [dict(role="dialog", name="New Document", box=[100, 100, 400, 300]), dict(role="spin button", name="Width", box=[300, 150, 60, 20], value=w),
                            dict(role="spin button", name="Height", box=[300, 180, 60, 20], value="626"), dict(role="push button", name="Create", box=[400, 360, 60, 24])]
        def now(app): return fields("1920") if self.ui.t < 1002 else fields("3000") if self.ui.t < 1004 else [dict(role="menu item", name="File", box=[0, 0, 40, 20])]
        class Sync(s.spots.Reader):
            def poll(r): return r.read()
        steps = [dict(box=[300, 150, 60, 20], your_turn="set Width to 3000", item=[1]), dict(box=[300, 180, 60, 20], your_turn="set Height to 3000", item=[1]), dict(box=[400, 360, 60, 24], your_turn="click", item=[1])]
        with patch.object(s, "buttons", now), patch.object(s.spots, "Reader", Sync):
            result = self.show(steps, ["Set the size, then Create"], "photocraft")
        self.report(result)
        self.assertLess(self.ui.t, 1010)
        self.assertEqual((len(self.ui.cards), self.done), (1, []))
        self.assertIn("Width 3000, Height 626", result[0]["person"])
        self.assertIn("ended_early", result[-1])

    def test_not_what_i_see(self):
        def person(t):
            if t > .5: self.ui.events.append({"ev": "lost"})
        self.ui.during = person
        result = self.show([CLICK, dict(caption="Next")], ["Click"])
        self.assertIn("I don't see this", result["ended_early"])
        self.assertEqual((len(self.ui.cards), self.done, s.busy.locked()), (1, [], False))

    def test_app_closed(self):
        def person(t):
            if t > .5: self.ui.find = lambda app: None
        self.ui.during = person
        result = self.show([CLICK], ["Click"])
        self.assertIn("closed", result["ended_early"])
        self.assertNotIn("stopped_by_person", result)

    def test_safe_card_stop_during_pause(self):
        def close(t):
            if t > .5: self.ui.events.append({"ev":"stop"})
        self.ui.during = close
        result = self.show([CLICK, dict(caption="Next")], ["Click"])
        self.assertTrue(result["stopped_by_person"])
        self.assertEqual(len(self.ui.cards), 1)
        self.assertFalse(s.busy.locked())

    def test_safe_undo_while_watching(self):
        def person(t):
            if 1 < t < 2 and not self.doc.edits: self.doc.edit("Rectangle")
            if t >= 2 and self.doc.edits: self.doc.call("vectorcraft", "undo", {})
        self.ui.during = person
        with patch.object(s, "report", wraps=s.report) as updates:
            self.show([WATCH], ["Rectangle"])
        self.assertTrue(any(c.kwargs.get("done") == [1] for c in updates.call_args_list))
        self.assertTrue(any(c.kwargs.get("undone") == [1] for c in updates.call_args_list))
        self.assertEqual(self.done, [])

    def test_safe_history_roll_and_order(self):
        self.assertEqual(s.since(["Open","Paint"], ["Paint","Scale"]), ["Scale"])
        watch = [dict(item=1, action="Paint"), dict(item=2, action="Scale")]
        self.assertEqual(s.marked(watch, ["Scale","Paint"]), {1,2})
        self.assertEqual(s.marked(watch * 2, ["Scale","Paint"]), set())
