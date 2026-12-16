#!/usr/bin/env python3
"""Drive a command in a pseudo-terminal like a person: answer prompts, optionally press Ctrl-C, keep a timed transcript.
usage: drive.py --log FILE [--timeout S] [--on REGEX=>ANSWER]... [--ctrlc REGEX] [--ctrlc-delay S] -- CMD ARGS...
ANSWER may contain \\n; the special answer CTRL-C sends ^C; KILL kills the child. Each --on fires once, in order of first match."""
import argparse, os, pty, re, select, signal, sys, time, json
ap = argparse.ArgumentParser()
ap.add_argument('--log', required=True)
ap.add_argument('--timeout', type=float, default=1800)
ap.add_argument('--on', action='append', default=[])
ap.add_argument('--quiet-exit', type=float, default=0, help='stop (Ctrl-C) after this many seconds without output once all --on fired')
ap.add_argument('cmd', nargs=argparse.REMAINDER)
a = ap.parse_args()
cmd = a.cmd[1:] if a.cmd and a.cmd[0] == '--' else a.cmd
rules = []
for r in a.on:
    pat, ans = r.split('=>', 1)
    rules.append([re.compile(pat), ans.encode().decode('unicode_escape'), False])
t0 = time.time()
pid, fd = pty.fork()
if pid == 0:
    os.environ['TERM'] = 'xterm'
    os.execvp(cmd[0], cmd)
import fcntl, termios, struct
fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack('HHHH', 40, 140, 0, 0))
log = open(a.log, 'w')
buf = ''
seen = ''
last_out = time.time()
def stamp(s):
    for line in s.splitlines(True):
        log.write(f'[{time.time()-t0:7.1f}s] {line}' if line.strip() else line)
    log.flush()
pending = ''
status = None
while True:
    if time.time() - t0 > a.timeout:
        log.write(f'\n[{time.time()-t0:7.1f}s] <<driver: timeout, sending Ctrl-C>>\n'); os.write(fd, b'\x03'); time.sleep(5)
        try: os.kill(pid, signal.SIGKILL)
        except Exception: pass
        break
    r, _, _ = select.select([fd], [], [], 0.5)
    if r:
        try:
            data = os.read(fd, 65536)
        except OSError:
            break
        if not data: break
        s = data.decode('utf-8', 'replace')
        s = re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '', s).replace('\r\n', '\n').replace('\r', '\n')
        pending += s
        seen += s
        last_out = time.time()
        if '\n' in pending:
            head, pending = pending.rsplit('\n', 1)
            stamp(head + '\n')
        for rule in rules:
            if not rule[2] and rule[0].search(seen):
                rule[2] = True
                if pending: stamp(pending + '\n'); pending = ''
                log.write(f'[{time.time()-t0:7.1f}s] <<driver: matched {rule[0].pattern!r}, sends {rule[1]!r}>>\n'); log.flush()
                time.sleep(0.3)
                if rule[1] == 'CTRL-C': os.write(fd, b'\x03')
                elif rule[1] == 'KILL': os.kill(pid, signal.SIGKILL)
                else: os.write(fd, rule[1].encode())
                seen = ''
                break
    elif a.quiet_exit and all(r[2] for r in rules) and time.time() - last_out > a.quiet_exit:
        log.write(f'\n[{time.time()-t0:7.1f}s] <<driver: quiet for {a.quiet_exit}s, sends Ctrl-C>>\n'); os.write(fd, b'\x03'); a.quiet_exit = 0
    done, st = os.waitpid(pid, os.WNOHANG)
    if done:
        status = st
        try:
            while True:
                data = os.read(fd, 65536)
                if not data: break
                pending += re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '', data.decode('utf-8','replace')).replace('\r\n','\n').replace('\r','\n')
        except OSError: pass
        break
if pending: stamp(pending + '\n')
if status is None:
    _, status = os.waitpid(pid, 0)
rc = os.waitstatus_to_exitcode(status)
log.write(f'\n[{time.time()-t0:7.1f}s] <<exit {rc}>>\n'); log.close()
print(json.dumps({'exit': rc, 'seconds': round(time.time()-t0,1), 'unfired': [r[0].pattern for r in rules if not r[2]]}))
