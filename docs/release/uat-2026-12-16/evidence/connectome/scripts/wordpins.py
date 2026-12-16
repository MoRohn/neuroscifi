"""Count assert statements that contain an English-sentence literal (>=5 words, has spaces, starts with letter) per test file."""
import ast, os, sys, collections, re
c = collections.Counter(); tot = 0
for d, _, fs in os.walk(sys.argv[1]):
    for f in fs:
        if f.endswith(".py"):
            p = os.path.join(d, f)
            try: t = ast.parse(open(p, encoding="utf8").read())
            except Exception: continue
            for n in ast.walk(t):
                if isinstance(n, ast.Assert):
                    for s in ast.walk(n.test):
                        if isinstance(s, ast.Constant) and isinstance(s.value, str) and len(s.value.split()) >= 5 and re.match(r"[A-Za-z]", s.value) and "\n" not in s.value[:0]:
                            c[p] += 1; tot += 1; break
print("assert statements with >=5-word sentence literal:", tot, "in", len(c), "files")
for p, n in c.most_common(20): print(n, p)
