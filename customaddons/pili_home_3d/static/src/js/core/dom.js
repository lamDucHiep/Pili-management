if ("scrollRestoration" in history) history.scrollRestoration = "manual";
window.scrollTo(0, 0);

export const pageRoot = document.querySelector(".pili-home-page");
export const rootScope = pageRoot || document;
export const prefersReduced = window.matchMedia(
  "(prefers-reduced-motion: reduce)",
).matches;
export const isMobile = window.matchMedia("(max-width: 760px)").matches;

export const setPageClass = (className, force = true) => {
  document.body.classList.toggle(className, force);
  pageRoot?.classList.toggle(
    className === "door-opened" ? "is-door-opened" : className,
    force,
  );
};

export const hasPageClass = (className) =>
  document.body.classList.contains(className) ||
  pageRoot?.classList.contains(
    className === "door-opened" ? "is-door-opened" : className,
  );
