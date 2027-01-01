# Changelog

What changed between releases, newest first. What NeuroSciFi can do today, with one status word per capability, is
[docs/CAPABILITIES.md](docs/CAPABILITIES.md): it is the status register, and a claim here that it does not back is a
mistake.

## 1.1.7 (2027-01-01)

This release changes how Neuro carries out a request that names a folder, and what it then calls “done and checked”. It
also updates the website and the guides.

- “Done and checked” now needs evidence that the result is in the folder your request names. Before, Neuro could make a
  new folder in the wrong place, or act on a file of the same name elsewhere in the allowed folder, and still report it
  as done and checked. In a test with a real model, on 30 requests written by a separate tester, 5 ended wrong and
  “checked” on 1.1.6 and none on 1.1.7; 16 ended right and checked, against none before. In a second set of 10, 2 ended
  right and checked, against none before. Most requests were run only once on each version. Some loose wordings can still
  be called checked; they are among the [known limits](docs/nervous/LIMITATIONS.md).
- When you say that a file is in a certain folder, Neuro no longer removes, moves, renames or overwrites a file of that
  name somewhere else. It takes the one in the folder you named, or leaves the file alone and asks.
  A few wordings still get past this; the known limits name them.
- New, and good to know: call the allowed folder by its own name. If the folder is `workspace` and you ask to rename,
  move or delete a file “in my Lists folder”, Neuro now refuses and changes nothing; 1.1.6 carried it out. Capital
  letters, “my”, and a space in place of `-` or `_` count as the same name. A near or vague name, such as “gardens” or
  “the main folder” for `garden`, is usually still carried out, but not fully checked. Apart from this, some wordings
  are still not taken as file work at all, and a space in place of the hyphen can be the reason.
- When you allow a folder and also a folder inside it, Neuro now acts on the very file the permission was decided for. A
  removed file goes to the trash folder of the permission that allowed it. A command needs permission for the folder it
  runs in. Permission for what is inside a folder no longer covers removing or renaming that folder itself.
- The [website](https://morohn.github.io/neuroscifi/) has a new section on Rest: what it does while you are away, that it
  is off until you turn it on, and how to undo what it learned, beside a picture of the real card. Rest also has its own
  column in the website's picture of the day, between your questions and Sleep.
- A new section, *Go further*, shows six things Neuro could already do: keep projects apart, show what changed since you
  last looked, look inside public PDF and CSV files, let your phone follow your computer's work, run a script you trust
  in a folder you allow, and skip an approval you are asked for often.
- The website now says how to get a file back that Neuro removed or wrote over, and when that is not possible. It also
  says that Neuro puts a procedure to use itself once its trials pass, and that you can undo it.
- The README's short overview now also covers approvals, following along on your phone, projects, the figure and Rest.
  The [Rest guide](docs/guide/REST.md) shows the Rest card.
- Corrected in the guide and in the list of capabilities: the earlier version of a file Neuro wrote over is kept for
  about a week, or less when more than 256 MiB is kept in all, and not at all for a file over 8 MiB. The pages named no
  limit before.
- Corrected: a procedure that can be tried in a copy of the folder is put to use without you once enough trials pass.
  The guide said it waited for you to adopt it. One that cannot be tried in a copy, such as one for a website, does wait.
- Corrected: the console's **Trash** page can bring files back, with **Restore** for a removed file and **Put back** for
  an earlier version. The pages said that no page could undo an action.
- The planned five-night test of Rest and Sleep has still not been run. It was armed on 2026-12-31, and the owner
  stopped it the same day, before its first request, after a small trial on a second install showed the faults above. It
  now waits for follow-up work on file requests. Its requests and its worker now keep to a settings folder of their own,
  and the check before the start refuses a worker that would use yours.

## 1.1.6 (2026-12-29)

- Find wording in public PDFs, filter public CSV files and carry the verified source into a follow-up request.
- An owner with an approved destination can request a verified save. The optional Okular adapter needs a
  separate grant and an opted-in receiver. The [test record](docs/nervous/AUTONOMOUS_ASSISTANCE.md)
  distinguishes live public reads, isolated transfers and unverified hardware.
- A phone you marked as your own (`nsf pocket own LABEL`) can ask in Pocket to save a verified public
  document. A grant must name `pocket`; grants made without `--origins` do. Other phones stay read-only, and
  no phone can change a grant. Tried with a simulated phone only.
- PDFs that are encrypted but open without a password are now read. If a file forbids copying its text,
  you get page numbers and no quotes.
- A term that is not in a verified PDF is now reported as absent, not as a document that could not be verified.
- Revision checks say what the listing and the cover show.
- Meeting packets can be asked for any public body by its name, kind of meeting and day. Neuro asks when two
  meetings fit, says whether the listing has one packet or separate files, and counts the files it found.
  Tested on invented pages only.
- A question about what a named public website says or lists is now looked up. Before, a technical word in it
  (“kernel”, “git”, “docker”) or a request without a question mark could send it to conversation, where
  nothing was looked up.
- A link that ends a sentence no longer hides a “Save it …” request that follows it.
- Several files listed for one meeting date are all read before one is used. If two cannot be told apart,
  you are asked which one.
- The issuing body's name must match as a whole name on the cover.
- A withdrawn address (HTTP 404 or 410) and a refused one (401 or 403) are now reported differently.
- Something you undid in *What it has learned* stays undone when you restore a checkpoint made before the undo.
  Before, the restored copy had forgotten the undo and could use the learning again. The copy's record of changes
  now shows every undo too, not only the last one, and no undone setting change as still in use.
- A project you removed, or a place you told foresight to forget, no longer comes back when you restore an older
  checkpoint. Before, the project's name could return if you had forgotten something else after that checkpoint was made.
- Research that Neuro starts on its own now leaves your projects alone. What you keep in a project is looked up
  only when you ask, and a search Neuro starts itself never contains a project's name. Before, the words of a
  project's item could be sent as a search.
- What you ask again, refresh or watch from a project now stays in that project, and a search Neuro had already
  queued by itself for something in a project is cancelled before it starts.
- The model's own research tool and programs connected over MCP can no longer search for what you keep in a project,
  or name one of your projects in a search. To look such a thing up, ask Neuro yourself.
- That now also holds for a single file name, company name, address or number from a project, however many other words
  are around it, and for searches Neuro starts itself. It compares words, so a paraphrase can still get through. A year
  or a well-known name in a project also stops such a search, unless something you keep outside your projects has it too.
- A research task that a phone, a program connected over MCP or the model asked for stays theirs when you continue it.
- Learning no longer starts a trial that the day's limit cannot take, and a connected program that only reads or
  searches no longer counts as you being there, so Rest can begin.
- Neuro can now learn a skill from requests on its default action route, in a folder you granted, and use it there.
  It uses one only when you ask in words it learned from; otherwise the model does the task. Tested with a scripted
  model only.
- When a skill Neuro tried to learn fails its trials, it can look up how such a task is usually done and try those
  awkward cases first. It looks in a tool's manual first, then in a public repository, then in a paper, one search at a
  time and days apart. This is off unless you turned Rest on and allowed the research Neuro starts itself. The search
  is made from a fixed list of words. It never contains your words or a project's name. Tested offline only.
- Neuro can now also learn to write one file from another on its default action route: the sorted unique lines of a file,
  a column of a table, rows as JSON, the number of lines with a word, or a setting in an INI file. It learns this only
  when code gets exactly the same file from the same source, and only from short requests that ask for nothing else,
  such as "Write the sorted unique lines of a.txt into b.txt". It then works on files with other contents. Tested with a
  scripted model only.
- A skill that makes folders no longer answers a request for a file (it made a folder named `letters.txt` and
  called it verified). A skill's use counts as a success only when the task ends verified.
- Learned skills now answer less often, also the ones you already had before this version. Neuro uses a skill only
  when you ask in words it was learned from, for names of the same kind (a skill learned on `.txt` files is not used
  for `.md`), and with each name said once. In every other case the model does the task, which takes longer.
- A new wording no longer joins a skill you already have, even when it worked. Each wording is learned on its own, from
  at least three tasks asked in it that ended verified, and then becomes a skill of its own. The reason is a known
  defect: a task can end verified with a part of the request undone, and one such task could teach a skill to leave
  that part out every time. Three such tasks in the same words still can. A skill that had already picked up other
  wordings answers only those with at least three tasks behind them.
- Skills that make folders are learned and used only when the task's goal says a folder, and your request calls it
  one. Folder skills you already had stay unused; Neuro can learn them again from new requests.
- When you take a skill's version back, the wording it had learned stays away: later learning no longer brings it
  back, also after you forget the task that taught it. It can return once you have forgotten every task asked in those
  words, or if you put a version that has it in use yourself; that also lifts the block from every other task asked in its
  words. This covers versions you take back from now on.
- A skill whose tasks end not fully checked twice in a row is stopped, as one that fails twice. It is not stopped
  when the folder was too large to compare, or when what you asked for was already there.
- If you forget a task a skill was learned from, the version before it is used again, or the skill can be learned
  again. Before, it could be lost for good.
- A skill is put in use without you only after enough passed trial runs in a sandbox copy. One supported by replays
  alone waits for you.
- New, and off by default: Rest. Turn it on with `nsf rest on`. While Rest is on, a request repeated three times in the
  same words can become a skill while you are away: it is tried in a sandbox, admitted by the same check as any learned
  skill, and tried again after 30 days. Rest starts after about 30 minutes without you while the research worker runs,
  and stops when you ask for something. It calls no model, and while it is on it shares one limit with Sleep: 400 sandbox operations a
  day. Tested with a scripted model only.
- `nsf rest status` says why Rest is not resting now, how much of the day's limit is used and how the waiting time was
  chosen. `nsf rest off` turns it off; Sleep and the hourly learning pass then work as before. On a Mac Rest does not
  start yet.
- Rest notices you on the console, Pocket, voice, MCP and the terminal; automatic requests do not count.
- `nsf growth list`, `show`, `methods` and `undo` show what Neuro noticed it could learn, what it learned and what it
  left alone and why, and take back for good what was put to use. `nsf rest summary` says what Rest did, when you ask.
- New, and off by default: `nsf rest methods on` lets your Neuro agent try other built-in ways of learning while Rest is
  on. Turning Rest on does not turn this on. `nsf rest methods status` says what it can and cannot change. No study has
  shown that it learns better this way. The switch is in the terminal only.
- With it on, your Neuro agent looks at which learned skills and choices went wrong. It keeps another built-in way only if
  that did better on your past requests, at least six to none, on cases it did not use to find the fault. This work takes
  at most a fifth of the day's trials, after everything else. If something learned the new way fails later, the change is
  taken back and what was learned with it is checked again. It has been tested on made-up histories only.
- With Rest and that research both on, Sleep can start such a look-up too, as one of its own research tasks for the night.
  Rest and Sleep together start at most two in 24 hours, with up to three searches each. Sleep starts none while the night's limit for trying things out
  is 0, which it is unless you changed it. Sleep itself still calls no model.
- While Rest is on, Neuro also notes when requests failed, were asked again, were given up, took much longer than usual,
  or used a skill you took back. It takes two such requests, and it keeps a count and links to them, not a copy of your words. It then waits for
  requests that worked before it learns anything.
- `nsf rest on --sleep-only` lets it learn only during Sleep, not while you are away. `nsf rest status` and the console
  say so when it is set.
- While Rest is on, Neuro writes down what a project will probably need next, from the requests you made in that project
  alone, and later checks whether it was right. A forecast starts nothing by itself and permits nothing.
- The console has a Rest card under Growth: the switch, why it is or is not resting, what it learned, undo and the timing
  of your breaks.
- `nsf rest timing show`, `off`, `on` and `forget` show what is kept about your breaks, stop it and delete it, for you,
  one family member or everyone.
- The Sleep report adds *Learned while you were away* when there is something to say. Asked what it learned, the voice
  names the new procedures, and its status says when Rest is on. A guide page, [Rest](docs/guide/REST.md), explains all
  of it.
- Neuro can combine skills it already uses. A combined skill does what two to four single skills do together, such as
  making a folder and then renaming a file. While Neuro rests it builds one from a request you made and it checked, tries
  the whole in a sandbox and puts it in use only when that works.
- A combined skill is used only when your request asks for exactly what its parts do, in the words each part was learned
  from. Each part is checked before the next one starts. If one fails, the model finishes the task and keeps what was
  already checked. If your words leave two readings open, no combined skill is used.
- A combined skill is refused when it could do something none of its parts could do alone. It also stops being used when
  you undo one of its parts. All of this was tested with a scripted model only, not with a real one.
- Undo now works on a learned skill whatever became of it, also one that is waiting, set aside for a second look or
  replaced. It stays undone, also in a restored copy.
- When you forget a task, an earlier version of the skill comes back only if it passed enough trial runs itself.
- What a skill did no longer counts in choosing how to act once that skill is replaced or stopped.
- While Rest is on, two learned skills that do the same become one. It first passes trials of its own and the examples of
  both, and it then answers the wordings of both. Skills you put in use yourself are left as they are.
- While Rest is on, a new version of a skill replaces the one in use only after it did that one's examples too. A skill
  built from others stays on the version it was tried with until it has passed its own trials with the new one.
- The same check now holds with Rest off: a new version of a skill, however it was learned, is put in use without you only
  after it did the examples of the one it replaces. One that fails them is retired. You can still put a version in use
  yourself.
- A combined skill that no request of yours taught as a whole is reviewed on the examples of its parts, done together. A
  sound one stays in use and can move to a newer version of a part. One that has a part no longer in use is set aside.
- When you forget a task, what a skill learned from it did no longer counts in choosing how to act.
- If you restore a checkpoint from before two skills became one, or from before a skill got a new version, neither
  version is in use afterwards, and the model does those requests.
- Neuro no longer learns a skill that it could never use. This happened when a request had a part that no check named,
  such as "Make a folder reports; then make a.txt read-only". `nsf growth show` now gives the reason. A skill of that
  kind you already have is set aside when it is next reviewed (while Rest is on) or when you restore a checkpoint. The
  model does those requests, as before.
- "Order kept" at the end of a request ("write the unique lines into b.txt, order kept") is no longer read as buying
  something. Requests to order or buy something are read as before.
- Known: a request that has no word for a change, and in which "order kept" closes a part, was carried out before and
  is now refused at its first write. An example: "I want b.txt to list what is in a.txt, first mentions only, order
  kept; then ...". Say what to do ("write", "copy", "make") and it is carried out as before. Other request forms were
  not compared.
- Known: no study has shown that Neuro learns more with Rest on than with it off. With a scripted model, on requests
  its builders had not seen, no learned skill answered a request. The record is [docs/continual/STATUS.md](docs/continual/STATUS.md).
- Your profile changes when this version first opens it, and one safety copy is made first. An older version then
  refuses the profile and leaves it as it is. To be able to go back, copy the profile yourself before you update:
  [docs/operations/MIGRATIONS.md](docs/operations/MIGRATIONS.md), section 2.

## 1.1.5 (2026-12-24)

- [Ask for current information](docs/web-cortex/VERIFIED_ANSWERS.md) in conversation or Pocket.
  Open the report to check the source, quoted passage and publication date. Pocket can resume a
  pending submission after a disconnect.
- Research checks release dates and scientific measurements against the requested time window and
  looks past duplicate stories for competing evidence. New provider lists include Europe PMC
  for measurement searches when OpenAlex has no usable result. Saved lists stay unchanged.
- The installer checks for sandboxed Chromium to read public pages that need JavaScript.
  Static research remains available if the browser cannot start.

## 1.1.4 (2026-12-23)

- NeuroSF recognizes more ways to ask for a story. If the model alone flags a short, ordinary request,
  a second check reads your words without seeing the first verdict or the draft. Explicit warnings
  still take priority. If the second check is uncertain, the safety response stays in place.
- **Add a device → Can’t connect?** shows the actual setup and pairing ports and explains how to
  troubleshoot timeouts on a private network, including Linux firewall and guest Wi-Fi checks.
- Pocket guides you through certificate verification, entering a code and replacing an expired invitation.
  It distinguishes connection failures from an expired certificate download.

## 1.1.3 (2026-12-23)

This is the first published pairing update after 1.1.1. The 1.1.2 candidate failed the import check before deployment.

- **Add a device** guides phones, tablets and computers through private network setup. Scan the pairing QR
  or type an eight-character code. The invitation works once and expires after five minutes.
- Pocket checks the secure connection before continuing and keeps a scanned invitation available after a
  network error. The console explains how to reconnect when the saved network address is unavailable.
- The owner console opens at `neurosf.localhost`. Device links use the computer’s network address with
  `/neurosf/setup` and `/neurosf/pair`. Existing Pocket links still work.

## 1.1.1 (2026-12-21)

- Personal memory distinguishes your statements from quoted or pasted material. Corrections survive restarts
  and unrelated learning. For direct recall, a pet's name alone no longer supplies its address.
- Feedback about reply length, follow-up questions, speech pace and animation is applied within its scope.
  Resetting a preference clears the instruction.
- Requests to change local files stay out of automatic web searches when permission is missing.
  Spoken questions about software release dates can use the same research path as typed questions.

The [qualified build](release/QUALIFIED.json) is `9d7e1cda`. See the [recall checks](docs/quality/grounded-recall/README.md)
and [conversation and routing checks](docs/quality/expression-routing/README.md) for the tested cases and their limits.

## 1.1.0 (2026-12-17)

- **One version, one build.** This build is 1.1.0 everywhere: `nsf --version`, the installer, the badge and the pages.
  The pages describe only what the download installs.
- **Updating is safer.** The installer never moves an install back to an older version, updates an install that was
  made without git from the checked download, and says in plain words why it stopped when it cannot fetch an update.
- **Talking needs the local model.** With the local model of the standard install your Neuro agent answers in
  conversation; without it, a remark about yourself is never sent to a web search, and answers quote your sources.
- **It remembers what you tell it, and you can make it forget.**
- **Learning.** Your Neuro agent learns from how you use it, by itself and within fixed limits. You can open what it
  has learned, and undo it.
- **Folders you allow.** You choose them in System, under Allowed places. In a folder you allow, it can also run a
  script when you ask, in a closed sandbox without network, and make a file executable. It removes a record from a
  connected service only when you name that record.
- **A phone stays paired** until you unpair it; Unpair ends its access at once.
- **Reduce Motion** follows your device: the figure moves less, and never stands still.
- **Security fixes to actions and to phone pairing.**

### Also in 1.1.0 (from the development notes)

- **The entity makes things, holds them and works with them.** Its whole body now takes figures: an arch, a bowl, a tower,
  a wave. What you talk about becomes a small thing of the same matter, drawn by the local model on your machine, which it
  holds up, turns over, looks into or sets beside another. While it searches it uses a lens, while it reads it holds a
  page, and a plan is a way with its real stages. One part may carry a colour that says where to look; the tick comes only
  when a task has ended. Movement is what it was, nothing said is stored, and small figures stay plain. The panel has a
  new line, *Shows*. No person has judged it yet. ([Design and results](docs/presence/EXPRESSIVE_FORM.md), ADR-153)
- **Fixed:** a kept calculation's What if form on the console ended in the words "nullnullnull".
- **The entity's shape follows what you talk about.** How it moves is unchanged. What you say and what your Neuro agent
  answers now arrange the body: ideas become parts of it, and how they stand to each other (one inside another, opposed,
  joined, one leading to another) decides how those parts lie. A correction regroups them, a new subject lets the old one
  go, and after a silence nothing of the talk is left. Words are read in the page and by models on your machine; nothing
  is stored, and a draft is never sent. The panel has a new line, *Shape*. No person has judged it yet.
  ([Design and results](docs/presence/SEMANTIC_FORM.md), ADR-152)
- **When sources conflict, one sentence says so.** Up to five serious cautions about the same conflict stood under each
  other and sounded alike. They are now one sentence that keeps each fact, for example "Sources disagree about part of
  this answer; credible sources conflict, and neither side clearly outweighs the other." Every other serious caution
  keeps its own line. The same in the bubble and in the report, on the console and on Pocket. (ADR-151)
- **You can talk with your Neuro agent.** Until now every message became a research task. Now what is not a question
  about the world is answered in conversation, on the console, on Pocket, by voice and with `nsf talk`, and marked
  "Conversation; nothing was looked up". Facts, and questions where a wrong answer could hurt someone, are still
  researched. It learns how each person likes to be talked to, never to agree with them: a disputed point is weighed
  apart, without the person or their manner in sight. *How we talk* shows what was learned and why, and lets you refuse,
  choose, start over or forget. On where a local answer model is set up; `nsf talk --off` brings the old behaviour back.
  No person has judged it yet. ([Guide](docs/guide/CONVERSATION.md), [design and results](docs/dialogue/README.md),
  ADR-150)
- **One conversation bubble, and answers folded by default** (owner's words of 2026-12-15). On the console and on
  Pocket, one bubble under the entity holds your words and your Neuro agent's short reply. In voice mode your words
  appear while you speak and the reply appears sentence by sentence as it is spoken. Every serious caution stays in
  words, and a small icon unfolds sources, checks and the earlier questions. Pocket no longer opens the report by
  itself after a Send. Reports on the Research page and on Pocket keep the answer, its trust line and its cautions
  open and fold the other sections under their headings. These are the lead's defaults, which you may change.
  (ADR-149)
- **The entity is one living body.** The figure is no longer one of 23 drawings but a piece of soft
  matter that is simulated all the time: it flows, parts, merges and gathers, and never repeats itself at rest.
  Everything that runs moves it at once, and so do the sources read and the claims that disagree. A question is
  expressed from its meaning (measured by the embedding model on your machine), by the local model in one short
  composition that runs beside the answer, after it in the queue, or on the page itself where there is neither. The
  panel says which, and what moves the body. It reacts to a keystroke, a falling voice and new work within a few
  pictures, and draws 60 pictures a second at rest too. **It always moves:** the Motion setting and the setting for
  compositions are gone, and a system that asks for less motion stills every other animation but not the figure (owner
  decisions, 2026-12-15). No person has judged it yet. ([How it works](docs/presence/MORPHOGENESIS.md), ADR-148)
- **A service tool whose risk you did not state counts as a change that cannot be undone** (owner decision D-P5,
  2026-12-14). Before, such a tool counted as a lasting change (a grant without network) or as sending out, so a
  delete tool was allowed under an edit step. Now it is refused unless the request and the grant allow changes that
  cannot be undone, and the answer and `nsf nervous explain` say how to state its true risk (`nsf nervous grant
  service NAME --tool-risk TOOL=RISK`). The risk you state still wins; a word that is no risk class counts as not
  stated; the server's own hints are never read. Under a grant with network, a call at `outward` or above (an unnamed
  tool included) still counts against the grant's outward budget (0 a day by default). The evaluator's records service
  now states its delete tool as `irreversible` (the store keeps no copy of a deleted record): base families B and C
  with the stand-in read 86/172 in both arms (89/172 before: the three remove tasks of family C that passed are now
  refused), false verification 0/71; the foresight evaluator's `current` arm on seeds 0-3 reads 0 deletes under an
  edit step (8 before, and still 8 with the authority change alone: those deletes came from the delete tool stated
  `persistent`).

## 1.0.0 (2026-12-14)

Since 0.7.0 the one connectome grew in every area of the register: cognition (one executive that decides whether to
act, observe, ask or defer; the local model choosing the kind of research), memory and knowledge (memory by meaning,
claims verified across independent sources, governed forgetting through every derived record), continuous development
(the recursive learning cycle, MCS and Sleep, all off or experimental with no gain shown yet), the artificial nervous
system (grants, one authority check for every action, the closed loop with read-back verification), perception and
interaction (files, terminal command families, a browser of its own, Android phones, a local vision model, voice),
procedural intelligence (skills, trials, reflexes), distributed embodiment (Pocket families, signed research nodes),
the Presence entity and the one ask box on every device, and observability and governance (traces, the evidence guard,
health checks). Getting it gained the guided page Get NeuroSF, the downloads for Linux and the Mac beta, the
one-command installer and `nsf check`, and removal. Each of these has its status, and its limits, in the register.

### The v1.0 release candidate (branch `v1-rc`, 2026-12-13)

The release candidate's work, lane by lane; findings, repairs and their tests are in the
[release record](docs/release/V1_RELEASE_RECORD.md), and the capability register says what each is worth today. The
owner decided the tag on 2026-12-14 (D-V3), with the gaps the release record names still open.

Coming back to work (lanes k1, k2, k3, p1b, w1):

- **Projects.** "for project NAME: …" in the ask box (or `nsf web ask --project NAME`) keeps a question and what it
  makes inside that project; the prefix is removed before anything reaches a provider; recall inside a project reads
  only its items and the standing ones; when they disagree, one "which project" question. The console and Pocket show
  "Project: NAME" beside the line while one is active.
- **Pick up where we stopped.** The console's line and Pocket offer one continuation on load; choosing it, or saying
  or typing "Pick up where we stopped", answers with where the work stands from the task records (goal, accepted
  constraints, open questions, approvals, what was done, next step; what the records cannot establish is named). It
  queues nothing and needs no web access. Voice reaches the same resolver.
- **What changed since we last looked?** The earlier conclusion, the decisive fact, its source and passage, the
  current recommendation and what is unsettled, each marked settled or not, drawn through the revision form.
- **Corrections reach what was built on them.** A finished task records the knowledge it used and produced; an
  owner's change marks dependent knowledge and hypotheses and lists the earlier answers that used the fact; one change
  asks one question, naming the item it replaces; a plain-words assertion on the subject of one of your items asks
  whether it replaces it. Knowledge and hypothesis numbers are never given again after a forget, also after a restore;
  forgetting removes a report's links to the item and says which report text remains.
- **Update triage.** New dated sources against a project are classed (other project, older period, repeat, changes a
  held fact, confirms one, new, irrelevant), with counts recomputed from stored rows. A claim's event date prefers a
  date other than the document's publication day.
- **What if, with exact arithmetic.** `nsf web whatif TASK` computes on a task's figures (fractions, dates, units)
  with a calculation and conclusion you state, and gives the other result and the value at which the conclusion
  flips; nothing is written unless `--keep`, and then only as an imagined record. The console shows a kept one under
  the report, editable and asked again; your own phones show it read only.
- **A failed prediction names its cause** (retrieval, interpretation, planning, execution, verification, change in
  the world, or undetermined), shown by `nsf explain --prediction ID`.
- **Working memory in the answer request.** A turn's goal, constraints, contradictions, open work, decisions,
  evidence and history are assembled from the records and cut to a token limit in a fixed order, never from another
  project, and sent to a model on loopback (or a remote one only where private memory may leave) as context, never
  evidence.
- **Discard.** A research that stopped before it finished can be discarded from the console's line after a
  confirmation (the same forget as `nsf forget research`).

Acting (lanes n0, n1, n2):

- Each service tool's input schema reaches the model; arguments that do not fit are refused with the validator's
  lines and counted, and an identical repeat ends the task; older answers drop their percept and a change is not
  started without room for the final read-back.
- A target your request names that the place does not show ends the task: "NAME" was not found in PLACE; nothing was
  changed. A change binds only to an exact or unambiguous match.
- "Done and checked" only when nothing else in a files or terminal place changed. A report lists what was done,
  whether the rest of the place was compared, and the undo that exists; the daily summary, the activity history and
  Presence count only checks made another way.
- An action cut off midway asks one question naming the operation and its place; confirming it reads the place back
  first and does only what is missing, under a fresh authority check.
- `nsf artifact preview` and `nsf artifact write`: something made, written into a file of yours, is revised later by
  a three-way merge that keeps your edits; an overlap refuses with both versions; a preview whose inputs changed is
  refused. A write needs a live files grant of that folder up to a persistent write; without one nothing is written
  and the refusal says why.
- Retiring a skill takes its episodes out of the worked examples and its reflex steps back out of the routing
  figures.
- The action harness gained a second stand-in (`--standin naive`) that takes arguments only from what the loop
  shows, frozen before the repairs, with its baseline.

Presence, console and Pocket (lanes p1a, p1b, w1):

- Answer forms read from a report's structure: revision, dispute and outcome; on the console also What if (a kept
  calculation) and What writing it would do (a kept preview). A malformed field gives the plain report.
- Presence readings carry a rising number, so a late one is dropped; Pocket looks more often for 30 seconds after a
  send.
- A stopped research says what it kept and offers Continue and Discard; an interrupted action offers Continue, read
  back first. A voice answer links to its report. Sleep's card shows the wake report's four headings.
- `nsf pocket own LABEL [--off]`: a paired family marked as your own follows all your tasks and reports, read only
  (no cancel of a console task, no action).
- A Pocket "pick up" no longer counts toward the family's 10 questions an hour.

Learning and Sleep (lane l1):

- A rollback leaves no residue: the candidate's open requests are closed and the restored parent has its own words.
- Unnecessary deferral is reported in search and test records and in the comparison harness, without changing any
  keep result.
- Sleep's learning stage takes the stop signal between variants.
- The wake report is grouped under four headings in `nsf sleep report`: reviewed, changed, needs your approval, still
  uncertain.
- The learning demo says what it shows on this tree and exits 0 only for that.

Checkpoints, first use and lifecycle (lane r2):

- A checkpoint holds the kept result files and the action captures under the same hash, and a restore replays every
  forget over them; Pocket's private database and certificate key are left out, said in words.
- Without a model, `nsf check` runs one offline example on a separate temporary individual and removes it; the
  installer and the setup plan say what runs here, what may leave, what is optional and what works at once.
- Tested: an interrupted `nsf setup` run again, a 0.7.0 individual upgraded through every migration with rollback
  from the safety copy, uninstall then setup keeping memory, low disk during a checkpoint.

Journeys and the website (lanes j1, j2, k4, s1):

- Acceptance journeys A, B and C (`python -m neuroscifi.acceptance.journeys DIR`) with a seeded generator of dated
  updates and an answer key the product never reads; five seeds each, on a stand-in model.
- Repairs found by the journeys: update triage reads the period a statement is about, matches a held item by its
  claims and wording, needs the same values for a copy and prefers your accepted item; every update a monitor's feeds
  listed is counted; What changed? names the earlier conclusion it judged against; "Pick up where we stopped" no
  longer takes an offer to review finished research as open work. After them, on a stand-in model with the answer key
  and checkers untouched: journey A 24 of 24 checks, B 18 of 18, C 13 of 13 and the three on one individual 10 of 10,
  on five seeds.
- The website's walkthrough, See Neuro at work, built outward from the unchanged brain hero: one recorded run
  replayed through the product's Presence and two recorded journeys through its revision and outcome forms, marked
  as simulated; on `get/`, an example to reproduce on your machine. Recorded again after the journey repairs.
- "No project" beside the ask box goes once the line says something other than a continuation or its card (it stayed
  after a report was opened, until the next Send).

Repairs after the reviews (lanes n3, f1, f2, f3, 2026-12-14):

- Acting (n3, stand-in only; the live effect is not measured): a named target counts only as whole words, so a part
  of a record's title no longer refuses a task whose target exists; every step call leaves a step or a counted
  refusal the model reads, and the harness records each call's outcome.
- Security review (f1): voice and Pocket cannot continue an interrupted action (only the owner on the console or the
  command line decides); a paired phone not marked as yours reads no knowledge through a resume card or the
  which-project question; a folder listing cut at its limit is never reported verified; a phone marked as yours
  follows your tasks and its own family's, never another phone family's; an artifact write checks its grant on the
  folder it writes to; the checkpoint message says it holds raw action captures and kept files.
- Code review (f2): update triage matches a held fact by the words its sentences share, not one sentence template; a
  year frames the period only when the value's clause is past; the same value in other words or another currency
  format confirms; a longer distinct name is another subject; a fact you stated keeps its period, so an older-period
  update stays one after you accept a correction. Voice says what changed and what is not settled, and a task's state
  in plain words. A question disputing what a finished research concluded keeps it as open work. What changed counts
  an earlier answer once and says when a monitor's listing was cut. Two writes to one file never remove each other's
  temporary file. A working memory that cannot be read is named in the report's limitations. Discard takes only a
  cancelled or failed research. Journey A's site replay recorded again: after the accepted correction the 2026
  deadline stays an older period and the earlier answer is counted once (the screenshots were not retaken).
- Architecture review (f3): saying "continue" never does an action again, whatever its state, and voice says it was
  an action; with no task in the conversation voice continues the one "Pick up where we stopped" would pick (one
  question when two are open), in the console's active project. The state card says what the task may do next: the
  live permissions over the places it acted in, with their highest risk and expiry, and whether an action can be
  asked for from here (console, Pocket, the command line and voice; a phone not marked as yours reads only that it
  cannot act). What changed says, from records, whether a draft was revised with your edits kept and how many things
  were sent since; a phone not marked as yours reads through it only what its own questions produced, none of your
  drafts or sends, and is no longer asked which project. An
  artifact write opens its folder once, never through a link; a voice reply to What changed goes when what it
  quoted is forgotten. Corrected: Pocket cannot start an action, but a request spoken to the console's own
  microphone can, within your permissions (your decision of 2026-12-14); `nsf nervous config set origins
  console,cli` takes voice out.

Approvals you can skip going forward (lane a1, the owner's request of 2026-12-14): every question your Neuro agent
asks before it goes ahead has a type, and while you have not chosen otherwise it offers "Skip the approval on these
going forward" (saying so when what it allows cannot be undone). Choosing it answers that question as approved and
saves the choice; the next question of that type is answered as approved and its record says "allowed by your standing
choice". Only you, on the console (Autonomy → Approvals, or the option on a question or a confirmation) or the command
line (`nsf approvals list|skip|ask`, `nsf resolve --skip-forward`, `skip` at `nsf sleep now` and
`nsf nervous trash empty`), can skip a type or ask it again; a phone cannot, and voice says it cannot. Grants, budgets
and refusals are unchanged, and continuing an interrupted action is always asked
([approvals](docs/guide/APPROVALS.md)).

Foresight (programme PREDICTIVE, 2026-12-14; off until you turn it on): a new package, `foresight`, records what your
Neuro agent expected at four points of an action (after a write, before a retry, at skill matching, before finishing)
and before each page research reads, and resolves each record once from what was later observed. While its mode is
not off, the nervous idle pass and Sleep's step `foresight.consolidate` turn finished records into a version on trial;
only `nsf nervous foresight adopt` puts one in use, and `rollback` returns to the one before. In mode active the fixed
rules read the record back once after an update only the service acknowledged, hold a repeat until a reading settles
it, skip a repeat a reading showed was not needed, and ask which view is authoritative when two views disagree; an
adopted version may also choose which view to read first, demote a reader in one place and hold back a skill under the
cues where it failed. Research reads a page from another origin sooner when every account read traces to one
announcement, and the report says so: "All three accounts trace back to one announcement. Independent confirmation is
still missing." Nothing changes a permission, how a result was checked, or a claim's label. Measured on a stand-in
model only, with no gain shown so far ([guide](docs/guide/FORESIGHT.md), [status](docs/foresight/STATUS.md),
[architecture](docs/foresight/ARCHITECTURE.md), ADR-147).

Foresight repairs (2026-12-14, after its registered comparison): what is learned can now change a choice (other views
read after one update count as evidence for reading them first, with no cost charged to them; the lookahead is
reachable; every decision point acts on its decision), and the evaluator puts the learned version in use. In a second
look on fresh tasks learning changed which view is read first in 27 decisions and no task's success (144 of 272 with
or without it). An error inside foresight no longer fails a task (foresight turns off for the rest of that task); "did
not land" is said only for an update of a named field; your answer to the views question must name a view exactly;
the announcer's own page never counts as independent; decisions left open are resolved unknown; a rollback retires the
versions built on the one rolled back. New: `nsf nervous foresight forget-place PLACE` (everything foresight holds for
one place) and `nsf nervous foresight mode active --explore RATE` (0 by default); the help text of `active` now says
what it does.

Schema migrations (the individual's database: version 33 on `main` before the candidate, 38 now; [migrations](docs/operations/MIGRATIONS.md)):

- 34: `web_task_premises`, what a finished task used and produced.
- 35: `web_knowledge` and `web_hypotheses` rebuilt as AUTOINCREMENT tables, so a forgotten number is never given
  again.
- 36: `web_projects`, `web_surfaces` and `web_update_classes`, for projects, resume and update triage.
- 37: `approval_choices`, your standing choices about approvals (added, never rewritten; a restore keeps them).
- 38: `foresight_decisions`, `foresight_refs`, `foresight_assoc`, `foresight_versions` and `foresight_corrections`,
  foresight's records, learned associations, versions and your corrections (empty until foresight is on).

New commands and routes: `nsf approvals`, `nsf resolve --skip-forward`, `nsf web whatif`, `nsf web ask --project`, `nsf explain --prediction ID` (with the cause),
`nsf artifact preview`, `nsf artifact write`, `nsf pocket own`, `nsf nervous foresight`; on the console `GET /api/web/resume`,
`POST /api/web/tasks/{id}/whatif`, `POST /api/web/tasks/{id}/discard`, `GET` and `POST /api/approvals`, `GET /api/artifacts/{id}/preview`; on Pocket
`research_resume`.

Known limitations of the candidate:

- The journeys pass on a stand-in model only, after repairs written against the same five seeds; no live model has
  run them ([journeys](docs/release/evidence/journeys/README.md)). Their planted updates use one sentence template
  per domain: journey A shows the fixture works, not general triage accuracy. Triage's limits are in the
  [register](docs/CAPABILITIES.md).
- No undo from a page: files an action removed come back with `nsf nervous trash restore ENTRY` only.
- "No project" is said only beside a continuation or a card, not at rest.
- No learning gain is shown. Real-model task success is low: in the one live run of the candidate (2026-12-13, the
  owner's model, 344 practice tasks) 27 and 24 of 172 succeeded in the two arms (14 to 16 %, against 12 to 14 % before
  the repairs), none was reported as checked when it was not, 2 changes were made but not verified, the service tasks
  that ran out of tokens rose from 36 to 78, and the named-target check refused 10 tasks whose target was there
  ([release record](docs/release/V1_RELEASE_RECORD.md) section 4).
- Nothing is verified on a real Mac Studio; the browser tests ran in Chromium, not WebKit.
- The `pages.yml` gate, a fetch by commit from github.com and a real source release need a push and are not checked.

The release binding and the version:

- `release/QUALIFIED.json` names the qualified commit and the sha256 of its source archive; it holds nulls until the
  release decision. `scripts/release/qualify.py <commit>` writes it, `--check` makes the archive again and compares,
  and `--asset DIR` writes the release asset. The sha256 is of the uncompressed `git archive` tar, which is the same
  bytes for a commit on every git; the gzip around it is not.
- The site's build stamps the installer from `release/QUALIFIED.json`. With a commit named, the installer fetches that
  commit by its id and checks `git rev-parse HEAD`; without git it downloads the archive of the release
  `source-<commit>` and checks its sha256 before anything is unpacked or installed; an install on `main` is moved to
  the qualified commit on the next run, and one with changes of yours is kept. `--ref` installs what it names and says
  "not the qualified build". With nulls it gets `main` as before and says "a development build". An archive install's
  marker holds the commit, not `main`.
- `INSTALLER_VERSION` is stamped by the build (the first 12 hex digits of the installer's sha256) instead of a
  hand-edited date; the zips stay byte-reproducible and are dated by the day of qualification (1980-01-01 before it).
- The installer's GitHub release also carries `install.sh` and `SHA256SUMS`; the qualified commit's archive gets a
  release of its own, `source-<commit>`, which is not counted as a download of the installer.
- `pages.yml` starts when `ci` completes for a push to `main` and publishes nothing from a commit `ci` has not passed
  (and nothing when the qualified commit has not passed it); the scheduled refresh of the downloads count stays.
  Unverified until a push.
- `nsf --version` prints the version and the installed commit ("unknown commit" when neither a checkout nor an archive
  marker names one); the setup record keeps the version and commit of the app that last ran `nsf setup`.
- The version is `1.0.0` (`1.0.0rc1` while it was a candidate), written once in `src/neuroscifi/__init__.py`; `pyproject.toml` reads it from there. The
  web and inference User-Agents name 1.0 (derived), and so does the open-webSearch patch script, which an existing
  patched open-webSearch install needs again (`npm ci`, then `npm run patch-ua`).
- Fixes: the operations runbook's link to the README's install section; the site's structured data names Linux and
  macOS (beta, Apple silicon); the guided page's terminal commands use the address the site is built for; the README
  says that `NeuroSciFi_Prototype.zip` carries the vendored TufaZip code with its MIT licence and notice.
