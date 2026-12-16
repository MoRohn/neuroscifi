# Day 1 user journey assessment

Walked by a model in a browser as a stranger would, on S-main; installing on S-pub in containers. No person took part (I4 unverified).

| Step | What happens | Verdict |
|---|---|---|
| 1 Discover | clear, fast, accessible pages, 0 broken links | good, but they show a newer build |
| 2 Understand | conversation promised without saying it needs the local model | misleads |
| 3 Install | about 22 s on a clean Linux; every interruption recovers. Core install: the first answer hides behind "Open" and every status says providers are failing | works, noisy |
| 4 First conversation | the download: "hi" becomes a web search. S-main with a model: pleasant, sometimes invents. S-main without one: remarks go to web search | blocked or unsafe |
| 5 Research | sources are real; the right answer is often only inside the report | confusing |
| 6 Personal context | remembered in part, sometimes denied or invented | unsafe to rely on |
| 7 A real task | allowing a folder needs a terminal; 0 of 8 everyday tasks done; one wrote into the wrong file | blocked |
| 8 Return | the console reopens in about 1 s; "pick up" offers old failures; the phone has to be paired again | confusing |
| 9 Failure | data safe; words are technical ("HTTP 409", "research worker") | recoverable, badly told |
| 10 Manage | no page for allowed folders, devices, update or removal; forget does not hold | needs a terminal |

Where an ordinary person is stuck: allowing a folder, unpairing a phone, updating, removing, a damaged file.
Where they are misled: the pages, "Not done" after a change, "I can't access your files", "Forget this".

Variants covered: interrupted installs, a stop during work, a failing and a hanging model, no model, two tabs, phone and console, simulated voice.
Details, screenshots and captures: `evidence/day1/`, `evidence/install/`, `evidence/public/`.
