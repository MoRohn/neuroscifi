// The owner console's outcome lines after an observation and an answer (src/neuroscifi/console/web/console.js). Round 5
// of the MCS belief hook: when the noise profiles cannot be read the reading or the answer is still stored and only
// the belief revision is skipped; evidence.observe then answers belief_revision {skipped: <sentence>} (an object, so
// "revision #[object Object]" was shown) and executive.resolve adds "warnings" (which the console never read).
// console.js is a page script, not a module: its functions are taken from its text and run here with a fake page.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const page = readFileSync(new URL("../../src/neuroscifi/console/web/console.js", import.meta.url), "utf8");
function source(name) {
  const at = page.search(new RegExp(`^(async )?function ${name}\\(`, "m"));
  assert.ok(at >= 0, `console.js defines ${name}`);
  return page.slice(at, page.indexOf("\n}\n", at) + 2);
}
const SKIP = "the belief revision of this change was not recorded: the MCS noise profiles could not be read " +
  "(ValueError); run `nsf mcs mode off` to switch the tuning off and revisions are recorded again";

// The observation's line: a number is the revision, the skipped object its sentence, null (or nothing) as before.
{
  const revisionNote = new Function(`${source("revisionNote")}\nreturn revisionNote;`)();
  assert.equal(revisionNote(7), "; beliefs changed (revision #7).");
  assert.equal(revisionNote(null), "; beliefs kept their MAP reading.");
  assert.equal(revisionNote(undefined), "; beliefs kept their MAP reading.");
  const said = revisionNote({ skipped: SKIP });
  assert.equal(said, `; warning: ${SKIP}.`);
  assert.ok(!said.includes("[object Object]") && !said.includes("revision #"));
  // the observe form's handler builds its line through it
  assert.match(page, /\+\s*revisionNote\(result\.belief_revision\)/);
  assert.doesNotMatch(page, /result\.belief_revision \?/);
}

// The answer's line: answerQuestion and resolveQuestion show the response's warnings after the outcome; with none,
// the line is the one shown before.
async function answered(fn, response, body) {
  const lines = [];
  const fake = {
    state: { epoch: "" },
    $: (id) => ({ id, value: "", focus() {} }),
    webScope: () => ({ kind: null }),
    reloadQuestionsKeepingFocus: async () => {},
    api: async (method, path) => { assert.equal(method, "POST"); assert.equal(path, "/api/pending/4/resolve"); return response; },
    act: async (control, status, work) => { lines.push(["status", await work()]); },
    say: (el, text) => lines.push([el.id, text]),
  };
  const run = new Function(...Object.keys(fake),
    `${source("resolveWarnings")}\n${source(fn)}\nreturn ${fn};`)(...Object.values(fake));
  const q = { id: 4, scope: "camera:d", epoch: "room" };
  const status = { isConnected: true };
  if (fn === "answerQuestion") await run(q, {}, status, body);
  else await run(q, { value: "it moved", focus() {} }, {}, status);
  status.isConnected = false;                  // the list was redrawn: the line goes to the view's status instead
  if (fn === "answerQuestion") await run(q, {}, status, body);
  else await run(q, { value: "it moved", focus() {} }, {}, status);
  return lines;
}
const PLAIN = "Question 4 resolved and recorded as a teacher intervention.";
for (const [fn, body, plain] of [["answerQuestion", { resolution: "yes", confirm: true }, `${PLAIN} Only that factor is relearned.`],
                                 ["resolveQuestion", undefined, PLAIN]]) {
  const warned = `${plain} Warning: ${SKIP}.`;
  assert.deepEqual(await answered(fn, { resolved_at: 1, changepoint: { confirmed: true }, warnings: [SKIP] }, body),
    [["status", warned], ["status", warned], ["questionStatus", warned]], fn);
  assert.deepEqual(await answered(fn, { resolved_at: 1, changepoint: null }, body),
    [["status", plain], ["status", plain], ["questionStatus", plain]], fn);
  assert.deepEqual(await answered(fn, null, body), [["status", plain], ["status", plain], ["questionStatus", plain]], fn);
}

console.log("console outcome check ok");
