import { gsap, ScrollTrigger, Lenis } from "./vendor.js";
import { prefersReduced } from "./dom.js";

export function initLenis() {
        if (prefersReduced) return;
        const lenis = new Lenis({
          duration: 1.18,
          lerp: 0.08,
          wheelMultiplier: 0.9,
          touchMultiplier: 1.1,
        });

        lenis.on("scroll", ScrollTrigger.update);
        gsap.ticker.add((time) => lenis.raf(time * 1000));
        gsap.ticker.lagSmoothing(0);
      }

