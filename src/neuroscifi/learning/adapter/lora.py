"""The low-rank adapter itself: the one module of the product that imports torch (spec section 9; ADR-121 item 1).

Nothing imports this module at the top of another of the product's: learning/adapter/train.py reaches torch through
torch_module() here, and the core (its tests included) never imports either. It runs where torch exists: in this
landing, a throwaway container started from the image already on the machine (learning/adapter/runner.py).

A hand-written equivalent of PEFT's LoRA (PEFT is in neither the repository's dependencies nor the image): every
linear projection named in TARGETS inside the model's attention (`q_proj` and `v_proj` of each layer) is replaced by
a module that adds scale * B(A(x)) to the original projection's output, with A (rank x in) drawn small and B (out x
rank) zero, so that before the first step the model's output is the base model's exactly; scale is alpha / rank. The
low-rank path is computed in float32 and added in the model's dtype. Only A and B are trained; the base weights are
frozen. detach() puts the original projections back, so after a rollback the model IS the base model again (its
logits equal the base logits exactly, not within a tolerance). disabled() turns the low-rank path off for a while
without removing it: self-distillation's anchor, the initial model, is read that way.

save() writes A and B alone (safetensors, a few MB) with metadata strings: the base model's sha256, rank, alpha,
targets, the template's digest, the trained form. load() takes such a file's BYTES (binding.select reads them once,
hashes them and hands them on), so what is loaded is what was checked; it puts them into a base model with the
shapes and scale they record. The file's sha256 binds it in the individual's database (binding.py).

load_base() reads the base model from its folder without writing to it (local files only), copying every tensor out
of the file mapping before it is moved to the device (deploy/memory/server.py measured about 5 MB/s otherwise on the
reference host).
"""
from __future__ import annotations

import contextlib
import hashlib
from pathlib import Path

TARGETS = ("q_proj", "v_proj")
_CLASS = {}


def torch_module():
    """torch, imported on first use."""
    import torch
    return torch


def _low_rank():
    """The adapted projection's class, built once torch is imported."""
    if "LowRank" in _CLASS:
        return _CLASS["LowRank"]
    torch = torch_module()

    class LowRank(torch.nn.Module):
        def __init__(self, base, rank: int, alpha: float, generator=None):
            super().__init__()
            self.base = base
            self.rank, self.alpha, self.scale = rank, float(alpha), float(alpha) / rank
            self.on = True
            a = torch.empty(rank, base.in_features, dtype=torch.float32, device=base.weight.device)
            torch.nn.init.normal_(a, std=1.0 / base.in_features ** 0.5, generator=generator)
            self.A = torch.nn.Parameter(a)
            self.B = torch.nn.Parameter(torch.zeros(base.out_features, rank, dtype=torch.float32,
                                                    device=base.weight.device))

        def forward(self, x):
            out = self.base(x)
            if not self.on:
                return out
            low = (x.to(torch.float32) @ self.A.t()) @ self.B.t()
            return out + (self.scale * low).to(out.dtype)

    _CLASS["LowRank"] = LowRank
    return LowRank


def _targets(model, targets=TARGETS):
    for name, module in model.named_modules():
        for child in targets:
            sub = getattr(module, child, None)
            if sub is not None and isinstance(sub, torch_module().nn.Linear):
                yield f"{name}.{child}", module, child, sub


def attach(model, *, rank: int = 8, alpha: float = 16.0, seed: int = 0, targets=TARGETS) -> list:
    """Freeze the model and put an adapter on every target projection; returns their names."""
    torch = torch_module()
    if adapted(model):
        raise RuntimeError("the model carries an adapter already; detach it first")
    for p in model.parameters():
        p.requires_grad_(False)
    LowRank = _low_rank()
    names = []
    for name, parent, child, linear in list(_targets(model, targets)):
        generator = torch.Generator(device=linear.weight.device)
        generator.manual_seed(int.from_bytes(hashlib.sha256(f"{seed}:{name}".encode()).digest()[:8], "little")
                              & 0x7FFFFFFFFFFFFFFF)
        setattr(parent, child, LowRank(linear, rank, alpha, generator))
        names.append(name)
    if not names:
        raise RuntimeError("no projection named " + ", ".join(targets) + " in this model")
    model._nsf_adapter = {"rank": rank, "alpha": float(alpha), "targets": list(targets)}
    return names


def modules(model) -> list:
    LowRank = _low_rank()
    return [(name, m) for name, m in model.named_modules() if isinstance(m, LowRank)]


def adapted(model) -> bool:
    return bool(modules(model))


def parameters(model) -> list:
    return [p for _, m in modules(model) for p in (m.A, m.B)]


def detach(model) -> int:
    """Put the original projections back; returns how many were adapted."""
    count = 0
    for name, module in modules(model):
        parent = model.get_submodule(name.rsplit(".", 1)[0]) if "." in name else model
        setattr(parent, name.rsplit(".", 1)[-1], module.base)
        count += 1
    model.__dict__.pop("_nsf_adapter", None)
    return count


@contextlib.contextmanager
def disabled(model):
    """The base model's output for a while, the adapter kept."""
    found = modules(model)
    for _, m in found:
        m.on = False
    try:
        yield model
    finally:
        for _, m in found:
            m.on = True


def norm(model) -> float:
    """The Frobenius norm of the adapter's whole change of weights: sqrt(sum over targets of ||scale * B A||^2)."""
    torch = torch_module()
    total = 0.0
    with torch.no_grad():
        for _, m in modules(model):
            total += float(torch.linalg.matrix_norm(m.scale * (m.B @ m.A)) ** 2)
    return total ** 0.5


def state(model) -> dict:
    return {f"{name}.{part}": getattr(m, part).detach().to("cpu").contiguous()
            for name, m in modules(model) for part in ("A", "B")}


def save(model, path: Path, metadata: dict) -> str:
    """Write the adapter alone to `path` (safetensors) with `metadata` (strings) and the shapes it needs; returns the
    file's sha256."""
    from safetensors.torch import save_file
    info = dict(getattr(model, "_nsf_adapter", {}))
    meta = {**{k: str(v) for k, v in metadata.items()}, "rank": str(info["rank"]), "alpha": repr(info["alpha"]),
            "targets": ",".join(info["targets"])}
    path = Path(path)
    save_file(state(model), str(path), metadata=meta)
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(model, data: bytes) -> dict:
    """Attach an adapter to `model` with the shapes the adapter file's bytes `data` record and load its matrices from
    those same bytes; returns its metadata."""
    from safetensors.torch import load as from_bytes

    from .binding import parse_header
    torch = torch_module()
    if not isinstance(data, bytes):
        raise TypeError("load takes the adapter file's bytes (binding.select), not a path")
    meta = dict(parse_header(data).get("__metadata__") or {})
    tensors = from_bytes(data)
    attach(model, rank=int(meta["rank"]), alpha=float(meta["alpha"]), targets=tuple(meta["targets"].split(",")))
    found = dict(modules(model))
    if {f"{n}.{p}" for n in found for p in ("A", "B")} != set(tensors):
        detach(model)
        raise ValueError("the adapter file's matrices do not fit this model")
    with torch.no_grad():
        for name, m in found.items():
            m.A.copy_(tensors[f"{name}.A"])
            m.B.copy_(tensors[f"{name}.B"])
    return meta


def load_base(model_dir: Path, device: str, dtype: str = "bfloat16"):
    """(model, tokenizer) from `model_dir`, local files only, the model on `device` in evaluation mode."""
    torch = torch_module()
    from transformers import AutoModelForCausalLM, AutoTokenizer
    tokenizer = AutoTokenizer.from_pretrained(str(model_dir), local_files_only=True)
    tokenizer.padding_side = "left"
    model = AutoModelForCausalLM.from_pretrained(str(model_dir), local_files_only=True,
                                                 dtype=getattr(torch, dtype), attn_implementation="eager")
    if device != "cpu":
        with torch.no_grad():
            for tensor in (*model.parameters(), *model.buffers()):
                tensor.data = tensor.data.clone().to(device)
    return model.to(device).eval(), tokenizer
