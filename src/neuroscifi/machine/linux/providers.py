"""The providers of Linux (the DGX Spark's): today's container records, unchanged. Each stack service runs as the
containers resources/idle.py describes, through Docker, with the NVIDIA GPU handed over by CDI where the record asks
for it (stack.services.STACK[...].gpu); no prerequisite, licence or limitation line is added to the plan screen.
gpu() is stack/services.py's Host.gpu, moved verbatim (MS-18a)."""
from __future__ import annotations

import os
from pathlib import Path
import re

from .. import providers as common

RUNTIME = {"search": "the pinned SearXNG image in Docker",
           "model": "vLLM in its pinned CUDA image (Docker, NVIDIA GPU)",
           "memory": "NeuroSciFi's memory server in the pinned vLLM image (Docker, NVIDIA GPU)",
           "voice": "the voice images built here on the pinned vLLM image (Docker, NVIDIA GPU)",
           "vision": "vLLM in its pinned CUDA image (Docker, NVIDIA GPU)"}


class Containers:
    priority_by_probe = False

    def for_service(self, name, host=None) -> tuple:
        if name not in RUNTIME:
            return ()
        return (common.Provider(service=name, id="containers", runtime=RUNTIME[name], licence="as each image says",
                                built=True, containers=True),)

    def availability(self, name, *, label) -> common.Availability:
        return common.availability(self.for_service(name), label=label, machine="your machine")

    def fix(self, code, *, which) -> str | None:
        """The command that mends a preflight code on Linux (moved from stack/services.py's _verdict), or None."""
        if code == "docker_denied":
            return "sudo usermod -aG docker $USER   (then log out and in again)"
        if code == "docker_down":
            return "sudo systemctl start docker"
        if code == "no_gpu" and which("nvidia-ctk"):
            return "sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml"
        return None

    def gpu(self, info) -> dict:
        """{"ok", "detail", "how"}: whether Docker can give a container the NVIDIA GPU as the deploy scripts ask for
        it (CDI: --device nvidia.com/gpu=all). Docker 28.2 and later list the CDI devices it knows
        (`docker info` DiscoveredDevices); an older one is asked through its CDI spec folders."""
        devices = info.get("DiscoveredDevices")
        if isinstance(devices, list):
            ids = {str(d.get("ID")) for d in devices if isinstance(d, dict) and d.get("Source") == "cdi"}
            ok = "nvidia.com/gpu=all" in ids
            return {"ok": ok, "how": "docker info: DiscoveredDevices",
                    "detail": "Docker can give the NVIDIA GPU to a container" if ok else
                    "Docker has no NVIDIA GPU device to give a container (CDI nvidia.com/gpu=all)"}
        folders = info.get("CDISpecDirs") or ["/etc/cdi", "/var/run/cdi"]
        for folder in folders:
            try:
                names = sorted(os.listdir(folder))
            except OSError:
                continue
            for name in names:
                if not name.endswith((".yaml", ".yml", ".json")):
                    continue
                try:
                    text = (Path(folder) / name).read_text(encoding="utf-8", errors="replace")[:4 << 20]
                except OSError:
                    continue
                if re.search(r'"?kind"?\s*:\s*"?nvidia\.com/gpu"?', text) and \
                        re.search(r'"?name"?\s*:\s*"?all"?\s*[,\n}]', text):
                    return {"ok": True, "how": f"CDI spec {Path(folder) / name}",
                            "detail": "Docker can give the NVIDIA GPU to a container"}
        return {"ok": False, "how": "CDI spec folders " + ", ".join(map(str, folders)),
                "detail": "Docker has no NVIDIA GPU device to give a container (CDI nvidia.com/gpu=all)"}
