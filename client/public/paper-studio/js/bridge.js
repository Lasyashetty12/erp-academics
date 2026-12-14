// Connects Paper Studio to Demo (same origin, so the Demo login token is available here).
// Re-routes its original API paths to /api/paper-studio and attaches the signed-in user's token.
(function () {
  try { if (window.self !== window.top) document.documentElement.classList.add("embedded"); } catch (e) { document.documentElement.classList.add("embedded"); }
  var MAP = [
    [/^\/api\/db\//, "/api/paper-studio/db/"],
    [/^\/api\/wizard\//, "/api/paper-studio/wizard/"],
    [/^\/api\/tests\/bank/, "/api/paper-studio/tests-bank"],
  ];
  // Where Demo's API lives (the page that embeds us passes it: it can be a separate backend, not this origin).
  try { document.documentElement.dataset.mode = new URLSearchParams(location.search).get("mode") || ""; } catch (e) { /* none */ }
  var BASE = "";
  try { BASE = (new URLSearchParams(location.search).get("api") || "").replace(/\/$/, ""); } catch (e) { /* none */ }
  var orig = window.fetch.bind(window);
  window.fetch = function (input, init) {
    if (typeof input === "string" && input.indexOf("/api/") === 0) {
      for (var i = 0; i < MAP.length; i++) input = input.replace(MAP[i][0], MAP[i][1]);
      if (BASE && BASE !== "/api") input = BASE + input.slice(4);
      var csrf = ""; try { csrf = sessionStorage.getItem("demo_erp_csrf") || ""; } catch (e) { /* blocked */ }
      init = init || {};
      init.credentials = "include";
      init.headers = Object.assign({}, init.headers || {}, csrf ? { "X-CSRFToken": csrf } : {});
    }
    return orig(input, init);
  };
  // Inside Demo: tell the page how tall we are (no scrollbar of our own) and where the visible part is (for windows).
  if (document.documentElement.classList.contains("embedded")) {
    var last = 0, root = document.documentElement;
    var report = function () {
      var h = Math.ceil(document.body.getBoundingClientRect().height);
      if (h !== last) { last = h; try { window.parent.postMessage({ type: "ps-height", h: h }, location.origin); } catch (e) { /* none */ } }
    };
    var place = function () {
      try {
        var r = window.frameElement.getBoundingClientRect();
        root.style.setProperty("--vt", Math.max(0, -r.top) + "px");
        root.style.setProperty("--vh", window.parent.innerHeight + "px");
      } catch (e) { /* none */ }
    };
    window.addEventListener("DOMContentLoaded", function () {
      new ResizeObserver(report).observe(document.body);
      report(); place();
      try { window.parent.addEventListener("scroll", place, true); window.parent.addEventListener("resize", place); } catch (e) { /* none */ }
      new MutationObserver(place).observe(document.body, { childList: true });
    });
  }
})();
