# Show Me

Ask how to do something from inside Blender or an ArtCraft app, and be shown in your own
open project: a second cursor points, the real buttons are outlined, a voice explains. Everything
except the agent that answers runs on this computer. That is Claude, Codex or OpenClaw, whichever you have.

## Install

You need Blender or one of the ArtCraft apps, and one of these, with your own account:

- [Claude Code](https://code.claude.com/docs/en/setup), with a Claude subscription
- [Codex](https://developers.openai.com/codex/cli), with a ChatGPT plan (on Linux, the one inside the ChatGPT app is found too)
- [OpenClaw](https://docs.openclaw.ai/install), running on the same computer

Then get the installer from this repo's Releases page:

- **Windows 10 and 11:** open the `.msi`. It needs no administrator.
- **Linux Mint 22 and Ubuntu 24.04 (X11):** open the `.deb`, or run `sudo apt install ./` followed by its name.

Then open Blender or an ArtCraft app and press Ctrl+Alt+C. On Linux, start "Show Me" from the menu once first:
that sets up the shortcut (on Cinnamon and GNOME; on other desktops, keep using the menu).

## How it works

**Not sure which app you need?** Start "Where do I start" from the menu, or press Ctrl+Alt+C in the ArtCraft launcher.
Say what you want to make. The chat beside the launcher names the app to begin in and why, opens it when you
say yes, and the chat in that app carries on from there.

**Who answers** is picked at the top of every chat: Claude, Codex or OpenClaw. You can change it in the middle of a
conversation; the new one is told what was said. Your own tool servers and plugins for Claude Code and Codex are left
out of these chats, and Codex gets no shell. For OpenClaw, a button in the chat adds an agent called "Show Me" that has only
these tools and web search, and turns on the gateway's chat endpoint; nothing is added before you press it. Its
key is read from OpenClaw's own settings when needed and never copied.

**Two modes**, picked at the top of every chat. *Human mode* (the start setting): the agent demonstrates
the effect live in your project, shows what its controls change, takes the demo back, and then you make
and tune it. The program enforces this: the agent cannot change your project in this mode, apart from such a
demo. If you change something while a demo is up, or the app joins the demo and your own work into one
undo (WordCraft), the demo is left in place and the agent names what it added. *Slop mode*: describe it and
it is made for you. Outside these chats, for example when Claude Code uses the tools itself, there is no mode.

**Where the chat is.** Blender: the Show Me tab in the sidebar (N). EffectCraft: a docked panel, when
the app was opened by Show Me. Other apps: a strip beside the window, which makes room for it.
The shortcut (Ctrl+Alt+C) opens it in whichever app is in front.
Each app has its own chat, which moves, hides and closes with that app's window. It comes by itself when an agent opens the
app, when you open the app from the launcher with the chat beside it, and when you left it open the last time. Once you
close a chat, it stays closed until you ask for it or an agent opens that app for you.

**Your turn.** After the demo the list in the chat is yours to do, in your own document. Show Me reads the
app's own undo list and the settings of your shapes, writes down what you do under the list, and ticks an item
when it is done; undo takes the tick away. Stop for a while and the agent looks at where you are and helps with the
next one. Apps that do not tell what was done in them (PdfCraft) go one step at a time instead.

**When it goes differently.** Pressed Enter too early, closed the box, or went another way? Show Me notices when what a step
points at is gone, stops pointing, and the agent goes on from what you have now. On the card, *Done* says you did it and
*I don't see this* says that the step does not fit your screen. You can also write while it waits: it reads that at once.
The card keeps out of the way: it moves aside when a menu or list opens, stays off the picture while you judge it by eye,
and you can drag it anywhere by its words. When you are dragging, turning or painting something, it stays until you press
*Done*, which lights up once you have changed something. A command that is greyed out is not pointed at; you hear what is
missing first. And you never have to type "done": when there is more to do, the button under the chat says *Next*.

If you did something of your own in the middle of a demo, the demo stops and nothing of yours is undone.

**Moving to another app.** When a job needs one, the agent leaves a short note of what you are making and what
comes next, says "I'll meet you in Blender once you've got the window in focus", and the chat over there
carries on by itself when that window is in front. It does not move your windows.

**Attach pictures, videos and files.** Press Attach, paste a copied picture, or drop files on the chat (not in Blender's and
EffectCraft's own panels; use their Attach and Paste buttons). Up to six files go with one question. From a video the agent sees a few moments, which needs
ffmpeg; of a sound or project file it only gets the name and place, so that it can use the file in your project. A
pasted picture is saved in `Documents/Show Me/Pasted`.

**Highlight a part.** The button under the chat lets you drag a box over anything in the app and ask what it
is, what it does and how to make it. Copy a picture anywhere and ask "how was this made?" to have it read.

**Examples for any subject.** The agent can fetch a free picture or shape (Openverse, Wikimedia Commons, Iconify)
or draw an example itself, and take it apart next to your work. It never goes into your own document. In
Blender, VectorCraft, PhotoCraft and EffectCraft it opens by itself; elsewhere it is only saved. Files and
their credits (`Credits.txt`) are in `Documents/Show Me/Examples`. Only the search words are sent to those
sites, and the same goes for a web search. What you type, highlight, attach or copy to ask about goes to the agent you picked.

**What it remembers.** `known.log` holds names of actions you did yourself and things you were shown,
never the contents of a project; the steps of the last explanations are kept too, so you can ask for them again. After three times on your own it stops giving tips on that. Say
"I know that", "explain that again" or "forget what you know about me" to change it.

## The files

The program is in `app/`. How the installers are built is in `packaging/README.md`.

| File | What it is |
|---|---|
| `chat.py`, `talk.py` | the chat process: docking, EffectCraft panel, and one conversation per app |
| `agents.py` | Claude Code, Codex and OpenClaw, all used the same way |
| `server.py` | the MCP server with the tools: open_app, switch_app, look, show, run, picture, example, earlier, tick, remember, settings, clear |
| `spots.py` | whether what a step points at is still there, and what its fields read |
| `learn.py` | the memory |
| `blender_addon.py`, `Claude.jsx` | the panels inside Blender and EffectCraft |
| `demo.py` | human mode: tells looking from changing, and takes a demo back |
| `handover.py`, `picture.py`, `examples.py` | moving to another app; reading a copied picture or video; examples |
| `setup_apps.py` | puts the tab into Blender's startup folder; `chat.py --remove` takes it out |
| `lin.py`, `linview.py`, `overlay.py`, `buttons.py` | Linux (X11) |
| `win.py`, `winview.py`, `winui.py`, `winoverlay.py` | Windows 10 and 11 |
| `voice.py`, `voices/` | speech with Piper |

Connections are on this computer only and need a key that lies in a private folder. ArtCraft apps
can be driven only when started with their control port on (`open_app` does that); PdfCraft can only be pointed at, and so can
newer DesignCraft and WordCraft unless you let agents use the window in their own settings. Blender's MCP
add-on is used if the tab is not there. For testing: SHOW_ME_TEST=1 (never draws on the screen),
SHOW_ME_CLAUDE and SHOW_ME_CODEX (another program in their place), SHOW_ME_CHATS, SHOW_ME_DATA.
`python3 -m unittest discover -s tests` runs the wrong turns people take, without any app or account.

## Licence

GPL-3.0-or-later, see `LICENSE`. The voices and libraries in the installers have their own licences, see
`CREDITS.md`; the "Ryan" voice is not for commercial use.
