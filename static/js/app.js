/* Petites interactions d'interface (menu mobile, année, bouton « blast »). */
(function () {
  "use strict";

  function initNav() {
    var nav = document.querySelector("[data-nav]");
    var toggle = nav && nav.querySelector("[data-nav-toggle]");
    if (!nav || !toggle) return;

    function close() {
      nav.classList.remove("is-open");
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "Ouvrir le menu");
    }

    toggle.addEventListener("click", function () {
      var open = nav.classList.toggle("is-open");
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "Fermer le menu" : "Ouvrir le menu");
    });

    nav.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", close);
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") close();
    });

    document.addEventListener("click", function (event) {
      if (!nav.contains(event.target)) close();
    });
  }

  function initYear() {
    document.querySelectorAll("[data-year]").forEach(function (el) {
      el.textContent = String(new Date().getFullYear());
    });
  }

  function initBlast() {
    var button = document.querySelector("[data-blast]");
    if (!button) return;

    var hero = button.closest(".hero");
    var original = button.textContent;
    var timer = 0;

    button.addEventListener("click", function () {
      button.classList.remove("is-blasting");
      if (hero) hero.classList.remove("is-blasting");
      void button.offsetWidth; // relance l'animation
      button.classList.add("is-blasting");
      if (hero) hero.classList.add("is-blasting");
      button.textContent = "≋ ≋ ≋";

      clearTimeout(timer);
      timer = setTimeout(function () {
        button.classList.remove("is-blasting");
        if (hero) hero.classList.remove("is-blasting");
        button.textContent = original;
      }, 700);
    });
  }

  function init() {
    initNav();
    initYear();
    initBlast();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
