"""UAT clock shim (NOT product code). First runs the ops lane hook (/tmp/claude-1000/uat/ops/hook/sitecustomize.py),
then moves this process's wall clock by an offset in seconds:
  UAT_CLOCK_OFFSET=<s>        fixed offset
  UAT_CLOCK_FILE=<path>       offset read from the file (re-read at most every 0.2 s: a live jump of a running process)
  UAT_CLOCK_ONLY=<substring>  apply only when /proc/self/cmdline (NUL -> space) contains it (e.g. "web work")
Patched: time.time, time.time_ns, time.localtime/gmtime/ctime/strftime default argument, datetime.datetime.now/
utcnow/today, datetime.date.today. NOT patched: monotonic clocks, file mtimes, SQLite's julianday('now')."""
import os

_HOOK = "/tmp/claude-1000/uat/ops/hook/sitecustomize.py"
exec(compile(open(_HOOK).read(), _HOOK, "exec"), {"__name__": "uat_ops_hook", "__file__": _HOOK})


def _install():
    only = os.environ.get("UAT_CLOCK_ONLY")
    if only:
        try:
            with open("/proc/self/cmdline", "rb") as fh:
                cmd = fh.read().replace(b"\0", b" ").decode(errors="replace")
        except OSError:
            cmd = ""
        if only not in cmd:
            return
    fixed = os.environ.get("UAT_CLOCK_OFFSET")
    path = os.environ.get("UAT_CLOCK_FILE")
    if fixed is None and path is None:
        return
    import time as _t
    import datetime as _d
    real_time, real_time_ns, mono = _t.time, _t.time_ns, _t.monotonic
    real_localtime, real_gmtime, real_ctime, real_strftime = _t.localtime, _t.gmtime, _t.ctime, _t.strftime
    cache = {"at": -1.0, "off": float(fixed or 0)}

    def off():
        if path is None:
            return cache["off"]
        m = mono()
        if m - cache["at"] >= 0.2:
            cache["at"] = m
            try:
                with open(path) as fh:
                    cache["off"] = float(fh.read().strip() or 0)
            except (OSError, ValueError):
                pass
        return cache["off"]

    def time():
        return real_time() + off()

    def time_ns():
        return real_time_ns() + int(off() * 1e9)

    def localtime(secs=None):
        return real_localtime(time() if secs is None else secs)

    def gmtime(secs=None):
        return real_gmtime(time() if secs is None else secs)

    def ctime(secs=None):
        return real_ctime(time() if secs is None else secs)

    def strftime(fmt, t=None):
        return real_strftime(fmt, localtime() if t is None else t)

    _t.time, _t.time_ns, _t.localtime, _t.gmtime, _t.ctime, _t.strftime = time, time_ns, localtime, gmtime, ctime, strftime

    class datetime(_d.datetime):
        @classmethod
        def now(cls, tz=None):
            return cls.fromtimestamp(time(), tz)

        @classmethod
        def utcnow(cls):
            return cls.fromtimestamp(time(), _d.timezone.utc).replace(tzinfo=None)

        @classmethod
        def today(cls):
            return cls.fromtimestamp(time())

    class date(_d.date):
        @classmethod
        def today(cls):
            return cls.fromtimestamp(time())

    _d.datetime, _d.date = datetime, date


_install()
