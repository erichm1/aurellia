const assert = require("node:assert/strict");
const { test } = require("node:test");
const { isGame, isWebsite, readServer } = require("../src/address");

test("servers", () => {
  const known = {
    "play.example.com": "https://play.example.com", " https://play.example.com/login?x=1 ": "https://play.example.com", "play.example.com:8443": "https://play.example.com:8443",
    "http://localhost:5173": "http://localhost:5173", "localhost:5173": "http://localhost:5173", "127.0.0.1:5173": "http://127.0.0.1:5173",
  };
  for (const [typed, expected] of Object.entries(known)) assert.equal(readServer(typed), expected, typed);
  for (const typed of ["", null, undefined, "http://play.example.com", "file:///c:/x", "javascript:alert(1)", "https://a:b@example.com", "ftp://example.com", "https://", "a b"]) assert.equal(readServer(typed), null, String(typed));
});

test("what belongs to the game", () => {
  const server = "https://play.example.com";
  assert.ok(isGame("https://play.example.com/admin.html#/x", server));
  assert.ok(isGame("blob:https://play.example.com/0b9c", server));
  assert.ok(!isGame("blob:https://evil.net/0b9c", server));
  for (const url of ["https://play.example.com.evil.net/", "http://play.example.com/", "https://play.example.com:444/", "file:///c:/x", "nonsense"]) assert.ok(!isGame(url, server), url);
  assert.ok(isWebsite("https://github.com/x"));
  for (const url of ["file:///c:/windows/system32/calc.exe", "ms-settings:", "nonsense"]) assert.ok(!isWebsite(url), url);
});
