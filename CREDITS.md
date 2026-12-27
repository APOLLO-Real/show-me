# Show Me: what is inside, and whose it is

Show Me is an independent tool. It is not made or endorsed by Anthropic, the Blender Foundation or ArtCraft.
It uses the Claude Code, Codex or OpenClaw you installed yourself, unchanged, with your own account. None of them is part of this package.

- Speech: Piper (piper-tts 1.9.2), GPL-3.0-or-later. Source: https://pypi.org/project/piper-tts/1.9.2/#files and https://github.com/OHF-Voice/piper1-gpl
- Voice "Ryan": Piper voices, https://huggingface.co/rhasspy/piper-voices (en_US/ryan/medium), from the RyanSpeech dataset, CC BY-NC-SA 4.0. **Not for commercial use.**
- Voice "Alba": Piper voices, en_GB/alba/medium, dataset CC BY 4.0.
- ONNX Runtime (MIT), NumPy (BSD), pathvalidate (MIT), Protocol Buffers (BSD). Windows also: Python 3.12.10 (PSF), Pillow (MIT-CMU), comtypes (MIT) and Microsoft's Visual C++ runtime files, under Microsoft's redistribution terms.

Each library's own licence text lies beside it in its `.dist-info` folder.
Show Me's own files are under GPL-3.0-or-later as well; they are readable text, so you have the source.
