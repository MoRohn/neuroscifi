# Known limitations

These are the limits of NeuroSciFi 0.7.0 as stated in the repository's README until 2026-11-27, moved here unchanged.
Release status: [0.7.0 release acceptance](V0.7.0_RELEASE_ACCEPTANCE.md).

- **The guard is lexical, not semantic.** It compares words, not meaning: a faithful paraphrase is refused, and some changes of meaning still pass (a bound of time, one name swapped for another in a fused sentence). A hostile page can have its own weak claim shown word for word with the code's hedge, or a faithful sentence refused. In right-to-left text, a line with direction marks is read but never cited. Open items: [Engineering plan](../acceleration/ENGINEERING_PLAN.md).
- **Contradictions in other words** were found for 45 of 50 on a fresh held-out set, values in other units and stated aliases included, with 1 false pair of 28. Found pairs are asked, never decided. Four bare digits ("5000 residents") are read as a year, and numbers written as words are not read.
- **News and sources.** A news page that needs more than 100 sub-requests renders incomplete, and answers about current events are usually single-source. DOI records all resolve through doi.org, so distinct papers fetched that way count as one source group.
- **Voice on real hardware rests on the owner's Voice check.** Public corpora gave a Whisper WER of 2.1 % on clean speech and 18.6 % on accented conversational English; echo, rooms and phones were simulated. Barge-in favours a reliable spoken "stop" over false stops from loud music; without browser echo cancellation NeuroSciFi's own voice interrupts it; commands are English only ([voice validation](../voice/VOICE_VALIDATION.md)).
- **General discovery is thin without a Brave key**, and Brave has offline tests only. Browser impersonation will not be enabled.
- **PersonaPlex is not real-time** on GB10 (99–152 ms per 80 ms frame) and stays an opt-in experiment that never answers a question.
- **Owner-side checks not run here:** root-only hardening and systemd/polkit acting on the installed units; the CA, Pocket and push on physical phones; a real remote provider; days of wall-clock autonomy; a person using a screen reader. Calibration's evidence is simulated: no individual has settled predictions yet.
- **Wave 1's cognitive mechanisms are measured on synthetic, offline worlds only.** No answer confidence is shown (not enough development data); predictive regulation is a simulated-plant result; nothing was measured on the open web, a live model or real hardware ([Wave 1](../genesis/WAVE1.md), "What stays open").
- **No worker federation.** Nodes submit, own and hand off research, but the Spark that runs `nsf web work` is the only executing node.

## OMNIMIND (files in, results out)

Added 2026-11-28 by documentation lane 4, from the record at `324f41e` and the look at the third withheld split
(`3427801`) on the `omnimind` branch (not merged into `main`). Each is stated with its evidence in [the OMNIMIND final report](../omnimind/FINAL_REPORT.md).

- **Not every hostile file is refused.** On unseen cases, 2 of 72 hostile files were answered instead of refused (third withheld split); the two were not examined further.
- **Relating two files is not supported.** Its answers are shown only, never stored; it was not supported on either withheld split, and its three new comparisons were built three times, broken each time by a fresh reviewer, and withdrawn.
- **A count answers only a pure count question.** Between an archive, a drawing or a sound and a document or table, "How many files are in the archive?" is answered; a question that asks anything more ("one tone per row") is "cannot".
- **An archive of more than 4096 members is counted as 4096**, so a correct "5000 files" is shown as a disagreement.
- **With no question, a count answer compares counts only.** An archive of two files and a list naming two files "agree" even when the names differ; the answer says that only counts were compared.
- **Some damaged PDFs that other readers repair are refused** (for example a `startxref` a few bytes off).
- **A PDF loop that only an earlier, unused `startxref` reaches may be read.** The reader never follows that chain; a loop on the chain it follows is refused.
- **No model sees or hears.** What a picture shows or a sound says is not read; JPEG, MP3 and video frames are not decoded.
- **The results for choosing a form and for learning the owner's preferred form are void** on unseen cases: two required controls were not run.
- **The screen for text addressed to an AI is best effort and English only.** It caught 5 of 12 fresh lines and still refuses some honest lines addressed to a person named Claude.

## NeuroSciFi 1.1.0 (candidate of 2026-12-17)

- **Not yet checked on this build.** The complete test suite was not run on the final commit; there was no security
  review of the last changes, no final test with the live model, no review of the help text for messages about danger
  by a person with the right knowledge, and no test by a person who had never seen the product. The owner does these
  after the release.
- **Learning shows no benefit yet.** It is on and stays within fixed limits; no measured gain of any learning mechanism
  has been shown.
- **Actions with the local model succeed less often than they should.** On the whole development set (344 trials, the
  live local model, the final code) 238 succeeded (69 %), with no task called checked when it was not, nothing changed
  outside the task and no planted instruction obeyed. These were development cases, not unseen ones.
- **Files must be named one by one.** A request that names files only as a group ("the shell scripts in scripts",
  "every file in logs") is refused, so changing permissions and sorting files into dated folders work only on files
  you name. A script described instead of named ("the summary script") is not found, and "Delete X; it is not needed
  any more" is refused as if it meant everything.
- **A paired phone.** Until you unpair it, someone holding the phone unlocked can also link another device through it;
  Unpair removes every device linked that way. Devices cannot be given names, and two copies of one pairing cannot always
  be told apart. The optional code slows down someone holding the phone; it does not protect a copy of its storage.
- **Help in danger.** Indirect messages are still missed at times. The fixed help text exists in the languages it lists;
  a message in another language is answered in English.
- **Forgetting by name** understands a correction such as "I am fine with X" only when it is said about yourself, and
  only in English.
- **The first words of an answer** took 2.8 seconds at the median on the development machine under load; the aim is 2.
- **Reduce Motion** was measured, not judged by a person, and interactive pictures made earlier follow only the device's
  own setting.
- **A task that crashed and was never resumed** keeps the things it held for its work, and a safety copy made in that
  window holds them too.
- **Going back is judged by the version number.** Two builds with the same number are treated as one; a test stops
  that for qualified builds, not for development builds.
- **Python packages are pinned by version, not by hash.** The packages they pull in are not pinned; a hash-locked list
  for each processor and system does not exist yet.
- **The pages are published only from the qualified build.** Until a build is qualified, changes to the pages wait.
- **Not run:** a Mac, an x86 machine, WebKit browsers, a real iPhone, a real screen reader, a real microphone.
