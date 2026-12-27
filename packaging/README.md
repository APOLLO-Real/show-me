# Building the installers

The libraries and voices are not kept in the source.

- Libraries: `piper-tts==1.9.2` and what it needs (onnxruntime 1.32.0, numpy 2.5.5, pathvalidate 3.3.1, protobuf 7.37.1, flatbuffers, packaging) for Python 3.12. Windows also needs pillow 13.0.0 and comtypes 1.5.1.
- Voices: `en_US-ryan-medium` and `en_GB-alba-medium` (`.onnx` and `.onnx.json`) from https://huggingface.co/rhasspy/piper-voices

**Linux (.deb).** Lay the files out like this and run `dpkg-deb --root-owner-group --build TREE OUT.deb`:

| In the package | From |
|---|---|
| `DEBIAN/control` | `linux/control` |
| `usr/lib/show-me/` | `app/` without the `win*.py` files, plus `lib/` (libraries) and `voices/` |
| `usr/share/applications/`, `usr/share/icons/hicolor/256x256/apps/` | `linux/show-me.desktop` and `linux/show-me-start.desktop`, `linux/show-me.png` |
| `usr/share/doc/show-me/` | `README.md`, and `CREDITS.md` named `copyright` |

**Windows (.msi).** Needs Python 3.12 for Windows (its `msilib` was removed in 3.13). Lay the files out like this and run `python windows/make_msi.py TREE OUT.msi`:

| In the tree | From |
|---|---|
| `app/` | `app/` without `lin.py`, `linview.py`, `overlay.py`, `buttons.py`, plus `windows/show-me.ico` and `voices/` |
| `python/` | the embeddable 64-bit Python 3.12.10, with `windows/python312._pth` |
| `lib/` | libraries |
| top folder | `README.md`, `CREDITS.md` |

The version number is in `app/server.py`, `linux/control` and `windows/make_msi.py`.
