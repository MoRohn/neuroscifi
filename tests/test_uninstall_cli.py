"""`nsf uninstall` (src/neuroscifi/uninstall_cli.py): the two levels, the question, dry runs, a second run, odd paths,
Docker resources NeuroSciFi does not name, a custom app folder, and the running processes.

Each case gets a home folder of its own and a PATH whose `docker` and `systemctl` are fakes (a docker that keeps its
containers and images in a JSON file and records every call; a systemctl that says no unit is active), so nothing
here can reach the host's own Docker or units. The hardened system install is looked for under
NSF_UNINSTALL_SYSROOT, a folder of the case's own."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

import pytest

from neuroscifi import cli, uninstall_cli
from neuroscifi.stack import services

FAKE_DOCKER = r'''#!PYTHON
import json, os, sys
state_path = os.environ["FAKE_DOCKER_STATE"]
state = json.load(open(state_path))
argv = sys.argv[1:]
with open(os.environ["FAKE_DOCKER_LOG"], "a") as log:
    log.write(json.dumps(argv) + "\n")

def save():
    json.dump(state, open(state_path, "w"))

def derived(ref):           # every image built on ref, ref included
    out = {ref}
    for name, image in state["images"].items():
        if image.get("base") in out:
            out.add(name)
    return out

boxes, images = state["containers"], state["images"]
if argv[:1] == ["info"]:
    print(json.dumps({"ServerVersion": "28.3.0", "DiscoveredDevices": [{"Source": "cdi", "ID": "nvidia.com/gpu=all"}]}))
elif argv[:1] == ["inspect"]:
    fmt = argv[argv.index("--format") + 1] if "--format" in argv else None
    names = [a for i, a in enumerate(argv[1:], 1) if not a.startswith("--") and argv[i - 1] not in ("--type", "--format")]
    found = [n for n in names if n in boxes]
    if fmt:
        for n in found:
            print(boxes[n].get("labels", {}).get("neuroscifi.component", ""))
    else:
        print(json.dumps([{"Name": "/" + n, "RestartCount": 0, "Config": {"Labels": boxes[n].get("labels", {}),
                                                                           "Image": boxes[n]["image"]},
                           "State": {"Status": boxes[n]["status"], "Running": boxes[n]["status"] == "running",
                                     **({"Health": {"Status": "healthy"}} if boxes[n]["status"] == "running" else {})},
                           "NetworkSettings": {"Ports": {}}} for n in found]))
    sys.exit(0 if len(found) == len(names) else 1)
elif argv[:2] == ["image", "inspect"]:
    ref = argv[-1]
    if ref not in images:
        sys.exit(1)
    print(images[ref]["size"] if "{{.Size}}" in argv else "sha256:" + ref)
elif argv[:1] == ["ps"]:
    ref = argv[argv.index("--filter") + 1].split("=", 1)[1]
    for name, box in boxes.items():
        if box["image"] in derived(ref):
            print(name)
elif argv[:1] == ["stop"]:
    if argv[-1] in boxes:
        boxes[argv[-1]]["status"] = "exited"
        save()
elif argv[:1] == ["rm"]:
    if argv[-1] not in boxes:
        print("Error: No such container: " + argv[-1], file=sys.stderr)
        sys.exit(1)
    if boxes[argv[-1]]["status"] == "running" and "-f" not in argv:
        print("Error: container is running", file=sys.stderr)
        sys.exit(1)
    del boxes[argv[-1]]
    save()
elif argv[:2] == ["image", "rm"]:
    ref = argv[-1]
    users = [n for n, b in boxes.items() if b["image"] in derived(ref)]
    if users:
        print(f"Error: conflict: unable to remove {ref}: used by {users[0]}", file=sys.stderr)
        sys.exit(1)
    images.pop(ref, None)
    save()
elif argv[:2] == ["volume", "inspect"]:
    sys.exit(0 if argv[-1] in state.get("volumes", []) else 1)
elif argv[:2] == ["volume", "rm"]:
    state["volumes"].remove(argv[-1])
    save()
else:
    sys.exit(0)
'''
TOOLS = ("bash", "sh", "rm", "env", "cat", "dirname", "basename", "mkdir", "chmod", "tr", "sed", "grep", "awk", "ps",
         "head", "id")
SYSTEMCTL = """#!/bin/sh
echo "systemctl $*" >> "$FAKE_DOCKER_LOG.systemctl"
case " $* " in *" is-active "*|*" is-enabled "*) exit 3 ;; esac
exit 0
"""


def _refs():
    """The images the stack names (from the deploy settings, as the removal reads them)."""
    host = services.Host(runner=lambda argv, timeout: subprocess.CompletedProcess(argv, 1, "", ""))
    refs = {}
    for name in ("model", "voice", "search"):
        for image in services.images(name, host):
            refs.setdefault(image["ref"], image)
    return refs


class Box:
    """One machine: a home folder with a NeuroSciFi the installer made, a fake Docker, a fake systemctl."""

    def __init__(self, base: Path, monkeypatch, capsys):
        self.base, self.capsys, self.monkeypatch = base, capsys, monkeypatch
        self.home = base / "h"
        self.data = self.home / ".local" / "share"
        self.config = self.home / ".config"
        self.state = self.home / ".local" / "state"
        self.cache = self.home / ".cache"
        self.bin = self.home / ".local" / "bin"
        self.sysroot = base / "sysroot"
        self.sysroot.mkdir(parents=True)
        self.fakes = base / "fakes"
        self.fakes.mkdir()
        self.docker_state = base / "docker.json"
        self.docker_log = base / "docker.log"
        self.docker_log.write_text("")
        (self.fakes / "docker").write_text(FAKE_DOCKER.replace("PYTHON", sys.executable))
        (self.fakes / "systemctl").write_text(SYSTEMCTL)
        for name in ("docker", "systemctl"):
            (self.fakes / name).chmod(0o755)
        tools = base / "tools"            # the host's basic tools, and never its docker or systemctl
        tools.mkdir()
        for name in TOOLS:
            found = shutil.which(name)
            if found:
                (tools / name).symlink_to(found)
        self.docker({}, {})
        for key, value in {"HOME": str(self.home), "XDG_DATA_HOME": str(self.data),
                           "XDG_CONFIG_HOME": str(self.config), "XDG_STATE_HOME": str(self.state),
                           "XDG_CACHE_HOME": str(self.cache), "NSF_UNINSTALL_SYSROOT": str(self.sysroot),
                           "PATH": f"{self.fakes}:{tools}", "FAKE_DOCKER_STATE": str(self.docker_state),
                           "FAKE_DOCKER_LOG": str(self.docker_log)}.items():
            monkeypatch.setenv(key, value)
        for key in ("NSF_DB", "NSF_INFERENCE_DIR", "NSF_MEMORY_DIR", "NSF_VLLM_IMAGE", "NSF_VOICE_ASR_IMAGE"):
            monkeypatch.delenv(key, raising=False)
        monkeypatch.setattr(uninstall_cli, "_tty", lambda: False)
        monkeypatch.chdir(base)
        # the real command runner, safe here: PATH holds the fake docker and systemctl and no real one
        monkeypatch.setattr(services, "_run", services._run.real)

    # ---- what the machine holds ----

    def install(self, app=None, *, uv=True, record=True, made=True):
        """What the installer and `nsf setup` leave: the app (with its marks), its .venv, the nsf link, uv, the
        installer's record and log, the individual, settings and keys, the weights, a cache."""
        app = app or self.data / "neuroscifi" / "app"
        (app / "src" / "neuroscifi").mkdir(parents=True)
        (app / "pyproject.toml").write_text('[project]\nname = "neuroscifi"\nversion = "0.7.0"\n')
        (app / "src" / "neuroscifi" / "cli.py").write_text("")
        if made:
            (app / ".git").mkdir()
            (app / ".git" / "neuroscifi-installed").write_text("abc\n")
        (app / ".venv" / "bin").mkdir(parents=True)
        (app / ".venv" / ".neuroscifi-installer").write_text("")
        (app / ".venv" / "bin" / "nsf").write_text("#!/bin/sh\n")
        self.bin.mkdir(parents=True, exist_ok=True)
        (self.bin / "nsf").symlink_to(app / ".venv" / "bin" / "nsf")
        if uv:
            (self.bin / "uv").write_text("uv")
            (self.bin / "uvx").write_text("uvx")
            # uv's layout: the interpreter, uv's link for the minor version, the environment's pyvenv.cfg naming it
            pythons = self.data / "uv" / "python"
            (pythons / "cpython-3.12.11-linux-x" / "bin").mkdir(parents=True)
            (pythons / "cpython-3.12.11-linux-x" / "bin" / "python3.12").write_text("p" * 5000)
            (pythons / "cpython-3.12-linux-x").symlink_to("cpython-3.12.11-linux-x")
            (app / ".venv" / "pyvenv.cfg").write_text(f"home = {pythons}/cpython-3.12-linux-x/bin\n"
                                                      "version_info = 3.12.11\n")
            (self.cache / "uv").mkdir(parents=True)
            (self.cache / "uv" / "CACHEDIR.TAG").write_text("Signature: 8a477f597d28d172789f06886806bc55\n")
            (self.config / "uv").mkdir(parents=True)
            (self.config / "uv" / "uv-receipt.json").write_text("{}")             # astral's installer writes it
        (self.state / "neuroscifi").mkdir(parents=True, exist_ok=True)
        if record:
            (self.state / "neuroscifi" / "install.json").write_text(json.dumps(
                {"version": 1, "complete": True, "result": "ready", "done": ["prepare", "uv", "app"] if uv else
                 ["prepare", "app"], "uv_by_installer": uv, "choices": {"dir": str(app)}}))
        (self.state / "neuroscifi" / "install.log").write_text("log\n")
        db = self.data / "neuroscifi" / "individual.sqlite"
        db.parent.mkdir(parents=True, exist_ok=True)
        db.write_text("memory" * 1000)
        (db.parent / "individual.pocket.sqlite").write_text("pairings")
        (db.parent / "individual.sqlite.resources").mkdir()
        (self.config / "neuroscifi" / "pocket").mkdir(parents=True)
        (self.config / "neuroscifi" / "pocket" / "server.key").write_text("key")
        (self.config / "neuroscifi" / "setup.json").write_text(json.dumps({"version": 2, "db": str(db),
                                                                           "profile": "full", "services": []}))
        (self.config / "neuroscifi" / "setup.json").chmod(0o600)
        weights = self.data / "neuroscifi" / "models" / "kokoro-82m"
        weights.mkdir(parents=True)
        (weights / "kokoro-v1_0.pth").write_bytes(b"w" * 300_000)
        (self.cache / "neuroscifi" / "vllm").mkdir(parents=True)
        (self.cache / "neuroscifi" / "vllm" / "compiled").write_text("c" * 2000)
        return app

    def docker(self, containers, images, volumes=()):
        self.docker_state.write_text(json.dumps({"containers": containers, "images": images,
                                                 "volumes": list(volumes)}))

    def docker_now(self):
        return json.loads(self.docker_state.read_text())

    def docker_calls(self):
        return [json.loads(line) for line in self.docker_log.read_text().splitlines()]

    def files(self, root=None):
        root = root or self.home
        return sorted(str(p.relative_to(root)) for p in root.rglob("*"))

    # ---- running it ----

    def run(self, *args, answers=(), tty=None):
        if tty is not None or answers:
            self.monkeypatch.setattr(uninstall_cli, "_tty", lambda: True)
        pending = list(answers)
        asked = []

        def line(prompt):
            asked.append(prompt)
            return pending.pop(0)
        self.monkeypatch.setattr(uninstall_cli.ASK, "line", line)
        self.capsys.readouterr()
        code = cli.main(["uninstall", *args])
        out = self.capsys.readouterr()
        self.asked = asked
        return code, out.out + out.err

    def report(self, *args):
        code, text = self.run("--json", *args)
        return code, json.loads(text)


@pytest.fixture
def box(tmp_path, monkeypatch, capsys):
    return Box(tmp_path, monkeypatch, capsys)


# what stays of uv's folders: other projects of yours may use them (only NeuroSciFi's Python goes)
UV_LEFT = [".cache/uv", ".cache/uv/CACHEDIR.TAG", ".local/share/uv", ".local/share/uv/python"]
KEPT_BY_DEFAULT = [".config/neuroscifi", ".config/neuroscifi/pocket", ".config/neuroscifi/pocket/server.key",
                   ".config/neuroscifi/setup.json", ".local", ".local/share", ".local/share/neuroscifi",
                   ".local/share/neuroscifi/individual.pocket.sqlite", ".local/share/neuroscifi/individual.sqlite",
                   ".local/share/neuroscifi/individual.sqlite.resources", ".local/state",
                   ".local/state/neuroscifi", ".local/state/neuroscifi/uninstall.log"]


# ---- level (a): remove NeuroSciFi, keep the memory ------------------------------------------------------------------

def test_the_default_removes_neuroscifi_and_keeps_the_individual_settings_and_keys(box):
    box.install()
    code, text = box.run("--yes")
    assert code == 0, text
    assert box.files() == [".cache", *UV_LEFT[:2], ".config", *KEPT_BY_DEFAULT[:4], ".local", ".local/bin",
                           *KEPT_BY_DEFAULT[5:10], *UV_LEFT[2:], *KEPT_BY_DEFAULT[10:]]
    assert "Kept, where they are:" in text and "~/.local/share/neuroscifi" in text and "~/.config/neuroscifi" in text
    assert "Reinstalling later finds the kept memory of your Neuro agent in place" in text
    assert "Remove Pocket from the phone's home screen yourself" in text
    assert "Space freed: about" in text and "the model weights: ~/.local/share/neuroscifi/models  (3" in text
    log = (box.state / "neuroscifi" / "uninstall.log").read_text()
    assert "nsf uninstall (app)" in log and "removed final" in log
    assert oct((box.state / "neuroscifi" / "uninstall.log").stat().st_mode & 0o777) == "0o600"


def test_the_question_lists_every_item_with_its_path_and_size_before_it_asks(box):
    box.install()
    code, text = box.run(answers=["1"], tty=True)
    assert code == 0, text
    asked_at = text.index("What should go?")
    for line in ("the app folder, with its Python environment: ~/.local/share/neuroscifi/app",
                 "the model weights: ~/.local/share/neuroscifi/models  (", "the nsf command: ~/.local/bin/nsf",
                 "uv, which the installer put here: ~/.local/bin/uv", "the services' caches: ~/.cache/neuroscifi",
                 "your settings and keys (Pocket's certificate and its authority among them): ~/.config/neuroscifi",
                 "your Neuro agent's memory: the individual, Pocket's pairings and your files there: "
                 "~/.local/share/neuroscifi  ("):
        assert line in text[:asked_at], line
    assert "1) Remove NeuroSciFi, keep your Neuro agent's memory" in text
    assert "2) Remove everything, including your Neuro agent's memory, settings and keys" in text
    assert "3) Cancel" in text and box.asked == ["Choose [1/2/3]: "]
    assert (box.data / "neuroscifi" / "individual.sqlite").exists() and not (box.bin / "nsf").exists()


def test_cancel_and_no_terminal_change_nothing(box):
    box.install()
    before = box.files()
    code, text = box.run(answers=["3"])
    assert code == 0 and "Cancelled. Nothing was changed." in text and box.files() == before
    box.monkeypatch.setattr(uninstall_cli, "_tty", lambda: False)
    code, text = box.run()
    assert code == 2 and "no terminal to ask in" in text and "--yes" in text and box.files() == before
    code, text = box.run("--json")
    assert code == 2 and "--json asks nothing" in text and box.files() == before


# ---- level (b): everything, with a typed word --------------------------------------------------------------------------

def test_everything_needs_the_word_and_then_leaves_nothing_but_its_log(box):
    box.install()
    before = box.files()
    for answer in ("yes", "y", "", "EVERYTHIN"):
        code, text = box.run("--everything", answers=[answer])
        assert code == 0 and "Not confirmed. Nothing was changed." in text and box.files() == before
    assert "Type everything to confirm" in box.asked[0]
    code, text = box.run("--everything", answers=["everything"])
    assert code == 0, text
    assert box.files() == [".cache", *UV_LEFT[:2], ".config", ".local", ".local/bin", ".local/share", *UV_LEFT[2:],
                           ".local/state", ".local/state/neuroscifi-uninstall.log"]
    assert "Nothing of your Neuro agent's memory was kept: a new install starts afresh." in text
    assert "if you installed NeuroSciFi's certificate there, remove that certificate" in text


def test_the_menu_choice_of_everything_asks_the_word_too(box):
    box.install()
    code, text = box.run(answers=["2", "nope"])
    assert code == 0 and "Not confirmed" in text and (box.data / "neuroscifi" / "individual.sqlite").exists()
    code, text = box.run(answers=["2", "everything"])
    assert code == 0 and not (box.data / "neuroscifi").exists() and not (box.config / "neuroscifi").exists()


def test_everything_with_yes_asks_nothing_and_yes_alone_never_removes_the_memory(box):
    box.install()
    code, report = box.report("--yes")
    assert code == 0 and report["level"] == "app" and (box.data / "neuroscifi" / "individual.sqlite").exists()
    code, report = box.report("--everything", "--yes")
    assert code == 0 and report["level"] == "everything" and not (box.data / "neuroscifi").exists()
    assert report["log"] == str(box.state / "neuroscifi-uninstall.log")


# ---- dry run, a second run -------------------------------------------------------------------------------------------

def test_a_dry_run_changes_nothing_at_either_level(box):
    box.install()
    box.docker({"neuroscifi-vllm": {"status": "running", "image": next(iter(_refs()))}},
               {ref: {"size": 1000} for ref in _refs()})
    before, docker_before = box.files(), box.docker_now()
    for args in ((), ("--everything",)):
        code, text = box.run("--dry-run", *args)
        assert code == 0 and "Dry run: every item is shown, nothing is changed." in text
        assert "would free about" in text and "Nothing was changed." in text
        code, report = box.report("--dry-run", *args)
        assert code == 0 and report["freed_bytes"] == 0 and report["would_free_bytes"] > 0
    assert box.files() == before and box.docker_now() == docker_before
    changing = {"stop", "rm", "pull", "run", "build"}
    assert not [c for c in box.docker_calls() if changing & set(c)]


def test_a_second_run_says_there_is_nothing_left(box):
    box.install()
    assert box.run("--yes")[0] == 0
    code, text = box.run("--yes")
    assert code == 0 and "Nothing of NeuroSciFi is left to remove on your machine." in text
    assert "--uninstall --everything" in text          # how to remove what was kept
    assert box.run("--everything", "--yes")[0] == 0
    code, text = box.run("--everything", "--yes")
    assert code == 0 and "Nothing of NeuroSciFi is left to remove on your machine." in text


# ---- safety ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("odd", ["/", "HOME", "HOME/..", "HOME/../h", "relative/app", "/etc", "HOME/Documents",
                                 "HOME/.local/share/neuroscifi/models\nHOME/Documents"])
def test_odd_paths_are_refused(box, odd):
    box.install()
    w = uninstall_cli.where()
    path = odd.replace("HOME", str(box.home))
    assert uninstall_cli.refused(path, w), path


def test_a_recorded_folder_that_is_odd_is_never_removed(box, monkeypatch):
    box.install()
    record = box.state / "neuroscifi" / "install.json"
    for odd in ("relative", "~/app", "/a\nb"):            # not a plain absolute path: refused, nothing changed
        data = json.loads(record.read_text())
        data["choices"]["dir"] = odd
        record.write_text(json.dumps(data))
        before = box.files()
        code, text = box.run("--everything", "--yes")
        assert code == 2 and "not a plain absolute path" in text and box.files() == before, odd
    for odd in ("/", str(box.home), str(box.home / "..")):
        data = json.loads(record.read_text())
        data["choices"]["dir"] = odd
        record.write_text(json.dumps(data))
        w = uninstall_cli.where()
        assert not w.is_app or w.app in (Path("/"), box.home), odd
        items = uninstall_cli.plan(w, "everything")
        assert not [i for i in items if i.key == "app" and i.level != "kept"], odd
    for _ in range(2):
        box.home.joinpath("Documents").mkdir(exist_ok=True)
    (box.home / "Documents" / "mine.txt").write_text("mine")
    data["choices"]["dir"] = str(box.home)
    record.write_text(json.dumps(data))
    assert box.run("--everything", "--yes")[0] in (0, 2)
    assert (box.home / "Documents" / "mine.txt").read_text() == "mine"


def test_links_are_removed_never_followed(box, tmp_path):
    box.install()
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "keep.bin").write_text("not neuroscifi's")
    models = box.data / "neuroscifi" / "models"
    (models / "kokoro-82m").rename(outside / "kokoro-82m")
    (models / "kokoro-82m").symlink_to(outside / "kokoro-82m")
    (box.cache / "neuroscifi" / "link").symlink_to(outside)
    code, text = box.run("--everything", "--yes")
    assert code == 0, text
    assert (outside / "keep.bin").read_text() == "not neuroscifi's" and (outside / "kokoro-82m").is_dir()
    assert not os.path.lexists(models) and not os.path.lexists(box.cache / "neuroscifi")


def test_a_root_reached_through_a_link_is_refused(box, tmp_path):
    box.install()
    real = tmp_path / "real-cache"
    (box.cache / "neuroscifi").rename(real)
    (box.cache / "neuroscifi").symlink_to(real)
    w = uninstall_cli.where()
    assert "is a link" in uninstall_cli.refused(str(box.cache / "neuroscifi" / "vllm"), w)
    assert uninstall_cli.refused(str(box.cache / "neuroscifi"), w) is None     # the link itself may go


# ---- Docker: only what NeuroSciFi names --------------------------------------------------------------------------------

def test_only_named_containers_and_images_go_and_an_image_in_use_by_another_container_stays(box):
    box.install()
    refs = _refs()
    vllm = next(r for r, i in refs.items() if i.get("base") or "vllm-openai" in r)
    asr = next(r for r in refs if "voice-asr" in r)
    tts = next(r for r in refs if "voice-tts" in r)
    search = next(r for r in refs if "searxng" in r)
    box.docker(
        {"neuroscifi-vllm": {"status": "running", "image": vllm},
         "neuroscifi-voice-asr": {"status": "exited", "image": asr},
         "neuroscifi-searxng": {"status": "exited", "image": search, "labels": {"neuroscifi.component": "searxng"}},
         "my-postgres": {"status": "running", "image": "postgres:16"},
         "neuroscifi-vllm-old": {"status": "exited", "image": "neuroscifi-voice-asr:0.6.0"}},
        {vllm: {"size": 38_664_287_829}, asr: {"size": 38_957_776_032, "base": vllm},
         tts: {"size": 39_038_471_144, "base": vllm}, search: {"size": 394_997_623},
         "postgres:16": {"size": 400_000_000}, "neuroscifi-voice-asr:0.6.0": {"size": 1, "base": vllm}})
    code, text = box.run("--dry-run")
    assert "the container image of voice: neuroscifi-voice-asr:0.7.0  (293 MB)" in text   # what it adds to vLLM's
    assert "used by your container neuroscifi-vllm-old" in text           # built on the vLLM image, not ours
    code, text = box.run("--yes")
    assert code == 0, text
    now = box.docker_now()
    assert set(now["containers"]) == {"my-postgres", "neuroscifi-vllm-old"}
    assert set(now["images"]) == {"postgres:16", "neuroscifi-voice-asr:0.6.0", vllm}
    removed = [c[-1] for c in box.docker_calls() if c[:2] == ["image", "rm"]]
    assert sorted(removed) == sorted([asr, tts, search])
    assert not [c for c in box.docker_calls() if c[:1] in (["rm"], ["stop"]) and c[-1] in ("my-postgres",
                                                                                           "neuroscifi-vllm-old")]
    assert "kept: used by your container neuroscifi-vllm-old" in text


def test_a_searxng_container_without_neuroscifis_label_is_kept(box):
    box.install()
    box.docker({"neuroscifi-searxng": {"status": "exited", "image": "someone/searxng:1"}}, {})
    code, text = box.run("--yes")
    assert code == 0 and "neuroscifi-searxng" in box.docker_now()["containers"]
    assert "kept: a container of that name that NeuroSciFi did not start" in text


def test_a_volume_a_later_package_names_is_removed(box, monkeypatch):
    box.install()
    monkeypatch.setattr(uninstall_cli, "VOLUMES", ["neuroscifi-colima-searxng"])
    box.docker({}, {}, volumes=["neuroscifi-colima-searxng", "someone-elses"])
    assert box.run("--yes")[0] == 0
    assert box.docker_now()["volumes"] == ["someone-elses"]


def test_without_docker_the_core_install_is_removed_and_nothing_is_said_about_docker(box):
    box.install()
    (box.fakes / "docker").unlink()
    code, text = box.run("--yes")
    assert code == 0 and "Docker" not in text and not (box.data / "neuroscifi" / "app").exists()


# ---- the app folder ----------------------------------------------------------------------------------------------------

def test_a_custom_dir_recorded_by_the_installer_is_the_one_removed(box, tmp_path):
    custom = box.home / "apps" / "nsf"
    box.install(custom)
    (box.home / "apps" / "other.txt").write_text("mine")
    code, text = box.run("--yes")
    assert code == 0, text
    assert not custom.exists() and (box.home / "apps" / "other.txt").exists() and not (box.bin / "nsf").exists()
    assert "~/apps/nsf" in text


def test_dir_names_the_app_folder_when_no_record_does(box):
    custom = box.home / "elsewhere" / "app"
    box.install(custom, record=False)
    assert box.run("--yes")[0] == 0
    assert custom.exists()                       # without --dir, the usual place: nothing there
    assert box.run("--yes", "--dir", str(custom))[0] == 0
    assert not custom.exists()


def test_a_folder_the_installer_did_not_make_keeps_everything_but_the_environment_it_made(box):
    app = box.install(made=False)
    code, text = box.run("--everything", "--yes")
    assert code == 0, text
    assert (app / "pyproject.toml").exists() and not (app / ".venv").exists()
    assert "your own NeuroSciFi folder" in text and "kept: the installer did not make it" in text


def test_uv_goes_only_when_the_installer_put_it_there(box):
    box.install(uv=False)
    (box.bin / "uv").write_text("someone else's uv")
    assert box.run("--yes")[0] == 0
    assert (box.bin / "uv").read_text() == "someone else's uv"


def test_uvs_receipt_goes_with_the_installers_uv_and_a_uv_setting_of_yours_stays(box):
    """(Without one, the folder goes too: the level (a) test lists every file left.)"""
    box.install()
    (box.config / "uv" / "uv.toml").write_text("native-tls = true\n")
    assert box.run("--yes")[0] == 0
    assert sorted(os.listdir(box.config / "uv")) == ["uv.toml"]


# ---- processes, units, the system install --------------------------------------------------------------------------

def test_the_running_nsf_start_and_its_parts_are_stopped_first(box):
    app = box.install()
    python = app / ".venv" / "bin" / "python3"
    python.symlink_to(sys.executable)
    procs = [subprocess.Popen([str(python), "-c", "import time; time.sleep(120)", "-m", "neuroscifi.cli", part],
                              start_new_session=True) for part in ("start", "console")]
    try:
        deadline = time.monotonic() + 10
        while len(uninstall_cli.find_processes(app / ".venv")) < 2 and time.monotonic() < deadline:
            time.sleep(0.1)
        found = uninstall_cli.find_processes(app / ".venv")
        assert sorted(p["start"] for p in found) == [False, True]
        code, text = box.run("--yes")
        assert code == 0, text
        assert "nsf start (its research worker, console and Pocket)" in text
        for proc in procs:
            assert proc.wait(timeout=20) is not None
    finally:
        for proc in procs:
            if proc.poll() is None:
                proc.kill()
                proc.wait()


def test_a_user_unit_named_for_neuroscifi_is_listed_and_kept_as_nsf_makes_none(box):
    box.install()
    units = box.config / "systemd" / "user"
    units.mkdir(parents=True)
    (units / "neuroscifi-sleep.timer").write_text("[Timer]\n")
    (units / "someone-else.service").write_text("[Service]\n")
    code, text = box.run("--everything", "--yes")
    assert code == 0 and (units / "neuroscifi-sleep.timer").exists() and (units / "someone-else.service").exists()
    assert "a systemd user unit named for NeuroSciFi: ~/.config/systemd/user/neuroscifi-sleep.timer" in text
    assert "kept: nsf makes no systemd user unit, so this one is yours" in text
    assert not (box.base / "docker.log.systemctl").exists()           # nothing disabled or stopped


def test_a_launchd_agent_a_later_package_lists_is_booted_out_then_removed(box, monkeypatch):
    box.install()
    agents = box.home / "Library" / "LaunchAgents"
    agents.mkdir(parents=True)
    (agents / "neuroscifi.later.plist").write_text("<plist/>")
    (agents / "com.example.plist").write_text("<plist/>")
    (box.fakes / "launchctl").write_text('#!/bin/sh\necho "launchctl $*" >> "$FAKE_DOCKER_LOG.launchctl"\n')
    (box.fakes / "launchctl").chmod(0o755)
    monkeypatch.setattr(uninstall_cli, "PATHS", [{"key": "agent", "kind": "launchd", "what": "a launchd agent",
                                                  "level": "app", "path": "{home}/Library/LaunchAgents/neuroscifi.*"},
                                                 *uninstall_cli.PATHS])
    assert box.run("--yes")[0] == 0
    assert not (agents / "neuroscifi.later.plist").exists() and (agents / "com.example.plist").exists()
    assert f"bootout gui/{os.getuid()}/neuroscifi.later" in \
        (box.base / "docker.log.launchctl").read_text()


def test_the_hardened_system_install_is_never_touched_and_its_steps_are_printed(box):
    box.install()
    units = box.sysroot / "etc" / "systemd" / "system"
    units.mkdir(parents=True)
    (units / "neuroscifi-pocket.service").write_text("")
    (units / "neuroscifi-searxng.service.d").mkdir()
    (box.sysroot / "opt" / "neuroscifi").mkdir(parents=True)
    (box.sysroot / "var" / "lib" / "neuroscifi").mkdir(parents=True)
    (box.sysroot / "etc" / "passwd").write_text("root:x:0:0::/root:/bin/sh\nneuroscifi:x:998:998::/var/lib:/bin/false\n")
    before = sorted(str(p) for p in box.sysroot.rglob("*"))
    code, text = box.run("--yes")
    assert code == 0 and "needs an administrator" in text
    assert "sudo systemctl disable --now neuroscifi-pocket.service" in text
    assert f"sudo rm -rf {box.sysroot / 'opt' / 'neuroscifi'}" in text and "userdel" not in text
    code, text = box.run("--everything", "--yes")
    assert "sudo userdel neuroscifi" in text and f"sudo rm -rf {box.sysroot / 'var' / 'lib' / 'neuroscifi'}" in text
    assert sorted(str(p) for p in box.sysroot.rglob("*")) == before


def test_the_hardened_system_install_keeps_the_stack_containers_and_images_and_names_its_group(box):
    """Review of 9741ca7d: a removal for one account never stops or removes what the system services run."""
    box.install()
    vllm = next(r for r in _refs() if "vllm-openai" in r)
    box.docker({"neuroscifi-vllm": {"status": "running", "image": vllm}}, {vllm: {"size": 38_664_287_829}})
    (box.sysroot / "etc" / "systemd" / "system").mkdir(parents=True)
    (box.sysroot / "etc" / "systemd" / "system" / "neuroscifi-pocket.service").write_text("")
    (box.sysroot / "etc" / "group").write_text("neuroscifi:x:998:pat,ops\n")
    code, text = box.run("--everything", "--yes")
    assert code == 0, text
    assert box.docker_now()["containers"] and vllm in box.docker_now()["images"]
    assert not [c for c in box.docker_calls() if c[:1] in (["stop"], ["rm"]) or c[:2] == ["image", "rm"]]
    assert "kept: used by the hardened system install" in text
    assert "sudo gpasswd -d pat neuroscifi" in text and "sudo gpasswd -d ops neuroscifi" in text
    assert "Installed with a --prefix or --unit-dir of its own, those folders are not found here" in text


def test_an_image_your_settings_name_instead_of_neuroscifis_is_said_so(box):
    box.install()
    mine = "vllm/vllm-openai@sha256:" + "a" * 64
    (box.config / "neuroscifi" / "inference").mkdir(parents=True)
    (box.config / "neuroscifi" / "inference" / "vllm.env").write_text(f"NSF_VLLM_IMAGE={mine}\n")
    box.docker({}, {mine: {"size": 1_000_000}})
    code, text = box.run("--dry-run")
    assert f"the container image of the local model: {mine}" in text
    assert f"named in your settings (line 1 of {box.config / 'neuroscifi' / 'inference' / 'vllm.env'})" in text


# ---- what is kept inside the app folder (review of 9741ca7d: CRITICAL) ------------------------------------------------

def _app_holding(box, app):
    """An installer-made app folder that also holds the individual (the record's db is typed inside it)."""
    box.install(app)
    db = app / "mine" / "individual.sqlite"
    db.parent.mkdir()
    db.write_text("memory")
    (db.parent / "individual.pocket.sqlite").write_text("pairings")
    (box.config / "neuroscifi" / "setup.json").write_text(json.dumps({"version": 2, "db": str(db), "profile": "core"}))
    return db


@pytest.mark.parametrize("level", [(), ("--everything",)])
def test_an_individual_inside_the_app_folder_is_kept_with_the_folder_and_only_the_environment_goes(box, level):
    app = box.home / "apps" / "nsf"
    db = _app_holding(box, app)
    code, text = box.run("--yes", *level)
    assert code == 0, text
    assert db.read_text() == "memory" and (db.parent / "individual.pocket.sqlite").read_text() == "pairings"
    assert (app / "pyproject.toml").exists() and not (app / ".venv").exists()
    assert "kept: it holds what stays (~/apps/nsf/mine/individual.sqlite); only its Python environment is removed" \
        in text
    assert "the app's Python environment: ~/apps/nsf/.venv" in text


def test_an_app_folder_that_is_the_data_folder_keeps_the_individual_at_the_default_level(box):
    app = box.data / "neuroscifi"               # --dir ~/.local/share/neuroscifi, before the installer refused it
    box.install(app)
    db = box.data / "neuroscifi" / "individual.sqlite"
    code, text = box.run("--yes")
    assert code == 0, text
    assert db.exists() and (box.data / "neuroscifi" / "individual.pocket.sqlite").exists()
    assert not (app / ".venv").exists() and not (box.data / "neuroscifi" / "models").exists()
    assert "kept: it holds what stays" in text
    code, text = box.run("--everything", "--yes")            # everything: then it all goes
    assert code == 0 and not (box.data / "neuroscifi").exists(), text


def test_an_individual_no_record_names_inside_the_app_folder_keeps_the_folder(box):
    """Found in the round trip: a reinstall chose the usual place, and the old individual in the app stayed unnamed."""
    app = box.home / "apps" / "nsf"
    box.install(app)
    (app / "mine").mkdir()
    (app / "mine" / "individual.sqlite").write_text("an older memory")
    code, text = box.run("--everything", "--yes")
    assert code == 0, text
    assert (app / "mine" / "individual.sqlite").read_text() == "an older memory" and not (app / ".venv").exists()
    assert "kept: it holds what stays (~/apps/nsf/mine/individual.sqlite)" in text


def test_settings_or_state_inside_the_app_folder_keep_the_folder(box, monkeypatch):
    app = box.home / "nsf"
    box.install(app)
    monkeypatch.setenv("XDG_STATE_HOME", str(app / "state"))        # the removal's log and the state folder in it
    (app / "state" / "neuroscifi").mkdir(parents=True)
    code, text = box.run("--yes", "--dir", str(app))
    assert code == 0, text
    assert (app / "state" / "neuroscifi" / "uninstall.log").exists() and (app / "pyproject.toml").exists()
    assert "kept: it holds what stays" in text


# ---- the re-review of 8370d221 ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("level", [(), ("--everything",)])
@pytest.mark.parametrize("record", ["writable by others", "db not a path", "not JSON"])
def test_a_setup_record_that_cannot_be_read_keeps_the_app_folder_whole(box, record, level):
    """An individual inside the app folder with no database name (~/apps/nsf/memory), named by a record that is not
    used: where the individual is is not known, so only the environment goes."""
    app = box.home / "apps" / "nsf"
    box.install(app)
    (app / "memory").write_text("an individual")
    path = box.config / "neuroscifi" / "setup.json"
    if record == "writable by others":
        path.write_text(json.dumps({"version": 2, "db": str(app / "memory")}))
        path.chmod(0o666)
    elif record == "db not a path":
        path.write_text(json.dumps({"version": 2, "db": 5}))
    else:
        path.write_text("{not json")
    code, text = box.run("--yes", *level)
    assert code == 0, text
    assert (app / "memory").read_text() == "an individual" and not (app / ".venv").exists()
    assert "kept: the setup record ~/.config/neuroscifi/setup.json cannot be read" in text
    if level:                          # nor does --everything say that nothing of the memory was kept
        assert "Nothing of your Neuro agent's memory was kept" not in text
        assert "Your Neuro agent's memory may still be in what is kept above" in text


@pytest.mark.parametrize("spelling", ["{config}//neuroscifi", "{config}/neuroscifi/.", "{config}/x/../neuroscifi",
                                      "{config}/neuroscifi/", "LINK"])
def test_an_app_recorded_with_another_spelling_of_the_settings_folder_keeps_the_keys(box, spelling):
    """The reviewer's case: an app recorded as ~/.config//neuroscifi took the keys at the default level."""
    box.install()
    config = box.config / "neuroscifi"
    (config / "src" / "neuroscifi").mkdir(parents=True)        # the app's pieces, in the settings folder
    (config / "src" / "neuroscifi" / "cli.py").write_text("")
    (config / "pyproject.toml").write_text('[project]\nname = "neuroscifi"\n')
    (config / ".git").mkdir()
    (config / ".git" / "neuroscifi-installed").write_text("abc\n")
    (config / ".venv").mkdir()
    (config / ".venv" / ".neuroscifi-installer").write_text("")
    (box.config / "x").mkdir()
    link = box.home / "link"
    link.symlink_to(config)
    dir_ = str(link) if spelling == "LINK" else spelling.format(config=box.config)
    record = box.state / "neuroscifi" / "install.json"
    data = json.loads(record.read_text())
    data["choices"]["dir"] = dir_
    record.write_text(json.dumps(data))
    code, text = box.run("--yes")
    assert code == 0, text
    assert (config / "pocket" / "server.key").read_text() == "key" and (config / "setup.json").exists()
    assert "kept: it holds what stays" in text


def test_a_pyvenv_cfg_naming_uvs_folder_itself_removes_nothing_and_does_not_fail(box):
    app = box.install()
    (app / ".venv" / "pyvenv.cfg").write_text(f"home = {box.data / 'uv' / 'python'}/\n")
    assert box.run("--yes")[0] == 0
    assert (box.data / "uv" / "python" / "cpython-3.12.11-linux-x").is_dir()


def test_the_plan_says_uvs_python_may_be_used_by_other_environments(box):
    box.install()
    code, text = box.run("--dry-run")
    assert "other uv environments of yours made with Python 3.12 may use it too" in text


# ---- uv's folders (review of 9741ca7d: MEDIUM) -------------------------------------------------------------------------

def test_only_the_python_the_app_runs_goes_and_the_rest_of_uvs_folders_stay(box):
    box.install()
    pythons = box.data / "uv" / "python"
    (pythons / "cpython-3.11.9-linux-x" / "bin").mkdir(parents=True)        # another project's Python
    (pythons / "cpython-3.11.9-linux-x" / "bin" / "python3.11").write_text("other")
    (box.data / "uv" / "tools" / "ruff").mkdir(parents=True)                # a tool of yours
    code, text = box.run("--yes")
    assert code == 0, text
    assert sorted(os.listdir(pythons)) == ["cpython-3.11.9-linux-x"]        # 3.12, and uv's link to it, gone
    assert (box.data / "uv" / "tools" / "ruff").is_dir() and (box.cache / "uv" / "CACHEDIR.TAG").exists()
    assert "the Python 3.12 uv downloaded for NeuroSciFi: ~/.local/share/uv/python/cpython-3.12-linux-x" in text
    assert "the Python 3.12 uv downloaded for NeuroSciFi: ~/.local/share/uv/python/cpython-3.12.11-linux-x" in text
    assert "kept: shared with other projects of yours; to empty it: uv cache clean" in text
    assert "kept: other projects of yours may use them" in text


def test_a_pyvenv_cfg_naming_a_python_elsewhere_removes_none_of_uvs(box):
    app = box.install()
    (app / ".venv" / "pyvenv.cfg").write_text("home = /usr/bin\n")
    assert box.run("--yes")[0] == 0
    assert (box.data / "uv" / "python" / "cpython-3.12.11-linux-x" / "bin" / "python3.12").exists()


def test_the_removal_list_says_where_each_path_comes_from():
    """Data, not guesses: every entry names the code that makes its path."""
    for entry in uninstall_cli.PATHS:
        assert entry.get("by") and entry["level"] in ("app", "everything", "kept"), entry
        assert entry["path"].split("/")[0] in ("{home}", "{data}", "{config}", "{state}", "{cache}", "{bin}"), entry


# ---- what the Mac memory service installs (deploy/macos/providers.json `installs`, MS-20) ---------------------------

PROVIDERS = Path(__file__).resolve().parents[1] / "deploy" / "macos" / "providers.json"
KEPT_ROLES = ("config", "key")           # the memory service's settings and key: the user's, kept by default


def mac_installs():
    from neuroscifi.machine import providers
    found = providers.read(PROVIDERS)
    return [dict(item, provider=p.id) for candidates in found.values() for p in candidates for item in p.installs]


def mac_memory_install(box):
    """Every path of every provider's `installs` (a log with its older part too), a bystander of each folder, and a
    launchctl stand-in that records its calls."""
    for item in mac_installs():
        path = box.home / item["path"][2:]
        if item["role"] in ("agent", "pid", "key", "config", "log", "record"):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x" * 100)
            if item["role"] == "log":
                Path(str(path) + ".1").write_text("old")
        else:
            path.mkdir(parents=True, exist_ok=True)
            (path / "inner").write_text("y" * 500)
    for other in (box.home / "Library" / "LaunchAgents" / "com.example.plist",
                  box.home / "Library" / "Logs" / "other.log", box.home / "Library" / "Caches" / "other" / "f",
                  box.home / ".local" / "share" / "neuroscifi" / "venvs" / "mine" / "f",
                  box.home / ".local" / "state" / "neuroscifi" / "run" / "mine.pid"):
        other.parent.mkdir(parents=True, exist_ok=True)
        other.write_text("mine")
    (box.fakes / "launchctl").write_text('#!/bin/sh\necho "launchctl $*" >> "$FAKE_DOCKER_LOG.launchctl"\n')
    (box.fakes / "launchctl").chmod(0o755)


def agent_labels():
    """The launchd labels of every provider's agents: what the removal must boot out, once each."""
    return sorted({Path(i["path"]).stem for i in mac_installs() if i["role"] == "agent"})   # shared agents once


def bootouts(box):
    log = box.base / "docker.log.launchctl"
    return sorted(log.read_text().splitlines()) if log.exists() else []


def test_the_providers_installs_and_the_removal_agree_on_every_path():
    installs = mac_installs()
    assert installs and {"agent", "venv", "cache", "sockets", "pid", "log"} <= {i["role"] for i in installs}
    derived = {e["path"] for e in uninstall_cli.install_entries()}
    expected = set()
    for item in installs:
        template = "{home}/" + item["path"][2:]
        if item["role"] not in uninstall_cli.INSTALL_COVERED:
            expected |= {template} | ({template + ".1"} if item["role"] == "log" else set())
    assert derived == expected          # exactly: no pattern, every log with its older part
    for item in installs:
        template = "{home}/" + item["path"][2:]
        if item["role"] in uninstall_cli.INSTALL_COVERED:
            # covered by a PATHS entry of its own: the weights by "models", the settings and key by "config"
            assert item["role"] in KEPT_ROLES + ("weights",), item
            assert any(item["path"].startswith(p) for p in ("~/.config/neuroscifi/", "~/.local/share/neuroscifi/models/"))
        else:
            assert template in derived, item


def test_the_default_removes_the_memory_service_and_keeps_what_is_the_users(box):
    box.install()
    mac_memory_install(box)
    code, text = box.run("--yes")
    assert code == 0, text
    home = box.home
    assert bootouts(box) == sorted(f"launchctl bootout gui/{os.getuid()}/{label}" for label in agent_labels())
    assert {"neuroscifi.memory", "neuroscifi.memory-ports", "neuroscifi.asr", "neuroscifi.asr-front"} <= \
        set(agent_labels())
    left = box.files()
    for gone in ("Library/LaunchAgents/neuroscifi.asr.plist", "Library/LaunchAgents/neuroscifi.asr-front.plist",
                 ".local/share/neuroscifi/venvs/asr", ".local/state/neuroscifi/run/neuroscifi.asr.pid",
                 ".local/state/neuroscifi/run/neuroscifi.asr-front.pid", "Library/Caches/neuroscifi/asr",
                 "Library/Caches/neuroscifi/a", "Library/Logs/neuroscifi/asr.log",
                 "Library/Logs/neuroscifi/asr-front.log.1", "Library/LaunchAgents/neuroscifi.memory.plist", "Library/LaunchAgents/neuroscifi.memory-ports.plist",
                 "Library/Logs/neuroscifi", "Library/Caches/neuroscifi", ".local/share/neuroscifi/venvs/memory",
                 ".local/state/neuroscifi/run/neuroscifi.memory.pid", ".local/share/neuroscifi/models",
                 "Library/LaunchAgents/neuroscifi.tts.plist", "Library/Logs/neuroscifi", ".local/share/neuroscifi/venvs/tts",
                 "Library/Caches/neuroscifi/tts", ".local/state/neuroscifi/run/neuroscifi.tts.pid"):
        assert gone not in left, gone
    # the settings, the key, the individual stay; so does what is not NeuroSciFi's (and the folders it sits in)
    for kept in (".config/neuroscifi/memory/mac.json", ".config/neuroscifi/memory/api_key",
                 ".config/neuroscifi/voice/asr-mac.json", ".config/neuroscifi/voice/api_key",
                 ".local/share/neuroscifi/individual.sqlite", "Library/LaunchAgents/com.example.plist",
                 "Library/Logs/other.log", "Library/Caches/other/f", ".local/share/neuroscifi/venvs/mine/f",
                 ".local/state/neuroscifi/run/mine.pid"):
        assert kept in left, kept
    assert (home / ".local/share/neuroscifi/venvs").is_dir() and (home / ".local/state/neuroscifi/run").is_dir()
    assert "the memory server's Python environment: ~/.local/share/neuroscifi/venvs/memory" in text
    assert "the memory server's launchd agent: ~/Library/LaunchAgents/neuroscifi.memory.plist" in text
    assert "the speech recognition's Python environment and the server program built in it: " \
        "~/.local/share/neuroscifi/venvs/asr" in text


def test_the_folders_that_held_only_the_venv_go_once_empty(box):
    box.install()
    mac_memory_install(box)
    for mine in (box.home / ".local/share/neuroscifi/venvs/mine", box.home / ".local/state/neuroscifi/run/mine.pid"):
        shutil.rmtree(mine) if mine.is_dir() else mine.unlink()
    assert box.run("--yes")[0] == 0
    left = box.files()
    assert ".local/share/neuroscifi/venvs" not in left and ".local/state/neuroscifi/run" not in left
    assert ".local/share/neuroscifi" in left and ".local/state/neuroscifi" in left and "Library/Caches" in left


def test_everything_removes_the_memory_services_settings_and_key_too(box):
    box.install()
    mac_memory_install(box)
    code, text = box.run("--everything", "--yes")
    assert code == 0, text
    left = box.files()
    assert not [f for f in left if f.startswith((".config/neuroscifi", ".local/share/neuroscifi"))]
    assert "Library/LaunchAgents/com.example.plist" in left and "Library/Caches/other/f" in left
    assert len(bootouts(box)) == len(agent_labels())


def test_dry_run_lists_the_memory_service_and_changes_nothing(box):
    box.install()
    mac_memory_install(box)
    before = box.files()
    code, text = box.run("--dry-run")
    assert code == 0 and box.files() == before and bootouts(box) == []
    for line in ("neuroscifi.memory.plist", "neuroscifi.memory-ports.plist", "venvs/memory", "Library/Caches/neuroscifi/m",
                 "memory.log", "neuroscifi.memory-ports.pid", "neuroscifi.tts.plist", "venvs/tts", "Library/Logs/neuroscifi/tts.log",
                 "Library/Caches/neuroscifi/tts", "neuroscifi.tts.pid"):
        assert line in text, line
    assert "mac.json" not in text.split("kept unless")[0]          # the settings and key are the user's: not removed
    assert "api_key" not in text.split("kept unless")[0]


def test_nothing_outside_the_listed_paths_is_touched_and_a_second_run_is_idle(box):
    box.install()
    mac_memory_install(box)
    before = set(box.files())
    assert box.run("--yes")[0] == 0
    removed = before - set(box.files())
    listed = tuple(i["path"][2:] for i in mac_installs() if i["role"] not in KEPT_ROLES + ("weights",))
    parents = ("Library/Logs/neuroscifi", "Library/Caches/neuroscifi", ".local/share/neuroscifi/venvs",
               ".local/share/neuroscifi/runtimes", ".local/state/neuroscifi/run")
    for path in removed:
        assert path.startswith(listed) or path in parents or path.startswith(".local/share/neuroscifi/models") or \
            path in (".local/bin/nsf", ".local/bin/uv", ".local/bin/uvx") or path.startswith(
                (".local/share/neuroscifi/app", ".cache/neuroscifi", ".local/state/neuroscifi/install",
                 ".local/state/neuroscifi/weights", ".local/share/uv/python/cpython", ".config/uv")), path
    code, text = box.run("--yes")
    assert code == 0 and "nothing" in text.lower()
    assert len(bootouts(box)) == len(agent_labels())


def test_without_launchctl_the_plists_are_still_removed(box):
    box.install()
    mac_memory_install(box)
    (box.fakes / "launchctl").unlink()
    assert box.run("--yes")[0] == 0
    assert not (box.home / "Library/LaunchAgents/neuroscifi.memory.plist").exists()


def test_the_search_engines_machine_is_deleted_by_its_own_colima_and_nothing_of_the_persons_is_touched(box):
    """MS-19: `colima delete --force --data` of NeuroSciFi's own profile, with NeuroSciFi's own colima and its own
    folders only, before the machine's folder goes; a Colima, Lima or Docker of the person's own stays."""
    box.install()
    mac_memory_install(box)
    vm = box.home / ".local/share/neuroscifi/vm"
    (vm / "nsf-search").mkdir(parents=True)
    (vm / "nsf-search" / "colima.yaml").write_text("cpu: 2\n")
    (vm / "_lima" / "colima-nsf-search").mkdir(parents=True)
    (vm / "_lima" / "colima-nsf-search" / "diffdisk").write_text("disk")
    log = box.base / "colima.log"
    colima = box.home / ".local/share/neuroscifi/runtimes/search/bin/colima"
    colima.parent.mkdir(parents=True)
    colima.write_text(f'#!/bin/sh\necho "$* {{$COLIMA_HOME}} {{$LIMA_HOME}} {{$DOCKER_CONFIG}}" >> "{log}"\n')
    colima.chmod(0o755)
    theirs = [box.home / p for p in (".colima/default/colima.yaml", ".lima/default/lima.yaml", ".docker/config.json",
                                     "Library/Caches/lima/download/data")]
    for path in theirs:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("theirs")
    code, text = box.run("--yes")
    assert code == 0, text
    assert log.read_text().splitlines() == [f"delete --profile nsf-search --force --data {{{vm}}} "
                                            f"{{{vm}/_lima}} {{{vm}/_docker}}"]
    assert not vm.exists() and not (box.home / ".local/share/neuroscifi/runtimes").exists()
    assert all(path.read_text() == "theirs" for path in theirs)


def test_without_its_colima_the_machines_folder_still_goes(tmp_path):
    vm = tmp_path / "vm"
    (vm / "nsf-search").mkdir(parents=True)
    (vm / "nsf-search" / "colima.yaml").write_text("cpu: 2\n")
    assert "is not there" in uninstall_cli.delete_vm(vm)
    assert uninstall_cli.delete_vm(tmp_path / "none") is None
    (vm / "nsf-search" / "colima.yaml").unlink()
    assert uninstall_cli.delete_vm(vm) is None                  # no profile: nothing to ask colima


def test_a_linux_machine_has_none_of_it_to_list(box):
    box.install()
    code, text = box.run("--dry-run")
    assert code == 0 and "launchd" not in text and "memory server" not in text


KEPT_FILE_LAYOUTS = [".local/share/neuroscifi/venvs/memory/mine.sqlite", "Library/Caches/neuroscifi/memory/mine.sqlite",
                     ".local/share/neuroscifi/venvs/tts/mine.sqlite", "Library/Caches/neuroscifi/tts/mine.sqlite",
                     "Library/Logs/neuroscifi/tts.log.sqlite",
                     "Library/Caches/neuroscifi/m/mine.sqlite", "Library/Logs/neuroscifi/memory.log.sqlite",
                     ".cache/neuroscifi/mine.sqlite"]


@pytest.mark.parametrize("level", [(), ("--everything",)])
@pytest.mark.parametrize("where", KEPT_FILE_LAYOUTS)
def test_an_individual_inside_a_removed_folder_is_never_deleted(box, where, level):
    box.install()
    mac_memory_install(box)
    db = box.home / where
    db.parent.mkdir(parents=True, exist_ok=True)
    db.write_text("memory")
    (db.parent / (db.stem + ".pocket.sqlite")).write_text("pairings")
    record = box.config / "neuroscifi" / "setup.json"
    record.write_text(json.dumps({"version": 2, "db": str(db), "profile": "full", "services": []}))
    record.chmod(0o600)
    code, text = box.run("--yes", *level)
    assert code == 0, text
    if level and where.startswith(".local/share/neuroscifi"):
        assert not db.exists()          # inside the data folder, which --everything removes by design
        return
    assert db.read_text() == "memory" and (db.parent / (db.stem + ".pocket.sqlite")).exists(), where


def test_an_item_that_is_itself_the_individual_is_reported_kept_not_removed(box):
    box.install()
    db = box.home / "Library" / "Logs" / "neuroscifi" / "memory.log"      # an install path that is the individual
    db.parent.mkdir(parents=True)
    db.write_text("memory")
    record = box.config / "neuroscifi" / "setup.json"
    record.write_text(json.dumps({"version": 2, "db": str(db), "profile": "full", "services": []}))
    record.chmod(0o600)
    code, report = box.report("--yes")
    assert code == 0 and db.read_text() == "memory"
    mine = [i for i in report["items"] if i["target"] == str(db)]
    assert mine and all(i["status"] == "kept" for i in mine), mine


def test_an_old_individual_in_the_home_data_folder_survives_a_data_home_elsewhere(box):
    box.install()
    mac_memory_install(box)
    old = box.home / ".local/share/neuroscifi/old-individual.sqlite"
    old.write_text("old memory")
    elsewhere = box.base / "xdgdata"
    elsewhere.mkdir()
    box.monkeypatch.setenv("XDG_DATA_HOME", str(elsewhere))
    assert box.run("--yes")[0] == 0 and old.exists()


def test_a_folder_that_is_a_link_is_not_reported_removed(box):
    box.install()
    mac_memory_install(box)
    real = box.base / "elsewhere"
    real.mkdir()
    venvs = box.home / ".local/share/neuroscifi/venvs"
    shutil.rmtree(venvs)
    venvs.symlink_to(real)
    code, text = box.run("--yes")
    assert code == 0 and real.is_dir() and venvs.is_symlink()
    assert "memory" not in [p.name for p in real.iterdir()]


def test_an_install_path_with_a_pattern_is_refused_by_the_reader():
    from neuroscifi.machine import providers
    for bad in ("~/Library/Logs/x*", "~/a?b", "~/a[1]", "~/{a,b}"):
        with pytest.raises(ValueError):
            providers._installs([{"role": "log", "what": "x", "path": bad}], "t")


def _relink(path, to):
    shutil.move(str(path), str(to))
    path.symlink_to(to)


def _set_db(box, db):
    record = box.config / "neuroscifi" / "setup.json"
    data = json.loads(record.read_text())
    data["db"] = str(db)
    record.write_text(json.dumps(data))
    record.chmod(0o600)


@pytest.mark.parametrize("above, db_at, outside", [
    ("Library/Caches", "Library/Caches/neuroscifi/memory/mine.sqlite", "extcaches/neuroscifi/memory/mine.sqlite"),
    (".local", ".local/share/neuroscifi/venvs/memory/mine.sqlite", "extlocal/share/neuroscifi/venvs/memory/mine.sqlite")])
def test_an_individual_is_kept_when_a_folder_above_the_removed_one_is_a_link(box, above, db_at, outside):
    box.install()
    mac_memory_install(box)
    _relink(box.home / above, box.base / outside.split("/")[0])
    db = box.home / db_at
    db.write_text("memory")
    _set_db(box, db)
    code, text = box.run("--yes")
    assert code == 0, text
    assert (box.base / outside).read_text() == "memory"


def test_a_linked_dot_local_with_the_usual_layout_removes_at_both_levels(box):
    box.install()
    mac_memory_install(box)
    _relink(box.home / ".local", box.base / "extlocal")
    assert box.run("--yes")[0] == 0
    assert (box.base / "extlocal/share/neuroscifi/individual.sqlite").exists()
    assert not (box.base / "extlocal/share/neuroscifi/venvs/memory").exists()
    assert box.run("--everything", "--yes")[0] == 0
    assert not (box.base / "extlocal/share/neuroscifi").exists()


# ---- what the Mac speech synthesis server installs (MS-22): both levels, nothing the user keeps is deleted ---------

TTS_GONE = ("Library/LaunchAgents/neuroscifi.tts.plist", "Library/Logs/neuroscifi/tts.log",
            "Library/Logs/neuroscifi/tts.log.1", "Library/Caches/neuroscifi/tts", ".local/share/neuroscifi/venvs/tts",
            ".local/state/neuroscifi/run/neuroscifi.tts.pid")
TTS_USERS = (".config/neuroscifi/voice/tts.mac.json", ".config/neuroscifi/voice/api_key")


def test_speech_synthesis_default_level_removes_the_app_and_keeps_its_settings_and_key(box):
    box.install()
    mac_memory_install(box)
    for other in ("Library/Caches/neuroscifi/tts-mine/f", ".local/share/neuroscifi/venvs/tts-mine/f"):
        (box.home / other).parent.mkdir(parents=True, exist_ok=True)
        (box.home / other).write_text("mine")
    code, text = box.run("--yes")
    assert code == 0, text
    left = box.files()
    for gone in TTS_GONE:
        assert gone not in left and not any(f.startswith(gone + "/") for f in left), gone
    for kept in TTS_USERS + ("Library/Caches/neuroscifi/tts-mine/f", ".local/share/neuroscifi/venvs/tts-mine/f"):
        assert kept in left, kept
    assert f"launchctl bootout gui/{os.getuid()}/neuroscifi.tts" in bootouts(box)
    assert "the speech server's Python environment: ~/.local/share/neuroscifi/venvs/tts" in text


def test_speech_synthesis_everything_level_removes_its_settings_and_the_shared_key_too(box):
    box.install()
    mac_memory_install(box)
    code, text = box.run("--everything", "--yes")
    assert code == 0, text
    left = box.files()
    for gone in TTS_GONE + TTS_USERS:
        assert gone not in left, gone
    assert "Library/LaunchAgents/com.example.plist" in left


def test_speech_synthesis_install_paths_are_the_providers_and_only_those(box):
    from neuroscifi.machine import providers
    mine = [p for p in providers.read(PROVIDERS)["voice"] if p.id == "kokoro-tts-cpu-mps"]
    assert len(mine) == 1
    paths = {i["role"]: i["path"] for i in mine[0].installs}
    assert paths["agent"] == "~/Library/LaunchAgents/neuroscifi.tts.plist"
    assert paths["venv"].endswith("/venvs/tts") and paths["cache"].endswith("/neuroscifi/tts")
    assert all(p.startswith("~/") and not any(c in p for c in "*?[]{}") for p in paths.values())


# ---- v1 R-e (3): uninstall with the default level, then install again ----------------------------------------------

def test_after_the_default_uninstall_a_reinstall_finds_the_memory_and_settings_as_they_were(box, monkeypatch):
    """The reinstall's own part on this machine is `nsf setup` (the installer runs it; tests/test_install_script.py
    covers the installer's side, which names the kept individual): it finds the kept individual through the kept
    setup record and changes nothing the owner had, here web access the owner turned off and a fact the owner told."""
    import socket
    from neuroscifi.instance import store
    from neuroscifi.pocket import tls
    from neuroscifi.webcortex import knowledge, state
    box.install()
    db_path = box.data / "neuroscifi" / "individual.sqlite"
    db_path.unlink()
    db = store.create(db_path, 1_800_000_000.0)
    try:
        knowledge.assert_fact(db, "The spare key is under the blue pot.", 1_800_000_010.0)
        state.set_config(db, {"enabled": False}, 1_800_000_020.0, stated=("enabled",))
        instance_id = store.birth(db)["instance_id"]
    finally:
        db.close()
    held = db_path.read_bytes()
    record = (box.config / "neuroscifi" / "setup.json").read_bytes()
    key = (box.config / "neuroscifi" / "pocket" / "server.key").read_bytes()
    code, text = box.run("--yes")
    assert code == 0, text
    assert db_path.read_bytes() == held and (box.config / "neuroscifi" / "setup.json").read_bytes() == record
    assert (box.config / "neuroscifi" / "pocket" / "server.key").read_bytes() == key
    assert not (box.data / "neuroscifi" / "app").exists()

    monkeypatch.setattr(tls, "DEFAULT_CA_DIR", box.config / "neuroscifi" / "ca")
    monkeypatch.setattr(tls, "lan_addresses", lambda: ["192.0.2.10"])
    monkeypatch.setattr(socket, "gethostname", lambda: "spark")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        closed = f"http://127.0.0.1:{s.getsockname()[1]}/v1"
    box.capsys.readouterr()
    code = cli.main(["setup", "--core", "--model-url", closed, "--json"])          # no --db: the kept record's
    report = json.loads(box.capsys.readouterr().out)
    assert code == 0, report
    steps = {s["step"]: s for s in report["steps"]}
    assert report["db"] == str(db_path) and steps["individual"]["status"] == "already done"
    db = store.open_existing(db_path)
    try:
        assert store.birth(db)["instance_id"] == instance_id                       # the same individual
        assert [s for (s,) in db.execute("SELECT statement FROM web_knowledge")] == [
            "The spare key is under the blue pot."]
        assert state.get_config(db).enabled is False                               # the owner's off stays off
    finally:
        db.close()
