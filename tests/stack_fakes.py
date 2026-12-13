"""A fake of docker, systemctl and the deploy scripts for the tests of neuroscifi.stack: it keeps containers and
images in memory, answers what the stack asks and records every command."""
import json
import subprocess

GIB = 1024 ** 3
CDI = [{"Source": "cdi", "ID": "nvidia.com/gpu=0"}, {"Source": "cdi", "ID": "nvidia.com/gpu=all"}]
VOICE = {"asr": "neuroscifi-voice-asr", "tts": "neuroscifi-voice-tts"}
HEALTHY = {"status": "running", "health": "healthy"}
SEARCH = "neuroscifi-searxng"
SEARCH_PUBLISHED = ["127.0.0.1:8888"]     # what `nsf web searxng start` publishes (a box's "published" says otherwise)


def done(code=0, out="", err=""):
    return subprocess.CompletedProcess([], code, out, err)


class FakeDocker:
    def __init__(self, containers=None, images=(), info=None, after_start="healthy", fail=(), health_lag=0):
        self.boxes = {name: dict(state) for name, state in (containers or {}).items()}
        self.images = set(images)
        self.info = {"ServerVersion": "29.9.1", "DiscoveredDevices": CDI, "DockerRootDir": "/var/lib/docker"} \
            if info is None else info
        self.after_start = after_start
        self.fail = set(fail)             # words: a command containing one fails
        self.calls = []
        self.enabled, self.active = set(), set()
        self.unit_pending = set()              # started by a unit: the container appears one look later (Type=simple)
        # docker's own health check runs every 30 s: a container the deploy's wait command found answering still
        # reads "starting" for this many more looks
        self.health_lag = health_lag
        self.key_dir = None               # deploy/vision/run.sh key: the folder of its key file (a test sets it)
        self.hv_support = None            # a Mac's `sysctl -n kern.hv_support` (MS-19), unanswered unless a test sets it

    def __call__(self, argv, timeout):
        argv = [str(a) for a in argv]
        self.calls.append(argv)
        if any(word in argv for word in self.fail):
            return done(1, "", "it failed")
        if argv == ["sysctl", "-n", "kern.hv_support"] and self.hv_support is not None:
            return done(0, f"{self.hv_support}\n")
        if argv[:2] == ["docker", "info"]:
            if isinstance(self.info, str):
                return done(1, "", self.info)
            return done(0, json.dumps(self.info))
        if argv[:2] == ["docker", "inspect"]:
            names = [a for a in argv[2:] if not a.startswith("--") and a != "container"]
            for box in (self.boxes[n] for n in names if n in self.boxes and self.boxes[n].get("lag") is not None):
                box["lag"] -= 1
                if box["lag"] < 0:
                    box.update(health="healthy", lag=None)
            found = [{"Name": "/" + n, "RestartCount": 0, "Config": {"Labels": {"neuroscifi.component": "searxng"}},
                      "State": {"Status": self.boxes[n]["status"], "Running": self.boxes[n]["status"] == "running",
                                **({"Health": {"Status": self.boxes[n]["health"]}}
                                   if self.boxes[n].get("health") else {})},
                      "NetworkSettings": {"Ports": {"8080/tcp": [
                          {"HostIp": where.rsplit(":", 1)[0], "HostPort": where.rsplit(":", 1)[1]}
                          for where in self.boxes[n].get("published", SEARCH_PUBLISHED if n == SEARCH else [])]}}}
                     for n in names if n in self.boxes]
            for name in [n for n in names if n in self.unit_pending]:     # one poll later the unit has made it
                self.unit_pending.discard(name)
                self.boxes[name] = {"status": "running", "health": None if name.endswith("-ports") else
                                    self.after_start}
            return done(0 if len(found) == len(names) else 1, json.dumps(found))
        if argv[:3] == ["docker", "image", "inspect"]:
            return done(0 if argv[-1] in self.images else 1, "sha256:x" if argv[-1] in self.images else "")
        if argv[:2] == ["docker", "pull"]:
            assert argv[2] == "--" and len(argv) == 4, argv       # `docker pull -- REF`: a ref is never an option
            self.images.add(argv[3])
            return done(0)
        if argv[:2] in (["docker", "stop"], ["docker", "rm"]):
            self.boxes.pop(argv[-1], None)
            return done(0)
        if argv[0] == "systemctl":
            if "is-enabled" in argv:
                return done(0 if argv[-1] in self.enabled else 1)
            if "is-active" in argv:
                return done(0 if argv[-1] in self.active else 3)
            box = argv[-1].removesuffix(".service")       # the units are named after their containers
            if "start" in argv:              # returns before the unit's wrapper has created the container
                self.unit_pending.update([box, "neuroscifi-memory-ports"] if box == "neuroscifi-memory" else [box])
                self.active.add(argv[-1])
            elif "stop" in argv:
                self.boxes.pop(box, None)
                self.active.discard(argv[-1])
            return done(0)
        if argv[0] == "bash" and argv[1].endswith("run.sh"):
            return self._script(argv[1].split("/")[-2], argv[2:])
        if "searxng" in argv and "web" in argv:
            if argv[argv.index("searxng") + 1] == "start":
                self.boxes["neuroscifi-searxng"] = {"status": "running", "health": self.after_start}
            else:
                self.boxes.pop("neuroscifi-searxng", None)
            return done(0, "{}")
        return done(127, "", f"the fake does not know {argv}")

    def _boxes(self, deploy, which):
        if deploy == "vllm":
            return ["neuroscifi-vllm"]
        if deploy == "vision":
            return ["neuroscifi-vision"]
        if deploy == "memory":
            return ["neuroscifi-memory", "neuroscifi-memory-ports"]
        return list(VOICE.values()) if which in (None, "all") else [VOICE[which]]

    def _script(self, deploy, args):
        action, which = args[0], (args[1] if len(args) > 1 else None)
        if action == "start":
            for box in self._boxes(deploy, which):
                if deploy == "memory" and self.boxes.get(box, {}).get("status") == "running":
                    continue              # run.sh start of the single memory server keeps a running one
                self.boxes[box] = {"status": "running",
                                   "health": None if box.endswith("-ports") else self.after_start}
        elif action == "stop":
            for box in self._boxes(deploy, which):
                self.boxes.pop(box, None)
        elif action == "wait":               # waits out a unit's container that is not there yet (its grace)
            for box in self._boxes(deploy, which):
                if box in self.unit_pending:
                    self.unit_pending.discard(box)
                    self.boxes[box] = {"status": "running", "health": None if box.endswith("-ports") else "healthy"}
                if box in self.boxes and self.boxes[box].get("health") == "starting":
                    if self.health_lag:
                        self.boxes[box].setdefault("lag", self.health_lag)
                    else:
                        self.boxes[box]["health"] = "healthy"
        elif action == "build":
            self.images.update({"neuroscifi-voice-asr:0.7.0", "neuroscifi-voice-tts:0.7.0"})
        elif action == "key":                # as run.sh: made 0600 when missing; the path is printed, never the key
            if self.key_dir is None:
                return done(1, "", "run.sh: the fake has no key folder")
            path = self.key_dir / "vision_api_key"
            if not path.exists():
                self.key_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
                path.write_text("nsf-fake-vision-key\n")
                path.chmod(0o600)
            return done(0, f"{path}\n")
        return done(0, "ok")

    def commands(self, *words):
        """The recorded commands with an argument equal to, or a path ending in, each of `words`."""
        return [c for c in self.calls if all(any(a == w or a.endswith("/" + w) for a in c) for w in words)]

    def changed_anything(self) -> bool:
        """Whether any command could have changed a container or an image."""
        verbs = {"start", "stop", "restart", "rm", "run", "pull", "build"}
        return any(verbs & set(c) for c in self.calls if c[:2] != ["systemctl", "is-enabled"]
                   and c[:2] != ["systemctl", "is-active"])


def everything_running():
    return {name: dict(HEALTHY) for name in ("neuroscifi-searxng", "neuroscifi-vllm", "neuroscifi-memory",
                                             "neuroscifi-voice-asr", "neuroscifi-voice-tts")} | \
        {"neuroscifi-memory-ports": {"status": "running", "health": None}}
