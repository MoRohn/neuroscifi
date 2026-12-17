# Owner decisions for the Day 1 development run

Asked from section 3 of `../uat-2026-12-16/EXECUTION_PROMPT.md`. Where they differ from a recommendation there, this file is newer.

| | Date | Decision |
|---|---|---|
| O-1 | 2026-12-16 | **Learning stays on by default.** Package 8 is to be more sophisticated: learning does not need an approval for every aspect, only for larger, potentially detrimental learnings. |
| O-1b | 2026-12-17 | **Learning is always on and autonomous.** "The Learning pieces, all four are integral to NeuroSciFi … at the core all must stay in-sync and always on. Autonomously, the NeuroSciFi system should handle these learnings and applications of each on its own and in the backend without need for human approval/awareness. This information could be summarized in trace context, simple messaging when learning was applied in the expandable context sections. Correct any rules, logic stating the opposite." Guardrails, compaction and ranking by time are wanted. Replaces O-1 where they differ: no learning asks. |
| O-2 | 2026-12-16 | Yes: actions change to the typed interface as the default once its gate passes. Otherwise they ship as a preview. |
| O-3 | 2026-12-16 | A phone stays paired: kept on the phone, sealed with a device key, after a threat review, with a device list and Unpair. |
| O-4 | 2026-12-16 | **No "Still" choice, ever.** A real, effective Reduce Motion option that tunes down the entity's movements and animations. |
| O-5 | 2026-12-16 | The release is **1.1.0**. |
| O-6 | 2026-12-16 | The owner finds a professional with the right knowledge. A review sheet is prepared for them; the release waits for their answer. |
| O-8 | 2026-12-16 | The owner's own phone is protected by the phone's own lock. Pairing says plainly what someone who holds the unlocked phone can see, and offers an extra NeuroSciFi code. Unpair ends access at once. |
| O-9 | 2026-12-17 | **The rules for actions must not block ordinary work.** "Current safety rules must be fixed, updated, and not result in a poorly functioning product like this result shows." Opened, in general and by code: running a script that the request names in an allowed folder (sandbox, no network); setting a named file executable or read-only (this decides D-V4); removing one record that the request names from a connected service, with the plain statement that it cannot be undone there; folders named by a pattern the request gives. Unchanged: no false "checked", nothing changed that the request does not cover, text that was read is never obeyed, trash and undo, the stop switch, protected places. |
| O-10 | 2026-12-17 | For this run only, the merge to main and the push go ahead without the complete test suite on the joined code and without the security review of the last changes. Both are open, not passed. |
| O-11 | 2026-12-17 | Version 1.1.0 is published without waiting for the professional's review of the help text (changes O-6 for this release). The owner does the security review and the user testing themself, after the release. All three are open, not passed; the help text stays marked as not reviewed. |

## Change after the freeze: criterion E1

E1 (gate R) read: "Every public statement about learning matches what is shown; no mechanism without shown benefit changes behaviour by default."
On 2026-12-17, after testing had begun and knowing that the second half was not met, the owner changed it (O-1b). It now reads: "Every public
statement about learning matches what is shown and claims no benefit that has not been shown; learning is on by default, stays within fixed
limits in code, never touches the never-list (safety, danger, medicine, honesty, permissions, privacy, sensitive traits, anything irreversible),
can be seen and undone, and forget reaches it."

The release decision reports both: the original E1 is NOT MET, because no benefit has been shown; the changed E1 is judged by its own words.
