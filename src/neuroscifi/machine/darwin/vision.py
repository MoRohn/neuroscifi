"""The vision model on a Mac (package mac-vision): deploy/macos/providers.json's `llama-cpp-vision`, run natively.

The DGX Spark serves Holo-3.1-9B with vLLM in a container (deploy/vision). A Mac serves the same model with llama.cpp's
llama-server and its multimodal library (libmtmd): the program is the local model's (machine/darwin/model.py, package
MS-24b), built from the same pinned source with the same options, in an environment of its own, so the vision model
does not depend on the local model being installed. It runs on a Unix socket by deploy/macos/model/llama_cpp_launch.py
(service "vision") under deploy/macos/sandbox/model.sb, behind deploy/macos/front.py (kind vision) on the Spark's
vision port (127.0.0.1:8826), each supervised by a launchd agent of the person's login: `neuroscifi.vision` and
`neuroscifi.vision-front`. The key is the Spark's (~/.config/neuroscifi/inference/vision_api_key).

The model files are made here (owner decision D3), never downloaded made: H Company's own weights of Holo-3.1-9B, the
catalog's `holo-3.1-9b` (the Spark's files, pinned by revision and per-file sha256), are downloaded, then converted by
llama.cpp's own converter (convert_hf_to_gguf.py of the same pinned source) in the conversion environment the local
model uses (deploy/macos/model/convert/requirements.lock), twice: the language part as an 8-bit file (Q8_0,
`holo-3.1-9b-q8_0`) and the image part as a 16-bit file (F16, `--mmproj`, `holo-3.1-9b-mmproj-f16`). Both files are
checked (stack/weights.check_converted: against the catalog's pin of a reference conversion, or, while none is pinned,
against this Mac's first conversion, which is recorded) and only then are H Company's weights and the conversion
environment deleted. Both files live in one folder (the catalog's "folder"), the one folder model.sb lets it read.

What it puts on the Mac is the provider's `installs` data (an uninstall reads the same list).

Everything that runs a command goes through the caller's `run(argv, timeout)` (stack.Host.run); nothing here imports
feature code."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import tarfile

from . import asr as _asr
from . import model as _model

GIB = _asr.GIB
SERVER, FRONT = "vision", "vision-front"                  # the launchd parts (labels neuroscifi.<part>)
SOURCE_ENTRY = "holo-3.1-9b"                              # the catalog's (and the Spark's) weights: the source
WEIGHTS = "holo-3.1-9b-q8_0"                              # the language part, 8-bit, made here
PROJECTOR = "holo-3.1-9b-mmproj-f16"                      # the image part (llama.cpp's mmproj), 16-bit, made here
MADE = (WEIGHTS, PROJECTOR)
CONVERT_TIMEOUT = 3600.0            # both conversions together (37 s and 3 s on the reference Linux machine's
#                                     processor; not measured on a Mac)
START_WINDOW = 600.0                # seconds a started server may take to answer: the launcher hashes 10.5 GB, then
#                                     the server maps both files and macOS compiles its Metal shaders
HOLD_GIB = 14.0                     # what it is estimated to hold while it runs (docs/platform/MACOS_VISION.md: the two
#                                     files, 10.4 GB; the KV cache and the recurrent state of 4 requests of 8192
#                                     tokens, about 1.2 GiB; work buffers for an image of 4096 tokens): not measured on
#                                     a Mac
CAP_GIB = 20.0                      # the watchdog's cap of the server's footprint: HOLD_GIB and room for the largest
#                                     image's work buffers; not measured
FRONT_CAP_BYTES = 640 << 20         # the front reads a request whole: two screenshots in base64 are up to 43 MiB
THREADS_MAX = _model.THREADS_MAX
CLT_MISSING = ("building the vision model needs Apple's command line tools (a compiler), and this Mac has none: run "
               "`xcode-select --install` (macOS shows its own window and its licence), then run this command again")


class VisionServer(_model.LlamaServer):
    """The provider `llama-cpp-vision` on this Mac. `metal`: the build and the server use Apple's GPU (False on a
    machine without one, such as CI's virtual Macs). The build (source, CMake lock, options) is the local model's."""

    START_WINDOW = START_WINDOW
    FOLDERS = MADE                      # the weights it reads: the two files made here (services.verify checks them)

    def marker(self, home) -> Path:
        return self.place("venv", home) / ".neuroscifi-vision"

    def tools_missing(self, *, run) -> str | None:
        found = _asr.AsrServer.tools_missing(self, run=run)
        return CLT_MISSING if found else None

    def labels(self) -> dict:
        return {"server": _asr._launchd.label(SERVER), "front": _asr._launchd.label(FRONT)}

    # ---- the conversion -----------------------------------------------------------------------------------------
    def convert(self, home, source_folder, target_folder, *, run, which, weights, progress=None, locked=False,
                root=None) -> dict:
        """Convert the source folder (already downloaded and checked) into the two files in `target_folder` and judge
        each (weights.check_converted). On success the conversion environment and H Company's weights are deleted
        (model.drop_source: the catalog's files only, in a folder under `root`, the models root) and both files
        are renamed into place; when either differs, neither is kept and nothing is recorded. The caller
        holds the weights' lock of WEIGHTS (`locked`), or it is taken here. {"ok", "detail", "files": {entry:
        check_converted's answer}, "first": [entries recorded now], "stale": [entries whose record was stale]}."""
        import contextlib
        target_folder = Path(target_folder)
        with contextlib.nullcontext() if locked else weights._locked(target_folder.parent, WEIGHTS):
            if not any(weights.missing(entry, base=target_folder) for entry in MADE):
                return {"ok": True, "detail": "another run made both files meanwhile", "files": {}, "first": [],
                        "stale": []}
            return self._convert_both(home, source_folder, target_folder, run=run, which=which, weights=weights,
                                      progress=progress, root=root)

    def _convert_both(self, home, source_folder, target_folder, *, run, which, weights, progress, root) -> dict:
        recipes = {entry: weights.converted(entry) for entry in MADE}
        failed = self.install_converter(home, run=run, which=which)
        if failed:
            return {"ok": False, "detail": f"the conversion's Python environment could not be made: {failed}"}
        work = self.convert_env(home) / "work"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(mode=0o700, parents=True)
        target_folder.mkdir(parents=True, exist_ok=True, mode=0o755)
        parts = {entry: target_folder / (recipes[entry]["file"] + ".part") for entry in MADE}
        for part in parts.values():
            _asr._remove(part)
        try:
            source = self.source()
            archive = work / "source.tar.gz"
            failed = self.fetch(source["url"], archive, source["sha256"], source["size"])
            if failed:
                return {"ok": False, "detail": failed}
            try:
                with tarfile.open(archive) as tar:
                    tar.extractall(work / "src", filter="data")
            except tarfile.TarError as error:       # a member or a link that would land outside its folder, among others
                return {"ok": False, "detail": f"the source archive was refused as it is: {error}"}
            converter = work / "src" / source["top"] / source["converter"]
            if not converter.is_file():
                return {"ok": False, "detail": f"the source archive holds no {source['top']}/{source['converter']}"}
            (work / "tmp").mkdir(mode=0o700)
            env = ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", f"HOME={work}", f"TMPDIR={work / 'tmp'}",
                   "HF_HUB_OFFLINE=1", "TRANSFORMERS_OFFLINE=1", "PYTHONDONTWRITEBYTECODE=1"]
            for entry in MADE:
                argv = weights.conversion_argv(entry, python=self.convert_env(home) / "bin" / "python",
                                               converter=converter, source=source_folder, out=parts[entry])
                done = run(env + argv, CONVERT_TIMEOUT)
                if getattr(done, "returncode", 1) != 0 or not parts[entry].is_file():
                    for part in parts.values():
                        _asr._remove(part)
                    return {"ok": False, "detail": f"the converter gave exit status {getattr(done, 'returncode', None)}"
                                                   f" for {recipes[entry]['file']}" + _asr._why(done)}
        finally:
            shutil.rmtree(work, ignore_errors=True)
        checked, stale, first = {}, [], {}
        for entry in MADE:                  # read inside the lock: another run may have just written a record
            if weights.stale_record(entry):
                stale.append(entry)
            first[entry] = weights.recorded(entry)
            checked[entry] = weights.check_converted(entry, parts[entry], first=first[entry], progress=progress)
            if not checked[entry]["ok"]:
                for part in parts.values():
                    _asr._remove(part)
                return {**checked[entry], "files": checked, "first": [], "stale": stale}
        recorded = []
        try:
            for entry in MADE:
                if not checked[entry]["pinned"] and first[entry] is None:
                    weights.record(entry, checked[entry])
                    recorded.append(entry)
        except BaseException:
            for part in parts.values():
                _asr._remove(part)          # no 10 GB file left behind without the record that vouches for it
            raise
        for entry in MADE:
            os.chmod(parts[entry], 0o644)
            os.replace(parts[entry], target_folder / recipes[entry]["file"])
        shutil.rmtree(self.convert_env(home), ignore_errors=True)
        _model.drop_source(weights, SOURCE_ENTRY, source_folder, root or weights.models_root())
        return {"ok": True, "detail": "both files are made and checked", "files": checked, "first": recorded,
                "stale": stale}

    # ---- the settings file and the agents ---------------------------------------------------------------------
    def configure(self, home, where, *, run=None) -> dict:
        """Write the launcher's settings and the two agents; nothing is started. `where`: {"model": the folder of the
        two files, "file", "projector", "key_file", "port", "served_name", "files": both files' checked lines,
        "ctx", "slots", "max_len", "image_min_tokens", "image_max_tokens", "max_images"}."""
        home = Path(home)
        self.key(where["key_file"])
        config_path = self.place("config", home)
        config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        for role in ("cache", "sockets"):
            self.place(role, home).mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(self.place(role, home), 0o700)
        labels = self.labels()
        config = {"format": 1, "service": "vision", "venv": str(self.place("venv", home)),
                  "python": str(self.python(home)), "server": str(self.program(home)),
                  "model": str(where["model"]), "file": where["file"], "projector": where["projector"],
                  "key_file": str(where["key_file"]), "cache": str(self.place("cache", home)),
                  "sockets": str(self.place("sockets", home)), "port": int(where["port"]),
                  "served_name": where["served_name"], "files": where["files"],
                  "threads": max(1, min(os.cpu_count() or 1, THREADS_MAX)), "ctx": int(where["ctx"]),
                  "slots": int(where["slots"]), "max_len": int(where["max_len"]),
                  "image_min_tokens": int(where["image_min_tokens"]),
                  "image_max_tokens": int(where["image_max_tokens"]), "max_images": int(where["max_images"]),
                  "metal": self.metal, "cap_bytes": int(CAP_GIB * GIB), "front_cap_bytes": FRONT_CAP_BYTES,
                  "pid_files": {"server": str(self.supervision.pid_file(labels["server"], home=home)),
                                "front": str(self.supervision.pid_file(labels["front"], home=home))}}
        _asr._write_json(config_path, config)
        launcher = [str(self.python(home)), "-I", "-S", str(self.folder() / "llama_cpp_launch.py")]
        self.supervision.install(SERVER, [*launcher, "server", "--config", str(config_path)])
        self.supervision.install(FRONT, [*launcher, "front", "--config", str(config_path)],
                                 sockets={"listen": config["port"]})       # MS-26: launchd binds 127.0.0.1:8826
        return {"threads": config["threads"], "metal": self.metal}


def image_tokens(kwargs) -> tuple[int, int]:
    """The Spark's image size limits (deploy/vision/vision.env NSF_VISION_MM_KWARGS, a JSON object whose "size" holds
    "shortest_edge" and "longest_edge" as pixel counts for this processor) as llama-server's image token limits: one
    image token is 32 x 32 pixels (16-pixel patches merged 2 x 2). (min, max); ValueError when they cannot be read."""
    import json
    size = (json.loads(kwargs) if isinstance(kwargs, str) else kwargs or {}).get("size") or {}
    low, high = size.get("shortest_edge"), size.get("longest_edge")
    if not all(isinstance(v, int) and not isinstance(v, bool) and v > 0 for v in (low, high)) or low > high:
        raise ValueError("NSF_VISION_MM_KWARGS has no size with whole shortest_edge and longest_edge pixel counts")
    return max(1, low // 1024), high // 1024


def image_limit(limits) -> int:
    """The Spark's images per request (NSF_VISION_MM_LIMIT, a JSON object: {"image": 2, "video": 0}); ValueError when
    it cannot be read or allows a video (llama-server is never sent one)."""
    import json
    found = json.loads(limits) if isinstance(limits, str) else limits
    if not isinstance(found, dict) or not isinstance(found.get("image"), int) or isinstance(found["image"], bool) \
            or not 1 <= found["image"] <= 16 or found.get("video", 0) != 0:
        raise ValueError("NSF_VISION_MM_LIMIT is not an image count from 1 to 16 with no video")
    return found["image"]


__all__ = ["VisionServer", "image_limit", "image_tokens"]
