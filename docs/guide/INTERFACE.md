# See it in action

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

All screenshots come from the real console and Pocket on seeded scratch instances ([how they are made](../assets/screenshots/README.md)) and follow your light or dark setting; the picture under the header lays three of them in drawn device frames. The interface calls the computer that runs NeuroSciFi "your machine", whichever machine it is (the menu entry **Your machine**, "Paired with your machine"), and the one you talk to "your Neuro agent"; this README quotes its words as it shows them.

**One entity, one menu.** The console and Pocket share one shell. The header holds the brain emblem (it returns to Presence), the small entity on the pages where it is not in the page itself, a chip that lights up while something needs you or a microphone, camera or sensor is on, and the menu button. The menu is compact and searchable (`Ctrl K`, `⌘ K` or `/`) and lists every page under four groups (the console): Presence, Workspace, Mind and System. There is no permanent sidebar. Every older address still opens the page that holds it. The console's Research page holds the ask box, the report and the research history; the web settings are on **Privacy and web** and provider health and the language model's state on **Overview** (both under System), and the topics your Neuro agent re-checks on a schedule have a page of their own, **Monitors** (under Mind). Research history is a quiet list, newest first: each question, then on a quieter line its state, the time it was asked (UTC), where it came from and the kind of research, then its buttons (Open, Cancel, Resume or Run again); a list that holds the newest 100 says so.

**One place to ask.** The console and Pocket have the same ask box, on Presence and on Research: a field, a microphone icon and Send, always in the same places, and nothing else. There is no kind of research to choose in the ask box. For a typed question your own model reads it and picks one: a quick lookup, a check of a claim, a comparison, a thorough look, what studies show, software facts, what changed, or keeping you informed. Simple wording rules pick instead for a spoken question, when the model is off or does not answer in time, and when the question holds private details (it is then not shown to the model) or is already being researched. On the console, the line that says your question is queued names what it picked. What happens to your question (queued, a question back to you, a refusal and what to do about it, or on a phone that it waits there until your machine can be reached) opens above the box, so the box and the entity stay where they are.

**One line for the question you follow.** While a question runs, one line by the ask box follows it, on the console and on Pocket alike: the step (for example "2 of 4"), one small mark for each page read, **Details**, **Open** and **Cancel**. It follows the question you sent, continued or resumed on that page, or the report you opened; a question from another device, a monitor or sleep never takes it over. On the console the stage's name is the entity's word while the entity shows that question; on Pocket the line names it too; either way a screen reader hears each stage once. **Details** opens in place: the stages (done, in progress, not reached), the searches and pages so far and, on the console, where the question was asked, the kind of research with why it was chosen, and the budget; on Pocket it also holds which device drives the research and its hand-off, and an offer to hand the research to this device comes up on the line by itself, with **Accept hand-off**. Where there is little room (a phone held sideways, the keyboard open, large text) the line takes one row: the step, Details and Cancel stay on it, and the marks move into Details. When the question ends, the line keeps its outcome and what you can do next (Open, Resume or Run again, Continue on Pocket) until you send another question or open another report.

**An answer in the form that fits it.** A finished report opens with its answer drawn by what kind of answer it is: for a claim you asked to check, the verdict first; for a comparison, on the console, a table with one row per aspect (an empty side says in words that the sources read say nothing about it); a short answer; findings, each with its cautions in words; or an answer from a saved copy, which says it was not checked now (on the console with **Research this on the web now**). A sentence that rests on one source says so. With the answer stand one line on how far to trust it and every caution that changes its meaning, in words; of the milder ones three are shown, and the rest wait behind one button only when the report below says them too. Everything the report showed before follows, in the same order, so for now the verdict and the comparison appear twice. A form is used only when it cannot say more than the evidence does. When no language model wrote the answer, when the evidence is weak, when any sentence of the answer rests on a claim that is disputed, not established or not evaluated, when there is too much to fit, or when something the form needs is unknown, the report keeps its usual order, with the trust line and the cautions under its answer (so even a claim you asked to check can open as the usual report); when anything cannot be drawn safely, the report is shown exactly as before. On Pocket a comparison is shown as the report as before, without a table.

The microphone icon:

- **On the console** it switches to voice mode.
- **On a phone or tablet where your machine offers voice** it switches to voice mode too.
- **On a phone or tablet where it does not**, but the phone or tablet can turn speech into text by itself, it writes what you say into the field, and a second tap stops it. Where neither works, there is no microphone icon.

Where voice is offered but cannot work here (your machine's speech recognition is not running, the voice session is set to text only, or the browser blocks the microphone), the icon is shown crossed out, and a tap opens the Voice page, which says why. On the console the icon shows this once the Voice page has been opened. **Type instead** on the Voice page switches back with your draft kept; the microphone is never on before you tap.

**How well it chooses.** On 160 test questions it was not tuned on, the model's choice matched the reference labels for 67.5 % of them, against 40.0 % for the wording rules. The labels were made by two reviewing models with a third settling their disagreements, not by people, and the measurement was made on one machine with one model. Two weak points: it picks a larger kind than needed more often than the rules do (12.5 % of questions against 5.6 %; a goal set beforehand and missed), and it is right on fewer plain quick lookups (46.2 % against 88.5 %), often reading a question about a current state as "what changed". `nsf web config --set kind_choice=false` switches the model's choice off. Details: [ADR-109](../architecture/ARCHITECTURAL_DECISIONS.md).

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/entity-alive-dark.webp">
  <img src="../assets/screenshots/entity-alive-light.webp" width="360" alt="The Presence entity morphing through 22 compositions in a shuffled order, each named under it: disconnected, responding, thinking, present, error, reading, experiment, execution, researching, waiting, exploring, construction, computing, recovering, growth, resting, ideation, asking, discovery, exploration, listening and achievement">
</picture>
<br><sub><b>The entity, alive.</b> One figure morphing through every composition a real state can draw (22 of its 23), in a shuffled order, drawn by the production interpreter and renderer; in each activity it holds or uses that activity's object. In use, its state is what your Neuro agent is really doing; here the gallery's test harness sets it.</sub>
</p>

<table>
<tr>
<td width="62%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/console-research-dark.png">
  <img src="../assets/screenshots/console-research-light.png" alt="Owner console, Research: a header with only the brain emblem and the menu button; the heading Research with Refresh; the Presence entity in a column on the left, reading a book, with the words Reading sources; beside it the finished report of the question Is it true that the Zephyr compiler version 4.2.0 was released?, marked Live and Check a claim, with a model-written answer whose sentences carry citations and the claim state C1: Supported; at the bottom the ask box (the field Ask anything…, a microphone icon and Send), and above it the line Completed with that question, Details and Open">
</picture>
<br><b>Owner console · Research.</b> The entity stays beside the work, here reading sources for the next question. The opened report names the kind of research that was picked and shows the model-written answer with citations and each claim's verification state; the knowledge gaps and the quoted evidence follow further down the page. The ask box stays at the bottom; the line above it follows the report you opened.
</td>
<td width="38%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/pocket-phone-dark.png">
  <img src="../assets/screenshots/pocket-phone-light.png" alt="Pocket on a phone, the Presence page: the brain emblem and the menu button at the top, the Presence entity large in the middle reading a book, with the words Reading sources, and at the bottom the ask box (the field Ask anything…, a microphone icon and Send) with the line Reading, 2 of 4, Details, and the buttons Open and Cancel research">
</picture>
<br><b>Pocket on a phone · Presence.</b> The entity above the ask box, in thumb reach, while your machine reads. The line above the box follows the phone's question; its stages and counts open from Details.
</td>
</tr>
<tr>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/voice-dark.png">
  <img src="../assets/screenshots/voice-light.png" alt="Console Voice page, top part, during a text-only voice session: the heading Voice, the Presence entity large in the middle, reading a book, with the words Reading sources, and under it the session controls Microphone off, End voice session, Turn microphone on and Mute speech, the line saying speech recognition and speech output are ready, Research: reading sources, and the mode choice with Text only chosen; at the bottom the button Type instead">
</picture>
<br><b>Voice.</b> The entity at the centre of a voice session, here reading sources for a typed question. Speak or type; the same research path answers, and every reply says how it was made. <b>Type instead</b> returns to the ask box.
</td>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/pocket-tablet-dark.png">
  <img src="../assets/screenshots/pocket-tablet-light.png" alt="Pocket on a tablet, Research: the Presence entity in a band under the header with the words Present and ready; Refresh questions, and What your Neuro agent is doing: no research is running; the finished report of What is the latest version of the Zephyr compiler?, its answer opening with one line on how far to trust it (the evidence was not enough; 4 sources read, 3 cited) and its cautions in words, then the model-written answer with citations, Supported; at the bottom the ask box (Ask anything…, a microphone icon and Send) with the line Completed with that question, Details and Open">
</picture>
<br><b>Pocket on a tablet · Research.</b> A linked tablet follows the phone's questions and opens their reports, with the entity in a band above them and the same ask box at the bottom. The answer opens with how far to trust it and the cautions that change its meaning.
</td>
</tr>
</table>

Still to come in this redesign: the entity gliding between its places and turning its attention to the answer (today it changes place at once), and the other settings pages regrouped (the Research page's settings have moved, as said above). Also not built yet: small variations in how the entity rests, and a map of how an answer's evidence connects. Marks beside the entity for the subject of a question (mathematics, software) were built and measured but not shipped: a list of words could not tell a subject safely ([status of this work](../living/STATUS.md)).

The shell's architecture is in [docs/ui/PRESENCE_ARCHITECTURE.md](../ui/PRESENCE_ARCHITECTURE.md) and its sizes in [docs/ui/RESPONSIVE_SPEC.md](../ui/RESPONSIVE_SPEC.md); the shared design system, the cross-device audit and a before/after gallery are in [docs/ui](../ui/DESIGN_SYSTEM.md). The entity's character rules (the creature, its twelve scenes with their objects, its sizes and what it never has) are in [docs/presence/CHARACTER.md](../presence/CHARACTER.md), and the measurements of the interface before this work in [docs/living/BASELINE.md](../living/BASELINE.md).
