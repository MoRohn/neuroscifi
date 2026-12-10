"""deploy/vision/run.sh, the optional on-demand vision model (NERVOUS lane N4v): the hardening of deploy/vllm/run.sh
(loopback only, image pinned by digest, read-only root and weights, no capabilities, the invoking user, offline), the
restart policy "no", its own API key file kept 0600 and never on a command line. A fake `docker` and `curl` on PATH
and a temporary HOME: nothing here starts a container or reaches the network."""
import os
from pathlib import Path
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = str(ROOT / "deploy" / "vision" / "run.sh")


def _run(tmp_path, *args, override=None, publishes=True):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    (bin_dir / "docker").write_text(
        "#!/usr/bin/env bash\n"
        f'echo "$*" >> "{tmp_path}/docker.args"\n'
        'case "$*" in\n'
        '  *State.Running*) echo true ;;\n'
        f'  port*) {"echo 127.0.0.1:8826" if publishes else "exit 0"} ;;\n'
        '  "image inspect"*) exit 0 ;;\n'
        '  run*) echo cid ;;\n'
        '  *) echo "/neuroscifi-vision running health=healthy started=T" ;;\n'
        "esac\n")
    (bin_dir / "curl").write_text(
        "#!/usr/bin/env bash\n"
        f'echo "$*" >> "{tmp_path}/curl.args"\n'
        f'case "$*" in *"-K -"*) cat >> "{tmp_path}/curl.stdin" ;; esac\n'
        'echo \'{"data": []}\'\n')
    for tool in ("docker", "curl"):
        (bin_dir / tool).chmod(0o755)
    models = tmp_path / ".local" / "share" / "neuroscifi" / "models" / "holo-3.1-9b"
    models.mkdir(parents=True, exist_ok=True)
    (models / "config.json").write_text("{}")
    inference = tmp_path / ".config" / "neuroscifi" / "inference"
    inference.mkdir(parents=True, exist_ok=True)
    if override:
        (inference / "vision.env").write_text(override)
    return subprocess.run(["bash", SCRIPT, *args], capture_output=True, text=True, timeout=60,
                          env={"PATH": f"{bin_dir}:{os.environ['PATH']}", "HOME": str(tmp_path)})


def test_print_shows_the_hardening_of_the_answer_model_and_restart_no(tmp_path):
    done = _run(tmp_path, "print")
    assert done.returncode == 0, done.stderr
    line = done.stdout
    assert line.startswith("docker run -d --restart no ")
    for part in ("--pull=never", "--name neuroscifi-vision", "-p 127.0.0.1:8826:8000", "--read-only",
                 "--cap-drop ALL", "--security-opt no-new-privileges", f"--user {os.getuid()}:{os.getgid()}",
                 "/models/holo-3.1-9b:ro", "HF_HUB_OFFLINE=1", "TRANSFORMERS_OFFLINE=1", "VLLM_NO_USAGE_STATS=1",
                 "--kv-cache-memory-bytes 1610612736", "--mm-processor-cache-gb 0", "--served-model-name holo-3.1-9b",
                 "vllm/vllm-openai@sha256:48c0a41e8268faf50317ab83dc12c54fe6549b1131b38d06abe5ed15e3009700",
                 "--env-file \\<NSF_INFERENCE_DIR\\>/vision.secret.env"):
        assert part in line, part
    assert "unless-stopped" not in line and "always" not in line
    assert not (tmp_path / "docker.args").exists()                 # print changes nothing and asks docker nothing


def test_start_runs_detached_with_restart_no_and_a_0600_key_of_its_own(tmp_path):
    done = _run(tmp_path, "start")
    assert done.returncode == 0, done.stderr
    runs = [row for row in (tmp_path / "docker.args").read_text().splitlines() if row.startswith("run ")]
    assert len(runs) == 1 and runs[0].startswith("run -d --restart no --pull=never --name neuroscifi-vision")
    folder = tmp_path / ".config" / "neuroscifi" / "inference"
    key, secret = folder / "vision_api_key", folder / "vision.secret.env"
    assert stat.S_IMODE(key.stat().st_mode) == 0o600 and stat.S_IMODE(secret.stat().st_mode) == 0o600
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    value = key.read_text().strip()
    assert value.startswith("nsf-") and secret.read_text() == f"VLLM_API_KEY={value}\n"
    assert value not in (tmp_path / "docker.args").read_text() + done.stdout + done.stderr
    assert not (folder / "api_key").exists()                       # the answer model's key is not touched


def test_status_sends_its_key_on_standard_input_and_only_to_the_container_that_publishes_the_port(tmp_path):
    folder = tmp_path / ".config" / "neuroscifi" / "inference"
    folder.mkdir(parents=True)
    (folder / "vision_api_key").write_text("nsf-vision-status-key\n")
    done = _run(tmp_path, "status")
    assert done.returncode == 0, done.stderr
    args = (tmp_path / "curl.args").read_text()
    assert "http://127.0.0.1:8826/v1/models" in args and "-K -" in args and "nsf-vision-status-key" not in args
    assert (tmp_path / "curl.stdin").read_text() == 'header = "Authorization: Bearer nsf-vision-status-key"\n'
    other = tmp_path / "other"
    other.mkdir()
    (other / ".config" / "neuroscifi" / "inference").mkdir(parents=True)
    (other / ".config" / "neuroscifi" / "inference" / "vision_api_key").write_text("nsf-k\n")
    done = _run(other, "status", publishes=False)
    assert done.returncode == 0 and "the key was not sent" in done.stdout and not (other / "curl.args").exists()


def test_it_refuses_an_address_off_loopback_an_unpinned_image_or_an_unbounded_kv_cache(tmp_path):
    for n, (override, why) in enumerate((("NSF_VISION_BIND=0.0.0.0\n", "NSF_VISION_BIND must be loopback"),
                                         ("NSF_VISION_IMAGE=vllm/vllm-openai:latest\n", "pinned by digest"),
                                         ("NSF_VISION_KV_CACHE_BYTES=\n", "NSF_VISION_KV_CACHE_BYTES must be"))):
        home = tmp_path / str(n)
        home.mkdir()
        done = _run(home, "start", override=override)
        assert done.returncode == 1 and why in done.stderr
        assert "run " not in ((home / "docker.args").read_text() if (home / "docker.args").exists() else "")


def test_the_env_file_is_loopback_with_its_own_port_and_no_restart_setting():
    text = (ROOT / "deploy" / "vision" / "vision.env").read_text()
    assert "NSF_VISION_BIND=127.0.0.1\n" in text and "NSF_VISION_PORT=8826\n" in text
    assert "NSF_VISION_RESTART" not in text and "NSF_VISION_RESTART" not in Path(SCRIPT).read_text()
    vllm = (ROOT / "deploy" / "vllm" / "vllm.env").read_text()
    image = next(row for row in text.splitlines() if row.startswith("NSF_VISION_IMAGE="))
    assert image.replace("NSF_VISION_IMAGE=", "NSF_VLLM_IMAGE=") in vllm          # the same image: nothing new
