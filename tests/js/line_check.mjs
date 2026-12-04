// The line under the entity on Presence (src/neuroscifi/presence/web/line.mjs), the one rule of the console and Pocket:
// which detail adds to the word, when the line hides, and how many lines fit above the composer. Shipped module,
// fake observers and boxes, no browser.
import assert from "node:assert/strict";

const observers = [];
globalThis.ResizeObserver = class { constructor(f) { this.f = f; } observe(n) { observers.push(["resize", n, this.f]); } };
globalThis.MutationObserver = class { constructor(f) { this.f = f; } observe(n, o) { observers.push(["mutation", n, this.f, o]); } };
const resizes = [];
globalThis.addEventListener = (type, f) => resizes.push([type, f]);
globalThis.getComputedStyle = () => ({ lineHeight: "24px" });

const { addsNothing, lineUnder } = await import(new URL("../../src/neuroscifi/presence/web/line.mjs", import.meta.url));

// the pairs the interpreter and the aggregator give today (as test_console_shell_e2e.py checks in the console)
for (const [word, detail, nothing] of [["Reading sources", "Reading sources", true], ["Finished", "Research finished", true],
  ["Finished", "Research finished with a partial report", false],
  ["Waiting for your answer", "Waiting for your answer: 1 open question", false],
  ["A task failed", "A research task failed: the provider did not answer", false], ["Present", "Connecting…", false],
  ["Present", "", true], ["Present", null, true], ["A finished task", "the TASK, finished!", true]]) {
  assert.equal(addsNothing(word, detail), nothing, `${word} / ${detail}`);
}

const line = { textContent: "", hidden: true, props: new Map(), getBoundingClientRect: () => ({ top: 300 }),
  style: { getPropertyValue(k) { return line.props.get(k) ?? ""; }, setProperty(k, v) { line.props.set(k, v); } } };
const presence = { intent: null, word: {}, root: {} };
let composerTop = 400;
const composer = { getBoundingClientRect: () => ({ top: composerTop }) };
const fit = lineUnder(presence, line, composer);
assert.equal(typeof fit, "function");
assert.deepEqual(observers.map(([k]) => k), ["resize", "mutation", "mutation"], "the line's size, the word, the root");
assert.equal(observers[0][1], line);
assert.deepEqual(observers[2][3], { attributes: true, attributeFilter: ["data-concept", "data-activity"] });
assert.deepEqual(resizes.map(([t]) => t), ["resize"]);
const show = observers[1][2];

// not known yet: hidden; at rest: hidden; a detail that only says the word again: hidden
assert.equal(line.hidden, true);
presence.intent = { short: "Ready", detail: "Ready; nothing is running", activity: "idle" }; show();
assert.equal(line.hidden, true); assert.equal(line.textContent, "");
presence.intent = { short: "Reading sources", detail: "Reading sources", activity: "researching" }; show();
assert.equal(line.hidden, true);
// a detail that adds something: shown, and as many lines as fit above the composer (at least one)
presence.intent = { short: "Finished", detail: "Research finished with a partial report", activity: "finished" }; show();
assert.equal(line.hidden, false); assert.equal(line.textContent, "Research finished with a partial report");
fit(); assert.equal(line.props.get("--line-fits"), "4", "(400 - 300 - 1) / 24 -> 4 lines");
composerTop = 310; fit(); assert.equal(line.props.get("--line-fits"), "1", "never fewer than one line");
composerTop = 0; fit(); assert.equal(line.props.get("--line-fits"), "1", "not laid out (another page): kept");
// an unknown state shows its own detail even when "resting"
presence.intent = { short: "Not connected", detail: "The state could not be read", activity: "idle", unknown: true }; show();
assert.equal(line.hidden, false);
// hidden lines are not measured
presence.intent = null; show(); line.props.clear(); fit();
assert.equal(line.hidden, true); assert.equal(line.props.size, 0);
console.log("Passed line under the entity: what adds to the word, hidden at rest and when it repeats the word, lines that fit above the composer.");
