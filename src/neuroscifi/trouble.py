"""What went wrong, in plain words: the one table every surface says it from (Day 1 package 7, UAT-11).

A cause is a key of WORDS; `said(cause, **values)` fills in the values. The agent speaks for itself (first person), as
the no-model sentence does (dialogue/turn.py NO_MODEL, which `said("no_model")` returns). The words name what is wrong,
what still works and the one thing to do; never a traceback, an HTTP code, a "research worker" for an action, or
`nsf init` for a damaged file (that would make a new, empty individual beside the checkpoints). Standard library only.
"""
from __future__ import annotations

from pathlib import Path

SILENT_SECONDS = 15.0            # a model call with no word for this long is "model_silent" on every surface

WORDS = {
    "model_silent": "My model isn't answering right now, so I can't reply yet. Nothing was sent anywhere. If this goes "
                    "on, run nsf check in a terminal on your machine.",
    "model_failed": "My model gave me no usable answer just now. Nothing was sent anywhere; please say it again.",
    "search_down": "The search engine on your machine isn't answering, so I couldn't look anything up. To see what is "
                   "wrong, run nsf check in a terminal on your machine.",
    "search_partly": "The search engine on your machine didn't answer some searches, so this answer may have missed "
                     "sources. To see what is wrong, run nsf check in a terminal on your machine.",
    "no_network": "Your machine isn't connected to the internet right now, so I couldn't look anything up.",
    "disk_full": "The disk of your machine is full, so I can't keep anything new. Nothing was lost: free some space, "
                 "then start me again.",
    "read_only": "I can't write to my data folder ({folder}): it is read-only or belongs to someone else. Nothing was "
                 "lost: make it writable for you, then start me again.",
    "damaged": "The file that holds what I know is damaged ({file}). I haven't changed it. {restore}",
    "missing": "The file that holds what I know isn't there ({file}). {restore}",
    "restore_from": "Your newest checkpoint is from {when}. To bring it back, move the damaged file aside and run, in a "
                    "terminal on your machine: nsf archive unpack {archive} {file}",
    "restore_missing": "Your newest checkpoint is from {when}. To bring it back, run, in a terminal on your machine: "
                       "nsf archive unpack {archive} {file}",
    "restore_none": "I found no checkpoint of it in {folder}. If you keep a copy of it, put it back at that place.",
    "second_start": "NeuroSciFi is already running on your machine. Its console link is in {file}.",
    "busy": "Your machine is busy with another request. Please try again in a moment.",
    "stopped_part": "Part of me stopped ({what}). I started it again.",
    "stopped_again": "Part of me keeps stopping ({what}), so I stopped everything. Start me again with nsf start; if "
                     "it happens again, run nsf check.",
    "interrupted": "I was stopped while {doing}; {next}.",
    "interrupted_work": "working on {what}",
    "interrupted_talk": "answering {what}",
    "interrupted_next": "I'm picking that up again now",
    "interrupted_next_talk": "please say it again if you still want an answer",
    "action_failed": "The action didn't finish.",
}


def said(cause: str, **values) -> str:
    """The sentence of `cause` with its values filled in. KeyError for a cause the table does not have."""
    if cause == "no_model":
        from .dialogue.turn import NO_MODEL
        return NO_MODEL
    return WORDS[cause].format(**values)


def quoted(text: str, limit: int = 60) -> str:
    """A person's own words, short and quoted, for a line about them."""
    text = " ".join(str(text or "").split())
    return "“" + (text if len(text) <= limit else text[:limit - 1].rstrip() + "…") + "”"


def newest_archive(folder) -> Path | None:
    """The newest checkpoint archive in an individual's checkpoint folder (instance/checkpoints.default_dir)."""
    try:
        found = [p for p in Path(folder).glob("checkpoint-*.nsfa") if p.is_file()]
    except OSError:
        return None
    return max(found, key=lambda p: p.stat().st_mtime, default=None)


def restore_words(db_path, *, missing: bool) -> str:
    """The restore sentence for a damaged or missing individual: its newest checkpoint and the command, or that there
    is none. Never `nsf init`."""
    import time

    from .instance.checkpoints import default_dir
    folder = default_dir(db_path)
    archive = newest_archive(folder)
    if archive is None:
        return said("restore_none", folder=folder)
    when = time.strftime("%Y-%m-%d %H:%M", time.localtime(archive.stat().st_mtime))
    return said("restore_missing" if missing else "restore_from", when=when, archive=archive, file=db_path)


__all__ = ["SILENT_SECONDS", "WORDS", "newest_archive", "quoted", "restore_words", "said"]
