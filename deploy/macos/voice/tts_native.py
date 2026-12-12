#!/usr/bin/env python3
"""Speech synthesis on a Mac (package MS-22): the DGX Spark's own deploy/voice/tts_server.py, imported and not edited,
served on this Mac's loopback address.

The classes (Engine, State, Handler, Server, VOICES, MAX_BODY ...) are the Spark's: same Kokoro weights, same twelve
voices, same misaki pronunciation markup, same routes, limits and answers. What this file adds, and nothing else:
  - it binds 127.0.0.1 itself (the Spark's main() binds 0.0.0.0 inside a container whose published port is loopback);
  - the device is the launcher's choice: "mps" (Apple's GPU, with PyTorch's CPU fallback for the steps it lacks) or
    "cpu";
  - /health carries X-NSF-Loaded-Sha256, the digest of the catalog's files the launcher checked (the contract's X5).

Run as `<tts venv>/bin/python -I -B tts_native.py --code DIR ...` by deploy/macos/voice/tts_launch.py, under
deploy/macos/sandbox/tts.sb. The standard library and the venv's packages only."""
from __future__ import annotations

import argparse
import importlib.util
import os
from pathlib import Path
import sys
import threading

LOOPBACK = "127.0.0.1"


def load_server(code):
    """deploy/voice/tts_server.py as a module of its own (a script folder is not on the path under python -I)."""
    spec = importlib.util.spec_from_file_location("nsf_tts_server", Path(code) / "tts_server.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def handler_with_digest(base, digest):
    """The Spark's Handler, whose /health also says which files were loaded (X-NSF-Loaded-Sha256)."""
    class Native(base):
        def reply(self, code, body, mime="application/json", extra=None):
            if digest and self.path == "/health":
                extra = {**(extra or {}), "X-NSF-Loaded-Sha256": digest}
            return super().reply(code, body, mime, extra)
    return Native


def build(code, *, model_dir, device, key, port, digest=None, threads=None, host=LOOPBACK):
    """(server, state): the Spark's Server and State on `host`:`port`, the engine loading in a thread of its own.
    `host` must be a loopback address."""
    if host not in (LOOPBACK, "::1"):
        raise ValueError(f"speech synthesis binds a loopback address, not {host!r}")
    tts = load_server(code)
    if threads:
        import torch
        torch.set_num_threads(int(threads))
    state = tts.State(key, lambda: tts.Engine(model_dir, device))
    server = tts.Server((host, int(port)), handler_with_digest(tts.Handler, digest))
    server.daemon_threads = True
    server.state = state
    return server, state


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("--code", required=True, help="the folder of tts_server.py (deploy/voice)")
    ap.add_argument("--model-dir", required=True, help="the Kokoro-82M folder (the catalog's files)")
    ap.add_argument("--device", choices=("mps", "cpu"), required=True)
    ap.add_argument("--key-file", required=True)
    ap.add_argument("--port", type=int, default=18432)
    ap.add_argument("--loaded-digest", default=None, help="the catalog digest of the files the launcher checked")
    ap.add_argument("--threads", type=int, default=None)
    a = ap.parse_args(argv)
    key = Path(a.key_file).read_text(encoding="utf-8").strip()
    if not key:
        print("tts: the key file is empty", file=sys.stderr)
        return 2
    if a.device == "mps":                   # the steps Apple's GPU lacks run on the processor, as the design says
        os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
    server, state = build(a.code, model_dir=a.model_dir, device=a.device, key=key, port=a.port,
                          digest=a.loaded_digest, threads=a.threads)
    threading.Thread(target=state.load, daemon=True).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
