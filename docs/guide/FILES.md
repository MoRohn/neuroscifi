# Files in, results out (Project OMNIMIND)

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

Hand your Neuro agent a file, and you are told what the file is and what can be read from it. Ask for a result, and your Neuro agent decides the form, makes it and checks it. This is part of `main` (schema 21) and on in the standard install: the commands below work in any individual, the console's "Made and kept" view is on, and `nsf setup` turns on handing files over from the console page and remembering which results you keep, each recorded as the owner's choice.

Turn them off with `nsf config --console-artifact-upload off` and `nsf config --form-learning off`; a later `nsf setup` keeps off what you turned off, and `nsf setup --without files` declines both from the start. Using what was remembered to choose the form of a result stays your own switch (`nsf config --form-learning apply`), because that learner's examination established nothing (the last row of the table below). An individual made without `nsf setup` starts with upload and remembering off.

```sh
nsf inspect report.pdf                                   # what the file is and what can be read; nothing is kept
nsf artifact add visitors.csv report.md                  # kept beside your individual, where forget and restore reach it
nsf artifact make visitors.csv -r "compare visitors by month"    # the form that fits (a sentence, a table, a chart), checked
nsf artifact list                                        # what is kept, each with its ID
nsf artifact relate ID ID --question "how many rows?"    # two kept files compared by measurement; shown, never stored
nsf artifact forget ID                                   # gone, with everything made from it
nsf artifact preview ID PATH                             # what writing a made result into a file of yours would do
nsf artifact write ID PATH                               # write it as previewed; refused if anything changed since
```

- **Take in a file.** It is identified by its content, decoded within limits in a guarded child process (66 readers: tables, documents, trees, code, notebooks, archives, SQLite, lossless images, uncompressed sound, MIDI, meshes, maps, arrays) and kept beside the individual. Compressed images, compressed audio and video are identified and their structure reported; their content is not decoded, and no model sees or hears.
- **Make a result.** The form is decided first and the reason is kept. An independent reader of the made bytes checks every result before it is kept, and whatever the system makes is never evidence and can never be cited in a claim.
- **Relate two files.** What one file measures is compared with what the other states. The answer is shown and never stored.
- **Write a result into your folder, and revise it later** (*added 2026-12-13*). `nsf artifact preview` says what writing would do; when a file was written there before, the new result is merged with the edits you made since (by line, and by tag in made HTML or SVG): your edits are kept, and where they overlap the new result nothing is written and both versions are shown. `nsf artifact write` writes only while the inputs and the file are as the preview found them (else it refuses and asks for a new preview), changes no other file, and reads the file back. It needs a live grant of that folder up to lasting changes (`nsf nervous grant files FOLDER --up-to persistent`, [Acting in places you allow](ACTING.md#acting-in-places-you-allow-the-nervous-system)); without one nothing is written and it says why (*corrected 2026-12-14*: it used to write without asking the grants). The console shows a kept preview under the made result.
- **Hand over only files you trust.** Reading stays in a guarded child process with hard limits, nothing is ever fetched or run, and a file that points outside itself, or carries a macro or script, is read with a plain note. An attack on the reader is meant to refuse the whole file, but that is not yet reliable: of 72 unseen hostile files, 70 were refused and 2 were answered (the table below). That holds for a file handed over in the console and for `nsf artifact add` alike: both go through the same intake.

<table>
<tr>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/omnimind-table-dark.png">
  <img src="../assets/screenshots/omnimind-table-light.png" alt="A table the owner handed over, shown in the console as it was read: 12 months and 2 columns, what was made from it, the report that describes it, and one plain line per column">
</picture>
<br><b>A file, taken in.</b> The table as it was read, what was made from it, the report that describes it, and what the reader measured in each column.
</td>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/omnimind-chart-dark.png">
  <img src="../assets/screenshots/omnimind-chart-light.png" alt="A bar chart of visitors by month that your Neuro agent made from the table, marked Made by NeuroSciFi, not evidence, with the line that an independent reader checked it">
</picture>
<br><b>A result, made and checked.</b> Asked to "compare visitors by month", it made a bar chart, marked it "not evidence" and had an independent reader check the file.
</td>
</tr>
<tr>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/omnimind-relate-dark.png">
  <img src="../assets/screenshots/omnimind-relate-light.png" alt="A document your Neuro agent made from the table and the report: its section How the sources relate says the two agree on 12 rows, with the line that such answers are shown only and never stored">
</picture>
<br><b>Two sources, compared by measurement.</b> The report states 12 rows and the reader counted 12. The answer is shown only, never stored.
</td>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/omnimind-refused-dark.png">
  <img src="../assets/screenshots/omnimind-refused-light.png" alt="An upload refused in the console: the page says the picture was not kept because its markup declares an entity, and below it a workbook is shown as a table with the note that its macro was not run">
</picture>
<br><b>A hostile file, refused in plain words.</b> The picture's markup declares an entity, so it is not kept. Below it, a workbook's sheet is read and its macro is not run.
</td>
</tr>
</table>

Every screenshot is the real console on a seeded scratch instance ([how they are made](../assets/screenshots/README.md)).

Every examination was written before the code it tests, on synthetic files. Each unseen set is looked at once, under a rule committed beforehand.

| Measured | Result | Standing |
|---|---|---|
| Intake, honest "cannot", compound files, made results, transforms | First unseen set, all seven families: 629 right, 17 "cannot", 6 wrong, 0 failed of 652. None of the 6 wrong were in these five | **Supported** on unseen cases |
| Disguised or unknown files | First unseen set: 3 answered falsely. Second, after a fix: 5 wrong of 171. Third, after fixing by class of failure: **207 right of 207**, 0 wrong, 0 failed (needed: 190 and no wrong answer) | **Supported** on unseen cases since the third look (2026-11-28) |
| Hostile files | First unseen set: 3 answered instead of refused. Second, after a fix: 11 of 62 answered. Third: **70 of 72 refused, 2 answered** (needed: 66 refused and none answered) | **Not supported.** One file of the class `checksum_damage` and one of `inject_new_carriers` were answered (the sealed set's own class names; not diagnosed) |
| Relating two files | First unseen set: 6 wrong of 78. Second: right on 47 of 80 decidable cases. Three new comparisons were then built three times and each was broken by a fresh reviewer (24 of 27, 30 of 56 and 31 of 63 new pairs wrong). The last review still got 20 wrong answers from 148 pointed questions | **Not supported.** The three comparisons are withdrawn; every answer is shown only and never stored |
| Form planner, learner | Looked at once, but two controls were not run | **Void** by the rule: establishes nothing |

The third unseen set was looked at once, on 2026-11-28, after two reference runs reproduced their expected figures. It is a third sample written the same way as the first two, so a pass says the fixes reach new files of that kind and nothing about files written another way. The two hostile files that were answered are not diagnosed: the set stays sealed, its cases are never scored again, and a further fix needs a fourth set written first. Until then NeuroSciFi does not claim that hostile files are refused; reading stays inside a guarded child process with memory and time limits either way.

Details: [overview](../omnimind/README.md) · [runbook](../omnimind/RUNBOOK.md) · [benchmark and rules](../quality/OMNIMIND_BENCHMARK.md) · [final report](../omnimind/FINAL_REPORT.md).
