"""Runs one nsf command in-process at an injected time: python auto_cli_at.py <epoch> <nsf args...> (NSF_DB set)."""
import sys,time,json,io,contextlib
T=float(sys.argv[1]); time.time=lambda: T
from neuroscifi import cli
sys.argv=["nsf"]+sys.argv[2:]
try: cli.main()
except SystemExit as e: print("exit",e.code)
