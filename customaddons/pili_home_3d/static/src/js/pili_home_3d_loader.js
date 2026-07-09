// @odoo-module ignore

(function () {
  "use strict";

  const loadHome = () => {
    if (!document.querySelector(".pili-home-page")) {
      return;
    }

    import("/pili_home_3d/static/src/js/pili_home_3d.js").catch((error) => {
      console.error("Unable to load PILI 3D homepage assets", error);
    });
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", loadHome, { once: true });
  } else {
    loadHome();
  }
})();
