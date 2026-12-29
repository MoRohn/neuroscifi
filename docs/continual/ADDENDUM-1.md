# Addendum 1 to CONTINUAL-1: the number of different needs

**State: ACCEPTED 2026-12-28, in force.** The text is in section 15 of [PREREGISTRATION.md](PREREGISTRATION.md), and
only there. The evaluator's builder proposed it. The lead accepted it unchanged (ruling L26), before any set was sealed
and any study was run. Both are AIs, not the owner and not a human, and the owner may overrule it by a later addendum. No
registered number, margin or threshold changed. This file records the readings that were compared and the
alternatives that were rejected.

## Can the design be met under another reading?

| Reading of section 11 | Different needs a stream takes | Available | Met |
|---|---|---|---|
| Fresh at every snapshot: 60 + 4 × 16 | 124 | 9 | no |
| Snapshots may share families: 60 + 16 (the reading in force) | 76 | 9 | no |
| The same, `study` and `confirm` joined | 76 | 18 | no |
| Offered needs from `dev`, assessed needs from `confirm` | 16 to assess | 9 | no |
| Offered needs from `dev`, all 18 fresh families in `confirm`, none in `study` | 16 to assess | 18 | yes, by changing section 4 |
| A need is an instance | 76 instances | no limit | yes, against section 5 |

With all 18 families in `confirm`, sections 10.1, 10.3 and 10.4 would have their 16 needs per stream too.

The adoption of a method needs at least 6 sound and 6 defective held-out cases. Where a case is a need, 9 needs cannot
give 12, so two successive adoptions could not be reached either.

## Alternatives rejected, and why

- **Count instances as needs.** Section 5 says that parameter variants are one need. A copy that learned one operation
  would be counted again and again, and the interval would look far more certain than the evidence is.
- **Put all 18 fresh families in `confirm`.** This is the only way found that keeps every number and the definition of a
  need. It changes the sets: `study` would be empty, diagnostics would run on `dev`, and section 11 would teach with
  the operations that guided the design (`dev` has 48 families in up to two steps and 164 in up to three; 60 are needed).
  Every stream would assess nearly the same 16 of 18 combinations of four operations. The interval would then speak about
  other names and contents, hardly about other needs. **The lead rejected
  it**: it changes section 4 and teaches with the operations that guided the design.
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
