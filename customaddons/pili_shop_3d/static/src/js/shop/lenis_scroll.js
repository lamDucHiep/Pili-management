/**
 * PILI Shop — Lenis smooth scroll
 * Disabled when Odoo website editor is active.
 */
(function () {
  "use strict";
  document.addEventListener("DOMContentLoaded", function () {
    // 5. Global Smooth Inertial Scroll (Lenis) with Editor Protection
    if (typeof Lenis !== "undefined") {
      // Only enable smooth scrolling if Odoo's website editor is not active
      var isEditorActive = document.documentElement.classList.contains("editor_enable") ||
        document.body.classList.contains("editor_enable") ||
        window.location.search.includes("enable_editor");

      if (!isEditorActive) {
        var lenis = new Lenis({
          duration: 1.2,
          easing: function (t) { return Math.min(1, 1.001 - Math.pow(2, -10 * t)); },
          direction: 'vertical',
          gestureDirection: 'vertical',
          smooth: true,
          mouseMultiplier: 1,
          smoothTouch: false,
          touchMultiplier: 2,
          infinite: false,
        });

        function raf(time) {
          lenis.raf(time);
          requestAnimationFrame(raf);
        }

        requestAnimationFrame(raf);
      }
    }
  });
})();
