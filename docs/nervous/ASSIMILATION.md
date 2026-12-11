# The nervous system: what was taken from other projects, and how

Each technology the programme studied (`.omc/handoffs/nervous/tech-research.md`, "[tech]" below) is either a real
adapter (the project's own code, behind the provider protocol, as an optional extra) or a native mechanism (the idea
rebuilt in the product's own code, cited). Nothing is copied. The vision model choice is in
`.omc/handoffs/nervous/vision/REPORT.md` ("[vision]"), the phone tooling in `.omc/handoffs/nervous/mobile/REPORT.md`
("[mobile]"). What each piece needs, and where it has run, is in `docs/nervous/COMPATIBILITY.md`.

## The six required technologies

| Technology | Kind | Module | Tests | Exercised |
|---|---|---|---|---|
| Agent-S | native mechanism | `nervous/organs/reflection.py`, `nervous/organs/grounding.py` | `tests/nervous/test_organ_reflection.py`, `tests/nervous/test_organ_grounding.py` | fixture (the real loop with a scripted model; evaluator worlds in headless Chromium) |
| Cua | adapter (`nervous-cua` extra) | `nervous/organs/cua.py` | `tests/nervous/test_organ_cua.py` | fixture only (a loopback fake replaying recorded driver answers) |
| OpenAdapt | native mechanism | `nervous/organs/demonstration.py` | `tests/nervous/test_organ_demonstration.py` | fixture (loopback pages in headless Chromium; a scratch workspace) |
| Stagehand | native mechanism | `nervous/organs/actioncache.py` | `tests/nervous/test_organ_actioncache.py` | fixture (five page variants in headless Chromium) |
| Mobilerun | adapter (`nervous-mobile` extra) | `nervous/organs/mobilerun.py` | `tests/nervous/test_organ_mobilerun.py`, `tests/nervous/host/test_mobile_live.py` | live on the practice phone (lane N4m) |
| Appium | adapter (`nervous-mobile` extra) | `nervous/organs/appium.py` | `tests/nervous/test_organ_appium.py`, `tests/nervous/host/test_mobile_live.py` | live on the practice phone (lane N4m); iOS not verified |

**Agent-S** (Simular; Apache-2.0 [tech 1]). Its packaged agent does not run on this machine as shipped (its OCR
dependency has no aarch64 wheel and its input library is X11 only [tech, summary table]), and it would bring a second
agent loop. Three of its mechanisms are rebuilt. S3's per-step "what changed" facts and its reflection agent become
`reflection.narrate` and `reflection.reflect`: code compares the percepts before and after an action and names the
situation (as expected, no effect, unexpected effects, expectation failed, not performed, unverified) with the
recovery rung it points to; no model is called. S2's narrative memory becomes `reflection.narratives`: whole
finished episodes of the same environment and plan verbs, told from the stored step rows, a success to follow and a
failure to avoid with its lesson; since the second security review (ruling R-16) a narrative names what changed but
never a value, and comes only from episodes of the same grant. Its mixture of grounders becomes
`grounding.confirm`: a point the vision level located acts only when it falls inside exactly one interactive element
of the structure percept (`agreed`), or on a
drawing surface and nothing else (`vision_only`, which the caller restricts); otherwise it is refused (`disagreed`).
Best-of-N rollouts are not taken: they need N copies of the starting state, which the owner's live machine is not.

**Cua** (trycua; the Cua Driver is MIT [tech 2]). An adapter, `organs/cua.py`: the desktop structure and input
levels inside a Cua computer, through the driver's MCP tools over Streamable HTTP on loopback, pinned to cua-driver
0.73.1 (the organ checks the version the driver reports). It is verified against recorded answers only; no Cua
computer has run here. Two limits: the driver's own transports are stdio MCP, a CLI over its daemon and an
in-process SDK, so the HTTP route needs a stdio-to-Streamable-HTTP bridge inside the computer (whether Cua ships one
is not verified); and the driver's telemetry must be switched off in the computer's image. Since lane N17 an
application grant may carry a Cua computer (`grants.DETAIL_KEYS["application"]` has `cua`, the computer's loopback
MCP URL, and `cua_secret`, the name of its bearer token in the owner's secret store; `nsf nervous grant application
... --cua URL --cua-secret NAME`), and the OSWorld adapter grants its computer that way. Cua Spaces (FSL-1.1-MIT),
`cua-som` and `cua-perception` (AGPL, OmniParser's old detector) are never installed.

**OpenAdapt** (MIT [tech 3]). Its recorder captures mouse, keyboard and video system-wide, and on Linux only under
X11 [tech 3]; neither fits. The idea kept is the demonstration as a source of procedures, with each action carrying
the element it acted on, and values turned into parameters. `organs/demonstration.py` records:
- in a web session, the trusted DOM events of the one granted page (clicks on controls, text entered, options chosen,
  a short list of navigation keys), each with the structure level's own descriptor of the element;
- in a terminal or files session, the operations the owner performs through the `cli` level.
Each value becomes a parameter slot with a redacted example; a password or otherwise sensitive field is never read,
and its slot names a secret. The record is `source: demonstration`, `provided_by: owner`, with only predicates that
pass on the final state.
**The boundary:** no desktop-wide capture, no screen or video recording, no keylogging (no character key is ever
recorded, only the field's resulting value as a parameter, and nothing outside the one page or the one workspace),
nothing recorded before `start()`, and nothing written by the recorder itself. The skills lane calls
`demonstration.validate(record)`, which returns the steps (in the skill body's step shape) or raises ValueError.

**Stagehand** (Browserbase; MIT [tech 4]). Its v4 SDK keeps its action cache on Browserbase's hosted service only
[tech 4], and the product's browser belongs to Playwright. The idea is rebuilt as `organs/actioncache.py`: an action
that verified is found again without inference, keyed by (origin, intention, descriptor digest), checked by predicate
when replayed, healed from its descriptor (role and name, then anchors) when the element moved or the page changed,
and evicted after one failure. The cache lives in memory for one task: there is no new table.

**Mobilerun** (formerly Droidrun; `mobilerun-core-local` MIT, the Portal app AGPL-3.0-or-later [tech 5]). An adapter
(lane N4m): the slim device layer `mobilerun-core-local` reads the phone's structure through the Portal app; the full
`mobilerun` agent package (a second agent loop, PostHog telemetry) is not used. The Portal is installed unmodified
from upstream by the owner, never bundled. Live on the practice phone [mobile].

**Appium** (Apache-2.0 [tech 6]). An adapter (lane N4m): element actions through UiAutomator2 on Android, the same
W3C interface that XCUITest gives for iOS on a Mac. Live on the practice phone [mobile]; iOS needs macOS, Xcode and
WebDriverAgent and is not verified.

## The other projects studied

**OpenCUA** (XLANG Lab; code and models MIT per its card [tech 7.1]). A family of computer-use models, a candidate
for local grounding. Not adopted: the vision lane measured the candidates and OpenCUA-7B was excluded as 15-35
points behind the chosen model on ScreenSpot-Pro [vision, "Exclusions"]. The chosen model is Holo-3.1-9B @
`bcd6a36a` (75.0 % on a 200-item ScreenSpot-Pro subset, 94.0 % on ScreenSpot-v2; Apache-2.0 per its card, with no
LICENSE file in the repository) [vision].

**UFO³ / UFO Galaxy** (Microsoft; MIT [tech 7.2]). A multi-device layer that turns a request into a task graph and
assigns each node to a device by declared capability. Reference only: the product's own devices, grants and routing
own that responsibility, and UFO's defaults are hosted models. Nothing of its code is used.

**UI-TARS** (ByteDance; UI-TARS-1.5-7B Apache-2.0 [tech 7.3]). Agent-S's recommended grounding model, and the
smallest permissive one. Not adopted: UI-TARS-1.5-7B was excluded as 15-35 points behind Holo-3.1-9B on
ScreenSpot-Pro [vision, "Exclusions"]; both of its repositories are archived [tech 7.3].

**OmniParser v2** (Microsoft; code CC-BY-4.0 [tech 7.4]). A detector of interactive regions plus a captioner, not a
grounding model: it says where controls are, not which one an instruction means. Its original `icon_detect` weights
are AGPL (Ultralytics YOLO); a later `icon_detect_v3` is MIT [vision, "Exclusions"; tech 7.4]. Not used; if it ever is,
only `icon_detect_v3`, pinned.

**Playwright** (Microsoft; Apache-2.0 [tech 7.5]). The product's own dependency (the `web-render` extra, 1.64.1): it
owns the browser pathway. The web structure and input levels, the demonstration recorder's web sessions and the
action cache's pages all run on the structure level's Playwright session; it is not an organ.

**Native accessibility** [tech 7.6]. The product reads accessibility trees itself rather than through a
framework: AT-SPI 2 on Linux (`levels/structure_atspi.py`, through PyGObject; dogtail is GPL-2.0 and only a
reference), the macOS AX interface (`levels/structure_ax.py`, declared and not verified), Android through the Portal
and UiAutomator (above), iOS only through XCUITest on a Mac (not verified). On Wayland, AT-SPI's screen coordinates
are unreliable, so the reader acts through Action and EditableText rather than by position.

## Call sites proposed for the loop and skills lanes

`nervous/loop.py` belongs to the loop lane and the skills code to the skills lane; these modules do not edit either.
Each line names the place and the exact call.

Wired by lane N17: 1 to 4 are in `nervous/loop.py` (the history and the step's tool answer carry `changed` and
`situation`; the narratives are bounded by `loop.NARRATIVE_ROOM`; with no structure percept at all a point counts as
`vision_only`; a cached entry's own predicates are not added to the step's, since they hold the value of the step
that stored them). 5 is reachable as `experience.demonstrated(record)`; nothing in the product records a
demonstration yet. 6 was done by lane N17 (R2). Since then the second security review changed 2 (the loop passes
`grant_id=`, ruling R-16) and 4 (a heal retargets only on exactly one unflagged entity); `grounding.confirm` gained
`not_before`, which the loop does not pass yet.

1. Reflection after each action (`organs/reflection.py`): in `Loop.conclude`, after `verify.verify`:
   `note = reflection.reflect(pending.before, after, verdict.verdict, effect.result, verdict.unexpected)`, and the
   history entry gains `"changed": note["facts"][:3], "situation": note["situation"]`.
2. Narrative memory (`organs/reflection.py`): in `Loop._run`, beside `self.examples = experience.examples(...)`:
   `self.narratives = reflection.narratives(self.db, self.env.kind, self.verbs(), k=2)`, and the step prompt's
   content gains `"narratives": self.narratives` (untrusted data, as the worked examples are).
3. Grounding agreement (`organs/grounding.py`): in `Loop.attempt`, after `op = self.s.providers[level].ground(...)`
   when `op.level == "input"` and `op.args["located_by"] == "vision"` (a vision point; a phone's tap at a control
   of its own structure also carries `x` and `y` and is not one):
   `op, word = grounding.confirm(op, structure_percept)`, `structure_percept` being the latest structure-level
   percept of the same environment. `disagreed` (op None) continues the routing loop as a refusal at that level;
   `vision_only` is proposed to act only when the operation's risk class is `observe` or `reversible`
   (`vocab.RISK_CLASSES`), so a lasting change never rests on a point the structure cannot confirm.
4. Action cache (`organs/actioncache.py`): `self.cache = actioncache.ActionCache()` in the loop's constructor; in
   `Loop.attempt`, before `ground` at the structure level and only when the model named no target,
   `hit = self.cache.replay(actioncache.origin(self.percept), intention, how, self.percept)`, and when `hit` is not
   None, `target = hit.handle`; in `Loop.conclude`, after `verify.verify`, `self.cache.confirm(hit.key,
   verdict.verdict)` for a replayed step and `self.cache.store(actioncache.origin(pending.before), pending.intention,
   op.how, op.target, pending.before, pending.predicates)` for a verified one.
5. Demonstrations (`organs/demonstration.py`), for the skills lane: `steps = demonstration.validate(record)` on a
   record made by `WebRecorder(provider, env).start()` ... `.stop(objective, verb)` or
   `WorkspaceRecorder(env, context).do(...)` ... `.stop(objective, verb)`; the steps go beside verified episodes in
   the alignment of SPEC 11.2.1, marked `source: demonstration`, `provided_by: owner`.
6. Cua grants: built by lane N17. `grants.DETAIL_KEYS["application"]` has `cua` (the computer's loopback MCP URL)
   and `cua_secret` (the name of its bearer token in the owner's secret store), so `organs/cua.py` can be granted,
   and OSWorld's adapter no longer reports its tasks as blocked for that reason.
