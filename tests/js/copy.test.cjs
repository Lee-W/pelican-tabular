const { test } = require("node:test");
const assert = require("node:assert/strict");
const { copyFromButton, onCopyClick, hideCopyWithoutClipboard } = require("../../src/pelican/plugins/tabular/static/js/tabular-core.js");

function setup({ words = { copied: "Copied", copy_failed: "Copy failed" }, value = "https://x.test/feed", status = { textContent: "" } } = {}) {
  const wrapper = { querySelector: (selector) => (selector === "[data-tabular-copy-status]" ? status : null) };
  const root = { dataset: { i18n: JSON.stringify({ locale: "en", words }) } };
  const button = {
    dataset: { tabularCopy: value },
    textContent: "Copy RSS",
    hidden: false,
    closest: (selector) => (selector === "[data-i18n]" ? root : selector === ".tabular-cards-wrapper" ? wrapper : null),
  };
  return { button, status };
}
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test("copies the data attribute and gives visible and announced feedback", async () => {
  const { button, status } = setup();
  const written = [];
  const state = await copyFromButton(button, { clipboard: { writeText: async (text) => written.push(text) }, resetMs: 10 });
  assert.equal(state, "done");
  assert.deepEqual(written, ["https://x.test/feed"]);
  assert.equal(button.textContent, "Copy RSS", "the button keeps its accessible name");
  assert.equal(button.dataset.copyState, "done");
  assert.equal(status.textContent, "Copied");
  await sleep(40);
  assert.equal(button.dataset.copyState, undefined);
  assert.equal(status.textContent, "");
});

test("uses the component's localized words", async () => {
  const { button, status } = setup({ words: { copied: "コピーしました", copy_failed: "コピーできませんでした" } });
  await copyFromButton(button, { clipboard: { writeText: async () => {} }, resetMs: 5 });
  assert.equal(status.textContent, "コピーしました");
  await sleep(30);
});

test("a rejecting or missing clipboard reports failure without throwing", async () => {
  for (const clipboard of [{ writeText: async () => { throw new Error("denied"); } }, {}, null, undefined]) {
    const { button, status } = setup();
    const state = await copyFromButton(button, { clipboard, resetMs: 5 });
    assert.equal(state, "failed");
    assert.equal(button.textContent, "Copy RSS");
    assert.equal(button.dataset.copyState, "failed");
    assert.equal(status.textContent, "Copy failed");
    await sleep(30);
    assert.equal(button.dataset.copyState, undefined);
  }
});

test("an explicit missing clipboard is a failure, not the host default", async () => {
  const { button } = setup();
  const original = globalThis.navigator;
  const written = [];
  Object.defineProperty(globalThis, "navigator", { value: { clipboard: { writeText: async (t) => written.push(t) } }, configurable: true });
  try {
    assert.equal(await copyFromButton(button, { resetMs: 5 }), "done");
    assert.equal(written.length, 1);
    assert.equal(await copyFromButton(button, { clipboard: undefined, resetMs: 5 }), "failed");
    assert.equal(written.length, 1);
  } finally {
    Object.defineProperty(globalThis, "navigator", { value: original, configurable: true });
  }
  await sleep(30);
});

test("a later message is not cleared by an earlier button's timer", async () => {
  const status = { textContent: "" };
  const first = setup({ status }).button;
  const second = setup({ status, words: { copied: "Second", copy_failed: "x" } }).button;
  const clipboard = { writeText: async () => {} };
  await copyFromButton(first, { clipboard, resetMs: 30 });
  await sleep(20);
  await copyFromButton(second, { clipboard, resetMs: 30 });
  await sleep(20); // the first timer would have fired by now
  assert.equal(status.textContent, "Second");
  await sleep(40);
  assert.equal(status.textContent, "");
});

test("clicks on a child element of the button are delegated to it", async () => {
  const { button, status } = setup();
  const child = { closest: (selector) => (selector === "[data-tabular-copy]" ? button : null) };
  const state = await onCopyClick({ target: child }, { clipboard: { writeText: async () => {} }, resetMs: 5 });
  assert.equal(state, "done");
  assert.equal(status.textContent, "Copied");
  const outside = { closest: () => null };
  assert.equal(onCopyClick({ target: outside }, { clipboard: {} }), undefined);
  await sleep(30);
});

test("copy buttons are hidden when there is no clipboard API", () => {
  const make = () => {
    const actions = { hidden: false, querySelectorAll: () => buttons };
    const buttons = [1, 2].map(() => ({ hidden: false, closest: () => actions }));
    const root = { querySelectorAll: () => buttons };
    return { actions, buttons, root };
  };
  let { actions, buttons, root } = make();
  hideCopyWithoutClipboard(root, { clipboard: undefined });
  assert.ok(buttons.every((b) => b.hidden));
  assert.equal(actions.hidden, true);
  ({ actions, buttons, root } = make());
  hideCopyWithoutClipboard(root, { clipboard: { writeText: async () => {} } });
  assert.ok(buttons.every((b) => !b.hidden));
  assert.equal(actions.hidden, false);
});
