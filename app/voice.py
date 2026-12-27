"""Speaks for show-me. One JSON line in {"text","file","voice","speed"}, one out {"file","seconds"}."""
import json, os, sys, wave

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.isdir(os.path.join(HERE, "lib")): sys.path.insert(0, os.path.join(HERE, "lib"))  # the Linux package brings its own
from piper_tts import PiperVoice, SynthesisConfig

loaded = {}
for line in sys.stdin:
    try:
        ask = json.loads(line)
        name = ask["voice"]
        if name not in loaded:
            loaded.clear()  # one voice in memory at a time
            loaded[name] = PiperVoice.load(os.path.join(HERE, "voices", name + ".onnx"))
        with wave.open(ask["file"], "wb") as w:
            loaded[name].synthesize_wav(ask["text"], w, syn_config=SynthesisConfig(length_scale=1 / ask.get("speed", 1)))
        with wave.open(ask["file"]) as w:
            out = {"file": ask["file"], "seconds": w.getnframes() / w.getframerate()}
    except Exception as e:
        out = {"error": f"{type(e).__name__}: {e}"}
    print(json.dumps(out), flush=True)
