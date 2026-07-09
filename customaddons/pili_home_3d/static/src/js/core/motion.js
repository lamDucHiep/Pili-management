import { gsap, ScrollTrigger } from "./vendor.js";
import { hasPageClass, isMobile, prefersReduced, setPageClass } from "./dom.js";

export function setupMotion() {
        if (prefersReduced) {
          document.querySelectorAll(".reveal").forEach((el) => {
            el.style.opacity = 1;
            el.style.transform = "none";
          });
          setPageClass("door-opened", true);
          return;
        }

        gsap.defaults({ ease: "expo.out", duration: 1.1 });

        gsap.set(".topbar", { autoAlpha: 0, y: -18 });
        gsap.set(".shell", { scale: 0.965, transformOrigin: "50% 16%" });
        gsap.set(".depth-veil", { yPercent: 0, opacity: 0.68 });

        const doorTl = gsap.timeline({
          paused: true,
          defaults: { ease: "none" },
          onUpdate: () => {
            setPageClass("door-opened", doorTl.progress() >= 0.998);
          },
          onComplete: () => {
            setPageClass("door-opened", true);
          },
        });

        doorTl
          .to(".door-panel-left", { xPercent: -108, rotateY: -14 }, 0)
          .to(".door-panel-right", { xPercent: 108, rotateY: 14 }, 0)
          .to(".door-logo", { autoAlpha: 0, scale: 0.88, y: -16 }, 0.08)
          .to(".door-seam", { autoAlpha: 0, scaleY: 0.55 }, 0.12)
          .to(".door-hint", { autoAlpha: 0, y: 18 }, 0.04)
          .to(".shell", { scale: 1 }, 0)
          .to(".topbar", { autoAlpha: 1, y: 0 }, 0.38)
          .to(".door-intro", { autoAlpha: 0 }, 0.86);

        let doorTargetProgress = 0;
        let touchStartY = 0;
        const doorScrub = { progress: 0 };
        const updateDoorProgress = (amount) => {
          doorTargetProgress = gsap.utils.clamp(
            0,
            1,
            doorTargetProgress + amount,
          );
          gsap.to(doorScrub, {
            progress: doorTargetProgress,
            duration: 0.72,
            ease: "power3.out",
            overwrite: true,
            onUpdate: () => doorTl.progress(doorScrub.progress),
          });
        };
        const openDoor = () => {
          if (hasPageClass("door-opened")) return;
          doorTargetProgress = 1;
          gsap.to(doorScrub, {
            progress: 1,
            duration: 0.9,
            ease: "power3.out",
            overwrite: true,
            onUpdate: () => doorTl.progress(doorScrub.progress),
            onComplete: () => doorTl.progress(1),
          });
        };
        const onDoorWheel = (event) => {
          const delta =
            Math.abs(event.deltaX) > Math.abs(event.deltaY)
              ? event.deltaX
              : event.deltaY;
          const canReclose =
            hasPageClass("door-opened") &&
            window.scrollY <= 2 &&
            delta < 0;
          if (hasPageClass("door-opened") && !canReclose)
            return;
          event.preventDefault();
          event.stopPropagation();
          updateDoorProgress(delta / 820);
        };
        const onDoorTouchStart = (event) => {
          touchStartY = event.touches?.[0]?.clientY || 0;
        };
        const onDoorTouchMove = (event) => {
          const currentY = event.touches?.[0]?.clientY || touchStartY;
          const delta = touchStartY - currentY;
          const canReclose =
            hasPageClass("door-opened") &&
            window.scrollY <= 2 &&
            delta < 0;
          if (hasPageClass("door-opened") && !canReclose)
            return;
          event.preventDefault();
          updateDoorProgress(delta / 560);
          touchStartY = currentY;
        };
        window.addEventListener("wheel", onDoorWheel, {
          passive: false,
          capture: true,
        });
        window.addEventListener("touchstart", onDoorTouchStart, {
          passive: true,
          capture: true,
        });
        window.addEventListener("touchmove", onDoorTouchMove, {
          passive: false,
          capture: true,
        });
        document
          .querySelector(".door-intro")
          ?.addEventListener("click", openDoor);
        window.addEventListener("keydown", (event) => {
          if (
            event.key === "Enter" ||
            event.key === " " ||
            event.key === "ArrowDown"
          )
            openDoor();
        });
        setTimeout(openDoor, isMobile ? 700 : 4200);

        gsap
          .timeline({ delay: 0.2 })
          .to(".hero .reveal", { opacity: 1, y: 0, stagger: 0.09 }, "-=.35");

        gsap.to(".progress-fill", {
          width: "100%",
          ease: "none",
          scrollTrigger: {
            trigger: document.body,
            start: "top top",
            end: "bottom bottom",
            scrub: true,
          },
        });

        gsap
          .timeline({
            scrollTrigger: {
              trigger: document.body,
              start: "top top",
              end: "bottom bottom",
              scrub: 1.6,
            },
          })
          .to(
            ".depth-veil",
            {
              yPercent: -7,
              opacity: 0.86,
              ease: "none",
            },
            0,
          )
          .to(
            ".noise",
            {
              opacity: 0.032,
              ease: "none",
            },
            0,
          );

        document
          .querySelectorAll(".section:not(.hero) .reveal, .story .reveal")
          .forEach((el) => {
            gsap.to(el, {
              opacity: 1,
              y: 0,
              scrollTrigger: {
                trigger: el,
                start: "top 82%",
                end: "top 46%",
                scrub: 1,
              },
            });
          });

        document.querySelectorAll(".product-card").forEach((card, i) => {
          gsap.from(card, {
            opacity: 0,
            y: 90,
            z: -180,
            rotateY: i % 2 ? -10 : 10,
            duration: 1.2,
            scrollTrigger: {
              trigger: "#collection",
              start: "top 62%",
              end: "center 36%",
              scrub: 1,
            },
          });
        });

        gsap.to(".float-label", {
          yPercent: (i) => (i % 2 ? -48 : 38),
          xPercent: (i) => (i === 1 ? 18 : -12),
          z: (i) => (i === 1 ? 120 : 80),
          rotateY: (i) => (i === 1 ? -26 : 24),
          ease: "none",
          scrollTrigger: {
            trigger: ".hero",
            start: "top top",
            end: "bottom top",
            scrub: true,
          },
        });

        gsap.utils.toArray(".hero-photo").forEach((photo, index) => {
          gsap.to(photo, {
            y: isMobile ? -10 : index ? -54 : -34,
            ease: "none",
            scrollTrigger: {
              trigger: ".hero",
              start: "top top",
              end: "bottom top",
              scrub: 1.4,
            },
          });
          ScrollTrigger.create({
            trigger: photo,
            start: "top 92%",
            end: "bottom 18%",
            onEnter: () => photo.classList.add("is-focused"),
            onEnterBack: () => photo.classList.add("is-focused"),
            onLeave: () => {
              photo.classList.remove("is-focused");
              photo.classList.add("is-soft");
            },
            onLeaveBack: () => {
              photo.classList.remove("is-focused");
              photo.classList.add("is-soft");
            },
          });
          ScrollTrigger.create({
            trigger: photo,
            start: "top 96%",
            end: "bottom -10%",
            onEnter: () => photo.classList.remove("is-soft"),
            onEnterBack: () => photo.classList.remove("is-soft"),
            onLeave: () => photo.classList.add("is-soft"),
            onLeaveBack: () => photo.classList.add("is-soft"),
          });
        });

        gsap.fromTo(
          ".floating-look",
          {
            y: 90,
            opacity: 0.18,
            scale: 0.9,
          },
          {
            y: 0,
            opacity: 1,
            scale: 1,
            ease: "power2.out",
            scrollTrigger: {
              trigger: ".floating-look-wrap",
              start: "top 82%",
              end: "center 46%",
              scrub: 1.2,
            },
          },
        );

        gsap
          .timeline({
            scrollTrigger: {
              trigger: "#story",
              start: "top top",
              end: "bottom bottom",
              scrub: 1,
            },
          })
          .to(
            ".frame-one",
            {
              xPercent: -10,
              yPercent: -8,
              rotateZ: -7,
              rotateY: -16,
              ease: "none",
            },
            0,
          )
          .to(
            ".frame-two",
            {
              xPercent: 18,
              yPercent: -26,
              rotateZ: 10,
              rotateY: 18,
              ease: "none",
            },
            0,
          )
          .to(
            ".frame-three",
            { xPercent: -8, yPercent: 36, rotateZ: -5, ease: "none" },
            0,
          )
          .to(".glass-stat", { yPercent: -54, xPercent: -12, ease: "none" }, 0);

        gsap
          .timeline({
            scrollTrigger: {
              trigger: "#highlight",
              start: "top bottom",
              end: "bottom top",
              scrub: 1,
            },
          })
          .to(".mega-word", { xPercent: -16, ease: "none" }, 0)
          .from(".feature-panel", { z: -220, rotateY: -8, ease: "none" }, 0);

        document.querySelectorAll(".product-card").forEach((card) => {
          card.addEventListener("pointermove", (event) => {
            const rect = card.getBoundingClientRect();
            const x = (event.clientX - rect.left) / rect.width - 0.5;
            const y = (event.clientY - rect.top) / rect.height - 0.5;
            gsap.to(card, {
              rotateY: x * 8,
              rotateX: -y * 7,
              y: -8,
              duration: 0.5,
              ease: "expo.out",
            });
          });
          card.addEventListener("pointerleave", () => {
            gsap.to(card, {
              rotateY: 0,
              rotateX: 0,
              y: 0,
              duration: 0.7,
              ease: "expo.out",
            });
          });
        });
      }

