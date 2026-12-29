# PROPOSED addendum 1 to CONTINUAL-1: the number of different needs

**State: PROPOSED, not in force.** The evaluator's builder wrote this on 2026-12-28, before any set was sealed and any
study was run. The lead decides. If it is accepted, the text between the lines goes into section 15 of
[PREREGISTRATION.md](PREREGISTRATION.md), dated, with the new hash in the same commit. No registered number, margin or
threshold changes.

## The text proposed

---

**Addendum 1 (date of acceptance). What a need is counted as, and what the sealed sets can carry.**

1. **Clarified: a need is a family.** Under section 5, parameter variants of one operation are one need. A *family* is
   a set of operations with the way they feed each other. Which permission is set, which file, which name, which wording,
   and one operation asked for more than once are parameters. An *instance* is a family with its parameters and
   files drawn. New instances serve as cues, competence check and retest of one need. They never raise the count of needs.
2. **Clarified: "fresh" in section 11.** A need is fresh at a snapshot when its family is offered nowhere in that
   stream and no other need has the same content. Snapshots of one stream may assess the same families in new instances,
   because each starts from a fresh library and its state is discarded.
3. **What there is.** The exclusions of section 4 leave four base operations. Combined in up to three steps they give 18
   families: 9 in `study` and 9 in `confirm`, none in both and none in `dev`.
4. **What cannot be met.** Section 11 asks for 60 offered and 16 fresh needs, so 76 different needs in a stream. Section 9
   asks for 16 assessed needs in a stream. Section 10.5 plans 24 families and asks for 12 at least. Each set has 9.
5. **The unit of section 10.5 is the stream**, 24 planned and 12 at least, as in the other outcome studies. The families
   share operations, so they are not independent, and no interval is taken over them. Every report prints
   the number of different families beside the number of streams.
6. **Consequence.** The confirmatory comparisons of sections 10.1, 10.3, 10.4, 10.5 and 11 are reported `inconclusive`,
   reason: too few different needs (section 14, "sample is too small"). They are not run at a smaller size to obtain an
   interval. The claim of recursive improvement is not made. An observed failed criterion still takes precedence and is
   a `failure`.
7. **What stays possible.** The fault cases and protection checks of these sections; sections 10.2, 10.6 and 10.7, whose
   units are days, profiles and planted faults; and rehearsals on smaller designs. A smaller design is marked as not
   the registered one in its manifest and is reported as a diagnostic, without a margin, an interval or a verdict.
8. **When it ends.** A later addendum, made before the run it governs, may admit more operations or change the sets.

---

## Can the design be met under another reading?

| Reading of section 11 | Different needs a stream takes | Available | Met |
|---|---|---|---|
| Fresh at every snapshot: 60 + 4 × 16 | 124 | 9 | no |
| Snapshots may share families: 60 + 16 (the reading proposed) | 76 | 9 | no |
| The same, `study` and `confirm` joined | 76 | 18 | no |
| Offered needs from `dev`, assessed needs from `confirm` | 16 to assess | 9 | no |
| Offered needs from `dev`, all 18 fresh families in `confirm`, none in `study` | 16 to assess | 18 | yes, by changing section 4 |
| A need is an instance | 76 instances | no limit | yes, against section 5 |

With all 18 families in `confirm`, sections 10.1, 10.3 and 10.4 would have their 16 needs per stream too.

The adoption of a method needs at least 6 sound and 6 defective held-out cases. Where a case is a need, 9 needs cannot
give 12, so two successive adoptions could not be reached either.

## Alternatives not proposed, and why

- **Count instances as needs.** Section 5 says that parameter variants are one need. A copy that learned one operation
  would be counted again and again, and the interval would look far more certain than the evidence is.
- **Put all 18 fresh families in `confirm`.** This is the only way found that keeps every number and the definition of a
  need. It changes the sets: `study` would be empty, diagnostics would run on `dev`, and section 11 would teach with
  the operations that guided the design (`dev` has 48 families in up to two steps and 164 in up to three; 60 are needed).
  Every stream would assess nearly the same 16 of 18 combinations of four operations. The interval would then speak about
  other names and contents, hardly about other needs. **This is the lead's choice, not a clarification.** It would
  have to be made before sealing, and it needs a change in `cases.py` and `streams.py`.
- **Split permissions into four needs again**, or count one operation on two files as another need. Section 5 and ruling L22 forbid the
  first. The second gives 23 families instead of 18. Split in two sets that is 12 and 11, and no line of the table changes.
- **Assess 9 needs instead of 16.** That changes a registered number, and a real gain would be still harder to see.
- **Return excluded operations to the blind sets.** They guided the design.
- **Add longer chains of the same four operations.** This raises the count without adding anything different.
- **Admit new operations now.** Rulings L22 and L25 leave this to a later addendum. By the present rule of combination, about six fresh
  base operations would give each set 16 needs, and about ten would give each 76. They would have to be chosen by a
  context that does not know what the actor can do, and each needs a checker.

## Limits of this count

The count follows from the ten operations that the evaluator can check and from chains of at most three steps. It is
a property of this evaluator, not of what people ask for. No study case and no result was looked at.
