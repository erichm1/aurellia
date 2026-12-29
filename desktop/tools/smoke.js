// Starts a program that has been built, and passes if it opens the game of a small server made for this. It shows that the
// program starts at all on this system, that its signature holds, and that it goes where it is told:
//
//     node tools/smoke.js dist/win-unpacked/Aurellia.exe [more arguments for the program]

const { spawn, spawnSync } = require("node:child_process");
const fs = require("node:fs");
const http = require("node:http");
const os = require("node:os");
const path = require("node:path");

const LIMIT_MS = 90_000;
const [program, ...more] = process.argv.slice(2);
if (!program) {
  console.error("Say which program to start.");
  process.exit(2);
}

const own = fs.mkdtempSync(path.join(os.tmpdir(), "aurellia-smoke-"));
let said = "";
let child;

function finish(problem) {
  clearTimeout(limit);
  child.removeAllListeners("exit");
  if (process.platform === "win32") spawnSync("taskkill", ["/pid", String(child.pid), "/t", "/f"]);
  else {
    try {
      process.kill(-child.pid, "SIGKILL"); // everything it has started
    } catch {
      // It has already ended.
    }
  }
  console.log(problem ? `${program}: ${problem}\n${said}` : `${program} starts and opens the game.`);
  try {
    fs.rmSync(own, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
  } catch {
    // Only a temporary folder.
  }
  process.exit(problem ? 1 : 0);
}

const server = http.createServer((request, response) => {
  response.setHeader("Content-Type", "text/html");
  response.end("<!doctype html><title>Aurellia</title><script>fetch('/works')</script>");
  if (request.url === "/works") finish(); // the page has not only been fetched but also runs
});
const limit = setTimeout(() => finish(`did not open the game within ${LIMIT_MS / 1000} seconds`), LIMIT_MS);

server.listen(0, "127.0.0.1", () => {
  const args = [`--server=http://127.0.0.1:${server.address().port}`, `--user-data-dir=${own}`, ...more];
  child = spawn(program, args, { detached: process.platform !== "win32", stdio: ["ignore", "pipe", "pipe"] });
  for (const stream of [child.stdout, child.stderr]) stream.on("data", (text) => (said += text));
  child.on("error", (error) => finish(error.message));
  child.on("exit", (code, signal) => finish(`ended by itself (${signal ?? code})`));
});
