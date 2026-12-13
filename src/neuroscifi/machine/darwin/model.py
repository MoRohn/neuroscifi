"""The local model on a Mac (packages MS-24b and MS-23): deploy/macos/providers.json's `llama-cpp`, run natively.

llama.cpp's llama-server, built on this Mac from a source archive pinned by version and sha256 (deploy/macos/model/
source.json; Metal on, the GPU's shaders compiled by macOS when the server starts) with CMake from its own pinned
wheel (deploy/macos/model/requirements.lock), and run on a Unix socket by deploy/macos/model/llama_cpp_launch.py under
deploy/macos/sandbox/model.sb, behind deploy/macos/front.py on the Spark's model port (127.0.0.1:8811), each supervised
by a launchd agent of the person's login: `neuroscifi.model` and `neuroscifi.model-front`. The key is the Spark's
(~/.config/neuroscifi/inference/api_key).

The model file (Qwen3-30B-A3B-Instruct-2507 as an 8-bit GGUF file, Q8_0) is made here (owner decision D3), never
downloaded made: Qwen's own BF16 weights, pinned by revision and per-file sha256 in the catalog, are downloaded, then
converted by llama.cpp's own converter (convert_hf_to_gguf.py of the same pinned source) in a Python environment of
its own, pinned by hashes (deploy/macos/model/convert/requirements.lock), then the file made is checked (stack/
weights.check_converted: against the catalog's pin of the reference conversion, or, while none is pinned, against this
Mac's first conversion, which it records), and only then are the BF16 download and the conversion environment deleted.

What it puts on the Mac is the provider's `installs` data (an uninstall reads the same list): the build environment
holding the built program (`server/`), the conversion environment while it is used, the cache and socket folders, the
launcher's settings file, the two agents, their logs and pid files, and the weights folders.

Everything that runs a command goes through the caller's `run(argv, timeout)` (stack.Host.run); nothing here imports
feature code."""
from __future__ import annotations

import contextlib
import json
import os
from pathlib import Path
import plistlib
import shutil
import tarfile

from . import asr as _asr

GIB = _asr.GIB
SERVER, FRONT = "model", "model-front"                     # the launchd parts (labels neuroscifi.<part>)
PYTHON = _asr.PYTHON
SOURCE_ENTRY = "qwen3-30b-a3b-instruct-2507-bf16"           # the catalog's BF16 weights, the conversion's source
WEIGHTS = "qwen3-30b-a3b-instruct-2507-q8_0"                # the catalog's 8-bit file, made here
RUNTIME_DOWNLOAD = 123_000_000      # bytes to download: the source archive (40 MB), the CMake wheel (57 MB) and uv's
#                                     CPython 3.12.16 (25 MB)
RUNTIME_DISK = 700_000_000          # bytes on disk at the build's peak: the source unpacked (210 MB, measured on Linux)
#                                     and its build folder (110 MB with Metal off), the venv with CMake (150 MB), uv's
#                                     CPython (71 MB, MS-20); after it, the program and the venv
CONVERT_DOWNLOAD = 150_000_000      # bytes the conversion environment downloads (torch's wheel for macOS is 70 MB)
CONVERT_DISK = 1_100_000_000        # bytes it takes on disk with the source tree (800 MB measured on Linux, CPU torch)
INSTALL_TIMEOUT = 1800.0
BUILD_TIMEOUT = 3600.0
CONVERT_TIMEOUT = 4 * 3600.0        # a 61 GB conversion; not measured on a Mac
START_WINDOW = 900.0                # seconds a started server may take to answer: the launcher hashes the 32 GB file,
#                                     then the server maps it and macOS compiles its Metal shaders
CAP_GIB = 60.0                      # the watchdog's cap of the server's footprint: the file (32.5 GB), the KV cache the
#                                     settings give (13 GB on the Spark's figures) and its work buffers; not measured
THREADS_MAX = 12
CLT_MISSING = ("building the local model needs Apple's command line tools (a compiler), and this Mac has none: run "
               "`xcode-select --install` (macOS shows its own window and its licence), then run this command again")


class LlamaServer(_asr.AsrServer):
    """The provider `llama-cpp` on this Mac. `metal`: the build and the server use Apple's GPU (False on a machine
    without one, such as CI's virtual Macs)."""

    START_WINDOW = START_WINDOW
    FOLDERS = (WEIGHTS,)                # the weights folder it reads: the 8-bit file made here
    RUNTIME_DOWNLOAD, RUNTIME_DISK = RUNTIME_DOWNLOAD, RUNTIME_DISK
    CONVERT_DOWNLOAD, CONVERT_DISK = CONVERT_DOWNLOAD, CONVERT_DISK
    NEEDS_COMPILER = True               # the program is built here (Apple's command line tools)
    CAN_CPU = True                      # NSF_LLAMA_METAL=0 runs it on the processor
    CAP_GIB = CAP_GIB
    LAUNCHER = "llama_cpp_launch.py"    # the launcher its agents run: the local model's agents are one provider's
    RUNTIME_LABEL = "the local model's program, llama.cpp (built here from source)"

    def __init__(self, provider, *, repo, supervision=None, health=None, fetch=None, metal=True):
        super().__init__(provider, repo=repo, supervision=supervision, health=health, fetch=fetch)
        self.metal = bool(metal)

    # ---- where ------------------------------------------------------------------------------------------------
    def folder(self) -> Path:
        return self.repo / "deploy" / "macos" / "model"

    def source(self) -> dict:
        return json.loads((self.folder() / "source.json").read_text("utf-8"))

    def lock(self) -> Path:
        return self.folder() / "requirements.lock"

    def convert_lock(self) -> Path:
        return self.folder() / "convert" / "requirements.lock"

    def marker(self, home) -> Path:
        return self.place("venv", home) / ".neuroscifi-model"

    def cmake_args(self) -> list:
        source = self.source()
        return [*source["cmake_args"], *(source["metal_args"] if self.metal else source["cpu_args"])]

    def tools_missing(self, *, run) -> str | None:
        found = super().tools_missing(run=run)
        return CLT_MISSING if found else None

    # ---- the conversion (MS-23) ---------------------------------------------------------------------------------
    def convert_env(self, home) -> Path:
        return self.place("convert", home)

    def install_converter(self, home, *, run, which) -> str | None:
        """The conversion environment: uv's CPython and the converter's pinned packages, every wheel by its hash."""
        uv = self._uv(home, which)
        if not uv:
            return "uv is not on this Mac (the NeuroSciFi installer puts it in ~/.local/bin): run the installer again"
        venv = self.convert_env(home)
        venv.parent.mkdir(parents=True, exist_ok=True)
        python = venv / "bin" / "python"
        for argv in ([uv, "venv", "--quiet", "--allow-existing", "--managed-python", "-p", PYTHON, str(venv)],
                     [uv, "pip", "sync", "--quiet", "--python", str(python), "--require-hashes", "--only-binary",
                      ":all:", str(self.convert_lock())]):
            done = run(argv, INSTALL_TIMEOUT)
            if getattr(done, "returncode", 1) != 0:
                return f"{argv[1]} {argv[2]} gave exit status {getattr(done, 'returncode', None)}" + _asr._why(done)
        return None

    def _uv(self, home, which):
        local = Path(home) / ".local" / "bin" / "uv"
        return which("uv") or (str(local) if local.exists() else None)

    def convert(self, home, source_folder, target_folder, *, run, which, weights, progress=None, locked=False,
                root=None) -> dict:
        """Convert the BF16 folder (already downloaded and checked) into the 8-bit file in `target_folder` and judge
        it (weights.check_converted). On success the conversion environment and the BF16 weights are deleted
        (drop_source: the catalog's files only, in a folder under `root`, the models root) and the file is renamed
        into place; a file that differs is deleted. One conversion at a time (the weights' lock of
        the folder, held throughout: two would share the partial file and the record). `weights` is stack.weights
        (passed in: nothing here imports feature code). {"ok", "detail", "size", "sha256", "pinned", "first",
        "stale"}: "stale" when a record made with another converter, source or environment was replaced. `locked`:
        the caller holds that lock already (a second hold from this process would wait on itself)."""
        target_folder = Path(target_folder)
        with contextlib.nullcontext() if locked else weights._locked(target_folder.parent, WEIGHTS):
            if not weights.missing(WEIGHTS, base=target_folder):       # another run made it while this one waited
                made = weights.files_of(WEIGHTS)[0]
                return {"ok": True, "detail": "another run made the 8-bit file meanwhile", "size": made["size"],
                        "sha256": made["sha256"], "pinned": weights.reference(WEIGHTS) is not None, "first": False,
                        "stale": False}
            return self._convert(home, source_folder, target_folder, run=run, which=which, weights=weights,
                                 progress=progress, root=root)

    def _convert(self, home, source_folder, target_folder, *, run, which, weights, progress, root) -> dict:
        recipe = weights.converted(WEIGHTS)
        failed = self.install_converter(home, run=run, which=which)
        if failed:
            return {"ok": False, "detail": f"the conversion's Python environment could not be made: {failed}"}
        work = self.convert_env(home) / "work"
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(mode=0o700, parents=True)
        target_folder.mkdir(parents=True, exist_ok=True, mode=0o755)
        out = target_folder / (recipe["file"] + ".part")
        _asr._remove(out)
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
            tree = work / "src" / source["top"]
            converter = tree / source["converter"]
            if not converter.is_file():
                return {"ok": False, "detail": f"the source archive holds no {source['top']}/{source['converter']}"}
            (work / "tmp").mkdir(mode=0o700)
            argv = weights.conversion_argv(WEIGHTS, python=self.convert_env(home) / "bin" / "python",
                                           converter=converter, source=source_folder, out=out)
            env = ["/usr/bin/env", "-i", "PATH=/usr/bin:/bin", f"HOME={work}", f"TMPDIR={work / 'tmp'}",
                   "HF_HUB_OFFLINE=1", "TRANSFORMERS_OFFLINE=1", "PYTHONDONTWRITEBYTECODE=1"]
            done = run(env + argv, CONVERT_TIMEOUT)
            if getattr(done, "returncode", 1) != 0 or not out.is_file():
                _asr._remove(out)
                return {"ok": False, "detail": f"the converter gave exit status {getattr(done, 'returncode', None)}"
                                               + _asr._why(done)}
        finally:
            shutil.rmtree(work, ignore_errors=True)
        stale = weights.stale_record(WEIGHTS)       # read inside the lock: another run may have just written it
        first = weights.recorded(WEIGHTS)
        checked = weights.check_converted(WEIGHTS, out, first=first, progress=progress)
        if not checked["ok"]:
            _asr._remove(out)
            return {**checked, "first": first is None, "stale": stale}
        if not checked["pinned"] and first is None:
            try:
                weights.record(WEIGHTS, checked)
            except BaseException:
                _asr._remove(out)              # no 32 GB file left behind without the record that vouches for it
                raise
        os.chmod(out, 0o644)
        os.replace(out, target_folder / recipe["file"])
        shutil.rmtree(self.convert_env(home), ignore_errors=True)
        drop_source(weights, SOURCE_ENTRY, source_folder, root or weights.models_root())
        return {**checked, "first": first is None and not checked["pinned"], "stale": stale}

    # ---- the settings file and the agents ---------------------------------------------------------------------
    def configure(self, home, where, *, run=None) -> dict:
        """Write the launcher's settings and the two agents; nothing is started. Agents of the local model that run
        another provider's launcher are stopped first (stop_foreign). `where`: {"model": the weights
        folder, "file", "key_file", "port", "served_name", "files": the file's checked line, "ctx", "slots",
        "max_len"}."""
        home = Path(home)
        self.stop_foreign(home, run=run)
        self.key(where["key_file"])
        config_path = self.place("config", home)
        config_path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        for role in ("cache", "sockets"):
            self.place(role, home).mkdir(parents=True, exist_ok=True, mode=0o700)
            os.chmod(self.place(role, home), 0o700)
        labels = self.labels()
        config = {"format": 1, "service": "model", "venv": str(self.place("venv", home)),
                  "python": str(self.python(home)), "server": str(self.program(home)),
                  "model": str(where["model"]), "file": where["file"], "key_file": str(where["key_file"]),
                  "cache": str(self.place("cache", home)), "sockets": str(self.place("sockets", home)),
                  "port": int(where["port"]), "served_name": where["served_name"], "files": where["files"],
                  "threads": max(1, min(os.cpu_count() or 1, THREADS_MAX)), "ctx": int(where["ctx"]),
                  "slots": int(where["slots"]), "max_len": int(where["max_len"]), "metal": self.metal,
                  "cap_bytes": int(CAP_GIB * GIB), "front_cap_bytes": 256 << 20,
                  "pid_files": {"server": str(self.supervision.pid_file(labels["server"], home=home)),
                                "front": str(self.supervision.pid_file(labels["front"], home=home))}}
        _asr._write_json(config_path, config)
        launcher = [str(self.python(home)), "-I", "-S", str(self.folder() / self.LAUNCHER)]
        self.supervision.install(SERVER, [*launcher, "server", "--config", str(config_path)])
        self.supervision.install(FRONT, [*launcher, "front", "--config", str(config_path)],
                                 sockets={"listen": config["port"]})
        return {"threads": config["threads"], "metal": self.metal}

    def labels(self) -> dict:
        return {"server": _asr._launchd.label(SERVER), "front": _asr._launchd.label(FRONT)}

    # ---- whose agents ------------------------------------------------------------------------------------------
    def launcher_of(self, home) -> str | None:
        """The launcher the local model's server agent runs (its file name), or None when there is no agent or it
        cannot be read: the agents are shared by the model's providers (llama-cpp, vllm-metal), one at a time."""
        path = Path(home) / "Library" / "LaunchAgents" / f"{self.labels()['server']}.plist"
        try:
            argv = plistlib.loads(path.read_bytes()).get("ProgramArguments")
        except (OSError, ValueError, plistlib.InvalidFileException):
            return None
        found = [Path(a).name for a in argv if isinstance(a, str) and a.endswith("_launch.py")] \
            if isinstance(argv, list) else []
        return found[0] if len(found) == 1 else None

    def installed(self, home) -> bool:
        """Both agents are installed, and they run this provider's launcher."""
        return super().installed(home) and self.launcher_of(home) == self.LAUNCHER

    def stop_foreign(self, home, *, run=None) -> bool:
        """Stop the local model's agents when they run another provider's launcher (before this provider's are
        written over them: launchd goes on running what it loaded). True when they were stopped."""
        other = self.launcher_of(home)
        if other is None or other == self.LAUNCHER or run is None:
            return False
        stopped = bool(self.stop(run=run)["ok"])
        if stopped and self.LAUNCHER != "vllm_metal_launch.py":
            from . import model_metal                     # vLLM's processes that outlived their launcher (MS-24a)
            from .providers import FromData
            found = [p for p in FromData(choice=dict).for_service("model") if p.id == "vllm-metal"]
            if found:
                vllm = model_metal.VllmMetal(found[0], repo=self.repo, supervision=self.supervision)
                model_metal.kill_strays(Path(home), vllm, run=run)
        return stopped


def drop_source(weights, entry, folder, root) -> None:
    """After a conversion, the weights it was made from: the catalog's files of `entry` are deleted from `folder`,
    then the folder itself if nothing else is left in it. Only in a folder under `root` (the models root): a folder
    the owner named elsewhere (NSF_VISION_MODEL_DIR, say) keeps everything, and so does anything the catalog does
    not name. A link is removed as a link (what it points to is not touched)."""
    folder = Path(folder)
    try:
        where, base = folder.resolve(strict=True), Path(root).resolve(strict=True)
    except OSError:
        return
    if where == base or not where.is_relative_to(base):
        return
    names = [item["path"] for item in weights.catalog()[entry]["files"]]
    for name in names:
        target = folder / name
        if target.is_symlink() or target.is_file():
            with contextlib.suppress(OSError):
                target.unlink()
    for sub in sorted({(folder / name).parent for name in names} | {folder}, key=lambda p: len(p.parts),
                      reverse=True):
        with contextlib.suppress(OSError):
            sub.rmdir()                       # only when empty


def kv_plan(kv_bytes, max_len, max_seqs, per_token) -> dict:
    """The Spark's KV cache settings in llama-server's terms: as many requests at once (at most `max_seqs`) as
    `kv_bytes` holds at `per_token` bytes a token (16-bit K and V), each with its own `max_len` tokens.
    {"ctx", "slots", "max_len"}; ValueError when not even one request fits."""
    slots = min(int(max_seqs), int(kv_bytes) // (int(per_token) * int(max_len)))
    if slots < 1:
        raise ValueError(f"the KV cache ({kv_bytes} bytes) holds less than one request of {max_len} tokens")
    return {"ctx": slots * int(max_len), "slots": slots, "max_len": int(max_len)}


__all__ = ["LlamaServer", "drop_source", "kv_plan"]
