// Which version comes next, by the rules of semver.org and what the commits since the last release begin with:
//
//     feat!: ...  or a line "BREAKING CHANGE: ..."    1.4.2 -> 2.0.0
//     feat: ...                                       1.4.2 -> 1.5.0
//     fix: ... or perf: ...                           1.4.2 -> 1.4.3
//     anything else, such as docs: or ci:             no release
//
// release.yml calls it. "node tools/version.js" says what would happen here, "node tools/version.js notes" what is new.

const { execFileSync } = require("node:child_process");

const SEMVER = /^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(-(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*)(?:\.(?:0|[1-9]\d*|\d*[A-Za-z-][0-9A-Za-z-]*))*)?$/;
const HEAD = /^(\w+)(?:\([^)]*\))?(!)?: +(.+)/;

const isVersion = (text) => SEMVER.test(text);

/** The newest of these tags that is a finished version, without its v. Test versions such as v1.2.0-beta.1 do not count. */
function newest(tags) {
  const versions = tags.filter((tag) => tag.startsWith("v") && SEMVER.test(tag.slice(1)) && !tag.includes("-")).map((tag) => tag.slice(1).split(".").map(Number));
  return versions.sort((a, b) => b[0] - a[0] || b[1] - a[1] || b[2] - a[2])[0]?.join(".") ?? null;
}

/** What a commit means for the version: 3 for a new first number, 2 for the second, 1 for the third, 0 for none. */
function weight(message) {
  const [, type, breaking] = HEAD.exec(message) ?? [];
  if (breaking || /^BREAKING[ -]CHANGE: /m.test(message)) return 3;
  return { feat: 2, fix: 1, perf: 1 }[type] ?? 0;
}

/** The version after `last`, or null if nothing in these commits is for players. */
function next(last, messages) {
  const [major, minor, patch] = last.split(".").map(Number);
  return [null, `${major}.${minor}.${patch + 1}`, `${major}.${minor + 1}.0`, `${major + 1}.0.0`][Math.max(0, ...messages.map(weight))];
}

/** A list of what is new, for the page of the release. */
function notes(messages) {
  const parts = [["Changes that need attention", 3], ["New", 2], ["Better", 1]].map(([title, heavy]) => {
    const lines = messages.filter((message) => weight(message) === heavy).map((message) => `- ${HEAD.exec(message)?.[3] ?? message.split("\n")[0]}`);
    return lines.length ? `### ${title}\n\n${lines.join("\n")}\n` : "";
  });
  return parts.filter(Boolean).join("\n");
}

const git = (...args) => execFileSync("git", args, { encoding: "utf8" });
const messagesSince = (last) => git("log", "--format=%B%x00", last ? `v${last}..HEAD` : "HEAD").split("\0").map((text) => text.trim()).filter(Boolean);

function main() {
  const { GITHUB_REF_TYPE: type, GITHUB_REF_NAME: name = "", GITHUB_REF: ref, GITHUB_EVENT_NAME: event } = process.env;
  const tag = type === "tag" ? name : null;
  const last = newest(git("tag", "--merged", "HEAD").split(/\s+/).filter((other) => other !== tag));
  const messages = messagesSince(last);
  if (process.argv[2] === "notes") return console.log(notes(messages));
  let version = tag?.replace(/^v/, "");
  if (tag && !isVersion(version)) {
    console.log(`::error::"${version}" is no version. Name the tag like v1.2.0 or v1.2.0-beta.1.`);
    process.exit(1);
  }
  const coming = last ? next(last, messages) : require("../package.json").version; // the first one is the one in package.json
  version ??= coming ?? last;
  const release = !!tag || (!!coming && (!event || (event === "push" && ref === "refs/heads/main")));
  console.log(`version=${version}\nrelease=${release}`);
}

module.exports = { isVersion, newest, next, notes };
if (require.main === module) main();
