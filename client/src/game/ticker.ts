/// <reference lib="webworker" />
// Browsers slow down the timers of tabs in the background, but not those of workers.
setInterval(() => postMessage(0), 50);
