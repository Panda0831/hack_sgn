/*
 * Mini-moteur de motion design pour les templates Django.
 *
 * Aucune dépendance : il suffit d'ajouter des attributs data-motion dans le HTML.
 * API publique : window.HackMotion.animate(el, preset, options)
 */
(function () {
  "use strict";

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  var keyframes = {
    "fade-up": [
      { opacity: 0, transform: "translateY(26px)" },
      { opacity: 1, transform: "translateY(0)" },
    ],
    "fade-in": [
      { opacity: 0 },
      { opacity: 1 },
    ],
    "slide-left": [
      { opacity: 0, transform: "translateX(-38px)" },
      { opacity: 1, transform: "translateX(0)" },
    ],
    "scale-in": [
      { opacity: 0, transform: "scale(0.94)" },
      { opacity: 1, transform: "scale(1)" },
    ],
  };

  function applyTiming(el) {
    if (el.dataset.motionDelay) {
      el.style.setProperty("--motion-delay", el.dataset.motionDelay + "ms");
    }
    if (el.dataset.motionDuration) {
      el.style.setProperty("--motion-duration", el.dataset.motionDuration + "ms");
    }
  }

  function initStagger() {
    document.querySelectorAll("[data-motion-stagger]").forEach(function (group) {
      var step = Number(group.dataset.motionStagger) || 90;
      group.querySelectorAll("[data-motion]").forEach(function (el, index) {
        if (!el.dataset.motionDelay) {
          el.style.setProperty("--motion-delay", index * step + "ms");
        }
      });
    });
  }

  function initReveal() {
    var targets = document.querySelectorAll("[data-motion]");

    if (reduceMotion || !("IntersectionObserver" in window)) {
      targets.forEach(function (el) {
        el.classList.add("is-visible");
      });
      return;
    }

    var observer = new IntersectionObserver(
      function (entries) {
        entries.forEach(function (entry) {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12, rootMargin: "0px 0px -8% 0px" }
    );

    targets.forEach(function (el) {
      applyTiming(el);
      observer.observe(el);
    });
  }

  function initMagnetic() {
    if (reduceMotion) return;

    document.querySelectorAll("[data-magnetic]").forEach(function (el) {
      var frame = 0;
      el.addEventListener("pointermove", function (event) {
        var rect = el.getBoundingClientRect();
        var x = (event.clientX - rect.left - rect.width / 2) / (rect.width / 2);
        var y = (event.clientY - rect.top - rect.height / 2) / (rect.height / 2);
        cancelAnimationFrame(frame);
        frame = requestAnimationFrame(function () {
          el.style.transform = "translate(" + x * 6 + "px, " + (y * 5 - 2) + "px)";
        });
      });
      el.addEventListener("pointerleave", function () {
        cancelAnimationFrame(frame);
        el.style.transform = "";
      });
    });
  }

  function initTilt() {
    if (reduceMotion) return;

    document.querySelectorAll("[data-tilt]").forEach(function (el) {
      el.addEventListener("pointermove", function (event) {
        var rect = el.getBoundingClientRect();
        var x = (event.clientX - rect.left) / rect.width - 0.5;
        var y = (event.clientY - rect.top) / rect.height - 0.5;
        el.style.transform =
          "perspective(900px) rotateX(" +
          -y * 5 +
          "deg) rotateY(" +
          x * 5 +
          "deg) translateY(-4px)";
      });
      el.addEventListener("pointerleave", function () {
        el.style.transform = "";
      });
    });
  }

  function initScrollProgress() {
    var bar = document.querySelector("[data-scroll-progress]");
    if (!bar) return;

    var frame = 0;
    function update() {
      var max = document.documentElement.scrollHeight - window.innerHeight;
      var progress = max > 0 ? window.scrollY / max : 0;
      bar.style.transform = "scaleX(" + progress + ")";
    }

    window.addEventListener(
      "scroll",
      function () {
        if (!frame) {
          frame = requestAnimationFrame(function () {
            update();
            frame = 0;
          });
        }
      },
      { passive: true }
    );
    update();
  }

  function initCursorGlow() {
    if (reduceMotion) return;

    document.querySelectorAll("[data-cursor-glow]").forEach(function (container) {
      var glow = document.createElement("div");
      glow.className = "cursor-glow";
      glow.setAttribute("aria-hidden", "true");
      container.appendChild(glow);

      var frame = 0;
      var x = 0;
      var y = 0;

      container.addEventListener("pointermove", function (event) {
        var rect = container.getBoundingClientRect();
        x = event.clientX - rect.left;
        y = event.clientY - rect.top;
        if (!frame) {
          frame = requestAnimationFrame(function () {
            container.style.setProperty("--cursor-x", x + "px");
            container.style.setProperty("--cursor-y", y + "px");
            frame = 0;
          });
        }
      });
    });
  }

  /* Animation ponctuelle : HackMotion.animate(el, "fade-up", { delay: 200 }) */
  function animate(el, preset, options) {
    if (!el) return null;
    var frames = keyframes[preset] || keyframes["fade-up"];
    if (reduceMotion) {
      el.style.opacity = "1";
      el.style.transform = "none";
      return null;
    }
    var settings = Object.assign(
      {
        duration: 700,
        easing: "cubic-bezier(0.22, 1, 0.36, 1)",
        fill: "both",
      },
      options || {}
    );
    return el.animate(frames, settings);
  }

  function init() {
    initStagger();
    initReveal();
    initMagnetic();
    initTilt();
    initScrollProgress();
    initCursorGlow();
  }

  window.HackMotion = {
    animate: animate,
    reveal: function (el) {
      if (el) el.classList.add("is-visible");
    },
    refresh: init,
    presets: Object.keys(keyframes),
  };

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
