import { gsap, ScrollTrigger } from "./vendor.js";
import { pageRoot, prefersReduced, rootScope } from "./dom.js";

export function bindForm() {
        const form = document.querySelector(".email-form");
        form.addEventListener("submit", (event) => {
          event.preventDefault();
          const button = form.querySelector("strong");
          button.textContent = "Đã lưu email";
          gsap.fromTo(
            form,
            { scale: 0.98 },
            { scale: 1, duration: 0.6, ease: "expo.out" },
          );
        });
      }

export function makeHeroPhotosDraggable() {
        document.querySelectorAll(".hero-photo").forEach((photo) => {
          const state = {
            x: 0,
            y: 0,
            startX: 0,
            startY: 0,
            baseX: 0,
            baseY: 0,
          };

          photo.addEventListener("pointerdown", (event) => {
            state.startX = event.clientX;
            state.startY = event.clientY;
            state.baseX = state.x;
            state.baseY = state.y;
            photo.classList.add("is-dragging");
            photo.setPointerCapture(event.pointerId);
          });

          photo.addEventListener("pointermove", (event) => {
            if (!photo.classList.contains("is-dragging")) return;
            state.x = state.baseX + event.clientX - state.startX;
            state.y = state.baseY + event.clientY - state.startY;
            photo.style.setProperty("--drag-x", `${state.x}px`);
            photo.style.setProperty("--drag-y", `${state.y}px`);
          });

          const release = (event) => {
            if (!photo.classList.contains("is-dragging")) return;
            photo.classList.remove("is-dragging");
            if (photo.hasPointerCapture(event.pointerId)) {
              photo.releasePointerCapture(event.pointerId);
            }
          };

          photo.addEventListener("pointerup", release);
          photo.addEventListener("pointercancel", release);
        });
      }

export function bindHorizontalProductRail() {
        const rail = document.querySelector(".rail");
        if (!rail) return;

        rail.addEventListener(
          "wheel",
          (event) => {
            const delta =
              Math.abs(event.deltaX) > Math.abs(event.deltaY)
                ? event.deltaX
                : event.deltaY;
            event.preventDefault();
            event.stopPropagation();
            rail.scrollBy({
              left: delta,
              behavior: "smooth",
            });
          },
          { passive: false },
        );
      }

export function bindObjectParallaxSlider() {
        const slider = document.querySelector(".ops-slider");
        const stage = document.querySelector(".ops-stage");
        if (!slider || !stage) return;

        const slides = gsap.utils.toArray(".ops-slide");
        const dots = gsap.utils.toArray(".ops-dot");
        const progress = document.querySelector(".ops-progress span");
        const prev = document.querySelector(".ops-prev");
        const next = document.querySelector(".ops-next");
        const total = slides.length;
        let activeIndex = 0;
        let dragStartX = 0;
        let isDragging = false;
        let lastWheelAt = 0;

        const normalizeIndex = (index) => (index + total) % total;

        const setOpsSlide = (index) => {
          activeIndex = normalizeIndex(index);
          const prevIndex = normalizeIndex(activeIndex - 1);
          const nextIndex = normalizeIndex(activeIndex + 1);
          slider.dataset.active = String(activeIndex);

          slides.forEach((slide, slideIndex) => {
            slide.classList.toggle("is-active", slideIndex === activeIndex);
            slide.classList.toggle("is-prev", slideIndex === prevIndex);
            slide.classList.toggle("is-next", slideIndex === nextIndex);
          });

          dots.forEach((dot, dotIndex) => {
            const isActive = dotIndex === activeIndex;
            dot.classList.toggle("is-active", isActive);
            dot.setAttribute("aria-pressed", String(isActive));
          });

          if (progress) {
            progress.style.transform = `scaleX(${(activeIndex + 1) / total})`;
          }
        };

        const setPointerVars = (event) => {
          const rect = stage.getBoundingClientRect();
          const x = ((event.clientX - rect.left) / rect.width - 0.5) * 2;
          const y = ((event.clientY - rect.top) / rect.height - 0.5) * 2;
          stage.style.setProperty("--ops-pointer-x", gsap.utils.clamp(-1, 1, x).toFixed(3));
          stage.style.setProperty("--ops-pointer-y", gsap.utils.clamp(-1, 1, y).toFixed(3));
        };

        prev?.addEventListener("click", () => setOpsSlide(activeIndex - 1));
        next?.addEventListener("click", () => setOpsSlide(activeIndex + 1));
        dots.forEach((dot) => {
          dot.addEventListener("click", () => setOpsSlide(Number(dot.dataset.opsDot)));
        });

        stage.addEventListener("pointermove", setPointerVars);
        stage.addEventListener("pointerleave", () => {
          stage.style.setProperty("--ops-pointer-x", "0");
          stage.style.setProperty("--ops-pointer-y", "0");
        });
        stage.addEventListener("pointerdown", (event) => {
          isDragging = true;
          dragStartX = event.clientX;
          stage.classList.add("is-dragging");
          stage.setPointerCapture(event.pointerId);
        });

        const releaseDrag = (event) => {
          if (!isDragging) return;
          isDragging = false;
          stage.classList.remove("is-dragging");
          const delta = event.clientX - dragStartX;
          if (Math.abs(delta) > 48) {
            setOpsSlide(activeIndex + (delta < 0 ? 1 : -1));
          }
          if (stage.hasPointerCapture(event.pointerId)) {
            stage.releasePointerCapture(event.pointerId);
          }
        };

        stage.addEventListener("pointerup", releaseDrag);
        stage.addEventListener("pointercancel", releaseDrag);
        stage.addEventListener("keydown", (event) => {
          if (event.key === "ArrowLeft") setOpsSlide(activeIndex - 1);
          if (event.key === "ArrowRight") setOpsSlide(activeIndex + 1);
        });
        stage.addEventListener(
          "wheel",
          (event) => {
            const delta =
              Math.abs(event.deltaX) > Math.abs(event.deltaY)
                ? event.deltaX
                : event.deltaY;
            if (Math.abs(delta) < 8) return;
            event.preventDefault();
            event.stopPropagation();
            const now = performance.now();
            if (now - lastWheelAt < 560) return;
            lastWheelAt = now;
            setOpsSlide(activeIndex + (delta > 0 ? 1 : -1));
          },
          { passive: false },
        );

        if (!prefersReduced) {
          gsap.to(stage, {
            "--ops-scroll": 1,
            ease: "none",
            scrollTrigger: {
              trigger: "#collection",
              start: "top bottom",
              end: "bottom top",
              scrub: 1,
            },
          });
        }

        setOpsSlide(0);
      }

export function bindSectionRail() {
        const rootElement = pageRoot || document.documentElement;
        const rail = rootScope.querySelector(".section-rail");
        if (!rail) return;

        const sectionLabels = [
          { id: "hero", label: "Ra mắt", stop: 0.08 },
          { id: "collection", label: "Bộ sưu tập", stop: 0.24 },
          { id: "story", label: "Câu chuyện", stop: 0.42 },
          { id: "highlight", label: "Lookbook", stop: 0.6 },
          { id: "cta", label: "Nhận tin", stop: 0.78 },
        ];
        let activeLabel = "";
        const stops = sectionLabels.map((item) => {
          const stop = document.createElement("span");
          stop.className = "section-rail-stop";
          stop.dataset.sectionRailStop = item.id;
          stop.style.setProperty("--stop", item.stop);
          stop.textContent = item.label;
          rail.appendChild(stop);
          return { ...item, stopEl: stop };
        });

        const setActiveSection = (nextLabel) => {
          if (activeLabel === nextLabel) return;
          activeLabel = nextLabel;
          const activeStop = stops.find((item) => item.label === nextLabel);
          if (activeStop) {
            rail.style.setProperty("--rail-active-stop", activeStop.stop);
          }
          stops.forEach((item) => {
            item.stopEl.classList.toggle("is-active", item.label === nextLabel);
          });
        };

        const updateRailProgress = () => {
          const rect = rootElement.getBoundingClientRect();
          const rootTop = window.scrollY + rect.top;
          const scrollable = rootElement.scrollHeight - window.innerHeight;
          const progress =
            scrollable > 0
              ? gsap.utils.clamp(0, 1, (window.scrollY - rootTop) / scrollable)
              : 0;
          rail.style.setProperty("--rail-progress", progress.toFixed(4));
        };

        setActiveSection(sectionLabels[0].label);

        if (prefersReduced) {
          const sections = sectionLabels
            .map((item) => ({
              ...item,
              el: rootScope.querySelector(`#${item.id}`),
            }))
            .filter((item) => item.el);
          if (!sections.length) return;

          const updateActive = () => {
            updateRailProgress();
            const viewportAnchor = window.innerHeight * 0.45;
            const current = sections.reduce(
              (closest, item) => {
                const distance = Math.abs(
                  item.el.getBoundingClientRect().top - viewportAnchor,
                );
                return distance < closest.distance
                  ? { item, distance }
                  : closest;
              },
              { item: sections[0], distance: Infinity },
            );
            setActiveSection(current.item.label);
          };

          updateActive();
          window.addEventListener("scroll", updateActive, { passive: true });
          window.addEventListener("resize", updateActive);
          return;
        }

        gsap.to(rail, {
          "--rail-progress": 1,
          ease: "none",
          scrollTrigger: {
            trigger: rootElement,
            start: "top top",
            end: "bottom bottom",
            scrub: true,
          },
        });

        sectionLabels.forEach((item) => {
          const section = rootScope.querySelector(`#${item.id}`);
          if (!section) return;
          ScrollTrigger.create({
            trigger: section,
            start: "top 58%",
            end: "bottom 42%",
            onEnter: () => setActiveSection(item.label),
            onEnterBack: () => setActiveSection(item.label),
          });
        });
      }


