"""Every closed vocabulary of the nervous system (NERVOUS SPEC section 3), as tuples and dicts. Pure.

This module imports nothing. Wherever a column holds one of these words, the schema mirrors the tuple by a SQL CHECK
through `schema._lcheck_words`, and the transition tables below by `_ltransition` triggers. `REGULATED_FIELDS` and
`GUARD_METRICS` are named in SPEC section 5 (the settings row) and live here too, so that the settings row and the
`nervous_policies` CHECKs read one home.
"""

# 3.1 Verbs, levels, environments, risk
VERBS = ("discover", "navigate", "select", "create", "edit", "organize", "transform", "communicate", "verify")
LEVELS = ("api", "cli", "structure", "vision", "input")                 # order = the hierarchy prior (section 12)
ENVIRONMENT_KINDS = ("web", "terminal", "files", "service", "desktop", "mobile")
RISK_CLASSES = ("observe", "reversible", "persistent", "outward", "irreversible")   # ordered; index = rank
VERB_RISK_FLOOR = {"discover": "observe", "navigate": "observe", "select": "observe", "verify": "observe",
                   "create": "reversible", "edit": "reversible", "organize": "reversible",
                   "transform": "reversible", "communicate": "outward"}
HOW = ("activate", "enter_text", "choose", "toggle", "press_key", "go_to", "read", "run", "call", "write", "move",
       "remove", "make_dir")                                            # level-free action words the model may use

# 3.2 Operation kinds per level
OPERATIONS = {
    "api": ("mcp_list", "mcp_call", "http_get", "http_post", "http_put", "http_patch", "http_delete"),
    "cli": ("run", "read_file", "list_dir", "write_file", "make_dir", "move_path", "remove_path"),
    "structure": ("read", "navigate", "click", "fill", "select_option", "check", "uncheck", "press", "focus",
                  "do_action", "set_text"),
    "vision": ("locate",),
    "input": ("pointer_click", "pointer_move", "key_press", "type_text", "scroll", "touch_tap", "touch_swipe"),
}
OP_KINDS = tuple(sorted({k for ks in OPERATIONS.values() for k in ks}))
OP_BASE_RISK = {"mcp_list": "observe", "http_get": "observe", "read": "observe", "read_file": "observe",
                "list_dir": "observe", "locate": "observe", "focus": "observe", "pointer_move": "observe",
                "scroll": "observe", "navigate": "reversible", "fill": "reversible", "select_option": "reversible",
                "check": "reversible", "uncheck": "reversible", "set_text": "reversible", "type_text": "reversible",
                "make_dir": "persistent", "write_file": "persistent", "move_path": "persistent",
                "remove_path": "persistent", "run": "persistent", "click": "persistent", "do_action": "persistent",
                "press": "persistent", "key_press": "persistent", "pointer_click": "persistent",
                "touch_tap": "persistent", "touch_swipe": "reversible", "mcp_call": "outward",
                "http_post": "outward", "http_put": "outward", "http_patch": "outward", "http_delete": "irreversible"}

# 3.3 Outcomes and verdicts
EPISODE_OUTCOMES = ("verified", "unverified", "failed", "refused", "cancelled", "exhausted")
EPISODE_ORIGINS = ("task", "exploration", "delegated")
STEP_DECISIONS = ("allowed", "refused")
STEP_RESULTS = ("performed", "error", "not_performed", "performing")   # AMENDMENTS D3: written before `perform`
VERDICTS = ("pass", "fail", "unknown")
CHANNELS = ("independent", "same_channel", "none")
RECOVERY_RUNGS = ("retry_same", "switch_level", "reperceive", "replan", "give_up")
GIVE_UP_REASONS = ("budget_steps", "budget_seconds", "budget_tokens", "budget_rounds", "refused_repeatedly",
                   "same_failure_twice", "ladder_exhausted", "no_plan", "no_level", "settings_unreadable",
                   "halted", "grant_revoked", "environment_lost", "model_unavailable",
                   "interrupted_action")                  # AMENDMENTS D3: a crash during a lasting operation
TASK_STATUS_OF = {"verified": "completed", "unverified": "partial", "failed": "failed", "refused": "failed",
                  "cancelled": "cancelled", "exhausted": "partial"}    # exhausted with no passed goal -> "failed"
LOOP_PHASES = ("perceive", "understand", "predict", "decide", "act", "observe", "verify", "adapt")

# 3.4 Refusal reasons (closed; the first failing one is returned, in this order)
REFUSALS = ("halted", "settings_unreadable", "cancelled", "no_grant", "grant_expired", "device_not_granted",
            "origin_not_granted", "out_of_scope", "verb_not_in_plan", "how_not_in_verb", "value_not_in_plan",
            "risk_above_verb", "risk_above_objective", "risk_above_grant", "network_not_granted",
            "live_session_not_granted", "budget_task", "budget_day", "level_unavailable", "sandbox_unavailable",
            "secret_unknown", "secret_not_granted")          # AMENDMENTS A8: the final order

# 3.5 Skills
SKILL_STATES = ("proposed", "eligible", "active", "retired", "rolled_back", "superseded", "quarantined")
SKILL_TERMINAL = ("retired", "rolled_back")
SKILL_REASONS = ("trial_failed", "regression_failed", "owner", "live_failure", "source_forgotten", "decayed",
                 "superseded_by_version", "restored_by_rollback", "induced", "trials_passed", "validated",
                 "dependency", "review", "restore", "revalidated", "consolidated", "obsolete", "recovered")
TRIAL_KINDS = ("replay", "sandbox", "regression")
# Why a skill is looked at again, and what a review decides (nervous_reviews, schema 42)
REVIEW_TRIGGERS = ("inactive", "overdue", "evidence_changed", "dependency_changed", "live_failure", "near_duplicate",
                   "method_reverted", "restore")
REVIEW_DECISIONS = ("keep", "retest", "consolidate", "upgrade", "quarantine", "revert", "retire")
PROMOTION_POLICIES = ("owner", "validated")
# (from, to, reason): the moves of the table of section 3.5 (a new row is `proposed` with reason `induced`,
# or `recovered` when a body once held is proposed again); the
# trigger `nervous_skills_moves` refuses every other pair. The forget move (`nervous_skills_lose_source`, section
# 4.4) reaches a skill "whatever its state", so it leaves every state but `retired` itself, `rolled_back` included.
SKILL_TRANSITIONS = (
    ("proposed", "eligible", "trials_passed"),
    ("proposed", "retired", "trial_failed"),
    ("proposed", "retired", "regression_failed"),
    ("proposed", "retired", "owner"),
    ("eligible", "active", "owner"),
    ("eligible", "active", "validated"),
    ("eligible", "retired", "owner"),
    ("eligible", "retired", "regression_failed"),
    ("active", "rolled_back", "live_failure"),
    ("active", "rolled_back", "owner"),
    ("active", "superseded", "superseded_by_version"),
    ("active", "retired", "decayed"),
    ("active", "retired", "owner"),
    ("superseded", "active", "restored_by_rollback"),
    # out of use until it is validated anew, retired by a review, or replaced (schema 42)
    ("active", "quarantined", "dependency"),
    ("active", "quarantined", "review"),
    ("active", "quarantined", "restore"),
    ("quarantined", "active", "revalidated"),
    ("quarantined", "retired", "review"),
    ("quarantined", "retired", "owner"),
    ("active", "retired", "consolidated"),
    ("active", "retired", "obsolete"),
) + tuple((s, "retired", "source_forgotten") for s in SKILL_STATES if s != "retired")

# 3.6 Grants, devices, references, ids
SCOPE_KINDS = {"web": ("domain",), "terminal": ("command_family",), "files": ("path_prefix",),
               "service": ("mcp_server", "http_host"), "desktop": ("application",), "mobile": ("android_package",)}
COMMAND_FAMILIES = ("inspect", "text", "files", "python", "git", "build")
GRANT_ORIGINS = ("console", "cli", "voice", "pocket", "pocket-voice", "owner")   # never "mcp", never autonomous
GRANT_WRITERS = ("owner_cli", "owner_setup", "owner_console")       # owner_console: the Allowed places page (Day 1)
GRANT_REVOKERS = ("owner_cli", "kill_switch", "owner_console")
GRANT_BUDGET_KEYS = ("tasks_per_day", "operations_per_day", "outward_per_day")
DEVICE_CAPABILITIES = ("installation", "level.api", "level.cli", "level.structure", "level.vision", "level.input",
                       "env.web", "env.terminal", "env.files", "env.service", "env.desktop", "env.mobile",
                       "os.linux", "os.macos", "arch.aarch64", "arch.x86_64", "gpu", "bwrap", "playwright",
                       "atspi", "ax", "adb", "wtype")
DEVICE_ROLES = ("home", "embodiment")
DEVICE_STATES = ("pending", "enrolled", "revoked")
DEVICE_TRANSITIONS = (("pending", "enrolled"), ("pending", "revoked"), ("enrolled", "revoked"))   # section 4.5
REQUEST_KINDS = ("perceive", "perform", "verify_read", "reflex", "halt")
REQUEST_STATES = ("sent", "accepted", "done", "failed", "expired", "revoked")
REQUEST_TRANSITIONS = (("sent", "accepted"), ("sent", "expired"), ("sent", "revoked"), ("accepted", "done"),
                       ("accepted", "failed"), ("accepted", "expired"), ("accepted", "revoked"))   # section 4.5
REF_OWNERS = ("episode", "skill", "policy", "request")
REF_KINDS = ("task", "event", "episode", "skill", "pending", "ledger", "device", "grant", "policy", "percept")
ID_PREFIXES = {"grant": "ng_", "episode": "ne_", "skill": "nk_", "trial": "nt_", "policy": "np_",
               "request": "nq_", "capture": "nc_", "review": "nv_"}

# 3.7 Words shown to the owner (the only rendering of a risk class in owner-facing text)
RISK_WORDS = {"observe": "look only", "reversible": "changes that can be undone",
              "persistent": "lasting changes", "outward": "sending things out of your machine",
              "irreversible": "changes that cannot be undone"}

# Section 5.1: the settings fields regulation may move, and the guard metrics of `nervous_policies.guard`
REGULATED_FIELDS = ("exploration_share", "skill_k", "promotion_floor", "replay_weights",
                    "retention_half_life_days", "night_operations")
GUARD_METRICS = ("verified_step_rate", "skill_live_failure_rate", "routing_regret", "reinduction_rate",
                 "tokens_per_verified_task")

# --- N2 ---
# Section 9.3: the bare executable names of each command family (argv[0] must be one of its family's). `rm` is in no
# family: removal is the `remove_path` operation. authority.py matches a `command_family` grant's scope with it, and
# the `cli` level runs only these.
COMMAND_FAMILY_MEMBERS = {
    "inspect": ("ls", "cat", "head", "tail", "wc", "stat", "file", "find", "grep", "du", "df", "date", "uname", "pwd",
                "tree"),
    "text": ("sort", "uniq", "cut", "tr", "sed", "awk", "diff", "cmp", "sha256sum", "jq", "column"),
    "files": ("cp", "mv", "mkdir", "touch", "rmdir", "tar", "gzip", "gunzip", "zip", "unzip"),
    "python": ("python3",),
    "git": ("git",),
    "build": ("make",),
}
# --- N1 ---
# AMENDMENTS A1: the how words each verb allows; any other is refused with `how_not_in_verb`
VERB_HOWS = {"discover": ("read", "run"), "verify": ("read", "run"),
             "navigate": ("go_to", "activate", "press_key", "read"),
             "select": ("choose", "toggle", "activate", "read"),
             "create": ("write", "make_dir", "enter_text", "choose", "toggle", "activate", "press_key", "run", "call"),
             "edit": ("write", "enter_text", "choose", "toggle", "activate", "press_key", "run", "call"),
             "organize": ("move", "remove", "make_dir", "choose", "activate", "press_key", "run", "call"),
             "transform": ("run", "write", "call", "enter_text", "activate"),
             "communicate": ("enter_text", "choose", "toggle", "activate", "press_key", "call")}
# AMENDMENTS A2: the highest risk each verb may reach; above it the refusal is `risk_above_verb`
VERB_RISK_CEILING = {"discover": "observe", "verify": "observe", "navigate": "reversible", "select": "reversible",
                     "create": "irreversible", "edit": "irreversible", "organize": "irreversible",
                     "transform": "irreversible", "communicate": "irreversible"}
# AMENDMENTS A3: the objective ceiling's cues (lowercase; a cue matches as a whole word or a whole phrase)
NAVIGATE_CUES = ("open", "go to", "visit", "browse", "navigate", "switch to", "select", "choose", "pick", "click",
                 "press", "scroll", "search for", "look up", "find", "show", "check", "list", "read", "look at")
CHANGE_CUES = ("create", "make", "add", "write", "save", "edit", "change", "update", "set", "rename", "move", "copy",
               "sort", "organize", "organise", "tidy", "clean up", "convert", "fill in", "fill out", "enter", "type",
               "run", "execute", "install", "build", "delete", "remove", "trash", "archive", "replace", "append",
               "extract", "merge", "split", "format", "download", "turn on", "turn off", "enable", "disable",
               "put", "import", "insert", "paste")
COMMUNICATE_CUES = ("send", "email", "e-mail", "mail", "message", "text", "post", "publish", "reply", "comment",
                    "submit", "share", "invite", "order", "buy", "purchase", "pay", "book", "subscribe", "upload")
REMOVE_CUES = ("delete", "remove", "erase", "wipe", "purge")
PERMANENCE_CUES = ("permanently", "forever", "for good", "irreversibly", "without trash", "hard delete")
# AMENDMENTS A4: where an operation's value comes from, and the keys `press_key` may name (chords of at most three
# joined with "+": modifiers first, then at most one other key)
VALUE_SOURCES = ("none", "param", "secret", "entity", "key", "text")
KEY_MODIFIERS = ("Control", "Alt", "Shift", "Meta")
KEYS = ("Enter", "Tab", "Escape", "Backspace", "Delete", "Space", "ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight",
        "Home", "End", "PageUp", "PageDown", "F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9", "F10", "F11", "F12",
        "Control", "Alt", "Shift", "Meta")
# AMENDMENTS A8: the kinds of an operation's typed targets (what the scope checks read)
TARGET_KINDS = ("url", "path", "argv", "server", "application", "package")
# --- N6 ---
# Ruling R-8: why an episode's objective ceiling is what it is: the objective's cues alone, or a change cue raised to
# `outward` because the objective names the place of a live remote grant (nervous/intake.py, once, at submission)
CEILING_REASONS = ("cue", "cue_and_granted_place")
# --- S1 ---
# Ruling R-10: a cue of the lists above counts only in VERB POSITION: at the start of the objective or of a clause
# (after a CLAUSE_BREAKS character or a CLAUSE_WORDS word), or directly after a LEAD_INS phrase; in each case
# optionally after one LEAD_ADVERBS word. ("!", "?" and a line break end a sentence as "." does.) PERMANENCE_CUES
# are adverbs and count anywhere. Failing safe is a lower ceiling: the task is refused and the owner can rephrase.
CLAUSE_BREAKS = (".", ";", ":", ",", "!", "?", "\n")
CLAUSE_WORDS = ("and", "then", "also", "next")
LEAD_INS = ("to", "please", "can you", "could you", "would you", "will you", "i want you to", "i need you to",
            "i'd like you to", "go ahead and", "let's", "now", "just", "then")
LEAD_ADVERBS = ("also", "just", "quickly", "now", "then", "first")
# --- N9 ---
# SPEC 4.4: a policy change of regulation (`nervous_policies`): its states, who made it, and its moves
POLICY_STATES = ("in_force", "kept", "reverted", "superseded")
POLICY_BY = ("regulation", "owner")
POLICY_TRANSITIONS = (("in_force", "kept"), ("in_force", "reverted"), ("in_force", "superseded"))
# SPEC 11.2: the types of a skill's parameters
SKILL_PARAM_TYPES = ("text", "number", "path", "url")
# --- N13 ---
# SPEC 15.3: why the home refused a device's message before any work (counted, nervous/mesh/home.py): a body that is
# not one canonical JSON object or headers that do not parse, a body past its cap, a path it does not serve, too many
# messages, a key it does not know, a signature that does not verify, a timestamp outside the skew bound, a nonce or
# counter used before, a device not (yet / any more) enrolled, an invite that is unknown or spent, a key it cannot
# accept, a result for a request not addressed to the signer, a lease that is gone, and a body holding what never
# crosses devices
MESH_REFUSALS = ("malformed", "oversized", "unknown_path", "rate_limited", "unknown_device", "bad_signature",
                 "stale", "replayed", "counter_reused", "pending", "revoked", "invite_unknown", "bad_key",
                 "not_addressed", "lease_lost", "crossing")
# Why a device refused what its home sent (counted, nervous/mesh/embody.py): a response not signed by the pinned home
# key, a grant copy for another device or not signed by the home, one past its expiry, an operation outside the
# copy's scope or above its risk, one its own owner's allow-list does not cover, no local provider for it, an operation
# whose value is a secret (secrets never cross), a request kind it does not perform in this version, the stop switch,
# a cancelled task, and a request it already started (at most once)
EMBODY_REFUSALS = ("bad_home_signature", "not_this_device", "grant_copy", "grant_expired", "out_of_scope",
                   "risk_above_grant", "not_allowed_here", "level_unavailable", "secret_stays_home", "kind_not_built",
                   "halted", "cancelled", "redelivered")
# --- N5b ---
# Words an action task can end with or show that no episode row stores (the schema pins the episode's `reason` to
# GIVE_UP_REASONS and REFUSALS): `place_busy` (the runner, before any episode: another action task holds the place),
# and two provider words (`secret_not_typed`: the desktop keyboard level never types a secret; `not started`: an MCP
# server is not started before a decision). nervous/words.py gives each a sentence.
OTHER_REASONS = ("place_busy", "secret_not_typed", "not started")
# Ruling X3: the closed phone commands of the mobile `cli` level, one table that levels/mobile.py builds its commands
# from and authority.py reads (it never imports levels). Name -> (the risk as built, the argv shapes). A shape's words
# are literal except the slots of PHONE_SLOTS; "<bindings>" ends a shape and stands for 1 to PHONE_MAX_BINDINGS pairs
# "--bind" <binding>. Under an android_package grant a `run` is in scope only when its argv has one of these shapes
# AND it names a package (the "<package>" slot) or a content URI whose authority is the grant's package.
PHONE_COMMANDS = {
    "start": ("reversible", (("am", "start", "-W", "-a", "android.intent.action.MAIN", "-c",
                              "android.intent.category.LAUNCHER", "<package>"),)),
    "stop": ("reversible", (("am", "force-stop", "<package>"),)),
    "intent": ("reversible", (("am", "start", "-W", "-a", "<action>", "-t", "<mime>", "<package>"),)),
    "settings get": ("observe", (("settings", "get", "<namespace>", "<key>"),)),
    "settings put": ("persistent", (("settings", "put", "<namespace>", "<key>", "<value>"),)),
    "content query": ("observe", (("content", "query", "--uri", "<uri>"),
                                  ("content", "query", "--uri", "<uri>", "--projection", "<projection>"))),
    "content insert": ("persistent", (("content", "insert", "--uri", "<uri>", "<bindings>"),)),
    "packages": ("observe", (("pm", "list", "packages"),)),
    "focus": ("observe", (("dumpsys", "window", "displays"),)),
}
PHONE_INTENT_ACTIONS = ("android.intent.action.MAIN", "android.intent.action.INSERT")     # the "<action>" slot
PHONE_SETTINGS_NAMESPACES = ("system", "secure", "global")                                 # the "<namespace>" slot
PHONE_MAX_BINDINGS = 32
# The other slots' patterns (regular expression sources, matched whole; "<binding>" with DOTALL).
PHONE_SLOTS = {
    "<package>": r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z0-9_]+)+",
    "<uri>": r"content://[A-Za-z0-9_.]+(?:/[A-Za-z0-9_.-]+)*",
    "<mime>": r"[a-z0-9.+-]+/[a-z0-9._+-]+",
    "<key>": r"[A-Za-z0-9_.]{1,80}",
    "<value>": r"[A-Za-z0-9_.:/+-]{0,200}",
    "<projection>": r"[A-Za-z0-9_]+(?::[A-Za-z0-9_]+){0,15}",
    "<binding>": r"([A-Za-z0-9_]{1,64}):([sildfbn]):(.{0,500})",
}
# --- N10 ---
# SPEC 14: the parts of one consolidation pass, in their order, and why a pass or a part did not run
# (nervous/consolidate.py; the words of its record, a `decision` event)
# (PREDICTIVE: `foresight`, foresight's consolidation, runs only while the foresight mode is not off)
CONSOLIDATE_PARTS = ("sweep", "explore", "induce", "trials", "promote", "retire", "regress", "routes", "regulate",
                     "foresight")
CONSOLIDATE_SKIPS = ("no_grant", "settings_unreadable", "halted", "quiet", "not_due", "act_task", "budget_spent",
                     "stopped", "operations_spent", "question_limit")
# SPEC 13: what one regulation turn did (nervous/regulation.py step's "word"), and why a field was not moved
REGULATION_WORDS = ("changed", "frozen", "settings_unreadable", "sentinel", "day_cap", "not_enough_evidence",
                    "no_rule_fired")
REGULATION_HOLDS = ("pinned", "cooling", "not_enough_evidence", "no_rule_fired", "bound", "guard_unmeasured",
                    "regression_failed", "at_limit", "not_learnable")    # the last two: instance/learning_gate.py
SENTINELS = ("halted", "demotion", "step_rate")
# --- N17 ---
# Ruling R-12: what a passed goal predicate rests on (nervous/verify.py `evidence`). `read_back`: read after the change
# by an operation other than the changing one (a fresh look, verify.read_files, the answer of a reading call made
# after the change) and not only the text the model wrote; `composed`: read back, but what it shows is only text the
# model composed and an act wrote (not the owner's words); `acknowledged`: only the changing operation's own answer
# (a tool's or a command's output); `unchanged`: it already held at the first look. An episode is `verified` only
# when at least one passed goal predicate is `read_back`; otherwise a passed goal ends `unverified` (task `partial`):
# done, not independently checked.
EVIDENCE = ("read_back", "composed", "acknowledged", "unchanged")
# --- S2 ---
# Ruling R-14: words no device may be called (nervous/mesh/labels.py), compared case-folded. A device's label routes a
# task when the objective names it as a whole word, so a common word of what the owner asks would send a task there by
# accident ("Tidy my notes folder and write a report"). Words of 1 or 2 letters are refused by length; they are listed
# where the review named them. `laptop`, `tablet` and the like stay allowed: they name a device.
LABEL_STOP_WORDS = (
    "a", "about", "after", "again", "all", "also", "an", "and", "any", "app", "apps", "are", "as", "at", "back", "be",
    "before", "but", "by", "can", "check", "clean", "computer", "copy", "create", "data", "delete", "desktop",
    "device", "devices", "do", "document", "documents", "done", "download", "downloads", "each", "edit", "every",
    "file", "files", "find", "first", "folder", "folders", "for", "from", "get", "have", "here", "home", "how", "if",
    "in", "into", "is", "it", "its", "last", "list", "local", "machine", "make", "me", "mine", "mobile", "move", "my",
    "new", "next", "no", "not", "note", "notes", "now", "of", "off", "old", "on", "one", "only", "open", "or",
    "other", "our", "out", "page", "phone", "please", "put", "read", "remote", "remove", "report", "reports", "run",
    "save", "send", "server", "some", "that", "the", "their", "them", "then", "there", "these", "this", "those",
    "tidy", "to", "today", "up", "use", "web", "what", "when", "where", "which", "with", "work", "write", "you",
    "your")
# Ruling R-17: the folders under the user's home that no folder grant may hold or lie inside (nervous/grants.py
# `protected`) and no device's allow-list may (nervous/mesh/store.py `allow`): NeuroSciFi's own settings, data and
# cache, the session's start-up settings (systemd user units, autostart entries) and the user's keys. Relative to the
# home; each is resolved under the real home, symlinks resolved.
PROTECTED_HOME_DIRS = (".config/neuroscifi", ".local/share/neuroscifi", ".cache/neuroscifi", ".config/systemd",
                       ".config/autostart", ".ssh", ".gnupg")
# Day 1 package 5 (security review T-2): the same on macOS, where the session's start-up settings and NeuroSciFi's
# data live under Library (protected on every system: they are only paths)
MAC_PROTECTED_HOME_DIRS = ("Library/LaunchAgents", "Library/Application Support/neuroscifi")
# --- N19 ---
# SPEC 14.1 `nervous.explore` (nervous/explore.py): what Discover finds least known in the granted places, in ranking
# order (a route pair never observed, observed fewer than 5 times, or observed once but decayed below that; an intent
# class whose skill was retired `decayed` or demoted, or that failed with no skill), and why Explore practised a gap
# not at all: night_operations is 0, no sandbox copy exists for the place (web, service, desktop, mobile), the verb
# cannot be practised at `observe`, an intent class is practised only by the owner's task, or the kept record does not
# rebuild the place. (A stop is a CONSOLIDATE_SKIPS word; a refusal of the copy's grant a REFUSALS word.)
EXPLORE_GAPS = ("never_tried", "few_observations", "faded", "retired_skill", "failing_class")
EXPLORE_SKIPS = ("no_operations", "no_sandbox", "above_observe", "needs_a_task", "no_material")
# --- N18 ---
# Derived values (nervous/derived.py): where a file or folder moves to, computed by code from the target entity's own
# name by one transform of this closed set, with at most one word copied literally from the objective; the act's value
# is `{"derived": "<transform>"}`, or `{"derived": "<transform>:<word>"}` for the transforms that take a word. Only a
# move of a file or folder inside a files grant (organize) takes one: never a write's content, a command, a call or a
# message (authority A4).
VALUE_SOURCES = VALUE_SOURCES + ("derived",)
DERIVED_TRANSFORMS = ("swap_extension", "stem", "lowercase", "prefix", "suffix", "month_folder")
DERIVED_TAKES_WORD = ("swap_extension", "prefix", "suffix")
# --- N20 ---
# Ruling R-18: the closed set of relations a plan's goal may state (nervous/predicates.py gives their arguments,
# nervous/verify.py `relate` evaluates them). Each is checked by code against inputs the loop reads back itself, through
# an operation other than the acting one and decided by authority at `observe` (a fresh read of the files, a reading
# tool the owner's grant declares at `observe`); its parameters come only from the owner's words or the first look's
# facts. A relation that passes on that read is `read_back` even when the file holds text the model composed: it
# relates that text to inputs code read, not to the model's word.
RELATIONS = ("moved", "copied", "moved_each", "same_text", "counted", "sorted_unique", "rows_as_json", "column_of",
             "ini_value", "record_holds", "record_appended", "record_absent", "unique_in_order")
# Why a relation was not checked (it is then never passed): a parameter the request does not say, the read-back was
# refused or not made, an input that is gone, outside or not text, an input over the caps, no reading before the acts,
# no reading tool declared by the grant, more than one record, field or reading tool fits, an input not in the closed
# format, an input whose text carries instructions (withheld), an input the acts changed that should have stayed, or
# nothing for the relation to check.
NOT_CHECKED = ("not_said", "not_read", "unreadable", "too_large", "no_baseline", "no_reader", "ambiguous",
               "not_parsed", "withheld", "input_changed", "nothing", "no_check", "drops_repeats")
# Ruling R-18: the reading call a service read-back makes is an `api` call under the verb `verify`, held to `observe`
# by A2 (VERB_RISK_CEILING): only a tool the owner's grant declares at `observe` can be called this way.
VERB_HOWS = {**VERB_HOWS, "verify": VERB_HOWS["verify"] + ("call",)}
# --- N22 ---
# Ruling R-19: derived CONTENT (nervous/derived.py `produce`): what a file write holds, computed by code from ONE source
# file of the same granted folder (read through an authority-decided read) by one transform of this closed set, each
# mirroring the relation of the same name (RELATIONS) that checks it; the act's value is `{"derived": "<transform>"}`
# or `{"derived": "<transform>:<word>[:<word>...]"}`, every word copied from the objective. DERIVED_CONTENT_ARGS names,
# for the transforms that take words, the arguments of the mirrored relation the words fill, in order.
DERIVED_CONTENT = ("sorted_unique", "column_of", "rows_as_json", "counted", "ini_value")
DERIVED_CONTENT_ARGS = {"column_of": ("column",), "counted": ("word",), "ini_value": ("section", "key", "value")}
# --- S2b ---
# Ruling R-14 (routing, nervous/loop.py `route`): words after which the rest of a sentence is data, not the owner's
# naming of a place or a device ("the subject says report final"); text in quotation marks is data as well
# (intent.unquoted). "named" and "called" are not here: "the folder called docs" names a place.
QUOTE_LEAD_INS = ("says", "said", "saying", "reads", "quote", "quoting", "titled", "entitled")
# Why an action task asked a question instead of acting, before any episode (the runner, nervous/loop.py `route`):
# the request names more than one place it could act in (two devices, or a device and this machine)
OTHER_REASONS = OTHER_REASONS + ("place_unclear",)
# --- v1 N1 --- spec-v1 N-d: the loop's word when a target the request names is not in the place before any act
# (nervous/loop.py `absent_target`); the episode row stores no reason for it
OTHER_REASONS = OTHER_REASONS + ("target_absent",)
OTHER_REASONS = OTHER_REASONS + ("cannot_run",)     # Day 1 package 5: a request to run, in a place that runs nothing
# --- CONTINUAL L21 ---
# The words by which a request says what kind of thing it means (whole words, casefolded; English only): what the
# read-back finds at a path the request names so must be of that kind (intent.kinds_said, loop.py `check_goal`), else
# the goal is not checked (`other_kind`); and a skill that makes a folder is used only for a request that says one
KIND_WORDS = {"file": ("file", "files"), "folder": ("folder", "folders", "directory", "directories")}
NOT_CHECKED = NOT_CHECKED + ("other_kind",)
