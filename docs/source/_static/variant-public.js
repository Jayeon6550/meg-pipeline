// Public build only. Adds an "NYU internal docs (login)" link to the sidebar
// that opens the SAME page on the internal, Cloudflare Access protected site.
// Works for the custom domains and for pages.dev preview/production URLs:
//   neurowaves.science                            -> internal.neurowaves.science
//   neurowaves-docs.pages.dev                     -> neurowaves-docs-internal.pages.dev
//   add-privatisation.neurowaves-docs.pages.dev   -> add-privatisation.neurowaves-docs-internal.pages.dev
// If the custom domains change, update the mapping in BOTH variant-public.js
// and variant-internal.js.
(function () {
  "use strict";

  function internalUrl() {
    var host = window.location.host;
    var target;
    if (host === "neurowaves.science" || host === "www.neurowaves.science") {
      target = "internal.neurowaves.science";
    } else if (host.indexOf("neurowaves-docs-internal") !== -1) {
      target = host; // already internal; should not happen on the public site
    } else if (host.indexOf("neurowaves-docs") !== -1) {
      target = host.replace("neurowaves-docs", "neurowaves-docs-internal");
    } else {
      target = "internal.neurowaves.science"; // local build fallback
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
