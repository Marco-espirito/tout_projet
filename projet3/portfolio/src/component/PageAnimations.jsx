import { useEffect } from "react";

// Progressive enhancement: content stays visible if animations are unavailable.
export default function PageAnimations() {
  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    let cleanup = () => {};
    const setup = () => {
      cleanup();
      if (preference.matches) return;
      const animations = new Set();
      const seen = new WeakSet();
      const selector = ".section-heading, .project-card, .service, .manifesto, .contact > h2, .contact > p, .contact > .pill";
      const reveal = new IntersectionObserver(entries => {
        for (const entry of entries) {
          if (!entry.isIntersecting) continue;
          reveal.unobserve(entry.target);
          const siblings = entry.target.parentElement?.children;
          const index = entry.target.matches(".project-card") ? Array.from(siblings).indexOf(entry.target) % 2 : 0;
          const animation = entry.target.animate([
            { opacity: 0, transform: "translateY(32px)" },
            { opacity: 1, transform: "translateY(0)" },
          ], { duration: 750, delay: index * 100, easing: "cubic-bezier(.2,.75,.25,1)", fill: "backwards" });
          animations.add(animation);
          animation.onfinish = () => animations.delete(animation);
        }
      }, { threshold: 0.12 });
      const observe = () => document.querySelectorAll(selector).forEach(element => {
        if (!seen.has(element)) { seen.add(element); reveal.observe(element); }
      });
      observe();
      const mutations = new MutationObserver(observe);
      mutations.observe(document.getElementById("main"), { childList: true, subtree: true });
      const portrait = document.querySelector(".hero-portrait");
      const header = document.querySelector(".site-header");
      let frame = 0;
      const update = () => {
        frame = 0;
        header?.classList.toggle("is-scrolled", window.scrollY > 70);
        // Small desktop-only movement; never move the mobile reading layout.
        const offset = window.innerWidth > 1000 ? Math.min(window.scrollY * 0.045, 24) : 0;
        portrait?.style.setProperty("--portrait-offset", `${offset}px`);
      };
      const schedule = () => { if (!frame) frame = requestAnimationFrame(update); };
      window.addEventListener("scroll", schedule, { passive: true });
      window.addEventListener("resize", schedule);
      update();
      cleanup = () => {
        reveal.disconnect(); mutations.disconnect();
        animations.forEach(animation => animation.cancel());
        cancelAnimationFrame(frame);
        window.removeEventListener("scroll", schedule);
        window.removeEventListener("resize", schedule);
        portrait?.style.removeProperty("--portrait-offset");
        header?.classList.remove("is-scrolled");
      };
    };
    setup();
    preference.addEventListener("change", setup);
    return () => { cleanup(); preference.removeEventListener("change", setup); };
  }, []);
  return null;
}
