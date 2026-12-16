"""Run `nsf ...` with a Python audit hook that prints every operation that can wait on something outside the process:
socket connects, flocks/fcntl locks, subprocesses, sqlite opens, thread starts, and reads of stdin (input).
usage: python audit_run.py nsf-args...   (stderr: AUDIT lines)"""
import runpy, sys
WATCH = ("socket.connect", "socket.getaddrinfo", "fcntl.flock", "fcntl.lockf", "fcntl.fcntl", "subprocess.Popen",
         "os.system", "sqlite3.connect", "_thread.start_new_thread", "builtins.input", "os.fork", "os.posix_spawn",
         "time.sleep", "select.select", "socket.bind")
def hook(event, args):
    if event in WATCH:
        a = repr(args)[:160]
        if event == "time.sleep" and args and args[0] < 0.05:
            return
        sys.__stderr__.write(f"AUDIT {event} {a}\n")
sys.addaudithook(hook)
sys.argv = ["neuroscifi.cli"] + sys.argv[1:]
runpy.run_module("neuroscifi.cli", run_name="__main__", alter_sys=True)
