// Only for the page that says the server does not answer. The game itself gets nothing from this program.
const { contextBridge, ipcRenderer } = require("electron");

if (location.protocol === "file:") contextBridge.exposeInMainWorld("aurellia", { connect: (server) => ipcRenderer.invoke("connect", server) });
