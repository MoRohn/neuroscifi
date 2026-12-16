import re, sys
for fn in sys.argv[1:]:
    print("=====", fn.rsplit("/", 1)[-1])
    for block in open(fn).read().split("### ")[1:]:
        head, *body = block.splitlines()
        keep = [l.strip()[:150] for l in body if re.search(r'"state"|"reason"|unavailable|timeout|refused|not |fail|error|  model |  search |  memory |  voice |first answer|ready for|NOT', l) and "bc:" not in l]
        print(" #", head[:90].replace("/tmp/claude-1000/uat/ops/i/fault1/home/.local/share/neuroscifi/", ""))
        for l in keep[:int(sys.argv[0] and 8)]:
            print("    ", l)
