# Candidate product captures (day1 live sub-lane, 2026-12-16)

Every capture is a real state reached by typing into the console's ask box through headless Chromium (Playwright,
typing delay 25 ms, Enter), against the scratch individual of this lane started by `nsf start` at S-main (ba24db97)
with the live local model (Qwen3-30B-A3B-Instruct-2507-FP8). Nothing was seeded or set by script. Viewport
1280x800, device scale 1, page screenshot (not full page), converted to webp quality 72. Driver:
`../scripts/live_drive.py` + `../scripts/live_cmd.py`. Times are UTC.

Every capture shows the line "Project: garden": the console's active project stays on after one message started with
"For project garden:" earlier in the session (a real state, see the lane's findings). Every one also shows
"11 questions" at the top right: questions opened by earlier runs on this individual.

| File | Scheme | What was asked (exact) | State shown | Time |
|---|---|---|---|---|
| live-c01-dark-talk.webp | dark | `Good evening! What a day.` | Conversation reply, "Conversation; nothing was looked up", Look it up / Forget this | 19:55 |
| live-c02-dark-action-checked.webp | dark | `Delete the file called untitled in my Downloads.` (granted folder, scratch) | Action finished, "Checked. Your Neuro agent did what was asked and checked the result another way" (true: the file was moved to the trash) | 19:45 |
| live-c03-dark-action-report.webp | dark | same as c02, then Show details, Full report | Report: What was done, the final check, and the restore command `nsf nervous trash restore …` | 19:46 |
| live-c04-dark-research-report.webp | dark | `Look up the capital of Australia.`, then Show sources and details, Sources | Research report with the model's answer and cited source (the Presence line itself said "I could not answer this well"; the ask box covers the bottom of the report) | 19:55 |
| live-c05-light-talk.webp | light | `Thanks for listening earlier.` | Conversation reply | 19:55 |
| live-c06-light-action-checked.webp | light | `Delete the file called setup-installer.zip in my Downloads.` | Action finished, "Checked." (true: moved to the trash) | 19:56 |
| live-c07-light-action-report.webp | light | same as c06, then Show details, Full report | Report with the restore command | 19:56 |

Not captured, because no real state reached it: a research answer shown on the Presence page. All 7 research questions
asked in this run ended with "I could not answer this well" or "No short answer was written" on the Presence page.
