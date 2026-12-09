// Tells the app (anonymously) which jargon words students open, for the teacher dashboard.
(function () {
  "use strict";
  if (!navigator.sendBeacon) return;
  document.querySelectorAll(".term-card[popover]").forEach(function (card) {
    card.addEventListener("toggle", function (event) {
      if (event.newState === "open") {
        navigator.sendBeacon("/api/jargon-open", card.id.replace(/^jb-/, ""));
      }
    });
  });
})();
