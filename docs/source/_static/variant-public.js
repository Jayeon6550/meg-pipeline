// Public build only. Adds a prominent "Log in" button to the sidebar that
// opens the SAME page on the internal, Cloudflare Access protected site.
// Works for the custom domains and for pages.dev preview/production URLs:
//   neurowaves.science                            -> internal.neurowaves.science
//   neurowaves-docs.pages.dev                     -> neurowaves-docs-internal.pages.dev
//   add-privatisation.neurowaves-docs.pages.dev   -> add-privatisation.neurowaves-docs-internal.pages.dev
// If the custom domains change, update the mapping in BOTH variant-public.js
// and variant-internal.js.
(function () {
  "use strict";

  var GOOGLE_G =
    '<svg viewBox="0 0 48 48" width="18" height="18" aria-hidden="true" focusable="false">' +
    '<path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>' +
    '<path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>' +
    '<path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>' +
    '<path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>';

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

  function injectStyle() {
    if (document.getElementById("nw-login-style")) return;
    var s = document.createElement("style");
    s.id = "nw-login-style";
    s.textContent =
      ".nw-login{display:flex!important;align-items:center;justify-content:center;gap:10px;" +
      "margin:14px auto 6px;padding:11px 14px;max-width:94%;box-sizing:border-box;" +
      "background:#ffffff!important;color:#202124!important;font-weight:700;" +
      "font-size:13px;line-height:1.25;text-align:left;text-decoration:none!important;" +
      "border-radius:10px;box-shadow:0 3px 10px rgba(0,0,0,.30);" +
      "border:2px solid #ffd54a;transition:transform .09s ease,box-shadow .09s ease;}" +
      ".nw-login:hover{transform:translateY(-1px);box-shadow:0 6px 16px rgba(0,0,0,.40);" +
      "color:#202124!important;background:#ffffff!important;}" +
      ".nw-login .nw-g{flex:0 0 auto;background:#fff;border-radius:50%;display:flex;" +
      "align-items:center;justify-content:center;width:26px;height:26px;box-shadow:0 0 0 1px rgba(0,0,0,.06);}" +
      ".nw-login .nw-label{flex:1 1 auto;}";
    document.head.appendChild(s);
  }

  function add() {
    injectStyle();
    var link = document.createElement("a");
    link.href = internalUrl();
    link.className = "nw-login";
    link.title =
      "Sign in with your @nyu.edu Google account to view the internal documentation.";
    link.innerHTML =
      '<span class="nw-g">' + GOOGLE_G + "</span>" +
      '<span class="nw-label">Log in here to enable NYU internal docs</span>';
    var search = document.querySelector(".wy-side-nav-search");
    if (search) {
      search.appendChild(link);
    } else {
      link.style.position = "fixed";
      link.style.bottom = "16px";
      link.style.right = "16px";
      link.style.zIndex = "1000";
      link.style.maxWidth = "260px";
      document.body.appendChild(link);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", add);
  } else {
    add();
  }
})();
