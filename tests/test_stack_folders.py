"""neuroscifi.stack: the weights folders as the deploy scripts resolve them (their env files and the owner's override
files), the download into such a folder, and a bring-up that does not wait (what `nsf start` uses)."""
from neuroscifi.stack import services, weights
from stack_fakes import GIB, FakeDocker, everything_running

PLENTY = {"total_bytes": 128 * GIB, "available_bytes": 100 * GIB}


def install(base, folder):
    for item in weights.catalog()[folder]["files"]:
        path = base / item["path"]
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "wb") as fh:
            fh.truncate(item["size"])


def host_of(tmp_path, fake=None):
    """A Host without a models root of its own: the folders come from the env files, under its home."""
    return services.Host(runner=fake or FakeDocker({}, set()), which=lambda n: f"/usr/bin/{n}",
                         memory=lambda: PLENTY, disk=lambda path: 900 * GIB, sleep=lambda s: None,
                         home=tmp_path / "home")


def test_the_default_folders_are_the_env_files_home_based_ones(tmp_path):
    host = host_of(tmp_path)
    root = tmp_path / "home" / ".local" / "share" / "neuroscifi" / "models"
    for folder in weights.catalog():
        if folder in services.FOLDER_SETTINGS:
            assert services.weights_dir(folder, host) == root / folder, folder


def test_an_owner_override_of_the_model_folder_is_where_the_weights_are_looked_for(tmp_path):
    folder = "qwen3-30b-a3b-instruct-2507-fp8"
    elsewhere = tmp_path / "big-disk" / "qwen"
    override = tmp_path / "home" / ".config" / "neuroscifi" / "inference" / "vllm.env"
    override.parent.mkdir(parents=True)
    override.write_text(f'# mine\nNSF_VLLM_MODEL_DIR="{elsewhere}"   # on the big disk\n')
    host = host_of(tmp_path)
    assert services.weights_dir(folder, host) == elsewhere
    assert services.status("model", host)["state"] == "not_installed"
    install(elsewhere, folder)
    assert "missing" not in services.status("model", host_of(tmp_path, FakeDocker({}, {
        services.images("model", host)[0]["ref"]})))
    override.write_text("NSF_VLLM_MODEL_DIR=${HOME}/models/qwen\n")
    assert services.weights_dir(folder, host) == tmp_path / "home" / "models" / "qwen"


def test_voice_and_memory_overrides_are_read_too(tmp_path, monkeypatch):
    voice = tmp_path / "home" / ".config" / "neuroscifi" / "voice" / "voice.env"
    voice.parent.mkdir(parents=True)
    voice.write_text("export NSF_VOICE_TTS_MODEL_DIR=$HOME/tts\n")
    memory = tmp_path / "memory-settings"
    memory.mkdir()
    (memory / "memory.env").write_text(f"NSF_MEMORY_EMBED_MODEL_DIR={tmp_path}/embed\n")
    monkeypatch.setenv("NSF_MEMORY_DIR", str(memory))
    host = host_of(tmp_path)
    assert services.weights_dir("kokoro-82m", host) == tmp_path / "home" / "tts"
    assert services.weights_dir("qwen3-embedding-0.6b", host) == tmp_path / "embed"
    assert services.weights_dir("qwen3-reranker-0.6b", host).parent.name == "models"     # not overridden


def test_a_download_goes_into_the_folder_the_settings_name(tmp_path, monkeypatch):
    import hashlib
    body = b"tiny weights\n" * 7
    cat = {"tiny": {"service": "model", "repo": "org/tiny", "revision": "b" * 40, "licence": "MIT",
                    "files": [{"path": "model.bin", "size": len(body), "sha256": hashlib.sha256(body).hexdigest()}]}}
    monkeypatch.setattr(weights, "catalog", lambda: cat)

    class Body:
        status, headers = 200, {"Content-Length": str(len(body))}

        def __init__(self):
            self.data = body

        def read(self, n):
            chunk, self.data = self.data[:n], self.data[n:]
            return chunk

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    out = weights.download("tiny", opener=lambda request, timeout: Body(), base=tmp_path / "named" / "here")
    assert out["fetched_bytes"] == len(body) and (tmp_path / "named" / "here" / "model.bin").read_bytes() == body
    assert weights.missing("tiny", base=tmp_path / "named" / "here") == []


def test_a_bring_up_that_does_not_wait_returns_once_started(tmp_path):
    models = tmp_path / "models"
    for folder in weights.folders("model"):
        install(models / folder, folder)
    images = {services.images("model", host_of(tmp_path))[0]["ref"]}
    fake = FakeDocker({}, images, after_start="starting")
    host = services.Host(runner=fake, which=lambda n: f"/usr/bin/{n}", memory=lambda: PLENTY,
                         disk=lambda path: 900 * GIB, sleep=lambda s: None, models=models, home=tmp_path / "home")
    out = services.ensure("model", host, wait_ready=False)
    assert (out["status"], out["state"], out["detail"]) == ("done", "starting", "the local model is starting")
    assert fake.commands("vllm/run.sh", "start") and not fake.commands("wait")
    fake.boxes = everything_running()
    assert services.ensure("model", host, wait_ready=False)["status"] == "already done"
