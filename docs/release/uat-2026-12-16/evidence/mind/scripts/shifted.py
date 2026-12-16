"""Run `nsf ARGS` with the wall clock moved by OFFSET seconds (time.time and time.time_ns; datetime.now does NOT follow), to stand for a
conversation on a later day. Monotonic clocks (timeouts) are untouched; no product code is changed.

usage: python shifted.py OFFSET ARGS...
"""
import sys
import time

offset = float(sys.argv[1])
_real = time.time
time.time = lambda: _real() + offset
_real_ns = time.time_ns
time.time_ns = lambda: _real_ns() + int(offset * 1e9)

from neuroscifi.cli import main  # noqa: E402

sys.argv = ["nsf"] + sys.argv[2:]
raise SystemExit(main(sys.argv[1:]))
