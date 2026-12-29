const assert = require("node:assert");
const { test } = require("node:test");
const { isVersion, newest, next, notes } = require("../tools/version");

test("the next version follows from what the commits begin with", () => {
  assert.equal(next("1.4.2", ["docs: words", "ci: faster", "Merge branch x", "feature: no such type"]), null);
  assert.equal(next("1.4.2", []), null);
  assert.equal(next("1.4.2", ["docs: words", "fix(bot): no longer stuck"]), "1.4.3");
  assert.equal(next("1.4.2", ["perf: quicker maps"]), "1.4.3");
  assert.equal(next("1.4.9", ["fix: a", "feat: b", "fix: c"]), "1.5.0");
  assert.equal(next("1.4.2", ["feat: b", "feat(world)!: new maps"]), "2.0.0");
  assert.equal(next("1.4.2", ["fix: c\n\nMore words.\n\nBREAKING CHANGE: old accounts end"]), "2.0.0");
});

test("the last version is the highest one that is finished", () => {
  assert.equal(newest(["v1.9.0", "v1.10.0", "v1.2.30", "v2.0.0-beta.1", "vfoo", "3.0.0", "v1.10", ""]), "1.10.0");
  assert.equal(newest([]), null);
});

test("only real versions are accepted", () => {
  for (const good of ["1.0.0", "0.10.3", "1.2.0-beta.1"]) assert.ok(isVersion(good), good);
  for (const bad of ["1.0", "01.0.0", "1.0.0-", "1.0.0-01", "v1.0.0", "1.0.0; rm"]) assert.ok(!isVersion(bad), bad);
});

test("the notes tell what is new, the most important first", () => {
  assert.equal(notes(["fix: a door", "ci: x", "feat(ui): a tour\n\nLong text.", "feat!: new maps"]), "### Changes that need attention\n\n- new maps\n\n### New\n\n- a tour\n\n### Better\n\n- a door\n");
});
