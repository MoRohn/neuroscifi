"""Mechanism probe for the learning-cycle kill flake: a parent launches a child exactly as candidate.test does
(start_new_session=True, the product's own _GUARD prctl PDEATHSIG=SIGKILL, cwd in a scratch folder); the parent is
killed by os.killpg(parent) as the test does; right after wait() we look whether the child still has its cwd in the
folder (what learning.sweep's _in_use() reads). N iterations; prints how often the child is still there."""
import os, signal, subprocess, sys, tempfile, time
sys.path.insert(0, "/home/rohn/neuroscifi/.claude/worktrees/uat/src")
from neuroscifi.learning import candidate
N = int(sys.argv[1]); root = tempfile.mkdtemp(dir="/tmp/claude-1000/uat/ops/hist/t")
PARENT = r'''
import os, subprocess, sys, time
fresh = sys.argv[1]; guard = sys.argv[2]
env = {"PATH": "/usr/bin:/bin", "LEARNING_PARENT": str(os.getpid())}
c = subprocess.Popen([sys.executable, "-I", "-c", guard + "import time; open('ready','w').close(); time.sleep(600)"],
                     env=env, cwd=fresh, start_new_session=True)
print(c.pid, flush=True); time.sleep(600)
'''
still = same_group = 0; lat = []
for i in range(N):
    fresh = tempfile.mkdtemp(prefix="learning-scratch-", dir=root)
    p = subprocess.Popen([sys.executable, "-c", PARENT, fresh, candidate._GUARD], stdout=subprocess.PIPE, text=True,
                         start_new_session=True)
    cpid = int(p.stdout.readline())
    while not os.path.exists(os.path.join(fresh, "ready")):
        time.sleep(0.005)
    same_group += os.getpgid(cpid) == os.getpgid(p.pid)
    os.killpg(p.pid, signal.SIGKILL); p.wait()
    try:
        alive = os.path.realpath(os.readlink(f"/proc/{cpid}/cwd")) == os.path.realpath(fresh)
    except OSError:
        alive = False
    still += alive
    t0 = time.monotonic(); gone = None
    for _ in range(2000):
        try: os.readlink(f"/proc/{cpid}/cwd"); time.sleep(0.001)
        except OSError: gone = time.monotonic() - t0; break
    lat.append(gone)
print(f"iterations={N} child_in_parent_group={same_group} child_still_in_folder_right_after_wait={still}")
ok=[x for x in lat if x is not None]; ok.sort()
print("never_gone_in_2s", len(lat)-len(ok), "gone_after_ms median %.2f max %.2f" % (1000*ok[len(ok)//2], 1000*ok[-1]) if ok else "")
