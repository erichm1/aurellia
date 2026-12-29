// A question with a line to type into. The browser's own does not exist in the Windows client.

/** What was typed, or null if they thought better of it. */
export function ask(question: string, yes = "OK"): Promise<string | null> {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.className = "ask";
    const form = document.createElement("form");
    form.method = "dialog";
    const label = document.createElement("label");
    const input = document.createElement("input");
    label.append(question, input);
    const buttons = document.createElement("div");
    buttons.className = "buttons";
    const cancel = document.createElement("button");
    cancel.type = "button";
    cancel.textContent = "Cancel";
    cancel.onclick = () => dialog.close();
    const send = document.createElement("button");
    send.className = "primary";
    send.value = "yes";
    send.textContent = yes;
    buttons.append(cancel, send);
    form.append(label, buttons);
    dialog.append(form);
    dialog.onclose = () => {
      dialog.remove();
      resolve(dialog.returnValue === "yes" ? input.value : null);
    };
    document.body.append(dialog);
    dialog.showModal();
    input.focus();
  });
}
