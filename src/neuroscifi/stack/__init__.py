"""The stack: the four services a full install runs beside NeuroSciFi (search, model, memory, voice).

services.py tells whether each can run here, what it is now and brings it up (`nsf services`, `nsf setup`,
`nsf start`); weights.py holds the pinned catalog of model weights and their downloader.
"""
from .services import (NAMES, STACK, STATES, Host, ensure, fetch, images, lacking, preflight, provider, restart, start,
                       status, stop, unverified, verify, wait)
from .weights import WeightsError, catalog, download

__all__ = ["NAMES", "STACK", "STATES", "Host", "ensure", "fetch", "images", "lacking", "preflight", "provider", "restart",
           "start", "status", "stop", "unverified", "verify", "wait", "WeightsError", "catalog", "download"]
