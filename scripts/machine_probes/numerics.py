"""Probe: which BLAS numpy is built with (numpy.show_config() reduced to names and versions), and the SHA-256 digests
of a fixed matrix product in float64 and float32, computed twice (do the digests match the Spark's, and does a
second run give the same bytes?). "unsupported" when numpy is not installed. Safe."""
import hashlib
import importlib.util

from _common import emit

NAME = "numerics"
SEED = 20261205
N = 256


def main():
    if importlib.util.find_spec("numpy") is None:
        emit(NAME, "unsupported", {"numpy": "not installed"})
        return
    import numpy as np

    config = np.show_config(mode="dicts")
    deps = config.get("Build Dependencies", {})
    simd = config.get("SIMD Extensions", {})
    rng = np.random.default_rng(SEED)
    a, b = rng.standard_normal((N, N)), rng.standard_normal((N, N))

    def digest(array) -> str:
        return hashlib.sha256(np.ascontiguousarray(array).tobytes()).hexdigest()

    products = {}
    for dtype in ("float64", "float32"):
        runs = [digest(a.astype(dtype) @ b.astype(dtype)) for _ in range(2)]
        products[dtype] = {"sha256": runs[0], "repeatable": runs[0] == runs[1]}
    emit(NAME, "ok", {
        "numpy": np.__version__,
        "blas": {key: deps.get("blas", {}).get(key) for key in ("name", "version")},
        "lapack": {key: deps.get("lapack", {}).get(key) for key in ("name", "version")},
        "simd": {key: simd.get(key) for key in ("baseline", "found")},
        "inputs": {"seed": SEED, "shape": [N, N], "sha256": digest(a) + digest(b)},
        "products": products,
    })


if __name__ == "__main__":
    main()
