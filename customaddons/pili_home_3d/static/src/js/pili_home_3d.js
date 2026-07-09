import { ScrollTrigger } from "./core/vendor.js";
import { setPageClass } from "./core/dom.js";
import { initLenis } from "./core/smooth-scroll.js";
import { setupMotion } from "./core/motion.js";
import {
  bindForm,
  bindObjectParallaxSlider,
  bindSectionRail,
  makeHeroPhotosDraggable,
} from "./core/bindings.js";

initLenis();
setupMotion();
bindForm();
makeHeroPhotosDraggable();
bindObjectParallaxSlider();
bindSectionRail();

window.addEventListener("load", () => {
  setPageClass("is-ready", true);
  ScrollTrigger.refresh();
});

setTimeout(() => {
  setPageClass("is-ready", true);
  ScrollTrigger.refresh();
}, 900);
