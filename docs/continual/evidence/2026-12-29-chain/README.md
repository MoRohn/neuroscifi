# One chain of learning, from a missed request to the next decision

Label: **scripted**. A scripted demonstration, no evidence of a learning gain.

A program played a person, a model and a clock on a scratch profile. It shows that the parts work together. It does not
show that your Neuro agent gets better at anything. No real person asked, no real model answered, no real night passed
and no web page was read.

| File | What it is |
|---|---|
| `make_chain.py` | The program. It uses the product's own code, and the stand-ins of `tests/growth/chainkit.py` |
| `records.jsonl` | What it wrote: one JSON object a line, each with `"label": "scripted"`. Never edited by hand |
| `cycles.md` | The Rest periods and Sleep cycles as a table, written by the same program |

## The links

Every link is a row that the product wrote on the scratch profile, read back through the product's own readers. The
row stands under `row`, as the product wrote it or some of its fields; what stands beside `row` was put there by the
program, some of it read from other rows of the product. The numbers below, and those in `cycles.md`, are those of this one run.

**This is not a verified home episode.** The use row says `device: home` and `outcome: verified`. Those are the
product's own words, written inside a scripted run: "this machine", and "the product's check passed". Rest's switch
`scripted` was on, so the product marked all 38 breaks it noted as scripted. The `header` record has both counts.

| Link in `records.jsonl` | What happened | Made by | Kind |
|---|---|---|---|
| `missed_opportunity` | Two requests to rename a file were not done; three like them were. The product noted a need, with the source `failure` | `growth.signs.note` | `scripted` |
| `rejected_hypothesis` | It drew a procedure from the three. Two of its six trials failed: the new name of a copy came out longer than a file name may be. The script chose file names of 200 characters to force this | `nervous.trials.settle` | `scripted` |
| `refused_promotion` (skill) | The same row of the product as `rejected_hypothesis`, some fields of it, and no second refusal. A rule of the trials ended the candidate at its second failed trial, reason `trial_failed`. It never reached the learning gate and was never put to use | `nervous.trials.settle` | `scripted` |
| `verified_acquisition` | Three plain renames led to a second procedure. Rest began its trials, a question stopped Rest, a later period handed over to Sleep, and Sleep finished. 16 of 16 trials passed and the learning gate put it to use, reason `validated` | `nervous.learn.promote` | `scripted` |
| `ordinary_use` | The next rename was carried by the learned procedure. The evaluator's own look at the folder says `pass` | `nervous.runner.run`, called by the test kit and not by the worker | `scripted` |
| `delayed_retention` | 31 days later on the injected clock the promised retest on copies passed (`hit`) | `growth.steps`, step `settle` | `scripted` |
| `next_method_decision` | The product compared its way of choosing trials (`seeded`) with another (`edge_first`) on 20 held-out cases: 0 fixes, 0 breaks. `seeded` stays | `growth.loop.compare` | `scripted` |
| `refused_promotion` (method) | The learning gate did not let `edge_first` in: `wait`, reason `unsupported` | `growth.loop.compare` | `scripted` |

The `cycle` records are not rows of the product. The program puts each together from the product's periods, cycles,
steps and forecasts, and it computes when a Rest period was planned (`planned_at`).

An `independent_check` record is the evaluator's word on one request (`acceptance/continual/checkers/`), not the
product's. Two of the ten are `fail`: the two requests that were not done. The scripted model asked for a wrong name
there, on purpose.

## What could not be produced

No link is missing. Three things that a reader might expect are not there. Each is a `gap` record.

1. **The missed need did not itself become the skill.** They are two rows, and no row of the product ties one to the
   other. The product files a request by its steps, and it never tries a refused procedure again.
2. **No real day passed.** The days are the injected clock's.
3. **The method decision does not follow from this one skill.** A comparison needs many learned procedures. The
   program made 36 more in this run and chose which of them failed. For this part it turned method changes on and
   raised the daily limit of practice operations from 400 to 2,000. Both are settings of the product.

External research is not in this chain. The network is refused.

## Make it again

From the root of the repository, with the development environment active. The profile folder must be new or empty.

```sh
mkdir -p /tmp/chain/home
env -u XDG_CONFIG_HOME -u XDG_DATA_HOME -u XDG_STATE_HOME -u XDG_CACHE_HOME HOME=/tmp/chain/home PYTHONPATH=src \
  python docs/continual/evidence/2026-12-29-chain/make_chain.py --profile /tmp/chain/profile --out /tmp/chain/out
```

Without `--out` it writes over the two files here. It refuses to run on your own profile. Ids, times taken and some
costs differ from run to run. So do the number of other procedures and the mix of sound and defective cases: this
run had 36 and 14 to 6; another run had 36 and 10 to 10, and an earlier one 40 and 14 to 6. The kinds of link do not
differ (`tests/acceptance/test_continual_report.py`). The `header` record names the git trees of `src` and
`scripts/continual` that made the file.
