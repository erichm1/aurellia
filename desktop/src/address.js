// Which servers the client may connect to, and which pages belong to the game.

const LOCAL = new Set(["localhost", "127.0.0.1", "[::1]"]);

/** "play.example.com" as "https://play.example.com", or null if it is no address. Only this computer may do without https. */
function readServer(text) {
  const typed = String(text ?? "").trim();
  if (!typed) return null;
  const bare = !/^[a-z][a-z0-9+.-]*:\/\//i.test(typed);
  let url;
  try {
    url = new URL(bare ? `https://${typed}` : typed);
    if (bare && LOCAL.has(url.hostname)) url = new URL(`http://${typed}`);
  } catch {
    return null;
  }
  if (url.username || url.password) return null;
  return url.protocol === "https:" || (url.protocol === "http:" && LOCAL.has(url.hostname)) ? url.origin : null;
}

const originOf = (address) => {
  try {
    return new URL(address).origin;
  } catch {
    return null;
  }
};
const isGame = (address, server) => originOf(address) === server;
/** Links that lead out of the game open in the browser, but nothing other than websites. */
const isWebsite = (address) => {
  try {
    return ["https:", "http:"].includes(new URL(address).protocol);
  } catch {
    return false;
  }
};

module.exports = { readServer, isGame, isWebsite };
