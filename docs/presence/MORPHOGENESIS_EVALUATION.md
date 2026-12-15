# Judging the living body: a protocol for people

Status: **prepared, not run**. No result exists. Nothing in the product or its documents may quote one until it does.

**Question.** Do people who do not know which is which find the new figure more fluid, responsive, continuous, fitting
and lifelike than the old one, without finding it more distracting?

**People.** At least 16 who did not build it. Ask about motion sensitivity first; anyone who reports it is not shown
moving material.

**Material.** `scripts/ui/morph_capture.py --web before=<web folder of 7f3d4163> --web after=<web folder under test>`
plays both versions through the same ten scenarios. Record its page at 60 frames a second at 272 px, light theme, 20 s a
clip, without the word under the figure. Use the seven scenarios in which both versions have something to show: idle,
conversation, reasoning, research, uncertain, together, unseen.

**Procedure.** One pair at a time, side by side or one after the other, left/right and first/second drawn at random per
person from a recorded seed. The clips are named by a random code; whoever runs the session does not know the key. Then:

1. Which one moves more fluidly? Which responds more to what happens? Which stays the same individual throughout? Which
   looks more alive? Which would you rather have beside your work? (left, right, no difference)
2. For each clip alone: how distracting is it, 1 to 7? Does anything look like a fault? Where?
3. **Fit** (new version only): shown one clip and four questions, one of them the question that was being worked on, pick
   the one it belongs to. Chance is 25 %. Run once with expressions from the meaning, once from the wording.

**Decided before anyone looks.** The main measure is the share preferring the new version on "more alive", over people
(each person's share across scenarios), tested against one half with a two-sided sign test at 0.05. It counts as better
only if that holds **and** the median distraction is not more than one point above the old version's. All other answers
are reported as descriptions, the ones that go against it included. Leave out a person only for not finishing.

**Report** the number of people, every question's counts, the seed, both commits and the recordings' checksums.
