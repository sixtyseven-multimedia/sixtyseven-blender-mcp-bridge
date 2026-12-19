/* Progressive enhancement: content is visible by default, including without JS. */
(() => {
  'use strict';
  if (!('IntersectionObserver' in window) || window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const observer = new IntersectionObserver((entries) => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add('is-visible');
      observer.unobserve(entry.target);
    }
  }, { threshold: 0.08 });
  document.querySelectorAll('main .section .panel, main .section .showcase-placeholder').forEach((element) => {
    element.classList.add('reveal-ready');
    observer.observe(element);
  });
})();
