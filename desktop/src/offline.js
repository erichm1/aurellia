const form = document.querySelector("form");
form.server.value = new URLSearchParams(location.search).get("server") ?? "";
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const known = await window.aurellia.connect(form.server.value);
  document.querySelector("#problem").textContent = known ? "" : "Write an address such as play.example.com. It has to use https.";
});
