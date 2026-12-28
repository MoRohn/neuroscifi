"""Loaded by any Python started with this directory on PYTHONPATH; does nothing unless NSF_BENCH_TRACE names a trace."""
import os

if os.environ.get("NSF_BENCH_TRACE") and os.environ.get("NSF_BENCH_TRACER") == "1":
    import nsf_bench_tracer
    nsf_bench_tracer.install()
