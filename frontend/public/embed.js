// Load from the same host as /widget/. The parent page gets no session data.
(() => {
  const script = document.currentScript;
  if (!script?.src || document.getElementById("citehandoff-support")) return;
  const widget = new URL("/widget/", script.src);
  if (script.hasAttribute("data-workspace")) widget.searchParams.set("workspace", script.dataset.workspace);
  function mount() {
    const container = document.createElement("div");
    container.id = "citehandoff-support";
    const root = container.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = `
      :host { all: initial; position: fixed; z-index: 2147483000; right: 18px; bottom: 18px; }
      button { cursor:pointer; background:#324de4; color:white; border:0; border-radius:28px;
        padding:15px 21px; box-shadow:0 5px 20px #12227433; font:600 15px system-ui; float:right; }
      button:focus-visible { outline:3px solid #94acff; outline-offset:3px; }
      iframe { display:block; width:min(395px, calc(100vw - 36px)); height:min(620px, calc(100dvh - 120px));
        background:white; border:1px solid #dce2ec; border-radius:20px; margin-bottom:12px;
        box-shadow:0 12px 50px #13215630; }
      iframe[hidden] { display:none; }
    `;
    const button = document.createElement("button");
    const frame = document.createElement("iframe");
    frame.title = "Support chat";
    frame.id = "chat";
    frame.hidden = true;
    frame.referrerPolicy = "no-referrer";
    button.type = "button";
    button.textContent = "Chat with us";
    button.setAttribute("aria-controls", "chat");
    button.setAttribute("aria-expanded", "false");
    button.addEventListener("click", () => {
      if (!frame.src) frame.src = widget.href;
      frame.hidden = !frame.hidden;
      button.setAttribute("aria-expanded", String(!frame.hidden));
      button.textContent = frame.hidden ? "Chat with us" : "Close chat";
      if (!frame.hidden) frame.focus();
    });
    root.append(style, frame, button);
    document.body.append(container);
  }
  if (document.body) mount();
  else document.addEventListener("DOMContentLoaded", mount, { once: true });
})();
