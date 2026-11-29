/* Installable app support: registers the service worker and drives the
   "Install the app" card ([data-pwa-card]). Chrome's install prompt fires once
   per page load, so it is captured here as early as possible. */
(function () {
  var KEY = ((document.currentScript && document.currentScript.dataset.key) || "app") + "-install-dismissed";
  var deferred = null;

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }

  function standalone() {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  }
  function isIos() { return /iphone|ipad|ipod/i.test(navigator.userAgent); }
  function dismissed() { try { return localStorage.getItem(KEY) === "1"; } catch (e) { return false; } }

  function render() {
    var cards = document.querySelectorAll("[data-pwa-card]");
    for (var i = 0; i < cards.length; i++) {
      var card = cards[i];
      var ios = isIos();
      var show = !standalone() && !dismissed() && (ios || !!deferred);
      card.hidden = !show;
      card.querySelector("[data-pwa-ios]").hidden = !ios;
      card.querySelector("[data-pwa-android]").hidden = ios;
      card.querySelector("[data-pwa-install]").hidden = !deferred;
    }
  }

  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferred = e;
    render();
  });
  window.addEventListener("appinstalled", function () { deferred = null; render(); });

  document.addEventListener("click", function (e) {
    var t = e.target.closest && e.target.closest("[data-pwa-install],[data-pwa-dismiss]");
    if (!t) return;
    if (t.hasAttribute("data-pwa-dismiss")) {
      try { localStorage.setItem(KEY, "1"); } catch (err) { /* not remembered */ }
      render();
    } else if (deferred) {
      deferred.prompt();
      deferred.userChoice.then(function () { deferred = null; render(); });
    }
  });

  document.addEventListener("DOMContentLoaded", render);
})();
