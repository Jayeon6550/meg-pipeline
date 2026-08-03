// Public build only. Adds an "NYU internal docs (login)" link to the sidebar
// that opens the SAME page on the internal, Cloudflare Access protected site.
// Host mapping works for production and for branch preview deployments:
//   neurowaves-docs.pages.dev                    -> neurowaves-docs-internal.pages.dev
//   add-privatisation.neurowaves-docs.pages.dev  -> add-privatisation.neurowaves-docs-internal.pages.dev
// If custom domains are added later, update the mapping below in BOTH
// variant-public.js and variant-internal.js.
(function () {
  "use strict";

  function internalUrl() {
    var host = window.location.host;
    var target;
    if (host.indexOf("neurowaves-docs-internal") !== -1) {
      target = host; // already on the internal host; should not happen here
    } else if (host.indexOf("neurowaves-docs") !== -1) {
      target = host.replace("neurowaves-docs", "neurowaves-docs-internal");
    } else {
      target = "neurowaves-docs-internal.pages.dev"; // local build fallback
    }
    return "https://" + target + window.location.pathname + window.location.hash;
  }

  function add() {
    var link = document.createElement("a");
    link.href = internalUrl();
    link.textContent = "NYU internal docs (login)";
    link.title =
      "Open this page in the internal documentation. Requires an @nyu.edu Google login (about once per month).";
    var search = document.querySelector(".wy-side-nav-search");
    if (search) {
      link.style.cssText =
        "display:block;margin:8px auto 0;padding:6px 10px;" +
        "background:rgba(255,255,255,0.18);color:#fff;border-radius:4px;" +
        "font-size:12px;text-align:center;max-width:90%;";
      search.appendChild(link);
    } else {
      link.style.cssText =
        "position:fixed;bottom:16px;right:16px;z-index:1000;" +
        "padding:8px 12px;background:#561A70;color:#fff;border-radius:4px;" +
        "font-size:12px;";
      document.body.appendChild(link);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", add);
  } else {
    add();
  }
})();
