// Internal build only. Shows a banner making clear this is the internal
// documentation, with a link back to the public version of the SAME page.
// Host mapping mirrors variant-public.js; update both together if the custom
// domains change.
(function () {
  "use strict";

  function publicUrl() {
    var host = window.location.host;
    var target;
    if (host === "internal.neurowaves.science") {
      target = "neurowaves.science";
    } else if (host.indexOf("neurowaves-docs-internal") !== -1) {
      target = host.replace("neurowaves-docs-internal", "neurowaves-docs");
    } else {
      target = "neurowaves.science"; // local build fallback
    }
    return "https://" + target + window.location.pathname + window.location.hash;
  }

  function add() {
    var content = document.querySelector(".wy-nav-content") || document.body;
    var bar = document.createElement("div");
    bar.style.cssText =
      "background:#561A70;color:#fff;padding:6px 12px;margin:-8px 0 12px;" +
      "border-radius:4px;font-size:13px;text-align:center;";
    bar.appendChild(
      document.createTextNode("Internal documentation (NYU access). ")
    );
    var link = document.createElement("a");
    link.href = publicUrl();
    link.textContent = "Switch to the public version of this page";
    link.style.cssText = "color:#fff;text-decoration:underline;";
    bar.appendChild(link);
    content.insertBefore(bar, content.firstChild);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", add);
  } else {
    add();
  }
})();
