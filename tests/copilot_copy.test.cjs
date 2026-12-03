const assert = require("node:assert/strict");
const { readFileSync } = require("node:fs");
const test = require("node:test");
const vm = require("node:vm");

const app = readFileSync(new URL("../static/app.js", require("node:url").pathToFileURL(__filename)), "utf8");
const start = app.indexOf("function appendCopilotMsg(");
const end = app.indexOf("\n}", start) + 2;
assert.ok(start >= 0 && end > start, "Copilot message renderer is present");

function clickCopy(clipboard) {
  const button = new EventTarget();
  button.textContent = "Copy";
  const toasts = [];
  const timers = [];
  const div = { querySelector: () => button, querySelectorAll: () => [] };
  const render = vm.runInNewContext(app.slice(start, end) + "\nappendCopilotMsg", {
    copilotMsgs: { appendChild() {} },
    document: { createElement: () => div },
    fmtCopilotText: (s) => s,
    navigator: { clipboard },
    toast: (...args) => toasts.push(args),
    setTimeout: (fn) => timers.push(fn),
  });
  render("ai", "**Total**: $55");
  button.dispatchEvent(new Event("click"));
  return { button, toasts, timers };
}

test("Copy confirms a successful async write and resets its label", async () => {
  const values = [];
  const { button, toasts, timers } = clickCopy({
    async writeText(value) { values.push(value); },
  });
  await new Promise(setImmediate);
  assert.deepEqual(values, ["Total: $55"]);
  assert.equal(button.textContent, "Copied");
  assert.deepEqual(toasts, []);
  timers[0]();
  assert.equal(button.textContent, "Copy");
});

test("Copy does not confirm success when clipboard access is unavailable", async () => {
  const { button, toasts, timers } = clickCopy(undefined);
  await new Promise(setImmediate);
  assert.equal(button.textContent, "Copy");
  assert.deepEqual(toasts, [["Copy failed.", "bad"]]);
  assert.deepEqual(timers, []);
});
