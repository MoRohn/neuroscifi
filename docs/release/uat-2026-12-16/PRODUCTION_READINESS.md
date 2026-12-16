# Production readiness assessment

| Area | Result | Evidence |
|---|---|---|
| Install, interrupt, uninstall | MET on clean aarch64 Ubuntu and Debian | C |
| Upgrade from the download to main | no loss, safety copy, safe when killed 10 times | C |
| Going back by accident | an older installer silently downgrades (INSTALL-01) | C |
| Crash | 52 kills, 12 of them during an upgrade: no accepted task lost, no damage. A finished action step is repeated; a talk message being answered when the stack stops is lost (DAY1-R05); never mentioned at the next start | D, S |
| One part dies | everything stops, no restart (OPS-07) | D |
| Model hangs | 45 to 54 s of silence with the switchable stand-in (S); about 15 s when the server accepts connections and answers nothing at all (day1, page). Why they differ is not proven; the 30 s mark is missed in the first case | S, D |
| Damaged file | traceback and "nsf init"; checkpoints not named | D |
| Restore | exact over a healthy file; after a lost file forgotten content returns | D |
| Sustained use, 2 h 37 min | 3,126 requests, all answered; server memory at most +4.7 %; open Pocket page +69 % | H, stand-in model |
| Idle | console ready in about 1 s; the figure uses about 55 % of one core, also on the GPU path | H, headless |
| Sandbox, web reader, MCP, script injection | held | D, S |
| Open doors | planted `.git`, loopback redirects, "Look it up" | D, S |
| Dependencies | nothing high or critical reachable; 11 of 18 runtime packages not pinned | D |
| Logs | no private words in log files | D |
| Machine | GB10, 121 GiB, driver 615.78.08; GPU samples beside the live runs in `evidence/live/benchmark/` | H |

Not covered: the standard install from nothing, a power cut, suspend and resume, x86 and Mac hardware, a visible browser on the GPU, a soak with the live model.
