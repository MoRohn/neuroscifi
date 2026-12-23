"""The feature-parity inventory (Project PRESENCE, work package 1A, hardened after the critics' findings F1 and the
re-check): docs/ui/feature-parity.json lists everything the console, Pocket, the phone setup page and the Presence
gallery let a person do, tell a person, hold a person to, or tell a person to do after a failure, as they were before
the redesign, and the live regions through which a screen reader is told what happened.

Two kinds of check keep it honest. The completeness checks fail when a page gains an element id, a live region, or a
server gains an address, that no row accounts for; every file a row cites is product code under src/neuroscifi/, and
what a row says the code writes (words, a limit's value, a scripted control's name) is checked against that file. The
parity gate compares the inventory with docs/ui/feature-parity.baseline.json, frozen from commit dc64085: it fails when
a row, a control (with or without an id), an address, a live region, the words of a disclosure or recovery sentence,
where focus goes after a failure, or the value of a limit leaves the record. One entry in `owner_approved_changes`
excuses exactly one such difference (a row, a field and, for controls, scripted controls, addresses and live regions,
the one item), and only when it cites a decision recorded in `owner_decisions` whose scope (`fields`, `rows`) holds
that field and that row, and that this file pins (OWNER_DECISIONS_PINNED), so a new or widened decision is an edit of
this test in review. Words, capability sentences and control names that changed by the product's name only
("NeuroSF" where the baseline says "NeuroSciFi") pass without an entry: allowed by the owner's identity directive of
2026-12-02. Growth shows too: an id newly listed as structure needs an approval, the visible words of each page are
pinned (`page_words`, with the sentences in docs/ui/feature-parity.pages.json), and a disclosure's `shows` (when it
is visible) may not change from its value at dc64085 without an approval. The gate is itself tested: each
`test_gate_*` breaks a copy of the inventory in one way and checks that the gate reports it. Pure Python; no browser
and no server.

What this cannot prove (FEATURE_PARITY.md says so): that a control still works or is still visible. Each row's
`check` names the browser test that will exercise it; the final validation (work package 7A) fails while one is null."""
import collections
import ast
import copy
import datetime
import functools
import hashlib
import html
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from neuroscifi.console import server as console_server
from neuroscifi.pocket import server as pocket_server
from neuroscifi.voice import http as voice_http

ROOT = Path(__file__).resolve().parents[2]
INVENTORY_FILE = ROOT / "docs" / "ui" / "feature-parity.json"
BASELINE_FILE = ROOT / "docs" / "ui" / "feature-parity.baseline.json"
PAGES_FILE = ROOT / "docs" / "ui" / "feature-parity.pages.json"
INVENTORY = json.loads(INVENTORY_FILE.read_text())
BASELINE = json.loads(BASELINE_FILE.read_text())
PAGES = json.loads(PAGES_FILE.read_text())
MARKDOWN = (ROOT / "docs" / "ui" / "FEATURE_PARITY.md").read_text()
ROWS = INVENTORY["destinations"]
APPS = ("console", "pocket", "setup", "gallery")
AUTH = {"owner-loopback", "family", "none"}
PRIVACY = {"mic", "camera", "sensing", "network", "push", "memory-write", "forget"}
KINDS = {"destination", "disclosure", "limit", "recovery"}
WORDED = {"disclosure", "recovery"}   # kinds whose `words` are checked against the code and frozen
FIELDS = {"id", "app", "kind", "current", "label", "capability", "note", "controls", "scripted", "api", "auth", "privacy",
          "cli_only", "target", "check"}
EXTRA = {"destination": set(), "disclosure": {"words", "beside", "shows"}, "limit": {"value", "unit"},
         "recovery": {"words", "focus_after"}}
SRC = "src/neuroscifi/"
# The source folders of each app: its own web folder and the voice, Presence and made-things folders its pages load.
APP_SOURCES = {"console": ("console/web", "voice/web", "presence/web", "artifacts/web"),
               "pocket": ("pocket/web", "voice/web", "presence/web"), "setup": ("pocket/web",),
               "gallery": ("presence/web",)}
LIVE_FOLDERS = ("console/web", "pocket/web", "voice/web", "presence/web", "artifacts/web")
BRANCH_POINT = "dc64085"
# The baseline's own digest, pinned here too: regenerating the baseline means changing this line, in review.
BASELINE_DIGEST = "2e3ace9564432a6c490a73e56bbc994776930fb2fd3a5590c33092638c899a6d"
IDENTITY = "IDENTITY-2026-12-02"
# The owner's answer O27 (2026-12-03): the privacy sentence leaves the ask box for a settings page, on these two rows.
PRIVACY_SENTENCE = "O27"
PRIVACY_SENTENCE_ROWS = ("console.disclose.ask", "pocket.disclose.research")
# The owner's Project PRESENCE directive (2026-11-30, .omc/handoffs/presence/DIRECTIVE.md), section 8 and the
# Presence-mode lists: no permanent sidebar, one compact menu. It excuses the console's sidebar list leaving console.nav.
PRESENCE_NAV = "PRESENCE-NAV"
# The same directive for Pocket (package 3C): its row of section links leaves; the menu carries the same links, and the
# two that had ids (Research #navresearch, Voice #navvoice) keep them on the menu's entries, outside the page's markup;
# the link Sense gets no entry, which would open the same page as Field session (the directive's "Avoid redundant
# navigation mechanisms that perform the same function.").
PRESENCE_NAV_POCKET = "PRESENCE-NAV-POCKET"
# The owner's words of 2026-12-04 (package ASK-A): the ask box much more simplified in all versions and the "kind of
# research" selector removed. In the console the selector askMode goes; the form's other ids are built by the one shared
# ask box (presence/web/ask.mjs), so they leave the page's markup. Package ASK-B extends it to Pocket: #researchmode
# goes, Submit's hint #researchsubmithint goes (ASK-A D5), and the form's other ids and #researchmsg are built by the box.
ASK_SIMPLE = "ASK-SIMPLE"
ASK_SIMPLE_ROWS = ("console.research.ask", "console.disclose.ask-anyway", "console.recover.ask-empty",
                   "console.recover.ask-private", "console.recover.ask-bytes")
ASK_SIMPLE_BUILT = ("askForm", "askObjective", "askCount", "askStatus", "askBtn", "askDisclose", "askDiscloseRow")
POCKET_FORM = "pocket.research.ask"
POCKET_RESEARCH = "pocket.research"
# pocket.recover.offline-wait: its capability said "beside Submit", which Pocket no longer has (fix round 1 of ASK-B, C10);
# pocket.share-target: its capability said "review and submit" (fix round 2 of ASK-B: no "Submit" a person reads or hears)
ASK_SIMPLE_POCKET_ROWS = (POCKET_FORM, POCKET_RESEARCH, "pocket.recover.private-device", "pocket.recover.private-spark",
                          "pocket.recover.offline-wait", "pocket.share-target")
ASK_SIMPLE_POCKET_BUILT = ("researchform", "objective", "objectivecount", "researchsubmit", "researchmsg")
ASK_SIMPLE_GONE = ("askMode", "researchmode", "researchsubmithint")   # the two selectors and Pocket's Submit hint
# The owner's own words of 2026-12-04, whole: ASK-SIMPLE is confirmed by its heading in OWNER_DECISIONS.md (as O27
# is), and these words must be in that file and in the decision's summary, word for word (white space collapsed).
ASK_SIMPLE_WORDS = ("As you continue the work on PRESENCE for all device UIs, make sure the ask box is much more "
                    "simplied in all versions, include a microphone icon for switching to/from voice mode. And make it "
                    "all less clunky and the 'kind of research' selector should be removed and the model/system should "
                    "automate and select automatically.")
# The owner's answers of 2026-12-04, evening (ASK-ANSWERS in OWNER_DECISIONS.md): to O18, where Pocket's Dictate goes,
# and the ask box's default text. Package ASK-B folds Pocket's Dictate button into the microphone icon.
ASK_ANSWERS = "ASK-ANSWERS"
ASK_ANSWERS_WORDS = ("Should fold into the microphone icon and be same layout/design to console for conformity in UI "
                     "across devices")
ASK_ANSWERS_TEXT_WORDS = ("Also need to make a minor update to the chat input/ask box default text. Switch from current "
                          "text to 'Ask anything...'")
# Each decision's own sentences of the owner, all of them (fix round 1 of ASK-B, C11: a decision may hold several)
# The owner's words of 2026-12-05 (package W): the one a person talks to is "your Neuro agent" until a name is chosen
# (AGENT-NAME), and the interface is no longer tied to one machine: the computer is "your machine" (MACHINE-WORDS, the
# word confirmed by the owner on 2026-12-07).
AGENT_NAME = "AGENT-NAME"
AGENT_NAME_WORDS = ("The wording referred to here and in general when talking to or about the AI Agent entity should be "
                    "simplified and default branded as 'the/your Neuro agent'. The entire NeuroSciFi system and entity "
                    "'identity' name should have a more customizable and learned process/customized setting that allows "
                    "users to fully customize and chose a standardized/identity 'Name' for their Neuro agent. It should "
                    "be something they can chose/decided in the setup and have optionality to change/customize later in "
                    "their usage of NeuroSciFi.")
MACHINE_WORDS = "MACHINE-WORDS-2026-12-05"
MACHINE_WORDS_WORDS = ("The product's own interface should change too with these latest updates to make the system more "
                       "or less, less tied to a Spark device. While new devices that are compatible with system will "
                       "surely be created and sold in the near future and present.")
# What each AGENT-NAME or MACHINE-WORDS approval lets in, exactly, as the digest of the new value (package W, as
# ASK_SIMPLE_NOW does for ASK-SIMPLE): the row's words, the new name of the scripted control the approval names (the
# old name is its item), or the disclosure's `shows` (one fold, renamed). An approval counts only while the row holds
# that value, so it never excuses a later change of the same field. Regenerate a line only with the change it excuses.
# The cross-device pairing request covers only these specific instruction and label changes.
PAIRING = "PAIRING-2026-12-23"
PAIRING_NOW = {
    ('setup.recover.not-trusted', 'words', None):
        "2e4e46412a0bbb515052bde7d84952e437068532b60ec8407d3addd489a6bdf5",
    ('console.nav', 'scripted', 'Add a phone'):
        "5469d968624a7e5d1dc6e7c114917a4a8d0409d7a4f7d9b211740395422a0fdc",
    ('console.phones', 'scripted', 'Check it is really your Spark (optional)'):
        "a3274f64029ba9b7f6cfb44b32194eebce74d0f1a54a592bfb490522f7d4b58c",
    ('console.phones.manual', 'scripted', "Can't scan the codes?"):
        "1668a5d3243e8d7da475485ae6b1cb66478977a0ea6f76e1fcf868b06f6aff1e",
    ('console.phones.manual', 'scripted', 'Adding a tablet or a second phone to the same family?'):
        "381448a2b6bd6687918f3242f8c6c305d42ba9148623fc6306525b92ad452dc2",
    ('console.disclose.phone-fingerprint', 'shows', None):
        "9823cfea5f15e2a39d5bb0fd16e3c06952c9b6328414b048511adc2db794c11b",
    ('console.disclose.linked-share', 'shows', None):
        "d3aba6267c0863e4e564f827658f570b47bf26b9b2b96d2cbd3e06d6d4142a61",
    ('console.disclose.phones', 'words', None):
        "60ec2333b0ad77e8db65b184bdbe299af55dacd7b13a24052415499d8ac50f0f",
    ('console.disclose.phone-fingerprint', 'words', None):
        "5faeb6b39c37c87c02f8c7a1eb838ef4ba295b3aab41757cae1962a0beca0943",
    ('console.disclose.linked-share', 'words', None):
        "b6cdb0c9b7f08f942639ba867c8b413e52c373ad71942c26bf8d53494e825dc4",
    ('console.recover.codes-expired', 'words', None):
        "df18d86dd8d7ae21e51a3da1a19f829e4844af10be1717b0f24a6876697fdde5",
    ('console.recover.codes-replaced', 'words', None):
        "0acce7c02d233b59f5a28ad0e539edcea0761b42721e22fe5957a85a32ac4667",
    ('setup.disclose.private', 'words', None):
        "da4dd4469b336bdeb6ecffd042f77579b6a97076a532b07a1ecaca7922c25c50",
    ('setup.disclose.certificate', 'words', None):
        "4188e1c91648513bb7e8f50da7a80bb669e4ddeed9db56a10d8733a09df95196",
    ('setup.disclose.certificate', 'shows', None):
        "fb2fde83545555a40d3112ebb9b99c66ffcac1d77406099d4cff428919cf1ee8",
    ('pocket.disclose.unpair-all', 'scripted', 'Erase this pairing and every phone or tablet linked with it? Each loses access and its records on your Spark.'):
        "af446b28e8f883c092e833a19f2a8e6e37a598d5003cddc2bdacc29f8af478ec",
    ('pocket.disclose.unpair-all', 'words', None):
        "af446b28e8f883c092e833a19f2a8e6e37a598d5003cddc2bdacc29f8af478ec",
}
W_NOW = {
    ("pocket.pair-nudge", "scripted", "Enter it under Your Spark"):
        "27c9702fa7e241d26f9ab6a49fdefb8c411d27a7afd775e83bf70784b13c3e66",
    ("pocket.nav", "scripted", "Spark"):
        "5ac7c4c77ebc6342453dbefdd6fe9fe8756e17f0327baa9de6fba010ad0b9e7f",
    ("setup.verify", "scripted", "Check it is really your Spark"):
        "0c5b59bd3ac452b5d5fb4234779ce12789044af77686939b894770b7e5b4a5bc",
    ("pocket.notification-open", "scripted", "Your Spark finished a research task"):
        "ce9cc7280c57b1e1c41478be23fa51962f0946310d2743e14cfb6aa3200bb7bb",
    ("console.disclose.autonomy", "words", None):
        "3c25c8b5a30265f6eebc2c49e68837dd680639cbce3058551ad2a0acc4af48ce",
    ("console.disclose.autonomy-confirm", "words", None):
        "8447647ac9bd978f17be692ea6db109ac723e81085e4b52fa6540a0999dcf054",
    ("console.disclose.nodes", "words", None):
        "8cab57c7e370d0eeb1ddeae3e3ca5f2b0eecf962c68433053049148057e82a1a",
    ("console.disclose.voice", "words", None):
        "254c28e4950bd46c92fc6adddd5e7d97a55400dd009544815a2745f5cd556dd2",
    ("console.disclose.voice-consent", "words", None):
        "dde7b18a753a6f30ddb6dcc7568b9b988ed85b0ec4f9efa9877cb197070c9ce2",
    ("console.disclose.voice-check", "words", None):
        "592ec229f9091d5f19085b9941d8839b129fa65aae4d31bb748834440a0f051d",
    ("console.disclose.voice-check-report", "words", None):
        "fe94040a2fd3d515725b4987110b415c929b7007e660395c3b1c4fee965a543a",
    ("pocket.disclose.voice-consent", "words", None):
        "dde7b18a753a6f30ddb6dcc7568b9b988ed85b0ec4f9efa9877cb197070c9ce2",
    ("pocket.disclose.voice-check", "words", None):
        "592ec229f9091d5f19085b9941d8839b129fa65aae4d31bb748834440a0f051d",
    ("pocket.disclose.voice-check-report", "words", None):
        "fe94040a2fd3d515725b4987110b415c929b7007e660395c3b1c4fee965a543a",
    ("pocket.disclose.research", "words", None):
        "b10167e6546b54b6c4083782897fb08eb791c151ba87887b09bbbd1ffc5fd6b2",
    ("pocket.disclose.push", "words", None):
        "da671fa8ddca8c334ca0ffab69c5cff2e176d81d1217cc6f6736b13c275e3b50",
    ("pocket.disclose.push-optout", "words", None):
        "fa6f89b345ff22caeb524de07f817ebbf7d5448651e84e69a18aa15b120e23d1",
    ("pocket.disclose.voice", "words", None):
        "0a11859ea1a6d38c3b930af0f7db3ea036d429bc70c69c6a62f93b58bad79e69",
    ("pocket.disclose.outbox-remove", "words", None):
        "2afd63bbc8fa2a432202b26ce7e14f5485ff6bd011f062b5a1388eab460cc188",
    ("pocket.disclose.outbox-remove", "scripted", "Remove this waiting question from this device? If an earlier try already reached your Spark, it stays there."):
        "2afd63bbc8fa2a432202b26ce7e14f5485ff6bd011f062b5a1388eab460cc188",
    ("pocket.disclose.share-episode", "words", None):
        "0de6f1e7f133db132c72dfc58556093de4595467e410b6067677e46b121e98c9",
    ("pocket.disclose.share-episode", "scripted", "Share these categories, outcome and learning choice with the paired Spark for up to 24 hours?"):
        "0de6f1e7f133db132c72dfc58556093de4595467e410b6067677e46b121e98c9",
    ("pocket.disclose.wipe", "words", None):
        "8f66b68c61c057cbdca2dd6ab5a6ca04364ca0367164239b43fefd7c387bb589",
    ("pocket.disclose.wipe", "scripted", "Erase this browser's encrypted vault and session memory? Spark copies have separate controls."):
        "8f66b68c61c057cbdca2dd6ab5a6ca04364ca0367164239b43fefd7c387bb589",
    ("setup.disclose.impostor", "shows", None):
        "ca7b3dd68975c4fcc213b3eb92c37bb6507c738e5ead8ee23e15d0112a185043",
    ("console.recover.web-off", "words", None):
        "0e1b6e10bd30753315ada1858b7970673e2c33c45dfab7cdca90a716da50f235",
    ("pocket.recover.unverified", "words", None):
        "0c860614200f529b54a41abc107772674adb44178a5c8e2d7d7704d8c3cb5851",
    ("pocket.recover.no-pin", "words", None):
        "52c8e47b99021bc1c4d93788fba034358f173180980b812d63afe1b63295f604",
    ("pocket.recover.daily-budget", "words", None):
        "f3ca4374687205589918258c6a01abe31e8175b90b22318c8b52554841c1a33d",
    ("pocket.recover.private-spark", "words", None):
        "777b91e114cacea47f3cf71daeb7c4dc3db26b1a070d501c9615906b5e6f556d",
    ("pocket.recover.research-storage", "words", None):
        "33de1f8f0a20b58b4d16988986a0d125e860b9423b64ac5ccd85953c70a190f8",
    ("pocket.recover.rejected", "words", None):
        "d8751db39f3bca3644eb7e9abbf078bfba7381236ff895ef5443de7ab4381121",
    ("pocket.recover.unreachable-research", "words", None):
        "5c5e34a1fb442ef6f72fd01d5ca97a7dbe7eb01ba8e0c408f1b8659c6c5b890e",
    ("pocket.recover.try-again", "words", None):
        "b8b17e20c812d84adaeebd4fc55ea52e98cdcb14e6070aaf7d4c9dd2b4576f82",
    ("pocket.recover.offline-wait", "words", None):
        "4fac2f6ec0e1c5eefb69233c742a147e8fece4680c0765615fe644428a504f35",
    ("pocket.recover.push-limit", "words", None):
        "7cdc7e2a48636a97b48920aa4a46da2b52ce78fbf0a633b4a00909928c01751c",
    ("pocket.recover.later-unverified", "words", None):
        "cacaa79aac97d19fc96dcb3e9af24a56d447fda1e436ccfe63bdfe20b93423f5",
    ("pocket.recover.later-unpaired", "words", None):
        "7f824037f8bc88b11e4721fdf9f8163a94bcf66c78c05dd6d6f6130638f65b82",
    ("pocket.recover.later-budget", "words", None):
        "b7a0eeb770be81fb197a34089975e86f6185e40f7b600e6e35b8eabba825e504",
    ("pocket.recover.later-storage", "words", None):
        "efdd439926f3e598a88f7a43ff5fe9964f1757526cfa4f2d31d102263abfb01d",
    ("pocket.recover.later-off", "words", None):
        "ed1f73264a126e6ebfb31511a432d68819012f4eca64223601eb3503870a4c95",
    ("pocket.recover.later-pairing", "words", None):
        "84d8c9911cd1e32e26d246cc91bc617eac619b3b26a34290588b80582bd04af9",
    ("pocket.recover.later-error", "words", None):
        "89b18275014914bf00f2c98eefce14d345f632ae95c36364444725cf22953135",
    ("pocket.recover.refused-private", "words", None):
        "71608fca5284094f190fa75d66138b46c742223827b25089da509d3ff78630a9",
    ("pocket.recover.refused-long", "words", None):
        "baabe7625b98f590b54f9940711a0c3b65357c44cd9e6a2fa538d69f950d536e",
    ("pocket.recover.node-signature-required", "words", None):
        "12658dba957e9ea3b59a782618f6e4f4d745f95c270e54b8665403dddee5e213",
    ("pocket.recover.node-signature-invalid", "words", None):
        "bd166e2326851a89ec98a92ec93e495197672f0615b0d01bea87cb2262a182ef",
    ("pocket.recover.node-replayed", "words", None):
        "caa43c6377e1a56755e17854c756491437af90d654a4b7ffa3c48e84fb5050bc",
    ("pocket.recover.node-clock", "words", None):
        "50556da8aaf4b9110e23b330a40783944fc74f2defc5f01b75c6f62320fd8e92",
    ("pocket.recover.node-node-revoked", "words", None):
        "ec7d475b130f59bc0337aa7bc7fc6b14ae4cd25e2d2455c2f2707775bb6ec160",
    ("pocket.recover.node-unknown-node", "words", None):
        "93a9103e87c0a2e6dc02bd810a563c9a161a70f9f14d3e65d0a362ca9c9677e4",
    ("pocket.recover.node-reenrol", "words", None):
        "7a5f58d86e3956424925bc11a1f81d3b323cd8d46d025fd30e973cec82327830",
    ("pocket.recover.pairing-ended", "words", None):
        "8742cea8c8b1d00d4e17f07a5bb005efc3d31515cb9c01556e5f64e24de6694d",
    ("pocket.recover.pairing-ended-help", "words", None):
        "ffe2621e51be41e95ed00bdc32313baa39992ac369fcb61769852b5611d50a61",
    ("pocket.recover.pair-unreachable", "words", None):
        "77aea91321ab7aba53845f61fb78627543d7880f57edbd3777ee67809d8c2ebf",
    ("pocket.recover.pair-family-full", "words", None):
        "0e7feb080fcc74920672aa0aa7e037f48a7dfe158451f20c0709eeb9c41ea7ae",
    ("pocket.recover.pair-code", "words", None):
        "3ce1b9201c5324b74039277770077f7c99724241fe8140d05f5c01c0fbadd3e7",
    ("pocket.recover.pair-error", "words", None):
        "2580ce1526c0a42a3cea82592a3dc107feaea94ce4f7d5fa6f86c59d6bc021ca",
    ("pocket.recover.unreachable", "words", None):
        "39573c9a06a987c56b8569fc7658a77f0509036cffa4f608fcdc0efcf8e13530",
    ("pocket.recover.writes-storage", "words", None):
        "0dfceaac23878c15b8e887e5c3da37ba3fd91474ed648d7d9519855e9ad9b340",
    ("pocket.recover.episode-unreachable", "words", None):
        "4f78d51c37a9f33d3931ea6fa0ccf1b97548464c28c9b9e08a89a0209e46c066",
}
# The owner's answer of 2026-12-10 to the NERVOUS standing question D-N7 (actions do not need web access; lane N21)
# made the console's web-off sentence untrue. Lane N23 added one clause; the words are the lane's, not the owner's. Its
# approval counts only while the row holds the value pinned here, as W_NOW does for package W.
D_N7 = "NERVOUS-D-N7"
D_N7_NOW = {("console.disclose.web-off", "words", None):
            "b0299a4d7e2ca5237b0b24b2be8aa45832dda887407ff0be45cf5b59746a2617"}
# The owner's words of 2026-12-16, "Run the execution prompt.", ran package 7 of
# docs/release/uat-2026-12-16/EXECUTION_PROMPT.md, whose item 3 asks for "one table of plain words"; finding DAY1-L12
# names the console's stale texts that told a person who ran `nsf start` to restart `nsf console`. The new words are
# package 7's, not the owner's; the approval counts only while each row holds the value pinned here.
DAY1_RUN = "DAY1-RUN-2026-12-16"
DAY1_RUN_NOW = {
    ("console.recover.offline", "words", None): "351d2334737fe94b31c431a8299260fac96ba0f79de33287f074b5ab5d99d7c0",
    ("console.disclose.locked", "words", None): "b7c21e50ebafb18f5044ac9c2c69ad3175c218ce48e7b5b7ce7bf66a0dd35912",
    ("console.disclose.loopback", "words", None): "8d3dd3bb7b512934b345a0c58f02862ff9f29cd7a3dd4ef7292a85aa80a75107",
    ("console.recover.token-rejected", "words", None):
        "48f51368f209e85a5cff9bd958d5841d2ca0bb883d5b85c64ef4afad5a5f3eab",
}
# The owner's decisions O-3 and O-8 of 2026-12-16 (docs/release/day1-2026-12-16/DECISIONS.md) built on Pocket by Day 1
# package 7: two new rows, "Keep this device paired?" and the code asked before a kept pairing is used. New rows are
# compared with no baseline, so each value is pinned here (the capability by its digest); the words are package 7's,
# not the owner's, and no approval cites this decision, as no existing row changed.
DAY1_O8 = "DAY1-O8-2026-12-17"
POCKET_PAGE = "src/neuroscifi/pocket/web/index.html"
DAY1_O8_NEW_ROWS = {
    "pocket.spark.keep": {
        "capability": "c6d885cbb826c21e81ec44cabcdf2414d482b37a35c0358b919f0499d1620a27",
        "controls": ["keepask", "keepsays", "keepcode", "keepq", "keepyes", "keepno", "keepmsg"],
        "scripted": [], "announces": ["keepmsg"]},
    "pocket.spark.code": {
        "capability": "4c88424999617a1c4aba4dd2410df5444a3c32aaa2ae7bffd3f17fec7ab275c6",
        "controls": ["codeask", "codeentry", "codeforget", "codemsg"],
        "scripted": [{"role": "button", "name": "Open", "in": POCKET_PAGE}], "announces": ["codemsg"]},
}
OWNER_WORDS = {ASK_SIMPLE: (ASK_SIMPLE_WORDS,), ASK_ANSWERS: (ASK_ANSWERS_WORDS, ASK_ANSWERS_TEXT_WORDS),
               AGENT_NAME: (AGENT_NAME_WORDS,), MACHINE_WORDS: (MACHINE_WORDS_WORDS,)}
ASK_FORM = "console.research.ask"
# What each ASK-SIMPLE approval lets in, exactly (fix round 1, B3): an approval of a whole sentence, a focus, a control
# the component builds or the live region excuses the change only while the row holds this new value; any other value
# is a change nobody approved. The controls the component builds stay the row's scripted controls, and ask:say stays
# with its match.
ASK_SIMPLE_NOW = {
    (ASK_FORM, "capability"): "Ask a research question of up to 2000 characters, from Presence or Research, in one field with the microphone and Send; the kind of research is chosen automatically. Details that look private are held back unless, after the refusal, you tick the box to send them anyway and confirm.",
    ("console.disclose.ask-anyway", "words"): "Your question contains {kinds}. If you continue, the question is sent as written to search providers and to the sites they return, which may log it. This is recorded as your authorisation for this question only.",
    ("console.recover.ask-private", "words"): "Nothing was sent. Your question contains {kinds}. Remove personal details such as e-mail addresses, phone numbers or names you marked private, or tick “Send these details to search providers anyway”.",
    ("console.recover.ask-bytes", "words"): "Too long by {over} bytes. Shorten the question.",
    **{(rid, "focus"): {"role": "textbox", "name": "Ask anything"} for rid in ASK_SIMPLE_ROWS[2:]},
    (POCKET_FORM, "capability"): "Ask your Spark a question of up to 300 characters, from Presence or Research, in one field with Send, typed or dictated on the device; the kind of research is chosen automatically.",
    ("pocket.recover.private-device", "words"): "Nothing was sent. The question contains {kinds}. Remove personal details and send again.",
    ("pocket.recover.private-spark", "words"): "Refused by your machine: the question contains personal details such as an e-mail address, a phone number or a name you marked private. Nothing was stored or searched. Remove personal details and send again.",
    **{(rid, "focus"): {"role": "textbox", "name": "Ask anything"} for rid in ASK_SIMPLE_POCKET_ROWS[2:4]},
    ("pocket.recover.offline-wait", "capability"): "Told, on the ask box's line while the device is offline, that the question waits on the device and is sent later.",
    ("pocket.share-target", "capability"): "Share a web link from another app to Pocket: it fills 'Summarize: <link>' as a research question for you to review and send; nothing is sent until you do.",
}
ASK_SIMPLE_SCRIPTED = {("textbox", "Ask anything"), ("button", "Send"),
                       ("checkbox", "Send these details to search providers anyway"), ("button", "Talk"),
                       ("button", "Microphone on")}
# Pocket's box (package ASK-B): the field, Send (named as the console's, Send: DAY1-M05)
# and the microphone icon, which is Dictate where the Spark offers no voice (ASK-ANSWERS: no More), "Starting dictation"
# while dictation starts (fix round 1 of ASK-B, C2).
ASK_SIMPLE_POCKET_SCRIPTED = {("textbox", "Ask anything"), ("button", "Send"), ("button", "Talk"),
                              ("button", "Dictate"), ("button", "Microphone on"), ("button", "Starting dictation")}
# The three rows ASK-A's fix round 2 added (M1), pinned (fix round 3, N7 i): new rows are compared with no baseline, so
# without this a row could go, or its words change together with the code, and the gate would pass. A pin, not an
# approval: changing one of these values is a change to this list too, where a reviewer sees it.
ASK_A_NEW_ROWS = {
    "console.recover.ask-private-edited": {
        "words": "Nothing was sent. The question you sent contains {kinds}, and you have changed it since. Send it again when it is ready.",
        "focus_after": {"role": "textbox", "name": "Ask anything"}},
    "console.recover.ask-private-named": {
        "words": "Nothing was sent. The question “{question}” contains {kinds}. Tick “Send these details to search providers anyway” to send it as written, or ask it again in your own words without them.",
        "focus_after": {"role": "button", "name": "Research this on the web now"}},
    "console.disclose.ask-anyway-named": {
        "words": "The question “{question}” contains {kinds}. If you continue, it is sent as written to search providers and to the sites they return, which may log it. This is recorded as your authorisation for this question only.",
        "focus_after": None},
}
# Package ASK-B's new rows, pinned the same way (fix round 1 of ASK-B, C1): the ask box and its microphone on Pocket,
# and the recoveries of its fix round 1 (C5: a refusal after an edit; C7: dictation at the limit; B4, C6). Each pin holds
# the row's capability, its scripted controls (role, name, file), its controls and its words; a value that changes
# changes here too, where a reviewer sees it.
POCKET_MIC_SCRIPTED = [{"role": "button", "name": n, "in": "src/neuroscifi/voice/web/voice-talk.mjs"}
                       for n in ("Talk", "Dictate", "Microphone on", "Starting dictation")]
ASK_B_NEW_ROWS = {
    "pocket.research.ask": {
        "capability": "Ask your Spark a question of up to 300 characters, from Presence or Research, in one field with Send, typed or dictated on the device; the kind of research is chosen automatically.",
        "scripted": [{"role": "textbox", "name": "Ask anything", "in": "src/neuroscifi/presence/web/ask-state.mjs"},
                     {"role": "button", "name": "Send", "in": "src/neuroscifi/presence/web/ask-state.mjs"}, *POCKET_MIC_SCRIPTED],
        "controls": ["researchask"], "words": None},
    "pocket.research.talk": {
        "capability": "Speak from the ask box with its one microphone icon: where your Spark offers voice it switches to voice mode (Voice opens, and Type instead brings you back); where it does not but this phone dictates on the device, it dictates into the field, shows its start while it begins, and a second tap stops it or cancels that start; otherwise it is not shown.",
        "scripted": POCKET_MIC_SCRIPTED, "controls": [], "words": None},
    "pocket.recover.private-spark-edited": {
        "capability": "Told that nothing was sent because your Spark refused the question that was sent for personal details, and that it has been changed since; the field (which holds the changed question) is not marked and keeps the focus.",
        "scripted": [], "controls": [],
        "words": "Nothing was sent. Your machine refused the question you sent because it contains personal details, and you have changed it since. Send it again when it is ready."},
    "pocket.recover.dictate-limit": {
        "capability": "Told, when dictation reaches the question's 300 characters, that it stopped there and that the words after it were not added; the count is on screen and the microphone is at rest.",
        "scripted": [], "controls": [],
        "words": "Dictation stopped at the 300-character limit; the words after it were not added. Review the question, then send it yourself."},
    # B4's sentences (the console's words win) and C6's, which had no row
    "pocket.recover.ask-empty": {
        "capability": "Told, after Send with an empty field, to type a question first; the field keeps the focus.",
        "scripted": [], "controls": [], "words": "Type a question first."},
    "pocket.recover.ask-long": {
        "capability": "Told, after Send with a question over its 300 characters, to shorten it to send it; the field keeps the focus.",
        "scripted": [], "controls": [], "words": "Shorten the question to send it."},
    # fix round 2 (W2): the count names only the bytes, the line says once to shorten the question
    "pocket.recover.ask-bytes": {
        "capability": "Told, while the question is within its 300 characters but over its 1024 bytes, by how many bytes it is too long; the line says, once, to shorten it to send it.",
        "scripted": [], "controls": [], "words": "Too long by {over} bytes."},
    "pocket.recover.share-unpaired": {
        "capability": "Told, after sharing a link to Pocket while it is not paired, that pairing lets your Spark summarize it and that nothing is sent before you send it.",
        "scripted": [], "controls": [], "words": "Pair with your machine to summarize the shared link. Nothing is sent before you send it yourself."},
    "pocket.recover.saved-unpaired": {
        "capability": "Told, on Research while Pocket is not paired, that the findings shown are saved on this device and that pairing lets it ask new questions.",
        "scripted": [], "controls": [], "words": "Saved findings on this device. Pair with your machine to ask new questions."},
    "pocket.recover.waiting-named": {
        "capability": "Told, while a question waits on this device for your Spark, which question it is (quoted, cut at 90 characters), with why it has not gone yet; on Presence and on Research.",
        "scripted": [], "controls": [], "words": "Waiting to send “{question}”"},
    # fix round 2: the others that wait counted (L4), the count's words (L11), and dictation's stops (M1); W4 removed
    # pocket.recover.ask-unpaired, whose sentence no state showed (the box is hidden while Pocket cannot send)
    "pocket.recover.waiting-more": {
        "capability": "Told, while several questions wait on this device for your Spark, which one was asked last (quoted, cut at 90 characters) and how many others wait with it, with why they have not gone yet; on Presence and on Research.",
        "scripted": [], "controls": [], "words": "Waiting to send “{question}” and {n} more"},
    "pocket.recover.ask-count": {
        "capability": "Shown, from 80 % of the question's 300 characters or 1024 bytes, how many characters it holds of the 300, on its own line under the state line.",
        "scripted": [], "controls": [], "words": "{chars} of {limit} characters"},
    "pocket.recover.dictate-stopped": {
        "capability": "Told, when dictation stops before it heard a question (a second tap, silence, the page hidden or left), that it stopped; the microphone is at rest and the field keeps what it held.",
        "scripted": [], "controls": [], "words": "Dictation stopped."},
    "pocket.recover.dictate-refused": {
        "capability": "Told, when the browser does not allow the microphone for dictation, that it was not allowed and to type the question; the microphone is at rest.",
        "scripted": [], "controls": [], "words": "The microphone was not allowed. Type your question."},
}
ASK_SIMPLE_SAY = {"region": "ask:say", "in": "src/neuroscifi/presence/web/ask.mjs",
                  "match": "'ask-vh ask-say', { id: idOf('say'), role: 'status', 'aria-live': 'polite', 'aria-atomic': 'true' }"}
FIRST_DAY = datetime.date(2026, 12, 2)     # no owner decision about the redesign predates the project
# ... except the directive itself, which founded the project: only a decision quoting it may carry its day.
DIRECTIVE_DAY = datetime.date(2026, 11, 30)
DIRECTIVE_DECISIONS = {PRESENCE_NAV, PRESENCE_NAV_POCKET}
APPROVAL_KEYS = {"row", "field", "item", "reason", "decision", "approved_by_owner_on"}
APPROVABLE = {"capability", "words", "value", "control", "scripted", "api", "auth", "privacy", "removed", "focus",
              "announce", "structural", "shows"}
ITEMIZED = {"control", "scripted", "api", "announce"}   # these name the one item they excuse; the rest name none
# A `structural` approval names the new structural id in `item` and this in `row`; a decision covers it when its
# `rows` holds "structural_ids:<id>" (or a prefix of it ending in "*").
STRUCTURAL_ROW = "structural_ids"
DECISION_KEYS = {"id", "date", "summary", "fields", "rows"}
# Every owner decision an approval may cite, with the digest of its whole entry (decision_digest below). Adding or
# widening a decision in feature-parity.json fails until this line changes too, in the same commit, where a reviewer
# sees it. Only add an answer the owner really gave (.omc/handoffs/presence/OWNER_DECISIONS.md, not committed).
OWNER_DECISIONS_PINNED = {
    PAIRING: "28a92f9a44426c8ce01ed7ceae80b522a24590d24354bf901e6e78bb9380bfcd",
    "IDENTITY-2026-12-02": "a9fe091cbb2009b4ee08887e9920d312edad50a27d0de7970bd86195fb8894db",
    "O27": "e9c2edffd245e3edfa3043c8bbae0ce97b6f870f1b28ef4feee1228202afde2b",
    "PRESENCE-NAV": "2c573c39f1895601eac078ee6b5bf28ad115cf90a2054951e841d48f9bf99dc1",
    "PRESENCE-NAV-POCKET": "e5ef21f88ff92abf8b9c6de7b9ec7da2a8a2138f76f6d05367860ea527c74e57",
    "ASK-SIMPLE": "503d7a32fc749da9da24fb246e476985252d347ea0acbb1e265e299bbccc925a",   # fix round 2 of ASK-B: no Submit
    "ASK-ANSWERS": "2763a002db17dd96a2c1454b65f961c687497a469af6974515406ea08c97b67c",
    "AGENT-NAME": "274c0fc1c73a301dfdb286af8de0f2b8c0ea3cb7f0c15c84ecbfe4f8f507f90e",                  # package W
    "MACHINE-WORDS-2026-12-05": "03850a4c6fd994aacc48ad6be275961eb71a614e1bc42065f373ec6cd5606441",    # package W
    "LIVING-ANSWERS": "b59dd65da7e6af6c437eaca921f738c79711ce3b8687dc1281fd8d05c40a805e",              # LIVING S1, S3a
    "NERVOUS-D-N7": "f740fd4427cddbf4eb83ba1e08aa9af22909fc63f358b01d6fbf828b4e421d49",                # NERVOUS N23
    "DAY1-RUN-2026-12-16": "bba8ba01694e82eefb4f7699c189c378f2fb2744a600ef032751c290e879857f",         # Day 1 package 7
    "DAY1-O8-2026-12-17": "1840a6445586112403afa5ff7777fdc8f3b1ddd2db0026a9b48ecc59102d0695",          # Day 1 package 7
}
# A decision narrower than a row: the only items its approvals may name. PRESENCE-NAV lets the sidebar list itself go,
# never the counts openCount and activeCount, which are controls of the same row. PRESENCE-NAV-POCKET lets only the two
# link ids and the one link Sense go from Pocket's page, never another link's name or the row. ASK-SIMPLE lets the
# selectors askMode and researchmode and Pocket's Submit hint go, and the ids the shared ask box builds leave the
# markup (seven on the console, five on Pocket); its whole-field approvals (capability, words, focus) name no item (None).
DECISION_ITEMS = {PRESENCE_NAV: {"nav"}, PRESENCE_NAV_POCKET: {"navresearch", "navvoice", "Sense"},
                  ASK_SIMPLE: {None, *ASK_SIMPLE_GONE, *ASK_SIMPLE_BUILT, *ASK_SIMPLE_POCKET_BUILT},
                  ASK_ANSWERS: {"dictate"}}
# LIVING-ANSWERS records answers 2, 3 and 4 in one entry, whose fields and rows the loop checks one by one; only these
# pairs are what the answers cover: answer 2 the link and the capability sentence of Autonomy's web-off notice (S3a,
# ADR-119), answers 3 and 4 the control and the announcement of Pocket's research card (S1, ADR-115). Any other pair,
# a capability change on pocket.research.view say, is refused.
LIVING_ANSWERS = "LIVING-ANSWERS"
LIVING_ANSWERS_PAIRS = {("console.autonomy.web-off", "scripted"), ("console.autonomy.web-off", "capability"),
                        ("pocket.research.view", "control"), ("pocket.research.view", "announce")}
NEW_DECISION = ("a new or changed owner decision: it must be an answer the owner really gave; update the pinned list "
                "in this test in the same commit")
# When each disclosure shows, as it did at dc64085 (`shows_at_dc64085` in feature-parity.pages.json), pinned here.
SHOWS_AT_BRANCH_POINT_DIGEST = "1922a9535ae5cf81dd919ffaaebffab5e7506a7a904a8005cdb25a8ff8ef3de8"
# `shows`: "always" (visible whenever its page section is), or one of these openings followed by what is true.
SHOWS = re.compile(r"^(?:always|(?:while|when|after|inside the fold|in the dialog that asks before"
                   r"|in the browser's confirmation box that asks before) \S.*)$")
FOLD = re.compile(r"^inside the fold '(.+?)'(?=$|[ ,;:.)])")   # the summary may hold an apostrophe ("Can't …")
# The person-facing words of a page (page_sentences): these attributes, and the content of these naming metas.
PERSON_ATTRS = {"title", "alt", "aria-label", "placeholder"}
NAMING_METAS = {"application-name", "apple-mobile-web-app-title", "description", "og:title", "og:description"}
INLINE = {"a", "abbr", "b", "bdi", "bdo", "cite", "code", "data", "dfn", "em", "i", "kbd", "mark", "q", "s", "samp",
          "small", "span", "strong", "sub", "sup", "time", "u", "var", "wbr"}
PRODUCT_NAME = re.compile(r"\bNeuroSF\b")
NAME_ONLY = "changed by the product's name only: allowed by the owner's identity directive of 2026-12-02"
ID = re.compile(r'(?<![\w:-])id="([^"]+)"')
AGENT_SPAN = re.compile(r'<span data-agent="(\{[^"{}]+\})">[^<]*</span>')   # the agent's words on a page (package W)
GROUP = re.compile(r"\([^()]*\)")          # one capture group of a route pattern: a path segment
PLACEHOLDER = re.compile(r"\{[^{}/]*\}")   # one {name} of an inventory address: the same segment
FILLED = re.compile(r"\$?\{[^{}]*\}")      # one {…} or ${…} of a name or words: filled in by the page
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LIVE_HTML = re.compile(r'role="(?:status|alert)"|aria-live=')
LIVE_JS = re.compile(r"""role:\s*['"](?:status|alert)['"]|['"]aria-live['"]\s*:|\.ariaLive\s*=|"""
                     r"""setAttribute\(\s*['"]aria-live['"]|setAttribute\(\s*['"]role['"]\s*,\s*['"](?:status|alert)""")


def page_ids(app):
    return ID.findall((ROOT / INVENTORY["pages"][app]).read_text())


def addresses(apps):
    """Every inventory address of these apps, its {placeholders} reduced to {}."""
    return {PLACEHOLDER.sub("{}", a) for r in ROWS if r["app"] in apps for a in r["api"]}


def console_routes():
    """"METHOD /api/path" of every console route, its capture groups reduced to {}, and every console voice op."""
    routes = {f"{method} " + GROUP.sub("{}", pattern.pattern.removeprefix("^").removesuffix("$"))
              for method, pattern, _ in console_server.ROUTES}
    routes |= {f"GET /api/voice/{op}" for op in voice_http.CONSOLE_GET}
    routes |= {f"POST /api/voice/{op}" for op in voice_http.CONSOLE_POST}
    return routes


def pocket_routes():
    """Every route the Pocket bridge accepts (pocket/server.py do_POST): all POST /api/<name>."""
    names = pocket_server.ROUTES | pocket_server.RESEARCH | voice_http.POCKET_ROUTES
    names |= {"presence", "presence/expression", "presence/meaning", pocket_server.PUSH}
    return {f"POST /api/{name}" for name in names}


# ---- what the product code says ----------------------------------------------------------------------------------
JOIN_NAME = re.compile(r"""["'`]\s*\+\s*([A-Za-z_$][\w.$()?]*)\s*\+\s*["'`]""")   # "a "+name+" b" -> a ${name} b
JOIN = re.compile(r"""["'`]\s*\+\s*["'`]""")                                    # "a " + "b"    -> a b
# the agent's words helper around one literal (package W): agentText('a ') + `b` -> 'a ' + `b`, so a sentence whose
# template comes first and its values after reads as one; only the helper's own call is unwrapped, never another's
AGENT_CALL = re.compile(r"""agentText\((['"`])((?:\\.|(?!\1)[^\\])*)\1\)""")


def product_file(path):
    """A file of the product itself: under src/neuroscifi/ and there. Never a document, a test or generated text."""
    return isinstance(path, str) and path.startswith(SRC) and ".." not in Path(path).parts and (ROOT / path).is_file()


def app_source(path, row):
    """A source file of the row's app (its web folders) or the file the row itself cites."""
    return product_file(path) and (path == row["current"]["file"]
                                   or any(path.startswith(f"{SRC}{folder}/") for folder in APP_SOURCES[row["app"]]))


@functools.cache
def said(path):
    """The text of a page or script as a person reads it: an HTML file without its tags, a script with its string
    pieces joined ("a" + "b", "a "+x+" b" as "a ${x} b") and its escaped quotes plain; white space collapsed. A page's
    agent words (`<span data-agent="{agent}">your Neuro agent</span>`, package W) read as their token, as a script
    writes them, so a row's words hold the template whichever file says them."""
    text = (ROOT / path).read_text()
    if path.endswith(".html"):
        text = html.unescape(re.sub(r"<[^>]+>", "", AGENT_SPAN.sub(r"\1", text)))
    else:
        text = AGENT_CALL.sub(r"\1\2\1", text)
        text = re.sub(r"""\\(['"])""", r"\1", JOIN.sub("", JOIN_NAME.sub(r"${\1}", text)))
    return " ".join(text.split())


@functools.cache
def written(path):
    """The file as written (attributes included), entities decoded and white space collapsed."""
    return " ".join(html.unescape((ROOT / path).read_text()).split())


def fixed(name):
    """The fixed pieces of a name: what is left between the parts the page fills in."""
    return [piece.strip() for piece in FILLED.split(name) if piece.strip()]


def words_of(text):
    return set(re.findall(r"[^\W_]+", FILLED.sub(" ", text).casefold()))


def holds(text, piece):
    """`piece` is in `text` as written, not as the inside of a longer word ("Play" is not in "Display")."""
    left = r"(?<!\w)" if piece[0].isalnum() else ""
    right = r"(?!\w)" if piece[-1].isalnum() else ""
    return re.search(left + re.escape(piece) + right, text) is not None


def scripted_pairs(row):
    return {(s["role"], s["name"]) for s in row["scripted"]}


def scripted_problems(rows):
    """Each scripted control is built by the code: its name's fixed text is written in its file (`in`), or, where the
    code puts the name together, every word of it is in `parts`, pieces of that file. A name that is all filled in by
    the page, or a key the browser itself answers, has `parts` that are the code that builds or handles it."""
    problems = []
    for r in rows:
        for s in r["scripted"]:
            what = f"{r['id']}: the {s['role']} '{s['name']}'"
            where = s.get("in")
            if not app_source(where, r):
                problems.append(f"{what}: 'in' {where!r} is not a source file of the {r['app']} app under {SRC}")
                continue
            texts = (said(where), written(where))
            pieces = fixed(s["name"])
            whole = bool(pieces) and all(any(holds(t, p) for t in texts) for p in pieces)
            parts = s.get("parts")
            if parts is None:
                if not whole:
                    problems.append(f"{what} is not built by {where}: it never writes "
                                    + " … ".join(f"“{p}”" for p in pieces or [s["name"]]))
                continue
            if whole:
                problems.append(f"{what} is written whole in {where}, so it lists no parts")
                continue
            if not isinstance(parts, list) or not parts or not all(isinstance(p, str) and p.strip() for p in parts):
                problems.append(f"{what}: parts must be a list of pieces of {where}")
                continue
            for part in parts:
                if not any(part.casefold() in t.casefold() for t in texts):
                    problems.append(f"{what}: {where} has no piece “{part}”")
            missing = set() if s["role"] == "key" else words_of(s["name"]) - words_of(" ".join(parts))
            if missing:
                problems.append(f"{what}: no part of {where} gives the words {sorted(missing)}")
    return problems


def live_units(path):
    """The live regions of a source file: each HTML tag, or each script line, that makes an element aria-live or
    role status or alert (script comments aside)."""
    text = (ROOT / path).read_text()
    if path.endswith(".html"):
        return [tag for tag in re.findall(r"<[a-zA-Z][^>]*>", text) if LIVE_HTML.search(tag)]
    return [line for line in text.splitlines() if not line.strip().startswith("//") and LIVE_JS.search(line)]


def live_files():
    return sorted(str(p.relative_to(ROOT)) for folder in LIVE_FOLDERS for p in (ROOT / SRC / folder).iterdir()
                  if p.suffix in (".html", ".js", ".mjs"))


def names_control(app, ref, rows):
    """`ref` is {id} of an element on the app's page, or {role, name} of a control a row of the app records."""
    if not isinstance(ref, dict):
        return False
    if set(ref) == {"id"}:
        return ref["id"] in page_ids(app)
    if set(ref) == {"role", "name"}:
        return (ref["role"], ref["name"]) in {p for x in rows if x["app"] == app for p in scripted_pairs(x)}
    return False


# ---- the frozen baseline --------------------------------------------------------------------------------------------
def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def seal(baseline):
    """The digest of a baseline's content, everything but its own `digest` field."""
    body = {k: v for k, v in baseline.items() if k != "digest"}
    return digest(json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":")))


def baseline_row(r):
    out = {"id": r["id"], "app": r["app"], "kind": r["kind"], "capability_sha256": digest(r["capability"]),
           "controls": sorted(r["controls"]), "scripted": sorted([s["role"], s["name"]] for s in r["scripted"]),
           "api": sorted(r["api"]), "auth": r["auth"], "privacy": sorted(r["privacy"]),
           "announces": sorted({a["region"] for a in r.get("announces", [])})}
    if r["kind"] in WORDED:
        out["words_sha256"] = digest(r.get("words") or "")
    if r["kind"] == "recovery":
        out["focus_after"] = r.get("focus_after")
    if r["kind"] == "limit":
        out["value"], out["unit"] = r.get("value"), r.get("unit")
    return out


def baseline_from(inventory):
    """The baseline record of an inventory: written once, from the branch point, by write_baseline() below."""
    baseline = {
        "about": ("Frozen record of docs/ui/feature-parity.json as it describes the product at commit "
                  f"{BRANCH_POINT} ('frozen_from'), the code Project PRESENCE starts from. Written by baseline_from() "
                  "in tests/console/test_feature_parity_inventory.py; never regenerated to make a test pass. 'digest' "
                  "seals this file's content and is pinned in that test, so a new baseline shows in review."),
        "frozen_from": BRANCH_POINT,
        "rows": [baseline_row(r) for r in inventory["destinations"]],
        "structural_ids": {app: sorted(ids) for app, ids in inventory["structural_ids"].items()},
    }
    baseline["digest"] = seal(baseline)
    return baseline


def write_baseline():   # pragma: no cover - run by hand, once, while src/ is the code at the branch point
    BASELINE_FILE.write_text(json.dumps(baseline_from(INVENTORY), indent=1, ensure_ascii=False) + "\n")


# ---- the words on each page -----------------------------------------------------------------------------------------
def page_sentences(path):
    """The words a person meets on a page, as a sorted list of sentences: its text and the person-facing attributes
    (title, alt, aria-label, placeholder, the content of naming metas), entities decoded, white space collapsed.
    Scripts, styles, comments and SVG drawings (the brand pipeline's generated blocks) are left out; an inline tag
    joins the text around it, any other tag separates it. Words a script writes later are not here."""
    text = re.sub(r"<!--.*?-->|<![^>]*>|<(script|style|svg)\b[^>]*>.*?</\1\s*>", " ", (ROOT / path).read_text(),
                  flags=re.S | re.I)
    units = []

    def tag(m):
        attrs = {k.lower(): html.unescape(v + w)   # one of the two is the value, the other empty
                 for k, v, w in re.findall(r"""([\w:-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')""", m.group(0))}
        units.extend(v for k, v in attrs.items() if k in PERSON_ATTRS)
        if m.group(1).lower() == "meta" and (attrs.get("name") or attrs.get("property")) in NAMING_METAS:
            units.append(attrs.get("content", ""))
        return "" if m.group(1).lower() in INLINE else "\0"
    units += html.unescape(re.sub(r"</?([a-zA-Z][\w-]*)\b[^>]*>", tag, text)).split("\0")
    sentences = []
    for unit in units:
        sentences += [s for s in re.split(r"(?<=[.!?…])\s+", " ".join(unit.split())) if s]
    return sorted(sentences)


def page_record(sentences):
    return {"words_sha256": digest("\n".join(sentences)), "words": sum(len(s.split()) for s in sentences)}


def page_words_problems(inventory, pages, path):
    """The page's words are the ones pinned in `page_words` (and kept as sentences beside it); if not, one plain
    message with the sentences added and removed."""
    pinned, kept = inventory["page_words"].get(path), pages["pages"].get(path)
    if pinned is None or kept is None:
        return [f"{path} has no pinned words in feature-parity.json (page_words) and feature-parity.pages.json"]
    if page_record(kept) != pinned:
        return [f"{path}: the sentences kept in feature-parity.pages.json are not the ones page_words pins"]
    now = page_sentences(path)
    if page_record(now) == pinned:
        return []
    old, new = collections.Counter(kept), collections.Counter(now)
    added, removed = sorted((new - old).elements()), sorted((old - new).elements())
    return [f"the words on {path} changed: update the inventory rows that describe them and this digest in the same "
            f"commit (write_pages() in this test rewrites page_words and the sentences; now "
            f"{page_record(now)})\n" + "".join(f"  + {s}\n" for s in added) + "".join(f"  - {s}\n" for s in removed)]


def write_pages():   # pragma: no cover - run by hand, in the commit that changes a page's words
    """Rewrites `page_words` in feature-parity.json and the sentences in feature-parity.pages.json from the pages as
    they are; never `shows_at_dc64085`, which is the record of dc64085."""
    inventory, pages = json.loads(INVENTORY_FILE.read_text()), json.loads(PAGES_FILE.read_text())
    sentences = {path: page_sentences(path) for path in inventory["pages"].values()}
    inventory["page_words"] = {path: page_record(s) for path, s in sentences.items()}
    pages["pages"] = sentences
    INVENTORY_FILE.write_text(json.dumps(inventory, indent=2, ensure_ascii=False) + "\n")
    PAGES_FILE.write_text(json.dumps(pages, indent=1, ensure_ascii=False) + "\n")


# ---- the parity gate ------------------------------------------------------------------------------------------------
def real_day(value, decision=None):
    """A real date (YYYY-MM-DD), not before the project's first day (the directive's day, for a decision quoting the
    directive) and not in the future."""
    try:
        day = datetime.date.fromisoformat(value) if isinstance(value, str) and DATE.match(value) else None
    except ValueError:
        day = None
    return day is not None and first_day(decision) <= day <= datetime.date.today()


def first_day(decision):
    return DIRECTIVE_DAY if decision in DIRECTIVE_DECISIONS else FIRST_DAY


def items_of(b, field):
    return {"control": b["controls"], "scripted": [name for _, name in b["scripted"]], "api": b["api"],
            "announce": b.get("announces", [])}[field]


def decision_digest(x):
    """The digest of an owner decision's whole entry: id, date, summary, fields and rows."""
    return digest(json.dumps({k: x.get(k) for k in sorted(DECISION_KEYS)}, sort_keys=True, ensure_ascii=False,
                             separators=(",", ":")))


def pinned_decisions(inventory):
    """The decisions of the inventory that this file pins, unchanged: the only ones an approval may cite."""
    return {x["id"]: x for x in inventory.get("owner_decisions", []) if isinstance(x, dict)
            and set(x) == DECISION_KEYS and OWNER_DECISIONS_PINNED.get(x["id"]) == decision_digest(x)}


def decision_pin_problems(inventory):
    """The committed decisions are exactly the pinned ones, entry for entry. Needs nothing but this checkout."""
    listed = {x.get("id"): decision_digest(x) for x in inventory.get("owner_decisions", []) if isinstance(x, dict)}
    problems = [f"{i}: {NEW_DECISION}." for i in sorted(listed, key=str) if OWNER_DECISIONS_PINNED.get(i) != listed[i]]
    problems += [f"{i}: pinned in this test but not in owner_decisions." for i in sorted(set(OWNER_DECISIONS_PINNED)
                                                                                          - set(listed))]
    return problems


def covers(decision, key):
    """A decision's `rows` holds this row id (or "structural_ids:<id>"), or a prefix of it that ends in "*"."""
    return any(key == r or (r.endswith("*") and key.startswith(r[:-1])) for r in decision["rows"])


def approval_problems(inventory, baseline):
    """An owner approval names one baseline row, one field, the one item it excuses (or none, for a change of a whole
    sentence or value), a reason, a recorded and pinned owner decision whose scope holds that field and that row, and
    the day the owner approved; anything less is refused."""
    known = {b["id"]: b for b in baseline["rows"]}
    decisions = {x.get("id") for x in inventory.get("owner_decisions", []) if isinstance(x, dict)}
    pinned = pinned_decisions(inventory)
    problems = []
    for n, entry in enumerate(inventory.get("owner_approved_changes", [])):
        if not isinstance(entry, dict) or set(entry) != APPROVAL_KEYS:
            problems.append(f"owner_approved_changes entry {n}: needs exactly row, field, item, reason, decision and "
                            "approved_by_owner_on.")
            continue
        what = f"owner_approved_changes entry {n} ({entry['row']}, {entry['field']}, {entry['item']})"
        field, item = entry["field"], entry["item"]
        b = known.get(entry["row"])
        if field == "structural":
            if entry["row"] != STRUCTURAL_ROW:
                problems.append(f"{what}: a structural approval has row {STRUCTURAL_ROW!r}.")
            if not isinstance(item, str) or not item:
                problems.append(f"{what}: a structural approval names the one new structural id in 'item'.")
            elif not any(item in ids and item not in baseline["structural_ids"].get(app, [])
                         for app, ids in inventory["structural_ids"].items()):
                problems.append(f"{what}: {item} is not a new structural id, so there is nothing to approve.")
        elif b is None:
            problems.append(f"{what}: no baseline row has this id.")
        elif field == "shows" and b["kind"] != "disclosure":
            problems.append(f"{what}: only a disclosure has 'shows'.")
        if field not in APPROVABLE:
            problems.append(f"{what}: field must be one of {sorted(APPROVABLE)}.")
        elif field == "structural":
            pass
        elif field in ITEMIZED:
            if not isinstance(item, str) or not item:
                problems.append(f"{what}: a {field} approval names the one {field} it excuses in 'item'.")
            elif b is not None and item not in items_of(b, field):
                problems.append(f"{what}: the baseline row has no {field} {item!r}.")
        elif item is not None:
            problems.append(f"{what}: 'item' is null for a change of the whole {field}.")
        if not isinstance(entry["reason"], str) or not entry["reason"].strip():
            problems.append(f"{what}: the reason is empty, so the approval does not count.")
        decision = pinned.get(entry["decision"])
        if entry["decision"] not in decisions:
            problems.append(f"{what}: decision {entry['decision']!r} is not in owner_decisions, so the approval does "
                            "not count.")
        elif decision is None:
            problems.append(f"{what}: decision {entry['decision']!r} is not pinned in this test as it stands ("
                            f"{NEW_DECISION}), so the approval does not count.")
        else:
            key = f"{STRUCTURAL_ROW}:{item}" if field == "structural" else entry["row"]
            if field not in decision["fields"]:
                problems.append(f"{what}: decision {decision['id']} may excuse only {', '.join(decision['fields'])}, "
                                f"not {field}, so the approval does not count.")
            if not covers(decision, key):
                problems.append(f"{what}: decision {decision['id']} does not cover {key}, so the approval does not "
                                "count.")
            if decision["id"] in DECISION_ITEMS and item not in DECISION_ITEMS[decision["id"]]:
                problems.append(f"{what}: decision {decision['id']} may excuse only "
                                f"{', '.join(sorted(map(str, DECISION_ITEMS[decision['id']])))}, not {item!r}, so the "
                                "approval does not count.")
            if decision["id"] == LIVING_ANSWERS and (entry["row"], field) not in LIVING_ANSWERS_PAIRS:
                problems.append(f"{what}: decision {LIVING_ANSWERS} excuses only "
                                f"{', '.join(f'{f} of {r}' for r, f in sorted(LIVING_ANSWERS_PAIRS))}, not {field} of "
                                f"{entry['row']}, so the approval does not count.")
            if decision["id"] == ASK_SIMPLE and not ask_simple_holds(inventory, entry):
                problems.append(f"{what}: decision {ASK_SIMPLE} lets in only the new value this test pins "
                                "(ASK_SIMPLE_NOW, ASK_SIMPLE_SCRIPTED, ASK_SIMPLE_SAY); the row holds another, so the "
                                "approval does not count.")
            if decision["id"] in (AGENT_NAME, MACHINE_WORDS) and not w_holds(inventory, entry):
                problems.append(f"{what}: decision {decision['id']} lets in only the new value this test pins (W_NOW); "
                                "the row holds another, so the approval does not count.")
            if decision["id"] == D_N7 and not w_holds(inventory, entry, D_N7_NOW):
                problems.append(f"{what}: decision {D_N7} lets in only the new value this test pins (D_N7_NOW); the "
                                "row holds another, so the approval does not count.")
            if decision["id"] == PAIRING and not w_holds(inventory, entry, PAIRING_NOW):
                problems.append(f"{what}: the pairing text differs from its pinned replacement.")
            if decision["id"] == DAY1_RUN and not w_holds(inventory, entry, DAY1_RUN_NOW):
                problems.append(f"{what}: decision {DAY1_RUN} lets in only the new value this test pins (DAY1_RUN_NOW); "
                                "the row holds another, so the approval does not count.")
            if decision["id"] == ASK_ANSWERS and not ask_answers_holds(inventory, entry):
                problems.append(f"{what}: decision {ASK_ANSWERS} lets dictate go only while the row records the "
                                "microphone icon's Dictate (voice-talk.mjs), so the approval does not count.")
        if not real_day(entry["approved_by_owner_on"], entry["decision"]):
            problems.append(f"{what}: approved_by_owner_on is not a real date (YYYY-MM-DD) from "
                            f"{first_day(entry['decision'])} to today, so the approval does not count.")
    return problems


def ask_simple_holds(inventory, entry):
    """Whether the row holds the exact new value an ASK-SIMPLE approval lets in (B3 of fix round 1)."""
    row = next((r for r in inventory.get("destinations", []) if isinstance(r, dict) and r.get("id") == entry["row"]), None)
    field = entry["field"]
    if row is None:            # the row is gone: that is judged on its own (a removal needs its own approval)
        return True
    if field in ("capability", "words"):
        return row.get(field) == ASK_SIMPLE_NOW.get((entry["row"], field), object())
    if field == "focus":
        return row.get("focus_after") == ASK_SIMPLE_NOW.get((entry["row"], field), object())
    if field == "control":     # a selector or Pocket's hint goes; every other item is a control the component builds
        if entry["item"] in ASK_SIMPLE_GONE:
            return True
        if entry["row"] == POCKET_RESEARCH:     # researchmsg: the box's state line, so the row reads out the box's line
            return ask_simple_holds(inventory, {**entry, "field": "announce"})
        pinned = ASK_SIMPLE_POCKET_SCRIPTED if entry["row"] == POCKET_FORM else ASK_SIMPLE_SCRIPTED
        return pinned <= scripted_pairs(row)
    if field == "announce":
        return any({k: a.get(k) for k in ASK_SIMPLE_SAY} == ASK_SIMPLE_SAY for a in row.get("announces", [])
                   if isinstance(a, dict))
    return False


def w_holds(inventory, entry, pins=W_NOW):
    """Whether the row holds the exact new value an AGENT-NAME or MACHINE-WORDS approval lets in (W_NOW), or the
    approval of another decision whose values `pins` holds (D_N7_NOW)."""
    row = next((r for r in inventory.get("destinations", []) if isinstance(r, dict) and r.get("id") == entry["row"]), None)
    pin = pins.get((entry["row"], entry["field"], entry["item"]))
    if pin is None:            # an approval without its pin lets nothing in
        return False
    if row is None:            # the row is gone: that is judged on its own (a removal needs its own approval)
        return True
    if entry["field"] == "scripted":
        return any(isinstance(s, dict) and digest(str(s.get("name"))) == pin for s in row.get("scripted", []))
    return digest(str(row.get(entry["field"]))) == pin


def ask_answers_holds(inventory, entry):
    """Whether the row records what the Dictate button became: the microphone icon's Dictate (ASK-ANSWERS)."""
    row = next((r for r in inventory.get("destinations", []) if isinstance(r, dict) and r.get("id") == entry["row"]), None)
    return row is None or any(isinstance(s, dict) and (s.get("role"), s.get("name"), s.get("in")) == (
        "button", "Dictate", "src/neuroscifi/voice/web/voice-talk.mjs") for s in row.get("scripted", []))


def excused(inventory, baseline):
    """(row, field, item) of each complete, valid owner approval: the one difference each lets through."""
    out = set()
    for entry in inventory.get("owner_approved_changes", []):
        if isinstance(entry, dict) and not approval_problems({**inventory, "owner_approved_changes": [entry]}, baseline):
            out.add((entry["row"], entry["field"], entry["item"]))
    return out


def by_name(text):
    """The text with the product's short name put back to the official one ("NeuroSF" -> "NeuroSciFi")."""
    return PRODUCT_NAME.sub("NeuroSciFi", text)


def compare(inventory, baseline, shows_at=None):
    """Everything the baseline holds that the inventory lost without the owner's approval, one plain sentence each,
    and the ids of rows that differ from the baseline by the product's name only. `shows_at` is when each disclosure
    showed at the branch point (the baseline does not hold it): feature-parity.pages.json's record by default."""
    shows_at = PAGES["shows_at_dc64085"] if shows_at is None else shows_at
    rows = {r["id"]: r for r in inventory["destinations"]}
    approved = excused(inventory, baseline)
    problems, name_only = [], set()

    def differs(rid, text, frozen):
        if digest(text) == frozen:
            return False
        if digest(by_name(text)) == frozen:
            name_only.add(rid)
            return False
        return True

    for b in baseline["rows"]:
        rid = b["id"]

        def unexcused(field, item=None, rid=rid):
            return (rid, field, item) not in approved

        r = rows.get(rid)
        if r is None:
            if unexcused("removed"):
                problems.append(f"{rid}: the row is gone from feature-parity.json, so what it records is no longer kept.")
            continue
        now = baseline_row(r)
        if now["kind"] != b["kind"]:
            problems.append(f"{rid}: its kind changed from {b['kind']} to {now['kind']}.")
        if now["app"] != b["app"]:
            problems.append(f"{rid}: it moved from {b['app']} to {now['app']}.")
        if differs(rid, r["capability"], b["capability_sha256"]) and unexcused("capability"):
            problems.append(f"{rid}: its capability sentence changed by more than the product's name, so what a person "
                            "could do may be lost.")
        if now["auth"] != b["auth"] and unexcused("auth"):
            problems.append(f"{rid}: who may use it changed from {b['auth']} to {now['auth']}.")
        if now["privacy"] != b["privacy"] and unexcused("privacy"):
            problems.append(f"{rid}: its privacy tags changed from {b['privacy']} to {now['privacy']}.")
        if "words_sha256" in b and differs(rid, r.get("words") or "", b["words_sha256"]) and unexcused("words"):
            problems.append(f"{rid}: the words a person is told changed by more than the product's name (only a change "
                            f"{NAME_ONLY}).")
        if "value" in b and (now.get("value"), now.get("unit")) != (b["value"], b["unit"]) and unexcused("value"):
            problems.append(f"{rid}: the limit changed from {b['value']} {b['unit']} to "
                            f"{now.get('value')} {now.get('unit')}.")
        if "focus_after" in b and now.get("focus_after") != b["focus_after"] and unexcused("focus"):
            problems.append(f"{rid}: where focus goes after the failure changed from {b['focus_after']} to "
                            f"{now.get('focus_after')}.")
        if b["kind"] == "disclosure" and r.get("shows") != shows_at.get(rid) and unexcused("shows"):
            problems.append(f"{rid}: when the disclosure shows changed from {shows_at.get(rid)!r} to "
                            f"{r.get('shows')!r}.")
        controls = set(now["controls"])
        for control in b["controls"]:
            if control in controls:
                continue
            if control in {by_name(c) for c in controls}:
                name_only.add(rid)
            elif unexcused("control", control):
                problems.append(f"{rid}: the control {control} is gone from the row.")
        pairs = {tuple(p) for p in now["scripted"]}
        for role, name in sorted({tuple(p) for p in b["scripted"]} - pairs):
            if (role, name) in {(x, by_name(y)) for x, y in pairs}:
                name_only.add(rid)
            elif unexcused("scripted", name):
                problems.append(f"{rid}: the {role} '{name}' that the page builds is gone from the row.")
        for address in sorted(set(b["api"]) - set(now["api"])):
            if unexcused("api", address):
                problems.append(f"{rid}: it no longer uses the address {address}.")
        for region in sorted(set(b.get("announces", [])) - set(now["announces"])):
            if unexcused("announce", region):
                problems.append(f"{rid}: the live region {region} that tells a screen reader what happened is gone.")
    for b in baseline["rows"]:
        for control in b["controls"]:
            if control in inventory["structural_ids"].get(b["app"], []) and (b["id"], "control", control) not in approved:
                problems.append(f"{b['id']}: its control {control} is now listed as structure, so nothing checks it.")
    for app, ids in inventory["structural_ids"].items():
        for sid in ids:
            if sid not in baseline["structural_ids"].get(app, []) and (STRUCTURAL_ROW, "structural", sid) not in approved:
                problems.append(f"{STRUCTURAL_ROW}: {sid} ({app}) was not structure at {BRANCH_POINT}; a new "
                                "structural id needs an owner approval (field structural) naming it, so it cannot hide "
                                "a control or a sentence.")
    for r in inventory["destinations"]:
        if r["kind"] != "disclosure":
            continue
        for control in r["controls"]:
            if control in inventory["structural_ids"].get(r["app"], []):
                problems.append(f"{r['id']}: the disclosure {control} is listed as structure, so its words could vanish.")
        if not r.get("beside"):
            problems.append(f"{r['id']}: the disclosure names no control it must stay beside.")
    return problems, name_only


def parity_problems(inventory, baseline):
    return compare(inventory, baseline)[0]


# ---- the record is complete and well formed -------------------------------------------------------------------------
def test_rows_are_complete_and_well_formed():
    assert ROWS, "the inventory has no rows"
    assert set(INVENTORY["pages"]) == set(APPS)
    roles = set(INVENTORY["vocabulary"]["role"])
    seen = set()
    for r in ROWS:
        where = r.get("id", r)
        kind = r.get("kind")
        assert kind in KINDS, f"{where}: kind {kind!r} is not one of {sorted(KINDS)}"
        fields = FIELDS | EXTRA[kind]
        assert set(r) - {"announces"} == fields, f"{where}: fields {sorted((set(r) - {'announces'}) ^ fields)} missing " \
                                                 "or unknown"
        assert r["id"] not in seen, f"{where}: id used twice"
        seen.add(r["id"])
        assert r["app"] in APPS, f"{where}: unknown app {r['app']!r}"
        assert isinstance(r["label"], str) and r["label"].strip(), f"{where}: no label"
        assert isinstance(r["capability"], str) and r["capability"].strip(), f"{where}: no capability"
        assert r["auth"] in AUTH, f"{where}: auth {r['auth']!r} is not one of {sorted(AUTH)}"
        assert set(r["privacy"]) <= PRIVACY, f"{where}: unknown privacy tag in {r['privacy']}"
        assert isinstance(r["cli_only"], bool), f"{where}: cli_only is not true or false"
        assert set(r["target"]) == {"group", "mode", "route"}, f"{where}: target needs group, mode and route"
        assert r["check"] is None or (isinstance(r["check"], str) and r["check"]), f"{where}: check is not a test name"
        for s in r["scripted"]:
            assert set(s) in ({"role", "name", "in"}, {"role", "name", "in", "parts"}) and s["role"] in roles \
                and isinstance(s["name"], str) and s["name"].strip(), \
                f"{where}: scripted control {s} needs a role from the vocabulary, a name, 'in' and maybe 'parts'"
        for a in r.get("announces", []):
            assert set(a) == {"region", "in", "match", "says"} and all(isinstance(a[k], str) and a[k].strip() for k in a), \
                f"{where}: live region {a} needs region, in, match and says"
        current = r["current"]
        keys = {"view", "section", "file", "line"} | ({"match"} if kind == "limit" else set())
        assert set(current) == keys, f"{where}: current needs {sorted(keys)}"
        source = ROOT / current["file"]
        assert source.is_file(), f"{where}: {current['file']} does not exist"
        assert isinstance(current["line"], int) and 1 <= current["line"] <= len(source.read_text().splitlines()), \
            f"{where}: line {current['line']} is outside {current['file']}"
        if kind in WORDED:
            assert isinstance(r["words"], str) and r["words"].strip(), f"{where}: a {kind} without words"
        if kind == "limit":
            assert isinstance(r["value"], (int, float)) and not isinstance(r["value"], bool), f"{where}: value not a number"
            assert isinstance(r["unit"], str) and r["unit"].strip(), f"{where}: a limit without a unit"
            assert isinstance(current["match"], str) and current["match"].strip(), f"{where}: a limit without match"


def test_every_cited_file_is_product_code():
    """Every page, every row's `current.file`, and every file a scripted name or live region is found in lies under
    src/neuroscifi/ and exists: words, values and controls are checked against the product, never against a document,
    the generated FEATURE_PARITY.md or a test."""
    outside = [f"pages.{app}: {path}" for app, path in INVENTORY["pages"].items() if not product_file(path)]
    for r in ROWS:
        if not product_file(r["current"]["file"]):
            outside.append(f"{r['id']}: current.file {r['current']['file']}")
        outside += [f"{r['id']}: scripted '{s['name']}' in {s.get('in')}" for s in r["scripted"]
                    if not product_file(s.get("in"))]
        outside += [f"{r['id']}: live region {a['region']} in {a['in']}" for a in r.get("announces", [])
                    if not product_file(a["in"])]
    assert not outside, f"these point outside the product code ({SRC}) or at no file:\n" + "\n".join(outside)


@pytest.mark.parametrize("app", APPS)
def test_every_element_id_is_in_exactly_one_row_or_structural(app):
    ids = page_ids(app)
    structural = set(INVENTORY["structural_ids"][app])
    owners = {}
    for r in ROWS:
        if r["app"] == app:
            for control in r["controls"]:
                owners.setdefault(control, []).append(r["id"])
    problems = []
    for element in ids:
        rows = owners.get(element, [])
        if element in structural and rows:
            problems.append(f"{element}: structural and also a control of {rows}")
        elif element not in structural and len(rows) != 1:
            problems.append(f"{element}: a control of {len(rows)} rows {rows}, needs exactly one or structural_ids")
    assert not problems, f"{INVENTORY['pages'][app]}:\n" + "\n".join(problems)


@pytest.mark.parametrize("app", APPS)
def test_every_inventoried_id_is_on_its_page(app):
    ids = set(page_ids(app))
    stale = sorted({c for r in ROWS if r["app"] == app for c in r["controls"]} - ids)
    stale += sorted(f"{s} (structural)" for s in set(INVENTORY["structural_ids"][app]) - ids)
    assert not stale, f"ids no longer on {INVENTORY['pages'][app]}: {stale}"


def test_every_console_route_is_in_some_row():
    missing = sorted(console_routes() - addresses({"console", "gallery"}))
    assert not missing, f"console server routes no inventory row lists: {missing}"


def test_every_pocket_route_is_in_some_row():
    missing = sorted(pocket_routes() - addresses({"pocket"}))
    assert not missing, f"Pocket bridge routes no inventory row lists: {missing}"


def test_every_listed_server_address_exists():
    """An /api/ address in a row is a real route of the server that serves that page (no typos, nothing removed)."""
    unknown = sorted(a for a in addresses({"console", "gallery"}) if "/api/" in a and a not in console_routes())
    unknown += sorted(a for a in addresses({"pocket"}) if "/api/" in a and a not in pocket_routes())
    assert not unknown, f"addresses no server answers: {unknown}"


def test_command_line_only_rows_name_what_the_console_lists():
    """The console's own "Only from the command line" card is covered, and a command line row has no page parts."""
    page = (ROOT / INVENTORY["pages"]["console"]).read_text()
    card = page[page.index('id="h-cli"'):]
    card = card[:card.index("</article>")]
    commands = re.findall(r"<code>(nsf [^<]+)</code>", card)
    assert commands, "the console's command-line card lists no commands"
    cli_rows = [r for r in ROWS if r["cli_only"]]
    for command in commands:
        assert any(command in r["note"] for r in cli_rows), f"no command-line row names {command!r}"
    for r in cli_rows:
        assert not r["controls"] and not r["scripted"] and not r["api"], \
            f"{r['id']}: a command-line row has no controls or addresses"


def test_disclosure_and_recovery_words_are_what_the_code_says_today():
    """The `words` of a disclosure or recovery sentence are in its product file now, word for word ("${…}" is what the
    page fills in)."""
    wrong = [f"{r['id']}: {r['current']['file']} does not say: {r['words']}" for r in ROWS
             if r["kind"] in WORDED and (not product_file(r["current"]["file"])
                                         or " ".join(r["words"].split()) not in said(r["current"]["file"]))]
    assert not wrong, "\n".join(wrong)


def test_disclosures_name_a_control_that_exists():
    """`beside` is an element id of the row's page, or a control (role and name) a row of the same app records."""
    wrong = [f"{r['id']}: beside {r['beside']}, which is not on {INVENTORY['pages'][r['app']]} or recorded by any row"
             for r in ROWS if r["kind"] == "disclosure" and not names_control(r["app"], r["beside"], ROWS)]
    assert not wrong, "\n".join(wrong)


def test_recovery_focus_names_a_control_that_exists():
    """`focus_after` is null (focus does not move), an element id of the row's page, or a recorded scripted control."""
    wrong = [f"{r['id']}: focus_after {r['focus_after']}, which is not on {INVENTORY['pages'][r['app']]} or recorded"
             for r in ROWS if r["kind"] == "recovery" and r["focus_after"] is not None
             and not names_control(r["app"], r["focus_after"], ROWS)]
    assert not wrong, "\n".join(wrong)


def test_limit_values_are_written_on_the_line_they_cite():
    """A limit's `current.match` is how the code writes it, exactly, on the line `current` cites, and that fragment
    holds the limit's `value` as a number: another number elsewhere on the line does not count."""
    wrong = []
    for r in ROWS:
        if r["kind"] != "limit":
            continue
        file, line, match = r["current"]["file"], r["current"]["line"], r["current"]["match"]
        text = (ROOT / file).read_text().splitlines()[line - 1] if product_file(file) else ""
        if match not in text:
            wrong.append(f"{r['id']}: {file}:{line} does not write {match!r}")
        elif not re.search(rf"(?<![\w.]){re.escape(str(r['value']))}(?![\d_])", match):
            wrong.append(f"{r['id']}: {match!r} does not hold the value {r['value']}")
    assert not wrong, "\n".join(wrong)


def test_scripted_names_are_built_by_the_code():
    problems = scripted_problems(ROWS)
    assert not problems, "\n".join(problems)


def test_every_live_region_is_in_some_row():
    """Every element that is aria-live or role status or alert, in the five web folders, is recorded by a row's
    `announces` (each recorded region is such an element of its file), so none can go without the gate noticing."""
    problems, regions = [], {}
    for r in ROWS:
        for a in r.get("announces", []):
            if not app_source(a["in"], r):
                problems.append(f"{r['id']}: live region {a['region']} is in {a['in']}, not a source file of the app")
            if regions.setdefault((a["in"], a["region"]), a["match"]) != a["match"]:
                problems.append(f"{r['id']}: live region {a['region']} is recorded with two different matches")
    by_file = {}
    for (file, _), match in regions.items():
        by_file.setdefault(file, []).append(match)
    scanned = live_files()
    problems += [f"{file}: holds a recorded live region but is not in the web folders" for file in by_file
                 if file not in scanned]
    for file in scanned:
        units, matches = live_units(file), by_file.get(file, [])
        problems += [f"{file}: a live region no row records: {unit.strip()[:120]}" for unit in units
                     if not any(m in unit for m in matches)]
        for match in sorted(set(matches)):
            have = sum(match in unit for unit in units)
            if have < matches.count(match):
                problems.append(f"{file}: {matches.count(match)} recorded live regions are made by {match!r}, but "
                                f"{have} live element(s) of the file are")
    assert not problems, "\n".join(problems)


def test_readable_copy_lists_every_row():
    missing = [r["id"] for r in ROWS if f"`{r['id']}`" not in MARKDOWN]
    assert not missing, f"FEATURE_PARITY.md does not list: {missing}"

    def section(title):
        text = MARKDOWN[MARKDOWN.index(f"\n## {title}"):]
        return text[:text.index("\n## ", 1)]
    tables = {"disclosure": section("Disclosures"), "limit": section("Limits"), "recovery": section("After a failure")}
    misplaced = [r["id"] for r in ROWS if r["kind"] in tables and f"`{r['id']}`" not in tables[r["kind"]]]
    live = section("Live regions")
    misplaced += [f"{r['id']} {a['region']}" for r in ROWS for a in r.get("announces", [])
                  if f"`{a['region']}`" not in live]
    assert not misplaced, f"FEATURE_PARITY.md does not list these in their own table: {misplaced}"


# ---- the frozen baseline, the owner's decisions and the parity gate ------------------------------------------------
def test_the_baseline_is_sealed_and_pinned():
    """The baseline says what it holds (its digest) and this file pins that digest, so it cannot be redone quietly."""
    assert BASELINE["frozen_from"] == BRANCH_POINT
    assert BASELINE["digest"] == seal(BASELINE), "feature-parity.baseline.json was changed after it was sealed"
    assert BASELINE["digest"] == BASELINE_DIGEST, "feature-parity.baseline.json is not the baseline this test pins"


def test_every_baseline_row_still_resolves():
    """Each row of the baseline is still a row of the inventory, or the owner approved its removal."""
    removed = {rid for rid, field, _ in excused(INVENTORY, BASELINE) if field == "removed"}
    now = {r["id"] for r in ROWS}
    lost = [b["id"] for b in BASELINE["rows"] if b["id"] not in now and b["id"] not in removed]
    assert not lost, f"baseline rows that are neither in the inventory nor approved as removed: {lost}"


def test_owner_decisions_are_recorded():
    """`owner_decisions` (committed) holds each decision an approval may cite: an id, a real date, a summary, the
    approval fields it may excuse and the rows it may excuse them on (ids, or prefixes ending in "*"). Where this
    checkout has the owner's own files (.omc/ is not committed), each id is confirmed there too."""
    decisions = INVENTORY["owner_decisions"]
    problems = []
    ids = [x.get("id") if isinstance(x, dict) else None for x in decisions]
    if IDENTITY not in ids:
        problems.append(f"{IDENTITY}, the owner's identity directive, is not recorded")
    problems += [f"{i}: recorded twice" for i in sorted({i for i in ids if ids.count(i) > 1}, key=str)]
    for x in decisions:
        if not isinstance(x, dict) or set(x) != DECISION_KEYS:
            problems.append(f"{x}: needs exactly id, date, summary, fields and rows")
            continue
        if not real_day(x["date"], x["id"]):
            problems.append(f"{x['id']}: date {x['date']!r} is not a real date from {first_day(x['id'])} to today")
        if not isinstance(x["summary"], str) or not x["summary"].strip():
            problems.append(f"{x['id']}: no summary")
        if not isinstance(x["fields"], list) or not x["fields"] or not set(x["fields"]) <= APPROVABLE:
            problems.append(f"{x['id']}: fields must be a list of approval fields from {sorted(APPROVABLE)}")
        if not isinstance(x["rows"], list) or not x["rows"] or not all(
                isinstance(r, str) and r.strip() and "*" not in r[:-1] and r != "*" for r in x["rows"]):
            problems.append(f"{x['id']}: rows must list row ids, or prefixes ending in '*' (never '*' alone)")
    owner = ROOT / ".omc" / "handoffs" / "presence"
    if owner.is_dir():
        for x in decisions:
            if not isinstance(x, dict):
                continue
            if x.get("id") == IDENTITY:
                if not (owner / "IDENTITY_DIRECTIVE.md").is_file():
                    problems.append(f"{IDENTITY}: .omc/handoffs/presence/IDENTITY_DIRECTIVE.md is missing")
                continue
            if x.get("id") in DIRECTIVE_DECISIONS:
                directive = owner / "DIRECTIVE.md"
                quoted = re.findall(r'"([^"]+)"', str(x.get("summary")))
                if not directive.is_file():
                    problems.append(f"{x.get('id')}: .omc/handoffs/presence/DIRECTIVE.md is missing")
                elif not quoted:
                    problems.append(f"{x.get('id')}: the summary quotes no sentence of the directive")
                else:
                    lines = {line.strip() for line in directive.read_text().splitlines()}
                    problems += [f"{x.get('id')}: {q!r} is not a line of the directive, word for word" for q in quoted
                                 if q not in lines]
                continue
            listed = owner / "OWNER_DECISIONS.md"
            if not listed.is_file():
                problems.append(f"{x.get('id')}: .omc/handoffs/presence/OWNER_DECISIONS.md is missing, so the "
                                "decision cannot be confirmed")
            elif not re.search(rf"^(?:#+\s+|\|\s*|[-*]\s+)?(?:\*\*)?{re.escape(str(x.get('id')))}\b",
                               listed.read_text(), re.M):
                problems.append(f"{x.get('id')}: no heading or list id in .omc/handoffs/presence/OWNER_DECISIONS.md")
            else:
                text = " ".join(listed.read_text().split())
                problems += [f"{x.get('id')}: the owner's words {w[:40]!r}… are not in "
                             ".omc/handoffs/presence/OWNER_DECISIONS.md, word for word"
                             for w in OWNER_WORDS.get(x.get("id"), ()) if " ".join(w.split()) not in text]
    for x in decisions:
        if isinstance(x, dict):
            summary = " ".join(str(x.get("summary")).split())
            problems += [f"{x.get('id')}: the summary does not quote the owner's words {w[:40]!r}… whole, word for word"
                         for w in OWNER_WORDS.get(x.get("id"), ()) if f'"{w}"' not in summary]
    assert not problems, "\n".join(problems)


def test_owner_decisions_are_pinned():
    """The committed list is the authority on a fresh clone (no .omc/), so its growth is loud: each decision's id and
    the digest of its whole entry are pinned in OWNER_DECISIONS_PINNED above, and differ only by an edit of this file."""
    problems = decision_pin_problems(INVENTORY)
    assert not problems, "\n".join(problems)


def test_owner_approvals_are_complete():
    problems = approval_problems(INVENTORY, BASELINE)
    assert not problems, "\n".join(problems)


def test_the_identity_decision_is_scoped_to_the_name():
    """IDENTITY-2026-12-02 may excuse only changes of words and names, on the rows that named the product at dc64085
    or that the brand audit lists, and the emblem's three structural ids; never a removal, an address, who may use a
    row, its privacy, a limit, where focus goes or when a disclosure shows."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == IDENTITY)
    assert set(x["fields"]) == {"words", "capability", "scripted", "control", "structural"}, x["fields"]
    assert not [r for r in x["rows"] if r.endswith("*")], "the identity decision lists its rows one by one"
    structural = sorted(r for r in x["rows"] if r.startswith(f"{STRUCTURAL_ROW}:"))
    assert structural == [f"{STRUCTURAL_ROW}:{i}" for i in ("emblemHint", "nsf-em-fill", "nsf-em-stroke")], structural
    known = {b["id"] for b in BASELINE["rows"]}
    assert set(x["rows"]) - set(structural) <= known, "the identity decision names a row the baseline does not hold"


def test_the_privacy_sentence_decision_is_scoped_to_its_place():
    """O27 moves the privacy sentence from the ask box to a settings page. The gate does not compare where a row
    points (`current`, `beside`), so the decision may excuse only what that move changes and the gate compares: when
    the sentence shows and the capability sentence that says where a person is told it, on its two rows; never the
    words, a control or a removal (the cases below prove each)."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == PRIVACY_SENTENCE)
    assert x["date"] == "2026-12-03", x["date"]
    assert set(x["fields"]) == {"capability", "shows"}, x["fields"]
    assert sorted(x["rows"]) == sorted(PRIVACY_SENTENCE_ROWS), x["rows"]
    assert "Add this to a settings page instead." in x["summary"], "the summary quotes the owner's answer"


def test_the_agent_name_decision_is_scoped_to_the_agent_words():
    """AGENT-NAME may excuse only the words and the scripted names of the rows whose sentences name the one you talk to
    (package W): never a removal, a control, an address, who may use a row, its privacy, a limit, where focus goes or when
    a disclosure shows; its rows are listed one by one and every one is a baseline row."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == AGENT_NAME)
    assert x["date"] == "2026-12-05", x["date"]
    assert set(x["fields"]) == {"words", "scripted"}, x["fields"]
    assert sorted(x["rows"]) == [
        "console.disclose.autonomy", "console.disclose.autonomy-confirm", "console.disclose.voice",
        "console.disclose.voice-consent", "console.disclose.web-off", "console.recover.web-off",
        "pocket.disclose.push", "pocket.disclose.research", "pocket.disclose.share-episode", "pocket.disclose.voice",
        "pocket.disclose.voice-consent", "pocket.notification-open"], x["rows"]
    assert not [r for r in x["rows"] if "*" in r or r.startswith(f"{STRUCTURAL_ROW}:")], x["rows"]
    assert set(x["rows"]) <= {b["id"] for b in BASELINE["rows"]}
    assert f'"{AGENT_NAME_WORDS}"' in x["summary"]


def test_the_machine_words_decision_is_scoped_to_the_machine_words():
    """MACHINE-WORDS-2026-12-05 may excuse only the words and the scripted names of the rows that named the computer
    "Spark", and one `shows` (a fold renamed, MACHINE_WORDS_SHOWS); never a removal, a control, an address, who may use a
    row, its privacy, a limit or where focus goes; its rows are listed one by one and every one is a baseline row."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == MACHINE_WORDS)
    assert x["date"] == "2026-12-05", x["date"]
    assert set(x["fields"]) == {"words", "scripted", "shows"}, x["fields"]
    assert sorted(x["rows"]) == [
        "console.disclose.nodes", "console.disclose.phone-fingerprint", "console.disclose.voice-check",
        "console.disclose.voice-check-report", "console.phones", "pocket.disclose.outbox-remove",
        "pocket.disclose.push-optout", "pocket.disclose.unpair-all", "pocket.disclose.voice-check",
        "pocket.disclose.voice-check-report", "pocket.disclose.wipe", "pocket.nav", "pocket.pair-nudge",
        "pocket.recover.daily-budget", "pocket.recover.episode-unreachable", "pocket.recover.later-budget",
        "pocket.recover.later-error", "pocket.recover.later-off", "pocket.recover.later-pairing",
        "pocket.recover.later-storage", "pocket.recover.later-unpaired", "pocket.recover.later-unverified",
        "pocket.recover.no-pin", "pocket.recover.node-clock", "pocket.recover.node-node-revoked",
        "pocket.recover.node-reenrol", "pocket.recover.node-replayed", "pocket.recover.node-signature-invalid",
        "pocket.recover.node-signature-required", "pocket.recover.node-unknown-node", "pocket.recover.offline-wait",
        "pocket.recover.pair-code", "pocket.recover.pair-error", "pocket.recover.pair-family-full",
        "pocket.recover.pair-unreachable", "pocket.recover.pairing-ended", "pocket.recover.pairing-ended-help",
        "pocket.recover.private-spark", "pocket.recover.push-limit", "pocket.recover.refused-long",
        "pocket.recover.refused-private", "pocket.recover.rejected", "pocket.recover.research-storage",
        "pocket.recover.try-again", "pocket.recover.unreachable", "pocket.recover.unreachable-research",
        "pocket.recover.unverified", "pocket.recover.writes-storage", "setup.disclose.certificate",
        "setup.disclose.impostor", "setup.disclose.private", "setup.verify"], x["rows"]
    assert not [r for r in x["rows"] if "*" in r or r.startswith(f"{STRUCTURAL_ROW}:")], x["rows"]
    assert set(x["rows"]) <= {b["id"] for b in BASELINE["rows"]}
    assert f'"{MACHINE_WORDS_WORDS}"' in x["summary"]
    shows = [a["row"] for a in INVENTORY["owner_approved_changes"] if a["decision"] == MACHINE_WORDS and a["field"] == "shows"]
    assert shows == ["setup.disclose.impostor"], shows
    assert row_of(INVENTORY, "setup.disclose.impostor")["shows"] == "inside the fold 'Check it is really your machine'"


def test_the_two_wording_decisions_let_in_only_the_values_they_pin():
    """Each AGENT-NAME and MACHINE-WORDS approval is pinned to its new value (W_NOW): every approval has a pin and
    every pin an approval, and a later change of the same field (the words, a scripted name, when a sentence shows)
    is not excused by it."""
    mine = {(a["row"], a["field"], a["item"]) for a in INVENTORY["owner_approved_changes"]
            if a["decision"] in (AGENT_NAME, MACHINE_WORDS)}
    pairing = {(a["row"], a["field"], a["item"]) for a in INVENTORY["owner_approved_changes"]
               if a["decision"] == PAIRING}
    assert pairing == set(PAIRING_NOW)
    assert mine == set(W_NOW), sorted(mine ^ set(W_NOW), key=str)
    for rid, field, change, words in (
            ("pocket.disclose.voice", "words", lambda r: r.__setitem__("words", "Talk to {agent}."),
             "words a person is told changed"),
            ("pocket.nav", "scripted", lambda r: [s.__setitem__("name", "Your computer") for s in r["scripted"]
                                                  if s["name"] == "Your machine"], "that the page builds is gone"),
            ("setup.disclose.impostor", "shows", lambda r: r.__setitem__("shows", "always"),
             "when the disclosure shows changed")):
        inventory = tampered(lambda i: change(row_of(i, rid)))
        assert any("(W_NOW)" in p for p in approval_problems(inventory, BASELINE)), (rid, field)
        gate_says(inventory, rid, words)


def test_the_d_n7_decision_lets_in_only_the_web_off_sentence_it_pins():
    """NERVOUS-D-N7 may excuse one thing: the words of console.disclose.web-off, and only the value D_N7_NOW pins (lane
    N23's clause "except to act in a place you allowed"); its summary quotes the owner's answer, and says the words
    are the lane's. A later change of the same words is not excused by it."""
    rid = "console.disclose.web-off"
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == D_N7)
    assert (x["date"], x["fields"], x["rows"]) == ("2026-12-10", ["words"], [rid]), x
    assert "answer standing questions with the ai recommended answers" in x["summary"]
    assert "are lane N23's, not the owner's" in x["summary"]
    mine = {(a["row"], a["field"], a["item"]) for a in INVENTORY["owner_approved_changes"] if a["decision"] == D_N7}
    assert mine == set(D_N7_NOW)
    assert "except to act in a place you allowed" in row_of(INVENTORY, rid)["words"]
    inventory = tampered(lambda i: row_of(i, rid).__setitem__(
        "words", row_of(i, rid)["words"].replace("a place you allowed", "any place")))
    assert any("(D_N7_NOW)" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, rid, "words a person is told changed")


def test_the_day1_run_decision_lets_in_only_the_four_stale_texts_it_pins():
    """DAY1-RUN-2026-12-16 may excuse the words of the four console texts DAY1-L12 names, and only the values
    DAY1_RUN_NOW pins; its summary quotes the owner's words and the prompt, and says the wording is not the owner's. A
    later change of the same words is not excused by it."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == DAY1_RUN)
    assert (x["date"], x["fields"], sorted(x["rows"])) == ("2026-12-16", ["words"], sorted(r for r, _, _ in DAY1_RUN_NOW))
    assert '"Run the execution prompt."' in x["summary"] and '"one table of plain words"' in x["summary"]
    assert "docs/release/uat-2026-12-16/EXECUTION_PROMPT.md" in x["summary"]
    assert "did not approve the new wording itself" in x["summary"]
    mine = {(a["row"], a["field"], a["item"]) for a in INVENTORY["owner_approved_changes"] if a["decision"] == DAY1_RUN}
    assert mine == set(DAY1_RUN_NOW)
    rid = "console.recover.offline"
    assert "nsf start" in row_of(INVENTORY, rid)["words"]
    inventory = tampered(lambda i: row_of(i, rid).__setitem__(
        "words", row_of(i, rid)["words"].replace("nsf start", "nsf console")))
    assert any("(DAY1_RUN_NOW)" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, rid, "words a person is told changed")


def test_the_day1_o8_decision_covers_only_its_two_new_pocket_rows():
    """DAY1-O8-2026-12-17 cites O-3 and O-8 and says the wording is not the owner's; it covers only Pocket's two new rows
    (Keep this device paired?, and the code), which hold the values DAY1_O8_NEW_ROWS pins, with the statement O-8 asks
    for on the page; no approval cites it, because no existing row changed."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == DAY1_O8)
    assert (x["date"], sorted(x["rows"])) == ("2026-12-17", sorted(DAY1_O8_NEW_ROWS))
    assert x["fields"] == ["capability", "control", "scripted", "announce"]
    assert all(w in x["summary"] for w in ("O-3", "O-8", "docs/release/day1-2026-12-16/DECISIONS.md",
                                           "The owner did not approve the wording itself"))
    assert not [a for a in INVENTORY["owner_approved_changes"] if a["decision"] == DAY1_O8]
    for rid, pin in DAY1_O8_NEW_ROWS.items():
        row = row_of(INVENTORY, rid)
        assert row["current"]["file"] == POCKET_PAGE and digest(row["capability"]) == pin["capability"], rid
        assert (row["controls"], row["scripted"]) == (pin["controls"], pin["scripted"]), rid
        assert [a["region"] for a in row["announces"]] == pin["announces"], rid
    page = (ROOT / POCKET_PAGE).read_text()
    for words in ("whoever holds it unlocked can read what you told your Neuro agent and your last exchanges",
                  "talk to your Neuro agent as you", "Everyone who uses this browser could then read this pairing",
                  "Keep this device paired?", ">Keep this device paired</button>", ">Only for now</button>",
                  "Add a code (optional)", ">Forget this pairing</button>"):
        assert words in page, words


def test_disclosures_say_when_they_show():
    """`shows` is "always" or says when the sentence is visible: "while …", "when …", "after …", "inside the fold
    '…'" (the fold's summary is in the row's file), "in the dialog that asks before …" or "in the browser's
    confirmation box that asks before …"."""
    wrong = []
    for r in ROWS:
        if r["kind"] != "disclosure":
            continue
        shows = r["shows"]
        if not isinstance(shows, str) or not SHOWS.match(shows):
            wrong.append(f"{r['id']}: shows {shows!r} is not 'always' or one of the forms of SHOWS")
        elif FOLD.match(shows) and FOLD.match(shows)[1] not in said(r["current"]["file"]):
            wrong.append(f"{r['id']}: {r['current']['file']} has no fold '{FOLD.match(shows)[1]}'")
    assert not wrong, "\n".join(wrong)


def test_when_disclosures_showed_at_the_branch_point_is_pinned():
    """The baseline does not hold `shows`, so feature-parity.pages.json records each baseline disclosure's value at
    dc64085, and this file pins that record's digest."""
    shows_at = PAGES["shows_at_dc64085"]
    disclosures = {b["id"] for b in BASELINE["rows"] if b["kind"] == "disclosure"}
    assert set(shows_at) == disclosures, sorted(set(shows_at) ^ disclosures)
    assert digest(json.dumps(shows_at, sort_keys=True, ensure_ascii=False)) == SHOWS_AT_BRANCH_POINT_DIGEST, \
        "shows_at_dc64085 in feature-parity.pages.json is not the record this test pins"


@pytest.mark.parametrize("app", APPS)
def test_the_words_of_each_page_are_pinned(app):
    """Every sentence a page writes is pinned: a new one (a disclosure or a limit without an id included) fails until
    the inventory's digest changes in the same commit, so it shows in the inventory's diff."""
    assert set(INVENTORY["page_words"]) == set(INVENTORY["pages"].values()) == set(PAGES["pages"])
    problems = page_words_problems(INVENTORY, PAGES, INVENTORY["pages"][app])
    assert not problems, "\n".join(problems)


def test_nothing_left_the_record_without_the_owner():
    problems = parity_problems(INVENTORY, BASELINE)
    assert not problems, "\n".join(problems)


def test_rows_changed_by_the_name_only_are_counted(capsys):
    """Shown on every run, so a reviewer sees how many rows rely on the name-only rule."""
    name_only = sorted(compare(INVENTORY, BASELINE)[1])
    with capsys.disabled():
        print(f"\n[feature parity] {len(name_only)} row(s) {NAME_ONLY}" + (f": {', '.join(name_only)}" if name_only else ""))
    assert len(name_only) <= len(BASELINE["rows"])


def test_every_check_names_an_existing_test():
    """`check` is "path/to/test_file.py::test_name" (or ::Class::test_name) of a real test. A misspelt name cannot fake
    coverage. Rows still without one are counted here; the final validation (7A) fails while any is left."""
    bad = []
    for r in ROWS:
        if r["check"] is None:
            continue
        path, _, name = r["check"].partition("::")
        file = ROOT / path
        if not path.endswith(".py") or not file.is_file() or not name:
            bad.append(f"{r['id']}: {r['check']}")
            continue
        names = set()
        for node in ast.walk(ast.parse(file.read_text())):
            if isinstance(node, ast.ClassDef):
                names |= {f"{node.name}::{f.name}" for f in node.body if isinstance(f, ast.FunctionDef)}
            elif isinstance(node, ast.FunctionDef) and node.name.startswith("test"):
                names.add(node.name)
        if name not in names:
            bad.append(f"{r['id']}: {r['check']}")
    missing = sum(1 for r in ROWS if r["check"] is None)
    assert not bad, f"{missing} of {len(ROWS)} rows have no check yet; these checks name no existing test: {bad}"


# ---- the gate is tested: each case breaks a copy of the inventory in one way --------------------------------------
def tampered(change):
    inventory = copy.deepcopy(INVENTORY)
    change(inventory)
    return inventory


def row_of(inventory, rid):
    return next(r for r in inventory["destinations"] if r["id"] == rid)


def first(kind, test=lambda r: True):
    return next(r["id"] for r in ROWS if r["kind"] == kind and test(r))


def gate_says(inventory, rid, words, baseline=BASELINE):
    problems = [p for p in parity_problems(inventory, baseline) if p.startswith(f"{rid}:")]
    assert any(words in p for p in problems), f"the gate did not report '{words}' for {rid}: {problems}"


def gate_passes(inventory, rid, baseline=BASELINE):
    problems = [p for p in parity_problems(inventory, baseline) if p.startswith(f"{rid}:")]
    assert not problems, problems


def approval(row, field, item=None, decision=IDENTITY, day="2026-12-02"):
    return {"row": row, "field": field, "item": item, "reason": "test", "decision": decision,
            "approved_by_owner_on": day}


# A decision made up for the gate's own tests, wide in its fields, narrow in its rows. `decided` adds it to a copy of
# the inventory and pins it for the one test, as a real decision is pinned in OWNER_DECISIONS_PINNED.
TESTING = {"id": "TEST-2026-12-02", "date": "2026-12-02", "summary": "made up for the gate's own tests",
           "fields": sorted(APPROVABLE), "rows": ["console.research.*", "console.disclose.ask"]}


@pytest.fixture
def decided(monkeypatch):
    monkeypatch.setitem(OWNER_DECISIONS_PINNED, TESTING["id"], decision_digest(TESTING))
    return lambda inventory: inventory["owner_decisions"].append(copy.deepcopy(TESTING))


def test_gate_catches_a_removed_row():
    rid = "console.research.ask"
    inventory = tampered(lambda i: i["destinations"].remove(row_of(i, rid)))
    gate_says(inventory, rid, "the row is gone")


@pytest.mark.parametrize("field, value, words", [
    ("capability", "Something else.", "capability sentence changed"),
    ("kind", "limit", "kind changed"),
    ("auth", "none", "who may use it changed"),
    ("privacy", [], "privacy tags changed"),
])
def test_gate_catches_a_changed_row(field, value, words):
    rid = "console.research.monitors"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__(field, value)), rid, words)


def test_gate_catches_changed_disclosure_words():
    rid = "pocket.disclose.push"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("words", "Off by default.")), rid, "words a person is told")


def test_gate_catches_changed_recovery_words():
    rid = "console.recover.web-off"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("words", "Web access is off.")), rid, "words a person is told")


def test_gate_catches_a_moved_focus():
    rid = "console.recover.web-off"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("focus_after", None)), rid, "where focus goes")


def test_gate_catches_a_changed_limit():
    rid = "pocket.limit.questions-per-hour"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("value", 1000)), rid, "the limit changed from 10")


def test_gate_catches_a_control_moved_into_structure():
    rid, control = "console.research.monitors", "monitorBtn"

    def move(i):
        row_of(i, rid)["controls"].remove(control)
        i["structural_ids"]["console"].append(control)
    gate_says(tampered(move), rid, f"its control {control} is now listed as structure")


def test_gate_catches_a_lost_control():
    rid = "pocket.spark.paired"
    gate_says(tampered(lambda i: row_of(i, rid)["controls"].remove("unpairall")), rid, "the control unpairall is gone")


def test_gate_catches_a_lost_scripted_control():
    rid = "console.autonomy.nodes"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__(
        "scripted", [s for s in row_of(i, rid)["scripted"] if s["name"] != "Revoke {label}"])),
        rid, "the button 'Revoke {label}' that the page builds is gone")


def test_gate_catches_a_lost_address():
    rid = "console.research.monitors"
    gate_says(tampered(lambda i: row_of(i, rid)["api"].remove("POST /api/web/monitors/{id}/stop")),
              rid, "no longer uses the address POST /api/web/monitors/{id}/stop")


def test_gate_catches_a_lost_live_region():
    rid = "console.research.monitors"
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__(
        "announces", [a for a in row_of(i, rid)["announces"] if a["region"] != "monitorStatus"])),
        rid, "the live region monitorStatus")


def test_gate_catches_a_disclosure_hidden_as_structure():
    rid = "console.disclose.ask"
    gate_says(tampered(lambda i: i["structural_ids"]["console"].append("askHelp")), rid,
              "the disclosure askHelp is listed as structure")


def test_gate_catches_a_disclosure_without_beside():
    rid = first("disclosure")
    gate_says(tampered(lambda i: row_of(i, rid).__setitem__("beside", None)), rid, "names no control it must stay beside")


# ---- the critic's three ways round the gate, each now refused -------------------------------------------------------
def test_a_row_citing_a_document_is_refused(monkeypatch):
    """(a) A row whose words or value are "found" in FEATURE_PARITY.md (or any file outside src/neuroscifi/)."""
    inventory = tampered(lambda i: row_of(i, "console.disclose.ask")["current"].__setitem__(
        "file", "docs/ui/FEATURE_PARITY.md"))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="point outside the product code"):
        test_every_cited_file_is_product_code()
    with pytest.raises(AssertionError, match="console.disclose.ask"):
        test_disclosure_and_recovery_words_are_what_the_code_says_today()


def test_a_made_up_scripted_control_is_refused():
    """(b) A scripted control no code builds."""
    inventory = tampered(lambda i: row_of(i, "console.research.ask")["scripted"].append(
        {"role": "button", "name": "Zzz no code builds this", "in": "src/neuroscifi/console/web/console.js"}))
    problems = scripted_problems(inventory["destinations"])
    assert any("Zzz no code builds this" in p and "is not built by" in p for p in problems), problems


def test_a_scripted_control_found_outside_its_app_is_refused():
    inventory = tampered(lambda i: row_of(i, "pocket.research.view")["scripted"][0].__setitem__(
        "in", "src/neuroscifi/console/web/console.js"))
    assert any("not a source file of the pocket app" in p for p in scripted_problems(inventory["destinations"]))


def test_a_limit_matched_by_another_number_on_its_line_is_refused(monkeypatch):
    """pocket/web/research-ui.mjs:17 writes MAX=300 and MAX_BYTES=1024 on one line: 1024 is not the character limit."""
    inventory = tampered(lambda i: row_of(i, "pocket.limit.question-chars").__setitem__("value", 1024))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="'MAX=300' does not hold the value 1024"):
        test_limit_values_are_written_on_the_line_they_cite()


def test_an_unrecorded_live_region_is_refused(monkeypatch):
    rid = "console.research.monitors"
    inventory = tampered(lambda i: row_of(i, rid).__setitem__(
        "announces", [a for a in row_of(i, rid)["announces"] if a["region"] != "monitorStatus"]))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match='a live region no row records: <p id="monitorStatus"'):
        test_every_live_region_is_in_some_row()


def test_parts_that_do_not_give_the_name_are_refused():
    def change(i):
        s = next(s for s in row_of(i, "console.research.monitors")["scripted"] if s["name"] == "Pause monitor: {topic}")
        s["name"] = "Delete monitor: {topic}"
    assert any("gives the words ['delete']" in p for p in scripted_problems(tampered(change)["destinations"]))


# (c) one approval let a whole row through: approvals are now narrow --------------------------------------------------
@pytest.mark.parametrize("entry, words", [
    ({"row": "console.research.ask", "field": "removed", "item": None, "reason": "r", "approved_by_owner_on": "2026-12-02"},
     "needs exactly"),
    ({"id": "console.research.ask", "reason": "r", "approved_by_owner_on": "2026-12-02"}, "needs exactly"),
    (approval("console.research.ask", "removed") | {"reason": " "}, "reason is empty"),
    (approval("console.research.ask", "removed", day="yesterday"), "not a real date"),
    (approval("console.research.ask", "removed", day="2026-02-30"), "not a real date"),
    (approval("console.research.ask", "removed", day="2026-12-01"), "not a real date"),
    (approval("console.research.ask", "removed", day="2999-01-01"), "not a real date"),
    (approval("console.research.ask", "removed", decision="O99"), "not in owner_decisions"),
    (approval("console.research.ask", "everything"), "field must be one of"),
    (approval("console.research.ask", "removed", item="askBtn"), "'item' is null"),
    (approval("console.research.ask", "control"), "names the one control"),
    (approval("console.research.ask", "control", item="noSuchId"), "has no control 'noSuchId'"),
    (approval("console.no.such.row", "removed"), "no baseline row"),
])
def test_an_incomplete_approval_is_refused(entry, words):
    rid = "console.research.ask"

    def drop(i):
        i["destinations"].remove(row_of(i, rid))
        i["owner_approved_changes"].append(entry)
    inventory = tampered(drop)
    problems = approval_problems(inventory, BASELINE)
    assert any(words in p for p in problems), f"expected '{words}' in {problems}"
    gate_says(inventory, rid, "the row is gone")


@pytest.mark.parametrize("entry", [
    approval("pocket.research.view", "capability", decision="LIVING-ANSWERS", day="2026-12-08"),
    approval("pocket.research.view", "scripted", "Review evidence", decision="LIVING-ANSWERS", day="2026-12-08"),
])
def test_living_answers_excuse_only_their_own_pairs(entry):
    """Each field and each row of LIVING-ANSWERS is in the decision, but this pair is in no answer: refused."""
    def add(i):
        i["owner_approved_changes"].append(entry)
    problems = approval_problems(tampered(add), BASELINE)
    assert any(f"not {entry['field']} of pocket.research.view" in p for p in problems), problems


def test_an_approval_of_one_control_excuses_that_control_only(decided):
    rid, approved, other, moved = "console.research.monitors", "monitorBtn", "monTopic", "monMode"

    def change(i):
        decided(i)
        r = row_of(i, rid)
        r["controls"].remove(approved)
        r["controls"].remove(other)
        r["controls"].remove(moved)
        i["structural_ids"]["console"].append(moved)
        r["capability"] = "Something else."
        i["owner_approved_changes"].append(approval(rid, "control", approved, decision=TESTING["id"]))
    inventory = tampered(change)
    assert not approval_problems(inventory, BASELINE)
    problems = [p for p in parity_problems(inventory, BASELINE) if p.startswith(f"{rid}:")]
    assert not [p for p in problems if f" {approved} " in p], problems
    assert any(f"the control {other} is gone" in p for p in problems), problems
    assert any(f"its control {moved} is now listed as structure" in p for p in problems), problems
    assert any("capability sentence changed" in p for p in problems), problems


def test_an_approval_of_one_control_does_not_excuse_the_words(decided):
    rid = "console.disclose.ask"

    def change(i):
        decided(i)
        row_of(i, rid)["words"] = "Anything goes."
        i["owner_approved_changes"].append(approval(rid, "control", "askHelp", decision=TESTING["id"]))
    inventory = tampered(change)
    assert not approval_problems(inventory, BASELINE)
    gate_says(inventory, rid, "words a person is told changed")


def test_an_approval_of_a_removal_lets_that_row_go_and_no_other(decided):
    rid = "console.research.ask"

    def drop(i):
        decided(i)
        i["destinations"].remove(row_of(i, rid))
        row_of(i, "console.research.monitors")["api"].remove("POST /api/web/monitors/{id}/stop")
        i["owner_approved_changes"].append(approval(rid, "removed", decision=TESTING["id"]))
    inventory = tampered(drop)
    assert not approval_problems(inventory, BASELINE)
    problems = parity_problems(inventory, BASELINE)
    assert not [p for p in problems if p.startswith(f"{rid}:")], problems
    assert [p for p in problems if p.startswith("console.research.monitors:")], problems


# ---- O27: the privacy sentence moves to a settings page, in the same words ------------------------------------------
def o27(row, field, item=None):
    return approval(row, field, item, decision=PRIVACY_SENTENCE, day="2026-12-03")


@pytest.mark.parametrize("rid", PRIVACY_SENTENCE_ROWS)
def test_o27_lets_the_privacy_sentence_move(rid):
    """(a) The sentence's row may point at the settings page and say when and where it now shows."""
    def move(i):
        r = row_of(i, rid)
        r["current"] = {**r["current"], "section": "privacy", "line": 1}
        r["shows"] = "while the settings page that holds it is open"
        r["capability"] = "Told, on the settings page, what is sent with a research question."
        i["owner_approved_changes"] += [o27(rid, "shows"), o27(rid, "capability")]
    inventory = tampered(move)
    assert not approval_problems(inventory, BASELINE), approval_problems(inventory, BASELINE)
    gate_passes(inventory, rid)


@pytest.mark.parametrize("rid", PRIVACY_SENTENCE_ROWS)
@pytest.mark.parametrize("field, change, words", [
    ("words", lambda r: r.__setitem__("words", "Your question stays private."), "words a person is told changed"),
    ("control", lambda r: r["controls"].clear(), "is gone from the row"),
])
def test_o27_does_not_excuse_the_words_or_a_control(rid, field, change, words):
    """(b) Approvals citing O27 do not count for the sentence's words or its control."""
    def tamper(i):
        r = row_of(i, rid)
        item = r["controls"][0] if field == "control" else None
        change(r)
        i["owner_approved_changes"].append(o27(rid, field, item))
    inventory = tampered(tamper)
    assert any(f"may excuse only capability, shows, not {field}" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, rid, words)


@pytest.mark.parametrize("rid", PRIVACY_SENTENCE_ROWS)
def test_o27_does_not_excuse_a_removal(rid):
    def drop(i):
        i["destinations"].remove(row_of(i, rid))
        i["owner_approved_changes"].append(o27(rid, "removed"))
    inventory = tampered(drop)
    assert any("not removed" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, rid, "the row is gone")


def test_o27_does_not_reach_another_row():
    rid = "console.disclose.web-off"
    inventory = tampered(lambda i: (row_of(i, rid).__setitem__("shows", "always"),
                                    i["owner_approved_changes"].append(o27(rid, "shows"))))
    assert any(f"does not cover {rid}" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, rid, "when the disclosure shows changed")


# ---- PRESENCE-NAV: the console's sidebar list goes; the menu carries the same links --------------------------------
NAV_ROW = "console.nav"
DIRECTIVE_SENTENCES = ("No permanent navigation sidebar.", "Compact navigation menu.", "Searchable command palette.",
                       "Avoid redundant navigation mechanisms that perform the same function.")


def nav_ok(row, field, item=None, day="2026-11-30"):
    return approval(row, field, item, decision=PRESENCE_NAV, day=day)


def test_the_sidebar_decision_is_scoped_to_the_control():
    """PRESENCE-NAV quotes the directive's four sentences and may excuse one thing: the control `nav` (the sidebar list)
    leaving console.nav. Never a link, a count, an address, the capability sentence or the row (the cases below)."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == PRESENCE_NAV)
    assert x["date"] == DIRECTIVE_DAY.isoformat(), x["date"]
    assert x["fields"] == ["control"] and x["rows"] == [NAV_ROW], (x["fields"], x["rows"])
    assert DECISION_ITEMS[PRESENCE_NAV] == {"nav"}
    assert all(f'"{s}"' in x["summary"] for s in DIRECTIVE_SENTENCES), "the summary quotes the directive verbatim"
    assert [(e["row"], e["field"], e["item"]) for e in INVENTORY["owner_approved_changes"]
            if e["decision"] == PRESENCE_NAV] == [(NAV_ROW, "control", "nav")]


def test_gate_catches_the_sidebar_leaving_without_the_decision():
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"] if e["decision"] != PRESENCE_NAV]))
    gate_says(inventory, NAV_ROW, "the control nav is gone from the row")


def test_gate_presence_nav_lets_only_the_sidebar_go():
    gate_passes(INVENTORY, NAV_ROW)


@pytest.mark.parametrize("field, item, change, refused, words", [
    ("scripted", "Knowledge", lambda r: r.__setitem__("scripted", [s for s in r["scripted"] if s["name"] != "Knowledge"]),
     "may excuse only control, not scripted", "the link 'Knowledge' that the page builds is gone"),
    ("control", "openCount", lambda r: r["controls"].remove("openCount"),
     "may excuse only nav, not 'openCount'", "the control openCount is gone"),
    ("control", "activeCount", lambda r: r["controls"].remove("activeCount"),
     "may excuse only nav, not 'activeCount'", "the control activeCount is gone"),
    ("api", "GET /api/inventory", lambda r: r["api"].remove("GET /api/inventory"),
     "may excuse only control, not api", "no longer uses the address GET /api/inventory"),
    ("capability", None, lambda r: r.__setitem__("capability", "Open the menu."),
     "may excuse only control, not capability", "capability sentence changed"),
])
def test_gate_presence_nav_does_not_excuse_a_link_a_count_a_route_or_the_capability(field, item, change, refused,
                                                                                       words):
    def tamper(i):
        change(row_of(i, NAV_ROW))
        i["owner_approved_changes"].append(nav_ok(NAV_ROW, field, item))
    inventory = tampered(tamper)
    assert any(refused in p for p in approval_problems(inventory, BASELINE)), approval_problems(inventory, BASELINE)
    gate_says(inventory, NAV_ROW, words)


def test_gate_presence_nav_does_not_excuse_a_removal():
    def drop(i):
        i["destinations"].remove(row_of(i, NAV_ROW))
        i["owner_approved_changes"].append(nav_ok(NAV_ROW, "removed"))
    inventory = tampered(drop)
    assert any("not removed" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, NAV_ROW, "the row is gone")


def test_gate_presence_nav_does_not_reach_another_row():
    """The same kind of control on Pocket's navigation (package 3C's) is not excused by it: Pocket's own decision is
    swapped for the console's here."""
    rid = "pocket.nav"

    def swap(i):
        i["owner_approved_changes"] = [e for e in i["owner_approved_changes"] if not (
            e["decision"] == PRESENCE_NAV_POCKET and e["item"] == "navvoice")]
        i["owner_approved_changes"].append(nav_ok(rid, "control", "navvoice"))
    inventory = tampered(swap)
    problems = approval_problems(inventory, BASELINE)
    assert any(f"does not cover {rid}" in p for p in problems) and any("may excuse only nav" in p for p in problems)
    gate_says(inventory, rid, "the control navvoice is gone")


@pytest.mark.parametrize("entry", [nav_ok(NAV_ROW, "control", "nav", day="2026-11-29"),
                                   approval(NAV_ROW, "control", "nav", day="2026-11-30")])
def test_gate_presence_nav_keeps_the_first_day(entry):
    """Only the decision quoting the directive may carry the directive's day; nothing may predate it."""
    def swap(i):
        i["owner_approved_changes"] = [e for e in i["owner_approved_changes"] if e["decision"] != PRESENCE_NAV]
        i["owner_approved_changes"].append(entry)
    inventory = tampered(swap)
    assert any("not a real date" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, NAV_ROW, "the control nav is gone from the row")


# ---- PRESENCE-NAV-POCKET: Pocket's row of section links goes; the menu carries the same links -----------------------
POCKET_NAV_ROW = "pocket.nav"
POCKET_NAV_SENTENCES = DIRECTIVE_SENTENCES[1:]
POCKET_NAV_ITEMS = ("navresearch", "navvoice")
POCKET_NAV_LINKS = ("Sense",)


def pocket_nav_ok(row, field, item=None, day="2026-11-30"):
    return approval(row, field, item, decision=PRESENCE_NAV_POCKET, day=day)


def test_the_pocket_links_decision_is_scoped_to_the_two_controls_and_sense():
    """PRESENCE-NAV-POCKET quotes three of the directive's sentences and may excuse three things: the controls
    navresearch and navvoice leaving pocket.nav (they are the menu's entries now, outside the page's markup), and the
    link Sense, which has no entry because it would open the same page as Field session. Never another link, an
    address, the capability sentence or the row (the cases below)."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == PRESENCE_NAV_POCKET)
    assert x["date"] == DIRECTIVE_DAY.isoformat(), x["date"]
    assert x["fields"] == ["control", "scripted"] and x["rows"] == [POCKET_NAV_ROW], (x["fields"], x["rows"])
    assert DECISION_ITEMS[PRESENCE_NAV_POCKET] == set(POCKET_NAV_ITEMS) | set(POCKET_NAV_LINKS)
    assert all(f'"{s}"' in x["summary"] for s in POCKET_NAV_SENTENCES), "the summary quotes the directive verbatim"
    assert "The link Sense gets no menu entry" in x["summary"], "the summary names the one link it excuses"
    assert sorted((e["row"], e["field"], e["item"]) for e in INVENTORY["owner_approved_changes"]
                  if e["decision"] == PRESENCE_NAV_POCKET) == sorted(
        [(POCKET_NAV_ROW, "control", i) for i in POCKET_NAV_ITEMS] + [(POCKET_NAV_ROW, "scripted", i) for i in POCKET_NAV_LINKS])


@pytest.mark.parametrize("item", POCKET_NAV_ITEMS)
def test_gate_catches_a_pocket_link_id_leaving_without_the_decision(item):
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"] if not (e["decision"] == PRESENCE_NAV_POCKET and e["item"] == item)]))
    gate_says(inventory, POCKET_NAV_ROW, f"the control {item} is gone from the row")


def test_gate_catches_sense_leaving_without_the_decision():
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"] if not (e["decision"] == PRESENCE_NAV_POCKET and e["item"] == "Sense")]))
    gate_says(inventory, POCKET_NAV_ROW, "the link 'Sense' that the page builds is gone")


def test_gate_presence_nav_pocket_lets_only_the_two_ids_and_sense_go():
    gate_passes(INVENTORY, POCKET_NAV_ROW)


@pytest.mark.parametrize("field, item, change, refused, words", [
    ("scripted", "Evening review",
     lambda r: r.__setitem__("scripted", [s for s in r["scripted"] if s["name"] != "Evening review"]),
     "may excuse only Sense, navresearch, navvoice, not 'Evening review'", "the link 'Evening review' that the page builds is gone"),
    ("scripted", "Research",
     lambda r: r.__setitem__("scripted", [s for s in r["scripted"] if s["name"] != "Research"]),
     "may excuse only Sense, navresearch, navvoice, not 'Research'", None),
    ("capability", None, lambda r: r.__setitem__("capability", "Open the menu."),
     "may excuse only control, scripted, not capability", "capability sentence changed"),
])
def test_gate_presence_nav_pocket_does_not_excuse_a_link_or_the_capability(field, item, change, refused, words):
    def tamper(i):
        change(row_of(i, POCKET_NAV_ROW))
        i["owner_approved_changes"].append(pocket_nav_ok(POCKET_NAV_ROW, field, item))
    inventory = tampered(tamper)
    assert any(refused in p for p in approval_problems(inventory, BASELINE)), approval_problems(inventory, BASELINE)
    if words:
        gate_says(inventory, POCKET_NAV_ROW, words)


def test_gate_presence_nav_pocket_does_not_excuse_another_control():
    """Only the two link ids: a control of another row (the Field session's Predict) is not excused."""
    rid = "pocket.field"
    inventory = tampered(lambda i: (row_of(i, rid)["controls"].remove("predict"),
                                    i["owner_approved_changes"].append(pocket_nav_ok(rid, "control", "predict"))))
    problems = approval_problems(inventory, BASELINE)
    assert any(f"does not cover {rid}" in p for p in problems), problems
    gate_says(inventory, rid, "the control predict is gone")


def test_gate_presence_nav_pocket_does_not_excuse_a_removal():
    def drop(i):
        i["destinations"].remove(row_of(i, POCKET_NAV_ROW))
        i["owner_approved_changes"].append(pocket_nav_ok(POCKET_NAV_ROW, "removed"))
    inventory = tampered(drop)
    assert any("not removed" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, POCKET_NAV_ROW, "the row is gone")


@pytest.mark.parametrize("entry", [pocket_nav_ok(POCKET_NAV_ROW, "control", "navvoice", day="2026-11-29"),
                                   approval(POCKET_NAV_ROW, "control", "navvoice", day="2026-11-30")])
def test_gate_presence_nav_pocket_keeps_the_first_day(entry):
    """Only a decision quoting the directive may carry the directive's day; nothing may predate it."""
    def swap(i):
        i["owner_approved_changes"] = [e for e in i["owner_approved_changes"] if not (
            e["decision"] == PRESENCE_NAV_POCKET and e["item"] == "navvoice")]
        i["owner_approved_changes"].append(entry)
    inventory = tampered(swap)
    assert any("not a real date" in p for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, POCKET_NAV_ROW, "the control navvoice is gone from the row")


# ---- ASK-SIMPLE: the owner's simpler ask box, without the kind of research ------------------------------------------
def ask_simple_ok(row, field, item=None, day="2026-12-04"):
    return approval(row, field, item, decision=ASK_SIMPLE, day=day)


def test_the_ask_box_decision_is_scoped_to_the_selector_and_the_ids_the_box_builds():
    """ASK-SIMPLE quotes the owner's words of 2026-12-04 whole and may excuse, on the console's ask form and its four
    sentences only: the selector askMode leaving, the seven ids the shared ask box builds leaving the page's markup,
    the live region askStatus (now the box's ask:say), the capability sentence without the kind of research, and the
    three recoveries' focus and the three sentences' filled-in parts. Package ASK-B extends it to Pocket's ask form,
    its Research row and two recoveries: the selector researchmode and Submit's hint leaving, the five ids the box
    builds, the live region researchmsg (now the box's ask:say), the capability sentence, the two recoveries' focus and
    one sentence's filled-in part (the cases below); its fix round 1 (C10), the offline recovery's capability, which
    named a Submit that is gone; its fix round 2 (part 1: no "Submit" a person reads or hears), the words of the Spark's
    privacy refusal and the share target's capability."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == ASK_SIMPLE)
    assert x["date"] == "2026-12-04", x["date"]
    assert set(x["fields"]) == {"capability", "control", "words", "focus", "announce"}, x["fields"]
    assert sorted(x["rows"]) == sorted(ASK_SIMPLE_ROWS + ASK_SIMPLE_POCKET_ROWS), x["rows"]
    assert DECISION_ITEMS[ASK_SIMPLE] == {None, "askMode", "researchmode", "researchsubmithint", *ASK_SIMPLE_BUILT,
                                          *ASK_SIMPLE_POCKET_BUILT}
    assert f'"{ASK_SIMPLE_WORDS}"' in x["summary"], "the summary quotes the owner's words whole, word for word"
    assert "Package ASK-B extends it to Pocket" in x["summary"] and "researchmode" in x["summary"]
    assert "pending" not in x["summary"]
    assert sorted((e["row"], e["field"], str(e["item"])) for e in INVENTORY["owner_approved_changes"]
                  if e["decision"] == ASK_SIMPLE) == sorted(
        [(ASK_FORM, "control", i) for i in ("askMode", *ASK_SIMPLE_BUILT)] + [(ASK_FORM, "capability", "None"),
                                                                             (ASK_FORM, "announce", "askStatus")]
        + [(r, "focus", "None") for r in ASK_SIMPLE_ROWS[2:]]
        + [(r, "words", "None") for r in ("console.disclose.ask-anyway", *ASK_SIMPLE_ROWS[3:])]
        + [(POCKET_FORM, "control", i) for i in ("researchmode", "researchsubmithint", *ASK_SIMPLE_POCKET_BUILT[:4])]
        + [(POCKET_FORM, "capability", "None"), (POCKET_RESEARCH, "control", "researchmsg"),
           (POCKET_RESEARCH, "announce", "researchmsg"), ("pocket.recover.private-device", "words", "None")]
        + [(r, "focus", "None") for r in ASK_SIMPLE_POCKET_ROWS[2:4]]
        + [("pocket.recover.offline-wait", "capability", "None")]
        + [("pocket.recover.private-spark", "words", "None"), ("pocket.share-target", "capability", "None")])


def test_the_ask_box_lets_only_its_own_items_go():
    for rid in ASK_SIMPLE_ROWS + ASK_SIMPLE_POCKET_ROWS:
        gate_passes(INVENTORY, rid)


@pytest.mark.parametrize("row, field, item, words", [
    (POCKET_FORM, "control", "researchmode", "the control researchmode is gone"),
    (POCKET_FORM, "control", "researchsubmithint", "the control researchsubmithint is gone"),
    (POCKET_FORM, "control", "objective", "the control objective is gone"),
    (POCKET_FORM, "capability", None, "capability sentence changed"),
    (POCKET_RESEARCH, "control", "researchmsg", "the control researchmsg is gone"),
    (POCKET_RESEARCH, "announce", "researchmsg", "the live region researchmsg"),
    ("pocket.recover.private-device", "words", None, "words a person is told changed"),
    ("pocket.recover.private-spark", "focus", None, "where focus goes after the failure changed"),
    ("pocket.recover.private-spark", "words", None, "words a person is told changed"),
    ("pocket.share-target", "capability", None, "capability sentence changed"),
])
def test_gate_catches_pocket_s_ask_form_changing_without_the_decision(row, field, item, words):
    """Package ASK-B: each of Pocket's ASK-SIMPLE approvals is needed; without it the gate reports the change. (Package W
    changed pocket.recover.private-spark's words once more, under MACHINE-WORDS: that approval goes too.)"""
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"]
        if not (e["decision"] in (ASK_SIMPLE, MACHINE_WORDS) and e["row"] == row and e["field"] == field
                and e["item"] == item)]))
    gate_says(inventory, row, words)


@pytest.mark.parametrize("field, item, words", [
    ("control", "askMode", "the control askMode is gone"),
    ("control", "askObjective", "the control askObjective is gone"),
    ("capability", None, "capability sentence changed"),
    ("announce", "askStatus", "the live region askStatus"),
])
def test_gate_catches_the_ask_form_changing_without_the_decision(field, item, words):
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"]
        if not (e["decision"] == ASK_SIMPLE and e["row"] == ASK_FORM and e["field"] == field and e["item"] == item)]))
    gate_says(inventory, ASK_FORM, words)


def test_gate_catches_recovery_words_changing_without_the_decision():
    rid = "console.recover.ask-bytes"
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"] if not (e["decision"] == ASK_SIMPLE and e["row"] == rid
                                                       and e["field"] == "words")]))
    gate_says(inventory, rid, "words a person is told changed")


def test_the_ask_box_decision_does_not_excuse_another_control_of_the_form():
    """askHistory is still on the page: the decision does not let it go."""
    inventory = tampered(lambda i: (row_of(i, ASK_FORM)["controls"].remove("askHistory"),
                                    i["owner_approved_changes"].append(ask_simple_ok(ASK_FORM, "control", "askHistory"))))
    refused(inventory, "may excuse only")
    gate_says(inventory, ASK_FORM, "the control askHistory is gone")


def test_the_ask_box_decision_does_not_excuse_another_control_of_pocket_s_form():
    """ASK-SIMPLE does not let Pocket's Dictate button go: only ASK-ANSWERS does (package ASK-B; until then this test
    checked that the decision did not reach Pocket's selector, pending ASK-B)."""
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"] if e["decision"] != ASK_ANSWERS] + [
        ask_simple_ok(POCKET_FORM, "control", "dictate")]))
    refused(inventory, "may excuse only")
    gate_says(inventory, POCKET_FORM, "the control dictate is gone")


# ---- ASK-ANSWERS: Pocket's Dictate folds into the microphone icon ----------------------------------------------------
def test_the_answers_decision_quotes_the_owner_and_lets_only_dictate_go():
    """ASK-ANSWERS quotes the owner's two sentences whole and may excuse one thing: the control dictate leaving
    pocket.research.ask, whose row records the microphone icon's Dictate instead."""
    x = next(x for x in INVENTORY["owner_decisions"] if x["id"] == ASK_ANSWERS)
    assert (x["date"], x["fields"], x["rows"]) == ("2026-12-04", ["control"], [POCKET_FORM]), x
    for words in (ASK_ANSWERS_WORDS, ASK_ANSWERS_TEXT_WORDS):
        assert f'"{words}"' in x["summary"], words
    assert DECISION_ITEMS[ASK_ANSWERS] == {"dictate"}
    assert [(e["row"], e["field"], e["item"]) for e in INVENTORY["owner_approved_changes"]
            if e["decision"] == ASK_ANSWERS] == [(POCKET_FORM, "control", "dictate")]
    assert "dictate" not in row_of(INVENTORY, POCKET_FORM)["controls"]
    gate_passes(INVENTORY, POCKET_FORM)


def test_gate_catches_dictate_going_without_the_answers_decision():
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"] if e["decision"] != ASK_ANSWERS]))
    gate_says(inventory, POCKET_FORM, "the control dictate is gone")


def test_the_answers_approval_counts_only_while_the_icon_s_dictate_is_recorded():
    """Without the microphone icon's Dictate on the row, the approval does not count: dictation would be lost."""
    inventory = tampered(lambda i: row_of(i, POCKET_FORM).__setitem__("scripted", [
        s for s in row_of(i, POCKET_FORM)["scripted"] if s["name"] != "Dictate"]))
    refused(inventory, f"decision {ASK_ANSWERS} lets dictate go only while the row records")
    gate_says(inventory, POCKET_FORM, "the control dictate is gone")


def test_the_answers_decision_does_not_reach_another_control():
    """ASK-ANSWERS names dictate alone: an approval of another control of the form under it is refused."""
    inventory = tampered(lambda i: i["owner_approved_changes"].append(
        approval(POCKET_FORM, "control", "objective", decision=ASK_ANSWERS, day="2026-12-04")))
    refused(inventory, f"decision {ASK_ANSWERS} may excuse only dictate")


def test_pocket_s_state_line_counts_only_while_the_row_reads_out_the_box_s_line():
    """researchmsg is excused on pocket.research as the box's state line only while the row records the box's ask:say;
    with the page's note alone, the approval of the control does not count either."""
    inventory = tampered(lambda i: row_of(i, POCKET_RESEARCH).__setitem__("announces", [
        a for a in row_of(i, POCKET_RESEARCH)["announces"] if a["region"] != "ask:say"]))
    assert any(f"({POCKET_RESEARCH}, control, researchmsg)" in p and "lets in only the new value" in p
               for p in approval_problems(inventory, BASELINE))
    gate_says(inventory, POCKET_RESEARCH, "the control researchmsg is gone")


def test_the_ask_box_decision_does_not_reach_a_pocket_row_it_does_not_name():
    """The decision names four of Pocket's rows; the waiting question's refusal is not one of them."""
    rid = "pocket.recover.refused-private"
    inventory = tampered(lambda i: (row_of(i, rid).__setitem__("words", "Not sent."),
                                    i["owner_approved_changes"].append(ask_simple_ok(rid, "words"))))
    refused(inventory, f"does not cover {rid}")
    gate_says(inventory, rid, "words a person is told changed")


@pytest.mark.parametrize("field, change, refused_words, words", [
    ("value", lambda i: row_of(i, "console.limit.question-chars").__setitem__("value", 4000),
     "does not cover console.limit.question-chars", "the limit changed from 2000"),
    ("removed", lambda i: i["destinations"].remove(row_of(i, ASK_FORM)), "may excuse only", "the row is gone"),
    ("privacy", lambda i: row_of(i, ASK_FORM).__setitem__("privacy", []), "may excuse only", "privacy tags changed"),
])
def test_the_ask_box_decision_does_not_excuse_a_limit_a_removal_or_privacy(field, change, refused_words, words):
    row = "console.limit.question-chars" if field == "value" else ASK_FORM

    def tamper(i):
        change(i)
        i["owner_approved_changes"].append(ask_simple_ok(row, field))
    inventory = tampered(tamper)
    refused(inventory, refused_words)
    gate_says(inventory, row, words)


def say_region_gone(i):
    row = row_of(i, ASK_FORM)
    row["announces"] = [a for a in row["announces"] if a["region"] != "ask:say"]


def recoveries_focus_nowhere(i):
    for rid in ASK_SIMPLE_ROWS[2:]:
        row_of(i, rid)["focus_after"] = None


# The six changes the code review made with the approvals in place, none of which the gate reported (fix round 1, B3).
@pytest.mark.parametrize("change, rid, words", [
    (lambda i: row_of(i, "console.disclose.ask-anyway").__setitem__(
        "words", "Your question contains {kinds}. If you continue, the question is sent."),
     "console.disclose.ask-anyway", "words a person is told changed"),
    (lambda i: row_of(i, "console.recover.ask-private").__setitem__("words", "Nothing was sent."),
     "console.recover.ask-private", "words a person is told changed"),
    (lambda i: row_of(i, ASK_FORM).__setitem__("capability", "Ask anything."), ASK_FORM, "capability sentence changed"),
    (recoveries_focus_nowhere, "console.recover.ask-bytes", "where focus goes after the failure changed"),
    (lambda i: row_of(i, ASK_FORM).__setitem__("scripted", []), ASK_FORM, "the control askObjective is gone"),
    (say_region_gone, ASK_FORM, "the live region askStatus"),
    (lambda i: row_of(i, POCKET_FORM).__setitem__("capability", "Ask anything."), POCKET_FORM,
     "capability sentence changed"),
    (lambda i: row_of(i, POCKET_FORM).__setitem__("scripted", []), POCKET_FORM, "the control objective is gone"),
    (lambda i: row_of(i, "pocket.recover.private-device").__setitem__("words", "Nothing was sent."),
     "pocket.recover.private-device", "words a person is told changed"),
    (lambda i: row_of(i, POCKET_RESEARCH).__setitem__("announces", []), POCKET_RESEARCH,
     "the live region researchmsg"),
], ids=["send-anyway-words", "private-words", "capability", "focus", "scripted-controls", "ask-say",
        "pocket-capability", "pocket-scripted-controls", "pocket-private-words", "pocket-ask-say"])
def test_each_change_the_approvals_did_not_bound_now_fails(change, rid, words):
    """Each ASK-SIMPLE approval excuses only the exact new value pinned above (ASK_SIMPLE_NOW, ASK_SIMPLE_SCRIPTED,
    ASK_SIMPLE_SAY): another value is refused, and the gate reports the change."""
    inventory = tampered(change)
    refused(inventory, f"decision {ASK_SIMPLE} lets in only the new value")
    gate_says(inventory, rid, words)


def test_the_ask_box_approvals_hold_the_values_pinned_here():
    """The committed inventory holds exactly the pinned new values, so every ASK-SIMPLE approval counts."""
    for e in INVENTORY["owner_approved_changes"]:
        if e["decision"] == ASK_SIMPLE:
            assert ask_simple_holds(INVENTORY, e), e


def test_presence_s_ask_box_records_the_component_s_controls():
    """console.home.ask is the same component on Presence: its row records the controls the component builds (the
    field, Send, the "send anyway" box, the microphone), pinned as on Research, so Presence's box is
    guarded too (fix round 1, B3). This assertion is the guard: the row's baseline at the branch point recorded no
    controls, so the comparison with it reports nothing when one of these goes (fix round 2, S3a)."""
    home = row_of(INVENTORY, "console.home.ask")
    assert scripted_pairs(home) == ASK_SIMPLE_SCRIPTED == scripted_pairs(row_of(INVENTORY, ASK_FORM)), home["scripted"]


@pytest.mark.parametrize("rid", sorted(ASK_A_NEW_ROWS))
def test_the_three_rows_of_ask_a_fix_round_2_hold_their_pinned_words(rid):
    """Each of the three rows is in the inventory with the pinned words and focus, and its words are in the file it
    cites (ask-state.mjs, word for word): removing a row, or changing its words with the code, fails here."""
    row = next((r for r in INVENTORY["destinations"] if r["id"] == rid), None)
    pin = ASK_A_NEW_ROWS[rid]
    assert row is not None, f"{rid} is gone from the inventory"
    assert row.get("words") == pin["words"], (rid, row.get("words"))
    assert row.get("focus_after") == pin["focus_after"], (rid, row.get("focus_after"))
    assert pin["words"] in (ROOT / row["current"]["file"]).read_text(), (rid, row["current"]["file"])


@pytest.mark.parametrize("rid", sorted(ASK_B_NEW_ROWS))
def test_the_new_rows_of_ask_b_hold_their_pinned_values(rid):
    """Each new row of package ASK-B is in the inventory with its pinned capability, scripted controls, controls and
    words; each scripted name and the words are in the file the row cites: deleting a row, rewording its capability or
    dropping one of its controls (Dictate) fails here, as no baseline row is compared with it (fix round 1, C1)."""
    row = next((r for r in INVENTORY["destinations"] if r["id"] == rid), None)
    pin = ASK_B_NEW_ROWS[rid]
    assert row is not None, f"{rid} is gone from the inventory"
    assert row["capability"] == pin["capability"], (rid, row["capability"])
    assert row["scripted"] == pin["scripted"], (rid, row["scripted"])
    assert row["controls"] == pin["controls"], (rid, row["controls"])
    assert row.get("words") == pin["words"], (rid, row.get("words"))
    for s in row["scripted"]:
        assert f'"{s["name"]}"' in (ROOT / s["in"]).read_text() or f"'{s['name']}'" in (ROOT / s["in"]).read_text(), (rid, s)
    if pin["words"]:
        assert pin["words"] in (ROOT / row["current"]["file"]).read_text(), (rid, row["current"]["file"])


def test_each_decision_holds_every_sentence_of_the_owner_it_quotes():
    """OWNER_WORDS takes several sentences per decision (fix round 1 of ASK-B, C11): ASK-ANSWERS holds both of the
    owner's sentences, the Dictate one and the "Ask anything..." one, and ASK-SIMPLE its one; both decisions are in it,
    with package W's two (AGENT-NAME and MACHINE-WORDS-2026-12-05), one sentence each."""
    assert set(OWNER_WORDS) == {ASK_SIMPLE, ASK_ANSWERS, AGENT_NAME, MACHINE_WORDS}
    assert OWNER_WORDS[AGENT_NAME] == (AGENT_NAME_WORDS,) and OWNER_WORDS[MACHINE_WORDS] == (MACHINE_WORDS_WORDS,)
    assert OWNER_WORDS[ASK_ANSWERS] == (ASK_ANSWERS_WORDS, ASK_ANSWERS_TEXT_WORDS)
    assert "fold into the microphone icon" in ASK_ANSWERS_WORDS and "'Ask anything...'" in ASK_ANSWERS_TEXT_WORDS
    assert OWNER_WORDS[ASK_SIMPLE] == (ASK_SIMPLE_WORDS,)
    summary = " ".join(next(x for x in INVENTORY["owner_decisions"] if x["id"] == ASK_ANSWERS)["summary"].split())
    assert all(f'"{w}"' in summary for w in OWNER_WORDS[ASK_ANSWERS]), summary


# ---- the name-only rule -------------------------------------------------------------------------------------------
VOICE_CONSENT = "console.disclose.voice-consent"
# The rule is about the product's name. Since package W these rows name the agent ({agent}) instead, so its cases use
# the words the rows held before W (package 2D's), with W's approval of the row taken away.
WORDS_2D = {
    VOICE_CONSENT: (
        "Before the first capture on this device: when the microphone is on, NeuroSF sends your speech to its own speec"
        "h recognition on this computer (never to an outside service) and keeps the transcript. Raw audio is not stored"
        " unless the owner turns retention on. You can turn the microphone off at any time; capture then stops."),
    "console.disclose.web-off": (
        "This individual does not contact the network. Turning web access on lets research tasks ask search providers a"
        "nd read public pages through the safe fetcher: robots.txt is honoured, private addresses are refused, and size"
        ", time and request budgets apply. You can turn it off again under Web settings."),
    "console.disclose.voice": (
        "Talk to NeuroSF. Questions go through the same research, evidence checks and memory as typed ones; spoken text"
        " is a short rendering of the checked answer, with details and citations here."),
}


def renamed(text):
    return text.replace("NeuroSciFi", "NeuroSF")


def before_w(inventory, rid, words=None):
    """The row with the given words (package 2D's by default) and without package W's approval of it."""
    row_of(inventory, rid)["words"] = WORDS_2D[rid] if words is None else words
    inventory["owner_approved_changes"] = [a for a in inventory["owner_approved_changes"]
                                           if not (a["row"] == rid and a["decision"] in (AGENT_NAME, MACHINE_WORDS))]
    return inventory


def test_name_only_words_pass_and_are_counted():
    """The identity refinement (package 2D) renamed this disclosure in the inventory itself: "NeuroSF" where the
    baseline says "NeuroSciFi", and nothing else."""
    assert "NeuroSF" in WORDS_2D[VOICE_CONSENT] and "NeuroSciFi" not in WORDS_2D[VOICE_CONSENT]
    gate_passes(tampered(lambda i: before_w(i, VOICE_CONSENT)), VOICE_CONSENT)
    inventory = tampered(lambda i: before_w(i, VOICE_CONSENT, renamed(WORDS_2D[VOICE_CONSENT])))
    gate_passes(inventory, VOICE_CONSENT)
    assert VOICE_CONSENT in compare(inventory, BASELINE)[1]


def test_name_only_capability_passes():
    rid = first("destination", lambda r: re.search(r"\bNeuroSciFi\b", r["capability"]))
    gate_passes(tampered(lambda i: row_of(i, rid).__setitem__("capability", renamed(row_of(i, rid)["capability"]))), rid)


def test_the_name_and_one_more_word_fail():
    words = renamed(WORDS_2D[VOICE_CONSENT]).replace("never to an outside service", "rarely to an outside service")
    gate_says(tampered(lambda i: before_w(i, VOICE_CONSENT, words)), VOICE_CONSENT, "words a person is told changed")


def test_the_name_brought_in_where_there_was_none_fails():
    rid = "console.disclose.web-off"
    assert "This individual" in WORDS_2D[rid]
    gate_passes(tampered(lambda i: before_w(i, rid)), rid)
    words = WORDS_2D[rid].replace("This individual", "NeuroSF")
    gate_says(tampered(lambda i: before_w(i, rid, words)), rid, "words a person is told changed")


def test_other_spellings_of_the_name_are_not_the_name():
    for other in ("neurosf", "NeuroSFs", "Neuro SF"):
        words = WORDS_2D[VOICE_CONSENT].replace("NeuroSF", other)
        assert words != WORDS_2D[VOICE_CONSENT]
        gate_says(tampered(lambda i, w=words: before_w(i, VOICE_CONSENT, w)), VOICE_CONSENT,
                  "words a person is told changed")


def test_removing_the_name_from_words_needs_the_identity_approval():
    rid = "console.disclose.voice"
    assert WORDS_2D[rid].startswith("Talk to NeuroSF.")
    words = WORDS_2D[rid].replace("Talk to NeuroSF.", "Talk to me.")
    inventory = tampered(lambda i: before_w(i, rid, words))
    gate_says(inventory, rid, "words a person is told changed")
    inventory["owner_approved_changes"].append(approval(rid, "words"))
    assert not approval_problems(inventory, BASELINE)
    gate_passes(inventory, rid)


SCRIPTED_ROW = "console.voice"   # a row that names the product at dc64085, so in the identity decision's scope


def with_scripted_name(name):
    """The baseline and inventory as if the voice page built a button named `name` (the brand audit's
    "Let NeuroSciFi choose" is an <option> of an id'd list, so no row has a scripted entry naming the product)."""
    baseline = copy.deepcopy(BASELINE)
    b = next(b for b in baseline["rows"] if b["id"] == SCRIPTED_ROW)
    b["scripted"] = sorted(b["scripted"] + [["button", name]])
    inventory = tampered(lambda i: row_of(i, SCRIPTED_ROW)["scripted"].append(
        {"role": "button", "name": name, "in": "src/neuroscifi/console/web/index.html"}))
    return baseline, inventory


def scripted_renamed(inventory, old, new):
    s = next(s for s in row_of(inventory, SCRIPTED_ROW)["scripted"] if s["name"] == old)
    s["name"] = new


def test_name_only_scripted_name_passes():
    baseline, inventory = with_scripted_name("Let NeuroSciFi choose")
    scripted_renamed(inventory, "Let NeuroSciFi choose", "Let NeuroSF choose")
    gate_passes(inventory, SCRIPTED_ROW, baseline)
    assert SCRIPTED_ROW in compare(inventory, baseline)[1]


def test_scripted_name_plus_a_word_fails():
    baseline, inventory = with_scripted_name("Let NeuroSciFi choose")
    scripted_renamed(inventory, "Let NeuroSciFi choose", "Let NeuroSF choose for you")
    gate_says(inventory, SCRIPTED_ROW, "the button 'Let NeuroSciFi choose' that the page builds is gone", baseline)


def test_removing_the_name_from_a_scripted_control_needs_the_identity_approval():
    baseline, inventory = with_scripted_name("Let NeuroSciFi choose")
    scripted_renamed(inventory, "Let NeuroSciFi choose", "Choose for me")
    gate_says(inventory, SCRIPTED_ROW, "the button 'Let NeuroSciFi choose' that the page builds is gone", baseline)
    inventory["owner_approved_changes"].append(approval(SCRIPTED_ROW, "scripted", "Let NeuroSciFi choose"))
    assert not approval_problems(inventory, baseline)
    gate_passes(inventory, SCRIPTED_ROW, baseline)


# ---- gate round 3: decisions are scoped and pinned, growth shows, and so does when a disclosure shows ------------
def refused(inventory, *words):
    problems = approval_problems(inventory, BASELINE)
    for w in words:
        assert any(w in p for p in problems), f"expected '{w}' in {problems}"


@pytest.mark.parametrize("rid", ["console.voice", "console.research.ask"])
def test_the_identity_decision_cannot_remove_a_row(rid):
    """The verifier's attack 4: an approval of a valid shape citing IDENTITY-2026-12-02 to remove a row, in or out of
    the decision's list."""
    def drop(i):
        i["destinations"].remove(row_of(i, rid))
        i["owner_approved_changes"].append(approval(rid, "removed"))
    inventory = tampered(drop)
    refused(inventory, f"decision {IDENTITY} may excuse only", "not removed, so the approval does not count")
    gate_says(inventory, rid, "the row is gone")


def test_the_identity_decision_cannot_change_an_address():
    rid, address = "console.voice", "POST /api/voice/session"

    def change(i):
        row_of(i, rid)["api"].remove(address)
        i["owner_approved_changes"].append(approval(rid, "api", address))
    inventory = tampered(change)
    refused(inventory, "not api, so the approval does not count")
    gate_says(inventory, rid, f"no longer uses the address {address}")


def test_the_identity_decision_cannot_change_a_limit():
    rid = "pocket.limit.questions-per-hour"

    def change(i):
        row_of(i, rid)["value"] = 1000
        i["owner_approved_changes"].append(approval(rid, "value"))
    inventory = tampered(change)
    refused(inventory, "not value, so the approval does not count", f"does not cover {rid}")
    gate_says(inventory, rid, "the limit changed from 10")


def test_the_identity_decision_cannot_touch_a_row_outside_its_list():
    rid = "pocket.disclose.push"

    def change(i):
        row_of(i, rid)["words"] = "Off by default."
        i["owner_approved_changes"].append(approval(rid, "words"))
    inventory = tampered(change)
    refused(inventory, f"decision {IDENTITY} does not cover {rid}, so the approval does not count")
    gate_says(inventory, rid, "words a person is told changed")


def test_a_decision_with_a_prefix_covers_those_rows_only(decided):
    def change(i):
        decided(i)
        row_of(i, "console.research.monitors")["api"].remove("POST /api/web/monitors/{id}/stop")
        i["owner_approved_changes"].append(approval("console.research.monitors", "api",
                                                    "POST /api/web/monitors/{id}/stop", decision=TESTING["id"]))
        row_of(i, "console.disclose.web-off")["words"] = "Web access is off."
        i["owner_approved_changes"].append(approval("console.disclose.web-off", "words", decision=TESTING["id"]))
    inventory = tampered(change)
    gate_passes(inventory, "console.research.monitors")
    refused(inventory, f"decision {TESTING['id']} does not cover console.disclose.web-off")
    gate_says(inventory, "console.disclose.web-off", "words a person is told changed")


def test_a_self_written_decision_is_refused_without_the_owner_files():
    """The verifier's attack 5: a decision written into feature-parity.json plus a row removal citing it. Nothing here
    reads .omc/ (absent on a fresh clone and in CI): the pin in this file refuses it."""
    rid = "console.research.ask"

    def invent(i):
        i["owner_decisions"].append({"id": "O99", "date": "2026-12-02", "summary": "remove the research form",
                                     "fields": ["removed"], "rows": [rid]})
        i["destinations"].remove(row_of(i, rid))
        i["owner_approved_changes"].append(approval(rid, "removed", decision="O99"))
    inventory = tampered(invent)
    assert f"O99: {NEW_DECISION}." in decision_pin_problems(inventory)
    refused(inventory, "decision 'O99' is not pinned in this test as it stands")
    gate_says(inventory, rid, "the row is gone")


def test_a_widened_decision_is_refused():
    rid = "console.voice"

    def widen(i):
        decision = next(x for x in i["owner_decisions"] if x["id"] == IDENTITY)
        decision["fields"].append("removed")
        i["destinations"].remove(row_of(i, rid))
        i["owner_approved_changes"].append(approval(rid, "removed"))
    inventory = tampered(widen)
    assert f"{IDENTITY}: {NEW_DECISION}." in decision_pin_problems(inventory)
    refused(inventory, f"decision {IDENTITY!r} is not pinned in this test as it stands")
    gate_says(inventory, rid, "the row is gone")


def test_a_new_structural_id_needs_an_approval():
    """A growth case of the verifier: an element with an id declared structure, so that no row has to account for it."""
    inventory = tampered(lambda i: i["structural_ids"]["console"].append("zzzPanel"))
    gate_says(inventory, STRUCTURAL_ROW, "zzzPanel (console) was not structure at dc64085")
    inventory["owner_approved_changes"].append(approval(STRUCTURAL_ROW, "structural", "zzzPanel"))
    refused(inventory, f"decision {IDENTITY} does not cover {STRUCTURAL_ROW}:zzzPanel")
    gate_says(inventory, STRUCTURAL_ROW, "zzzPanel (console) was not structure at dc64085")


def test_the_emblem_ids_are_structural_by_approval_only():
    approved = sorted(e["item"] for e in INVENTORY["owner_approved_changes"] if e["field"] == "structural")
    assert approved == ["emblemHint", "nsf-em-fill", "nsf-em-stroke"], approved
    inventory = tampered(lambda i: i.__setitem__("owner_approved_changes", [
        e for e in i["owner_approved_changes"] if e["item"] != "emblemHint"]))
    gate_says(inventory, STRUCTURAL_ROW, "emblemHint (console) was not structure")
    gate_says(inventory, STRUCTURAL_ROW, "emblemHint (pocket) was not structure")


def test_a_structural_approval_of_an_old_id_is_refused():
    inventory = tampered(lambda i: i["owner_approved_changes"].append(approval(STRUCTURAL_ROW, "structural", "h-ask")))
    refused(inventory, "h-ask is not a new structural id")


FOCUS_OR_TEXT = "while the field has focus or holds text"


def test_when_a_disclosure_shows_cannot_change_without_the_owner():
    """Only O27 covers `shows`, and only for the two privacy sentences it moved: another sentence that always shows (the
    providers' note) may not become conditional, even with an approval citing the identity decision."""
    rid = "console.disclose.providers"
    assert row_of(INVENTORY, rid)["shows"] == "always"
    inventory = tampered(lambda i: row_of(i, rid).__setitem__("shows", FOCUS_OR_TEXT))
    gate_says(inventory, rid, f"when the disclosure shows changed from 'always' to '{FOCUS_OR_TEXT}'")
    inventory["owner_approved_changes"].append(approval(rid, "shows"))
    refused(inventory, "not shows, so the approval does not count", f"does not cover {rid}")
    gate_says(inventory, rid, "when the disclosure shows changed")


def test_a_shows_approval_in_scope_lets_it_change(decided):
    rid = "console.disclose.ask"

    def change(i):
        decided(i)
        row_of(i, rid)["shows"] = FOCUS_OR_TEXT
        i["owner_approved_changes"].append(approval(rid, "shows", decision=TESTING["id"]))
    inventory = tampered(change)
    assert not approval_problems(inventory, BASELINE)
    gate_passes(inventory, rid)


@pytest.mark.parametrize("shows", ["sometimes", "while", "inside the fold", ""])
def test_a_shows_outside_the_vocabulary_is_refused(monkeypatch, shows):
    inventory = tampered(lambda i: row_of(i, "console.disclose.ask").__setitem__("shows", shows))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="console.disclose.ask: shows"):
        test_disclosures_say_when_they_show()


def test_a_fold_that_is_not_on_the_page_is_refused(monkeypatch):
    inventory = tampered(lambda i: row_of(i, "pocket.disclose.vault").__setitem__("shows", "inside the fold 'Zzz'"))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="has no fold 'Zzz'"):
        test_disclosures_say_when_they_show()


def test_a_new_sentence_on_a_page_fails_with_the_sentence(monkeypatch, tmp_path):
    """A growth case of the verifier: a new sentence without an id (a disclosure or a limit) on the console's page."""
    path = INVENTORY["pages"]["console"]
    page = (ROOT / path).read_text().replace('<p id="askHelp" class="sub">',
                                             '<p class="sub">Questions are kept for 99 days.</p><p id="askHelp" class="sub">')
    assert "kept for 99 days" in page
    (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / path).write_text(page)
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    problems = page_words_problems(INVENTORY, PAGES, path)
    assert len(problems) == 1 and problems[0].startswith(
        f"the words on {path} changed: update the inventory rows that describe them and this digest in the same "
        "commit"), problems
    assert "\n  + Questions are kept for 99 days.\n" in problems[0], problems
    assert "\n  - " not in problems[0], problems


def test_a_removed_sentence_on_a_page_is_shown(monkeypatch, tmp_path):
    path = INVENTORY["pages"]["setup"]
    sentence = "It is not an app and holds no secrets."
    page = (ROOT / path).read_text()
    assert sentence in page
    (tmp_path / path).parent.mkdir(parents=True)
    (tmp_path / path).write_text(page.replace(sentence, ""))
    monkeypatch.setattr(sys.modules[__name__], "ROOT", tmp_path)
    problems = page_words_problems(INVENTORY, PAGES, path)
    assert problems and f"\n  - {sentence}\n" in problems[0], problems


def test_the_kept_sentences_must_match_the_pinned_digest():
    path = INVENTORY["pages"]["gallery"]
    pages = copy.deepcopy(PAGES)
    pages["pages"][path].append("A sentence slipped into the record only.")
    assert page_words_problems(INVENTORY, pages, path) == [
        f"{path}: the sentences kept in feature-parity.pages.json are not the ones page_words pins"]


def test_page_sentences_leave_out_scripts_styles_and_drawings():
    words = page_sentences(INVENTORY["pages"]["console"])
    assert "NeuroSF · Owner console" in words                       # the title
    assert "Back to Presence" in words and "NeuroSciFi" in words    # the emblem link's title and aria-label
    assert not [s for s in words if "linearGradient" in s or "nsf-emblem:begin" in s or "import " in s]


def test_the_seal_catches_an_edited_baseline():
    edited = copy.deepcopy(BASELINE)
    edited["rows"] = [b for b in edited["rows"] if b["id"] != "console.research.ask"]
    assert seal(edited) != edited["digest"]


def test_a_misspelt_check_is_refused(monkeypatch):
    rid = first("destination")
    inventory = tampered(lambda i: row_of(i, rid).__setitem__(
        "check", "tests/console/test_feature_parity_inventory.py::test_nothing_left_the_record_without_the_ownr"))
    monkeypatch.setattr(sys.modules[__name__], "ROWS", inventory["destinations"])
    with pytest.raises(AssertionError, match="name no existing test"):
        test_every_check_names_an_existing_test()


def test_the_readable_copy_is_what_the_json_gives():
    """FEATURE_PARITY.md is written from the JSON by scripts/ui/render_feature_parity.py and never edited by hand."""
    done = subprocess.run([sys.executable, str(ROOT / "scripts/ui/render_feature_parity.py"), "--check"],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0, done.stderr or done.stdout
