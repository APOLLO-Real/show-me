// The Claude panel in EffectCraft. It only shows and collects: scripts may not reach files or the
// network here, so show-me's chat.py writes to `in` and reads `out` over the control connection.
(function (thisObj) {
  var w = thisObj instanceof Panel ? thisObj : new Window("palette", "Show Me", undefined, { resizeable: true });
  w.orientation = "column"; w.alignChildren = ["fill", "top"]; w.spacing = 6; w.margins = 10;
  var top = w.add("group", undefined, { name: "top" }); top.alignChildren = ["left", "center"];
  var fresh = top.add("button", undefined, "New"), voice = top.add("button", undefined, "Voice on");
  var modes = w.add("group", undefined, { name: "modes" }); modes.alignChildren = ["left", "center"];
  var human = modes.add("radiobutton", undefined, "Human mode", { name: "human" }), slop = modes.add("radiobutton", undefined, "Slop mode", { name: "slop" }); human.value = true;
  human.helpTip = "You are shown how. You make it and tune it."; slop.helpTip = "It is made for you.";
  human.onClick = function () { send({ op: "mode", mode: "human" }); }; slop.onClick = function () { send({ op: "mode", mode: "slop" }); };
  var who = w.add("group", undefined, { name: "agents" }), agents = {}, names = { claude: "Claude", codex: "Codex", openclaw: "OpenClaw" }; who.alignChildren = ["left", "center"]; who.spacing = 6;
  for (var a in names) (function (a) { agents[a] = who.add("radiobutton", undefined, names[a], { name: a }); agents[a].onClick = function () { send({ op: "agent", agent: a }); }; })(a);
  agents.claude.value = true;
  var q = w.add("edittext", undefined, "", { multiline: true, name: "q" }); q.preferredSize = [224, 54];
  var bring = w.add("group", undefined, { name: "bring" }); bring.alignChildren = ["left", "center"]; bring.spacing = 6;
  var ask = bring.add("button", undefined, "Ask", { name: "ask" }), clip = bring.add("button", undefined, "Attach...", { name: "clip" }), paste = bring.add("button", undefined, "Paste", { name: "paste" });
  var held = w.add("button", undefined, "", { name: "held" }), files = 0; held.visible = false; held.preferredSize = [224, 0]; held.helpTip = "Remove";
  var mark = w.add("button", undefined, "Highlight a part...", { name: "mark" }); mark.helpTip = "Drag a box around anything here to be told what it is, what it does and how to make it. Type a question first if you have one.";
  clip.helpTip = "Pictures, videos or other files to go with your question."; paste.helpTip = "Attach the picture or file you copied.";
  clip.onClick = function () { send({ op: "browse" }); }; paste.onClick = function () { send({ op: "paste" }); }; held.onClick = function () { send({ op: "detach" }); };
  var title = w.add("statictext", undefined, "", { multiline: true, name: "title" }), items = [], n = 0, busy = false, next = false, state = {}, drew = null;
  title.preferredSize = [224, 0];
  var list = w.add("group", undefined, { name: "list" }); list.orientation = "column"; list.alignChildren = ["fill", "top"]; list.spacing = 4; list.margins = 0;
  for (var i = 1; i <= 10; i++) (function (i) {
    var r = list.add("group", undefined, { name: "row" + i }), c = r.add("checkbox", undefined, "", { name: "item" + i }), l = r.add("statictext", undefined, "", { multiline: true, name: "text" + i });
    r.orientation = "row"; r.alignChildren = ["left", "top"]; r.spacing = 2; r.margins = 0; r.visible = c.visible = l.visible = false; c.preferredSize = [18, 0]; l.preferredSize = [204, 0];
    c.onClick = function () { send({ op: "tick", i: i }); }; items.push({ row: r, box: c, text: l });
  })(i);
  var page = w.add("statictext", undefined, "Press Ctrl+Alt+C to connect.", { multiline: true, name: "page" }); page.preferredSize = [224, 40];
  var signin = w.add("button", undefined, "Sign in", { name: "signin" }); signin.visible = false; signin.preferredSize = [224, 0];
  var inn = w.add("edittext", undefined, "", { name: "in" }), out = w.add("edittext", undefined, "", { name: "out" });
  inn.visible = out.visible = false; inn.preferredSize = out.preferredSize = [224, 0];
  function wrap(t, fit) {  // text here does not break by itself
    var out = [""], p = t.split(" ");
    for (var i = 0; i < p.length; i++) { var k = out.length - 1; if (out[k] && out[k].length + 1 + p[i].length > fit) out.push(p[i]); else out[k] += (out[k] ? " " : "") + p[i]; }
    return out;
  }
  function label() { return !busy ? (next && !q.text && !files ? "Next" : "Ask") : q.text || files ? "Send" : "Stop"; }
  q.onChanging = q.onChange = function () { ask.text = label(); };
  var wait = [], took = -1;  // sent, and not read yet by chat.py
  function send(m) { m.n = ++n; wait.push(m); out.text = JSON.stringify(wait); }
  ask.onClick = function () { if (busy && !q.text && !files) send({ op: "stop" }); else if (q.text || files || next) { send({ op: "ask", text: q.text }); q.text = ""; } };
  mark.onClick = function () { if (!busy) { send({ op: "point", text: q.text }); drew = q.text; } };
  fresh.onClick = function () { send({ op: "new" }); }; voice.onClick = function () { send({ op: "voice" }); }; signin.onClick = function () { send({ op: "signin" }); };
  inn.onChange = inn.onChanging = function () {
    var s; try { s = JSON.parse(inn.text); } catch (e) { return; }
    if (wait.length && s.ack >= wait[0].n) { while (wait.length && wait[0].n <= s.ack) wait.shift(); out.text = wait.length ? JSON.stringify(wait) : ""; }
    if (took >= 0 && s.took !== took && drew !== null && q.text === drew) q.text = "";  // the part was chosen: the question is on its way
    if (s.took !== took) { took = s.took; drew = null; }
    page.text = s.text; page.preferredSize = [224, 16 * s.text.split("\n").length + 6];
    var head = wrap(s.title || "", 36); title.text = head.join("\n"); title.preferredSize = [224, s.title ? 4 + 15 * head.length : 0];
    for (var i = 0; i < items.length; i++) {
      var t = s.items[i], c = items[i], say = t ? wrap(t.t, 34) : [], h = t ? 4 + 15 * say.length : 0; c.row.visible = c.box.visible = c.text.visible = !!t; c.box.preferredSize = [18, t ? 18 : 0]; c.text.preferredSize = [204, h];
      if (t) { c.text.text = say.join("\n"); c.box.value = t.v; }
    }
    for (var a in agents) agents[a].value = a === s.agent; human.value = s.mode !== "slop"; slop.value = s.mode === "slop"; busy = s.busy; next = !!s.next; ask.text = label(); mark.enabled = !busy; voice.text = s.voice ? "Voice on" : "Voice off";
    files = s.files.length; held.visible = !!files; held.text = files ? "x   " + s.files[0].slice(0, 24) + (files > 1 ? "  and " + (files - 1) + " more" : "") : ""; held.preferredSize = [224, files ? 25 : 0]; ask.text = label();
    signin.visible = !!s.signin; if (s.signin) signin.text = s.signin; signin.preferredSize = [224, s.signin ? 25 : 0]; w.layout.layout(true);
  };
  if (w instanceof Window) { w.center(); w.show(); } else w.layout.layout(true);
  return w;
})(this);
