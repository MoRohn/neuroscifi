# Asking Neuro for current information

Ask in the usual box, for example “What is the latest version of requests on PyPI?” A precise registry question goes to the named registry first. Open the report to see the cited passage or release field, the source, its publication date when known and the retrieval time. In Pocket, select **Open** beside the question. **Read aloud** requires an on-device voice. A saved report retains its original observation time.

For a schedule, name the service and city. “Is the Harbor ferry running tomorrow in Tokyo?” followed by “What about Sunday?” keeps that service in the same conversation. Neuro uses recognized time zone city names or discloses use of the host calendar. A bare weekday means the next occurrence including today. A regular timetable alone cannot confirm a holiday exception. The dated passage must identify the requested service. A timetable that puts the name only in a separate heading can still lead to an unanswered question. Separate CLI invocations have no shared conversation. Include the service in each command.

A link to a single page can avoid search entirely. When a page needs JavaScript, the browser can open native disclosures, select one labelled date, weekday, year or numeric version, or follow up to three verified next-page links on the same list. It needs a matching visible result. A login, custom widget, ambiguous filter, unchanged result, or blocked request can still leave a gap. Neuro may look for another public source. It does not sign in or submit forms.

## Controls and upgrades

The standard installer requests the web dependencies and a sandboxed Chromium launch. Web access, paired-device research and background work retain their own permissions. A standalone database starts with web access off. Use `nsf web status` to inspect the switches. When already authorized, `nsf web config --enable` enables web access and `nsf web config --pocket-research` enables paired submissions. The host worker must be running. A disconnected Pocket retries a waiting submission under its original key.

- Fresh web configurations default to automatic foreground rendering. A saved legacy browser setting without the new setting retains its old behavior. This includes the indistinguishable case of a saved default false and an explicit refusal.
- To enable foreground rendering on that older configuration, use `nsf web config --news-render --question-render`. For the prior timely-only behavior with general rendering off, use `nsf web config --no-browser --news-render --no-question-render`. To prohibit all rendering use `nsf web config --no-browser --no-news-render`.
- The broader `--browser` switch permits rendering for background work too. No new grant is needed for public pages. Existing network rules, sandbox, scheduler pressure checks, daily limit and task budgets still apply.
- Check the installation in the same Python environment and service account as the worker with `python -m neuroscifi.webcortex.browser`. For a missing binary, provision it with `python -m playwright install chromium` or configure `NSF_CHROMIUM`. Do not disable Chromium's sandbox. Static retrieval and structured APIs remain available on a launch failure.
- To roll back code, stop the worker, restore the prior application and environment together, and restart using the existing database. This change adds no database migration. Preserve the database and device grants. Reload Pocket online so its service worker can refresh the cached shell.

## Finding current evidence

For recent open source developments, Neuro can check published project releases. For a disputed scientific quantity, it can search for the same subject and unit without assuming the number in the question is correct. A recent source can still disagree with other evidence. Check the date, uncertainty and source in the report.

New provider lists include `europepmc`. If OpenAlex is unavailable or finds no matching measurement, Neuro can send the same screened subject and unit, with a publication window, to the [Europe PMC search service](https://europepmc.org/RestfulWebService). It accepts a dated abstract with a DOI and the measured quantity. Existing saved provider lists remain unchanged. To opt in on an older installation, inspect `nsf web status` and add `"europepmc"` to the current `providers` array using `nsf web config --set`. Preserve all other entries and their order. Remove that entry to disable the fallback.

On installations using the pinned open-webSearch daemon, stop the daemon before upgrading it. Run `npm run patch-ua` in `deploy/open-websearch` after updating the source, then restart the daemon. A clean installation runs the patch after `npm ci`. The patch removes a forced Bing region and language. Other engines can still return rate limits or no results. No new search account or key is required.

A quantitative question can use two additional page reads when duplicate leads suggest syndication. Explicit task limits still apply. When all pages contain instructions aimed at an agent, Neuro explains the evidence gap and keeps the pages out of the answer.

## A named computer

“What version is installed on my Omarchy machine, and is it current?” checks the device enrolled as **Omarchy**. An authorized owner can also ask “What version of Omarchy is installed on my studio laptop, and is it current?” for the device labelled **studio**. The machine must advertise Linux and have one live, matching file grant for the installation folder named **omarchy**. Neuro reads only the numeric `version` file through NERVOUS and checks the [upstream stable GitHub release](https://github.com/omacom/omarchy/releases/latest) separately. A matching number establishes equality with that tag. It cannot establish the branch, pending packages or an update recommendation.

The same narrow check supports an explicitly named `github:owner/repository` with a matching granted folder and version file. Owner console, CLI and host voice can use an eligible existing grant. Pocket families and MCP cannot initiate a device read through this path. Ambiguous, denied, revoked or unavailable observations leave the installed half unknown. No other computer is used.

See the [latest retest](RESEARCH_FOLLOWUP.md) and [original measurements and reproduction steps](VERIFIED_ANSWERS_RESULTS.md).
