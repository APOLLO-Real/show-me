"""Where the card goes, open menus, and when a step is over."""
from unittest.mock import patch
import json

from standins import Case, s
import place, spots, talk

W, H, FRAME = 360, 160, (0, 0, 1400, 900)
def q(role, name, box, **k): return {"role": role, "name": name, "box": box, **k}


class Place(Case):
    def at(self, **k): x, y = place.best(W, H, FRAME, **k); return [x, y, W, H]

    def test_leaves_room_for_a_menu(self):
        """Pointing at a word in the menu bar: the menu and its submenu fit beside the card before they open."""
        c = self.at(box=[158, 4, 47, 24], tip=(190, 20))
        for menu in ([164, 34, 203, 812], [375, 315, 204, 405]): self.assertFalse(place.overlap(c, menu), c)

    def test_moves_off_a_menu(self):
        """Wherever a menu opens, the card finds a free place, inside the window."""
        for menu in ([500, 300, 204, 500], [600, 0, 300, 900], [0, 0, 700, 900], [700, 0, 700, 900], [300, 100, 800, 300]):
            for now in ((520, 320), (20, 20), (1000, 700)):
                x, y = place.best(W, H, FRAME, box=[1118, 466, 138, 24], tip=(1240, 485), menus=[menu], now=now)
                self.assertFalse(place.overlap([x, y, W, H], menu), (menu, now, x, y)); self.assertTrue(0 <= x <= 1040 and 0 <= y <= 740)

    def test_stays_when_nothing_is_in_the_way(self):
        self.assertEqual(place.best(W, H, FRAME, box=[30, 30, 20, 20], menus=[[900, 500, 200, 200]], now=(300, 300)), (300, 300))

    def test_stays_where_they_put_it(self):
        self.assertEqual(place.best(W, H, FRAME, box=[30, 30, 20, 20], pin=(640, 420)), (640, 420))
        self.assertNotEqual(place.best(W, H, FRAME, box=[650, 430, 90, 30], pin=(640, 420)), (640, 420))  # not over what is pointed at

    def test_keeps_off_the_picture(self):
        """The picture is the box, and they judge it by eye: its middle stays free."""
        c = self.at(box=[60, 80, 1000, 780], judge=True); self.assertLess(place.overlap(c, [300, 267, 520, 405]) / (W * H), .05)

    def test_columns(self):
        """A menu with its submenu becomes two boxes."""
        items = [[164, 34, 367, 846], [170, 54, 360, 78], [282, 159, 359, 183], [375, 315, 579, 720], [381, 321, 573, 345]]
        self.assertEqual(place.columns(items), [[164, 34, 203, 812], [375, 315, 204, 405]])

    def test_blender_menu_in_a_picture(self):
        w, h = 800, 600; menu = (24, 24, 24)
        def shot(*boxes):
            px = bytearray(bytes((60, 60, 60)) * w * h)
            for x, y, bw, bh, c in boxes:
                for r in range(y, y + bh): px[(r * w + x) * 3:(r * w + x + bw) * 3] = bytes(c) * bw
            return place.cells(bytes(px), w * 3, 3, w, h)
        words = [(320, y, 90, 6, (220, 220, 220)) for y in range(120, 400, 24)]
        got = place.menus_in(shot(), shot((300, 100, 200, 320, menu), *words), menu); self.assertEqual(len(got), 1)
        self.assertGreater(place.overlap(got[0], [300, 100, 200, 320]), .85 * 200 * 320)
        self.assertEqual(place.menus_in(shot(), shot((300, 100, 200, 320, (90, 90, 160))), menu), [])  # something else changed


class Over(Case):
    """When a step is over, and when it is not."""
    def screen(self, *steps):
        """What is on screen: (from which second on, things)."""
        def now(app): t = self.ui.t - 1000; return next((l for a, l in reversed(steps) if t >= a), steps[0][1])
        self.enterContext(patch.object(s, "buttons", now))
        class Sync(spots.Reader):
            def poll(r): return r.read()
        self.enterContext(patch.object(spots, "Reader", Sync))

    def test_adjusting_stays(self):
        """They turn a layer, stop to look, turn it again, and press Done."""
        def person(t):
            if t > 2 and not self.doc.edits: self.doc.edit("Rotate")
            if t > 22 and len(self.doc.edits) == 1: self.doc.edit("Rotate")
            if t > 40: self.ui.events.append({"ev": "done"})
        self.ui.during = person; r = self.show([dict(your_turn="rotate it until you like it", box=[30, 30, 20, 20])], ["Rotate"])
        self.assertGreater(self.ui.t - 1000, 40); self.assertTrue(r[0]["person"].startswith("did it, they say")); self.assertEqual(self.done if r[0].get("item") else [], [])

    def test_adjusting_ends_when_left_alone(self):
        def person(t):
            if t > 2 and not self.doc.edits: self.doc.edit("Levels")
        self.ui.during = person; r = self.show([dict(your_turn="set the three triangles", adjust=True)])
        self.assertIn("left it alone", r[0]["person"]); self.assertLess(self.ui.t - 1000, 70)

    def test_one_action_goes_on_by_itself(self):
        def person(t):
            if t > 2 and not self.doc.edits: self.doc.edit("New Layer")
        self.ui.during = person; r = self.show([dict(your_turn="add an empty layer")])
        self.assertTrue(r[0]["person"].startswith("did something")); self.assertLess(self.ui.t - 1000, 12)

    def test_done_but_nothing_changed(self):
        self.ui.during = lambda t: t > 3 and self.ui.events.append({"ev": "done"})
        r = self.show([dict(your_turn="press Ctrl+T", item=[1])], ["Free Transform"])
        self.assertIn("Nothing in the document has changed", r[0]["person"]); self.assertEqual(self.done, [])

    def test_zoom_and_layer_change_the_title(self):
        canvas = lambda n: [q("canvas", n, [0, 0, 700, 500]), q("push button", "Levels", [710, 20, 60, 20])]
        self.screen((0, canvas("Untitled-1 @ 10.3% (Layer 1, RGB/8)")), (3, canvas("Untitled-1 @ 25% (Black & White 1, Layer Mask/8)*")))
        r = self.show([dict(box=[100, 100, 300, 300], caption="Look here", hold=6), dict(box=[100, 100, 300, 300], caption="And here")])
        self.assertFalse([x for x in r if "ended_early" in x], r)

    def test_renamed_layer_is_not_gone(self):
        layer = lambda n: [q("list item", n, [500, 300, 200, 24])]
        self.screen((0, layer("Layer 1")), (3, layer("Boxes")))
        def person(t):
            if t > 3 and not self.doc.edits: self.doc.edit("Rename")
        self.ui.during = person; r = self.show([dict(target="Layer 1", box=[500, 300, 200, 24], your_turn="double-click the name and call it Boxes")])
        self.assertTrue(r[0]["person"].startswith("did something"), r)

    def test_box_that_belongs_to_the_step(self):
        """Layer > New > Layer, then OK: the box is part of it, and the tool behind it is not gone."""
        tool = q("push button", "Rectangular Marquee Tool", [10, 60, 24, 24]); menu = q("menu item", "Layer", [160, 4, 40, 24]); box = q("dialog", "New Layer", [300, 200, 300, 200])
        self.screen((0, [menu, tool]), (3, [box]), (8, [menu, tool]))
        def person(t):
            if t > 8 and not self.doc.edits: self.doc.edit("New Layer")
        self.ui.during = person
        r = self.show([dict(box=[160, 4, 40, 24], your_turn="choose Layer > New > Layer, then OK"), dict(box=[10, 60, 24, 24], caption="Now this tool")])
        self.assertIn("they finished the box", r[0]["person"]); self.assertEqual(len(r), 2); self.assertNotIn("ended_early", r[1])

    def test_box_that_was_cancelled(self):
        menu = q("menu item", "Layer", [160, 4, 40, 24]); self.screen((0, [menu]), (3, [q("dialog", "New Layer", [300, 200, 300, 200])]), (7, [menu]))
        r = self.show([dict(box=[160, 4, 40, 24], your_turn="choose Layer > New > Layer, then OK", item=[1])], ["New layer"])
        self.assertIn("nothing in the document changed", r[0]["person"]); self.assertEqual(self.done, [])

    def test_open_box_before_the_next_step(self):
        """A box is still open where the next step's button was: say so and wait, instead of giving up."""
        a, b = q("push button", "Canvas Size", [160, 4, 40, 24]), q("push button", "Pen", [10, 60, 24, 24])
        self.screen((0, [a, b]), (2, [q("dialog", "Canvas Size", [300, 200, 300, 200])]), (14, [a, b]))
        r = self.show([dict(box=[160, 4, 40, 24], your_turn="open Canvas Size"), dict(box=[10, 60, 24, 24], caption="Now the pen")])
        self.assertTrue(any("still open" in (c.get("caption") or "") for c in self.ui.cards)); self.assertFalse([x for x in r if "ended_early" in x], r)

    def test_greyed_out(self):
        """Said before the person finds out, and only once."""
        s.refused.clear(); self.screen((0, [q("push button", "Link layers", [500, 500, 24, 24], off=True)]))
        step = [dict(box=[500, 500, 24, 24], your_turn="click")]; self.assertIn("greyed out", self.show(step)[-1]["ended_early"])
        self.ui.during = lambda t: self.ui.events.append({"ev": "done"}); self.assertNotIn("ended_early", self.show(step)[-1])

    def test_greyed_out_command(self):
        s.refused.clear(); listing = [dict(id="edit.copy", label="Copy", menu=["Edit"], enabled=False, disabledReason="no selection"), dict(id="edit.copyMerged", label="Copy Merged", menu=["Edit"], enabled=True)]
        with patch.object(s, "tool_list", lambda app: {"command_list": {}, "inspect_document": {}}), patch.object(s, "listening", lambda p: True), patch.object(s, "catch_up", lambda *a: None), \
             patch.object(s, "craft_call", lambda app, t, a: [{"type": "text", "text": json.dumps(listing)}] if t == "command_list" else self.doc.call(app, t, a)):
            self.assertIn("no selection", s.cannot("vectorcraft", dict(your_turn="Choose Edit → Copy"), None, [])); self.assertEqual(s.cannot("vectorcraft", dict(your_turn="Choose Edit → Copy"), None, []), "")
            self.assertEqual(s.cannot("vectorcraft", dict(your_turn="Edit > Copy Merged"), None, []), "")

    def test_saving_shows_in_the_title(self):
        self.ui.title = "drawing* - VectorCraft"
        def person(t):
            if t > 4: self.ui.title = "drawing - VectorCraft"
        self.ui.during = person; r = self.show([dict(your_turn="save it with Ctrl+S", item=[1])], ["Save"])
        self.assertTrue(r[0]["person"].startswith("saved"), r); self.assertEqual(self.done, [1])


class Learning(Case):
    def test_no_document_yet(self):
        """The app was opened without a document: what they do later still counts."""
        state = {"a": None}; seen = []
        with patch.object(s, "actions", lambda app: state["a"]), patch.object(s, "listening", lambda p: True), patch.object(s, "tool_list", lambda app: {}), \
             patch.object(s.crafts["vectorcraft"], "rpc", lambda *a: {"tools": []}), patch.object(s.known, "add", lambda *a: seen.append(a)):
            s.past.clear(); s.rest.clear(); s.catch_up("vectorcraft"); self.ui.t += 11
            state["a"] = ["New"]; s.catch_up("vectorcraft"); state["a"] = ["New", "Rectangle"]; s.catch_up("vectorcraft")
        self.assertEqual(seen, [("vectorcraft", "did", "Rectangle")])

    def test_ticked_by_the_agent_counts(self):
        seen = []; s.listed_plan["vectorcraft"] = ["New layer", "Levels"]
        with patch.object(s.known, "add", lambda *a: seen.append(a)): s.tick("vectorcraft", [2])
        self.assertEqual(seen, [("vectorcraft", "helped", "Levels")])


class Next(Case):
    def test_next(self):
        """Nothing has to be typed to go on with an unfinished plan."""
        t = talk.Talk("vectorcraft", self.ui); s.set_pref("mode", "human"); self.assertFalse(t.next)
        t.keep("me", "how?"); t.keep("plan", {"title": "Poster", "items": ["New", "Levels"], "ticks": [1]}); t.keep("claude", "Over to you."); self.assertTrue(t.next)
        sent = []; t.send = lambda *a, **k: sent.append(k); t.do("ask", text="  "); self.assertEqual(sent[0]["shown"], "Next")
        t.plan()["ticks"].append(2); self.assertFalse(t.next)
        s.set_pref("mode", "slop"); t.plan()["ticks"].pop(); self.assertFalse(t.next); s.set_pref("mode", "human")
