// Plain ScriptUI widgets. Run the actual panel handlers between two Python polls.
const fs = require('fs'), vm = require('vm'), path = require('path');
const widgets = {};
class Panel {
  constructor() { this.layout = {layout(){}}; }
  add(kind, bounds, text, props) {
    const w = new Panel();
    if (typeof text === 'object') props = text;
    if (props) widgets[props.name] = w;
    w.text = typeof text === 'string' ? text : '';
    return w;
  }
}
class Window extends Panel { center() {} show() {} }
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../app/Claude.jsx'), 'utf8'), {Panel,Window});
widgets.q.text = 'How do I mask this layer?';
widgets.ask.onClick();
const first = widgets.out.text;
widgets.codex.onClick();
console.log(JSON.stringify([first, widgets.out.text, widgets.q.text]));
