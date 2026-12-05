"""Probe: does torch's MPS backend or MLX see a Metal device, when they are installed? Recorded, never relied on: the
hosted runner's GPU is not documented, and MPS has been reported "available" on runners where it is not. Safe."""
import importlib.util

from _common import emit, scrub

NAME = "metal"


def _torch() -> dict:
    import torch

    mps = getattr(torch.backends, "mps", None)
    return {"version": torch.__version__,
            "mps_built": bool(mps and mps.is_built()), "mps_available": bool(mps and mps.is_available())}


def _mlx() -> dict:
    import mlx.core as mx

    return {"metal_available": bool(mx.metal.is_available()), "default_device": str(mx.default_device())}


def main():
    facts = {}
    for name, read in (("torch", _torch), ("mlx", _mlx)):
        if importlib.util.find_spec(name) is None:
            facts[name] = "not installed"
            continue
        try:
            facts[name] = read()
        except Exception as e:                  # an installed package that fails to load is the fact
            facts[name] = {"error": scrub(f"{type(e).__name__}: {e}")[:160]}
    installed = any(value != "not installed" for value in facts.values())
    emit(NAME, "ok" if installed else "unsupported", facts)


if __name__ == "__main__":
    main()
