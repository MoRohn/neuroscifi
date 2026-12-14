# Web Cortex: governed web research

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

On in the standard install: `nsf setup` turns web access on, with Pocket research and research on its own, and records each as the owner's choice. Turning it off is one command, `nsf web config --disable`; research touches nothing on the network while it is off, and a later `nsf setup` keeps it off. Actions do not need it: an action in a place you allowed (a site, a service, a terminal folder allowed the network) still reaches that place, and only that place ([the nervous system](ACTING.md#acting-in-places-you-allow-the-nervous-system)). Only an individual made without `nsf setup` starts with it off, until `nsf web config --enable`. Findings enter memory only as candidates the owner accepts or rejects. In the console, the same switches are under menu → **Privacy and web** → Web settings, and the topics re-checked on a schedule under menu → **Monitors**.

```sh
nsf web ask "What is the capital of Australia?"  # cited report: sources, dates, verification state, contradictions
nsf web deps                                     # installed versions vs newer releases and advisories; installs nothing
nsf web mcp                                      # read-mostly MCP tool server over stdio
nsf web ask --project atlas "Is the launch still in May?"   # kept inside the project atlas (or start with "for project atlas:")
nsf web ask "Pick up where we stopped"           # where your last work stands, from your records; queues nothing
nsf web whatif TASK --figure NAME=k:ID --result EXPR --holds 'OP EXPR' --change NAME=VALUE
                                                 # exact arithmetic on a task's figures: the other result, where it flips
```

Pages are read four at a time, with identical outcomes to one at a time; a cancel, web-off or deny is honoured before every request of every kind, and unused read-ahead traffic has a small allowance of its own (`nsf web config --set read_ahead=1` reads one page at a time). Read the [architecture](../web-cortex/ARCHITECTURE.md), [claim verification](../knowledge/CLAIM_VERIFICATION.md), the [security model](../web-cortex/SECURITY_MODEL.md) and the [measured results](../web-cortex/TEST_RESULTS.md).
