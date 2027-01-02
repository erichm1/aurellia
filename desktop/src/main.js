// The desktop client: a window of its own for the game that the server sends. The game always comes from the
// server, so players have the newest version without installing anything again.

const { app, BrowserWindow, dialog, ipcMain, Menu, net, screen, session, shell } = require("electron");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");
const { isGame, isWebsite, readServer } = require("./address");

const OFFLINE = path.join(__dirname, "offline.html");
const OFFLINE_URL = pathToFileURL(OFFLINE).href;
const RETRY_MS = 5000;
const FIRST = { width: 1366, height: 820 };

let window = null;
let server;
let retry;

// ---------------------------------------------------------------- settings

const place = () => path.join(app.getPath("userData"), "settings.json");

function settings() {
  try {
    return JSON.parse(fs.readFileSync(place(), "utf8")) ?? {};
  } catch {
    return {};
  }
}

function remember(change) {
  try {
    fs.writeFileSync(place(), JSON.stringify({ ...settings(), ...change }));
  } catch {
    // Then it is forgotten next time.
  }
}

/** Where the window was, unless that screen is gone. */
function lastBounds() {
  const { bounds } = settings();
  if (!bounds || ![bounds.x, bounds.y, bounds.width, bounds.height].every(Number.isInteger)) return FIRST;
  const area = screen.getDisplayMatching(bounds).workArea;
  const seen = bounds.x < area.x + area.width - 100 && bounds.x + bounds.width > area.x + 100 && bounds.y >= area.y - 10 && bounds.y < area.y + area.height - 50;
  return seen ? bounds : FIRST;
}

// -------------------------------------------------------------- connecting

function connect() {
  clearInterval(retry);
  window?.loadURL(server).catch(() => undefined); // did-fail-load deals with it
}

/** Says that the server does not answer, and goes on trying. */
function offline() {
  clearInterval(retry);
  window?.loadFile(OFFLINE, { query: { server } }).catch(() => undefined);
  retry = setInterval(async () => {
    const wanted = server;
    const answer = await net.fetch(wanted, { signal: AbortSignal.timeout(RETRY_MS - 500) }).catch(() => null);
    if (answer?.ok && wanted === server && window?.webContents.getURL().startsWith(OFFLINE_URL)) connect();
  }, RETRY_MS);
}

// Only the page of this program that says the server does not answer may choose another one.
const isOffline = (event) => event.senderFrame?.url.startsWith(OFFLINE_URL);
ipcMain.handle("connect", (event, text) => {
  if (!isOffline(event)) return false;
  const wanted = readServer(text);
  if (!wanted) return false;
  server = wanted;
  remember({ server });
  connect();
  return true;
});

// ------------------------------------------------------------------ window

/** The same rules for every window: only the game is shown, everything else goes to the browser. */
function guard(contents) {
  contents.on("will-navigate", (event) => {
    if (isGame(event.url, server)) return;
    event.preventDefault();
    if (isWebsite(event.url)) shell.openExternal(event.url);
  });
  contents.on("will-redirect", (event) => {
    if (event.isMainFrame && !isGame(event.url, server)) event.preventDefault();
  });
  contents.on("will-attach-webview", (event) => event.preventDefault());
  contents.setWindowOpenHandler(({ url }) => {
    if (isGame(url, server)) return { action: "allow", overrideBrowserWindowOptions: { ...looks(), width: 1280, height: 860 } };
    if (isWebsite(url)) shell.openExternal(url);
    return { action: "deny" };
  });
  contents.on("before-input-event", (event, { type, key }) => {
    if (type !== "keyDown" || key !== "F11") return;
    event.preventDefault();
    const own = BrowserWindow.fromWebContents(contents);
    own?.setFullScreen(!own.isFullScreen());
  });
  // Browsers ask before unsaved work is lost. Here nothing would happen at all, and the window would not close.
  contents.on("will-prevent-unload", (event) => {
    const leave = dialog.showMessageBoxSync(BrowserWindow.fromWebContents(contents), {
      type: "question", buttons: ["Leave", "Stay"], defaultId: 1, cancelId: 1, title: "Aurellia", message: "Leave without saving your changes?",
    }); // prettier-ignore
    if (leave === 0) event.preventDefault();
  });
}

const looks = () => ({
  backgroundColor: "#0d1411",
  autoHideMenuBar: true,
  icon: path.join(__dirname, "../build/icon.png"),
  webPreferences: { preload: path.join(__dirname, "preload.js"), contextIsolation: true, sandbox: true, nodeIntegration: false, backgroundThrottling: false },
});

function open() {
  window = new BrowserWindow({ ...looks(), ...lastBounds(), minWidth: 960, minHeight: 600, title: "Aurellia", show: false });
  const { maximized = true, full } = settings(); // the first time it fills the screen
  if (maximized) window.maximize();
  if (full) window.setFullScreen(true);
  window.once("ready-to-show", () => window.show());
  window.on("close", () => remember({ bounds: window.getNormalBounds(), maximized: window.isMaximized(), full: window.isFullScreen() }));
  window.on("closed", () => {
    clearInterval(retry);
    window = null;
    app.quit(); // the staff panel does not stay open without the game
  });
  const { webContents } = window;
  webContents.on("did-fail-load", (_, code, __, url, isMainFrame) => {
    if (isMainFrame && code !== -3 && !url.startsWith(OFFLINE_URL)) offline(); // -3 is a page that was left before it had loaded
  });
  webContents.on("did-navigate", (_, url, code) => {
    if (isGame(url, server) && code >= 500) offline(); // the web server is there, but the game is not
  });
  webContents.on("render-process-gone", (_, { reason }) => reason !== "clean-exit" && connect());
  connect();
}

app.on("web-contents-created", (_, contents) => guard(contents));

app.commandLine.appendSwitch("force_high_performance_gpu"); // for computers with two graphics chips

if (!app.requestSingleInstanceLock()) app.quit();
else {
  app.on("second-instance", () => {
    if (window?.isMinimized()) window.restore();
    window?.focus();
  });
  app.whenReady().then(() => {
    server = readServer(app.commandLine.getSwitchValue("server")) ?? readServer(settings().server) ?? readServer(require("../package.json").gameServer);
    app.setAppUserModelId("game.aurellia.client");
    // The shortcuts of a menu would get in the way of hotkeys. On a Mac, though, nothing can be copied, pasted or quit without one.
    Menu.setApplicationMenu(process.platform === "darwin" ? Menu.buildFromTemplate([{ role: "appMenu" }, { role: "editMenu" }]) : null);
    // The game needs no camera, no place and no notifications. In full screen it wants the Escape key for its windows, and its cam records them.
    const allowed = ["fullscreen", "keyboardLock", "display-capture"];
    session.defaultSession.setPermissionRequestHandler((_, permission, answer) => answer(allowed.includes(permission)));
    session.defaultSession.setPermissionCheckHandler((_, permission) => allowed.includes(permission));
    // The cam gets the window that asks and nothing else, never the screen or another program.
    session.defaultSession.setDisplayMediaRequestHandler(({ frame }, answer) => answer(frame && !frame.parent && isGame(frame.url, server) ? { video: frame } : null));
    // What the game exports, such as hotkeys. The system asks where to put it.
    session.defaultSession.on("will-download", (event, item) => !isGame(item.getURL(), server) && event.preventDefault());
    open();
  });
  app.on("window-all-closed", () => app.quit());
}
