"""A throwaway individual that answers with the local model, for the conversation evaluation. Never the owner's file."""
from __future__ import annotations

from pathlib import Path
import tempfile
import time

from neuroscifi.inference import config as iconfig
from neuroscifi.instance import store


def individual(url="http://127.0.0.1:8811/v1", folder=None):
    """(db, path) of a new empty individual in a temporary folder, its answer model the running local service."""
    path = Path(folder or tempfile.mkdtemp(prefix="nsf-dialogue-")) / "i.sqlite"
    db = store.create(path, time.time())
    key = Path.home() / ".config/neuroscifi/inference/api_key"
    iconfig.set_config(db, {"base_url": url} | ({"key_file": str(key)} if key.exists() else {}), time.time())
    return db, path
