# Finding a public document and using it on a computer

This development branch starts at `18d2032140af0bb5523319c469179c883152899e`. The installer for 1.1.5 contains the earlier research changes merged in `c1e07505` and the fixes through `b3f1f9e7`. It does not include this branch.

## Asking for an outcome

In the owner console, try “Find the CSV at https://raw.githubusercontent.com/mwaskom/seaborn-data/master/tips.csv where day = Sun.” Check the source and the sample in the answer. Then ask “Save it in my work folder on laptop.” Replace both names with the actual folder name and device label. Use `home` to explicitly name the home computer. A location such as “here” is insufficient.

You can also ask from Pocket, for example “… Save it in my work folder on laptop.” First run `nsf pocket own LABEL` on the home computer, and allow `pocket` in the folder grant. Type the request: a save spoken through a phone is not honoured. A phone not marked as yours stays read-only and is told what it needs.

For a PDF, ask for an exact term and its page numbers. “Open the one I just saved” uses the verified copy on the original recipient. If the source changes between turns, Neuro stops. Page numbers count from the first physical PDF page, including any cover. Search uses literal text, so scans, hyphenation and synonyms may be missed. If there is no match, the answer says so: “No exact match for “term” in the text of the N pages read.” The result stays partial. Up to 750 pages are inspected for a term, subject to time and text limits. An encrypted PDF that opens without a password is read, as a PDF reader would. One that needs a password stays closed. If its permissions forbid extracting text, you get the matching page numbers and no quotes.

A meeting packet needs a dated listing with a matching cover. The issuing body’s name must appear on the cover as a whole name: “Elm” does not match “Elmwood”. A revision check says what it found:

- Listing and cover both marked: “Marked revised.”
- Cover only: “The cover is marked revised; the listing does not say so.”
- Neither, when you asked: “No revision mark on the listing or the cover.”

If the listing claims a revision that the cover does not show, the result stays incomplete.

When a listing gives several files for the same meeting date, all are read before one is used. A withdrawn file (HTTP 404 or 410) is mentioned and set aside. The same bytes under two links count as one document. A revised cover supersedes an unrevised file. If two different packets cannot be told apart, Neuro asks which one to use. If one cannot be read, the result is incomplete. For a failed read, 404 or 410 is reported as “Nothing is published at this address”, and 401 or 403 as “The site refused this request”.

The body, the kind of meeting and the day come from your words only: “the March 3, 2026 special meeting of the Harbor Transit Authority”, “last Tuesday’s meeting”, “the next meeting”. Nothing is filled in from a familiar place. Relative days are read against the day you asked, in this computer’s time zone, and the answer says so. Neuro asks one short question when the choice changes the answer: two meetings on one day, a regular and a special meeting, two bodies with one name, a date that reads two ways, or a day’s difference that would pick another meeting. To answer, ask again in full: a follow-up such as “the special one” is not understood yet.

The answer says whether the listing gives one consolidated packet, separate files, or both. Separate files are counted against the listing (“3 of 4 listed attachments retrieved”), the missing ones are named, and the set is never called a packet or merged. Only files listed on the meeting’s own page are counted, not files on each agenda item’s page. A cancelled, postponed or rescheduled meeting is said and is not taken as the latest held meeting. An agenda or minutes are not offered as the packet.

“Latest” means the latest listed meeting on or before the day you asked. It compares the candidates on the listing reached. It cannot establish that every relevant archive was indexed.

For a local draft, ask “Help me fill out this form at PUBLIC_URL with Team = Blue, Day = Friday and stop before submission.” Use public, nonsensitive values. The draft stays in the task record. No fields are filled on the site, including forms that might autosave.

## Capability and evidence matrix

| Outcome | Required access | Evidence from this pass |
| --- | --- | --- |
| Read a public document, show the source, locate an exact term | Web enabled and retrieval permitted. Static reads precede optional sandboxed Chromium. | Live PDF probes on 15 hosts. Dynamic disclosures, date controls and pagination tested on controlled pages. |
| Find a packet from a listing or frame | Publicly readable links. Without a supplied link, the body’s own website must be the one its English Wikipedia article declares, and its front page must name the body or place. A search result alone never makes a site official. | Signed Pocket fixtures exercised redirects, revised and missing records. Raleigh remained incomplete. The 1.1.6 rules for any public body are tested on invented pages only; five development attempts on real sites found no packet (three refused the request, one timed out, one listing is filled in by scripts). |
| Continue a document task | Same active project and surface. Console and its microphone share a surface. Pocket uses the pairing family. | Follow-up, stop, source change, replay and isolation tests. A second authorized phone client read the result. No physical phone test. |
| Write a PDF or filtered CSV | Explicit owner request (console, command line, the console’s voice, or Pocket on a device marked as yours) plus a unique persistent files grant for that origin, folder and device. The receiver must allow the path. The home action sandbox must be available. | Six public datasets and six controlled transfers to a disposable signed recipient. Simulated sandbox availability. The Pocket save used a simulated phone and a recipient on loopback. No physical phone or remote computer test. |
| Open a PDF at a page | Separate reversible desktop grant for Okular including local-only and live-session permission, plus receiver opt-in. From Pocket: a device marked as yours, and a grant that names `pocket`. | Simulated D-Bus and accessibility state. Real Linux viewer and account unverified. |
| Draft labelled fields | One public form with uniquely matching visible labels | Local fixture, no autosave or submit requests. No test account or authenticated browser. |
| Start a request by voice or from Pocket | Web and Pocket research enabled where applicable | Owner voice and Pocket voice bridge tests used text input. Phone requests can retrieve evidence. From a device marked as yours, a typed request can also save the document where a grant names `pocket`. A phone cannot create, widen or revoke a grant. Microphone, interruption and physical pairing remain unverified. |
| Compare an installed release, inspect a timetable or navigate arbitrary settings | Existing release comparison, research or granted desktop paths still apply | No new end-to-end proof for these tasks, arbitrary app navigation, visual fallback, full paper interpretation or login handoff. |

## Setting up an authorized recipient

Use the existing [action permissions](../guide/ACTING.md) and an enrolled device. Check `nsf nervous devices`, `nsf nervous grants` and `nsf nervous mesh status` first. The mesh uses loopback, so separate hosts need an established authorized connection. These commands illustrate the scope for an existing directory and an enrolled label. Substitute the actual path and label. Only grant access you intend.

On the home instance, the first grant allows lasting changes to the directory. The second is optional and permits interaction with a live application. Only attest to local-only operation if the viewer is configured accordingly.

```sh
nsf nervous grant files /home/user/work --device laptop --up-to persistent --origins console,cli
nsf nervous grant desktop Okular --device laptop --up-to reversible --origins console,cli --local-only --live-session --yes-live-session
```

These two grants admit nothing from a phone. To allow your own phone, mark it on the home computer and add `pocket` to the grant’s origins. A folder grant made without `--origins` includes Pocket, so to exclude phones, name the origins without it, for example `--origins console,cli`. If you limited the `origins` setting with `nsf nervous config set`, `pocket` must be in that list too.

```sh
nsf pocket own LABEL
nsf nervous grant files /home/user/work --device laptop --up-to persistent --origins console,cli,pocket
```

Use this grant in place of the first one above: a save needs exactly one matching grant. For the viewer step, add `pocket` to the desktop grant the same way.

On the receiving account, authorize the folder independently. Omit `--okular` for files alone. Viewing requires a single active Okular window, either empty or showing this same document, session D-Bus, PyGObject and AT-SPI. The adapter never launches a process or types into the desktop.

```sh
nsf nervous mesh allow files /home/user/work --up-to persistent --level cli
nsf nervous mesh embody --okular
```

The recipient accepts at most 5,000,000 bytes in signed segments, verifies the digest and checks the format. It creates a private file under a digest-derived name, refuses an occupied name with different bytes and reads back the result. Identical content can be verified again. Public document bytes may remain in ordinary mesh request records. These checks do not guarantee a downloaded document is harmless. Never use this route for private documents. The viewer accepts only the most recently verified PDF in that recipient process. If focus, grants or document identity change, the result may be partial. On an uncertain save, inspect the destination before another request.

## Where the original request went wrong

On the released build the council request missed the conversation routing rule in `dialogue/door.py`. Direct submission became a quick lookup. Two unrelated encyclopedia pages yielded a completed research task. There was no document identity, destination or page for another turn.

Now the person’s request is parsed before generic action selection in `webcortex/orchestrator.py`. The task checkpoint carries the document goal, source digest and selected pages. `webcortex/navigation.py` uses the existing search registry, network gate, browser and retrieval budgets. A new document host or frame is a separately checked public read. Anonymous discovery has no access to a logged-in browser. `webcortex/assistance.py` calls the NERVOUS runner for action checks. `nervous/documents.py` and `mesh/embody.py` perform and verify the transfer. `nervous/viewer.py` checks the foreground process, document and page separately. Show and continue never repeat a write. Selecting the other result is limited to an identified pair of alternatives.

The console, CLI, voice bridge and Pocket can submit to the shared orchestrator. Presence consumes the research report. A model tool or explicit lookup has no permission to write. An explicit research mode can bypass the automatic document route. Existing grants for authenticated browsing remain separate. The evaluation did not establish all possible client combinations.

See the [before and after measurements, misses and replay commands](evidence/2026-12-24-assistance/README.md).
