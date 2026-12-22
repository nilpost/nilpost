// Loaded only in the Claude artifact copy. Artifacts run in a sandbox that blocks downloads,
// confirm() and window.open(), so this gives the unchanged app a working equivalent of each.
(() => {
  const bar = (text, href) => {
    document.getElementById("artifact-note")?.remove();
    const el = document.createElement("div");
    el.id = "artifact-note";
    el.setAttribute("role", "status");
    el.textContent = text + " ";
    if (href && /^https:\/\//.test(href)) {
      const a = document.createElement("a");
      a.href = href; a.target = "_blank"; a.rel = "noopener"; a.textContent = "Open the link";
      a.onclick = () => setTimeout(() => el.remove(), 300);
      el.append(a);
    }
    document.body.append(el);
    setTimeout(() => el.remove(), href ? 30000 : 6000);
  };

  // Downloads: remember each blob, then hand it to the artifact's own save dialog.
  const blobs = new Map(), make = URL.createObjectURL.bind(URL);
  URL.createObjectURL = (b) => { const u = make(b); if (b instanceof Blob) { blobs.set(u, b); setTimeout(() => blobs.delete(u), 60000); } return u; };
  const click = HTMLAnchorElement.prototype.click;
  HTMLAnchorElement.prototype.click = function () {
    const data = this.download && blobs.get(this.href);
    if (!data) return click.call(this);
    const filename = this.download;
    Promise.resolve(window.claude?.use?.("downloads"))
      .then((d) => { if (!d) throw 0; return d.save({ filename, data }); })
      .catch(() => bar("The file was not saved. If saving is not available here, use the web or GitHub version."));
  };

  // confirm(): the first click asks, a second click within 8 seconds goes ahead.
  let asked = "", at = 0;
  window.confirm = (m) => {
    if (asked === m && Date.now() - at < 8000) { asked = ""; return true; }
    asked = m; at = Date.now(); bar(m + " Click again to go ahead."); return false;
  };

  // window.open(): show a link the viewer can click.
  window.open = (url) => { bar("This opens outside the page.", String(url)); return null; };
})();
