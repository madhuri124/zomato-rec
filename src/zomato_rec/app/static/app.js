(() => {
  const body = document.body;
  const form = document.getElementById("search-form");
  const promptInput = document.getElementById("additional_preferences");
  const locationInput = document.getElementById("location");
  const cuisineInput = document.getElementById("cuisine");
  const budgetInput = document.getElementById("budget");
  const loadingMask = document.getElementById("loading-mask");
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const gsapLib = window.gsap;
  const canAnimate = Boolean(gsapLib) && !reduceMotion;

  const pinPositions = [
    [22, 18],
    [38, 62],
    [58, 34],
    [28, 70],
    [68, 58],
    [48, 16],
    [72, 28],
    [18, 46],
    [54, 74],
    [36, 42],
  ];

  function animateChip(chip) {
    if (!canAnimate || !chip) return;
    gsapLib.fromTo(chip, { scale: 0.94 }, { scale: 1, duration: 0.22, ease: "power2.out", overwrite: true });
  }

  function playEntrance() {
    if (!canAnimate) return;
    const mm = gsapLib.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      const timeline = gsapLib.timeline({ defaults: { ease: "power2.out" } });
      timeline
        .from(".app-header", { y: -14, autoAlpha: 0, duration: 0.38 })
        .from(".search-rail .panel", { y: 18, autoAlpha: 0, duration: 0.42 }, "-=0.18")
        .from(".results-pane", { y: 18, autoAlpha: 0, duration: 0.42 }, "-=0.28");

      const rows = document.querySelectorAll(".result-list .result-row");
      if (rows.length) {
        gsapLib.from(rows, {
          y: 22,
          autoAlpha: 0,
          duration: 0.4,
          stagger: 0.08,
          ease: "power2.out",
          delay: 0.08,
        });
      }

      const empty = document.querySelector(".results-pane .empty-state");
      if (empty && !rows.length) {
        gsapLib.from(empty, { y: 12, autoAlpha: 0, duration: 0.35, delay: 0.12, ease: "power2.out" });
      }

      const gallery = document.querySelectorAll(".food-gallery figure");
      if (gallery.length) {
        gsapLib.from(gallery, {
          y: 14,
          autoAlpha: 0,
          duration: 0.34,
          stagger: 0.06,
          delay: 0.18,
          ease: "power2.out",
        });
      }
    });
  }

  function playMapEntrance() {
    if (!canAnimate) return;
    gsapLib.from(".map-layout .results-head", { y: 12, autoAlpha: 0, duration: 0.32, ease: "power2.out" });
    gsapLib.from(".map-item", { x: -12, autoAlpha: 0, duration: 0.32, stagger: 0.06, ease: "power2.out" });
    gsapLib.from(".map-pin", { scale: 0.4, autoAlpha: 0, duration: 0.34, stagger: 0.05, ease: "back.out(1.5)" });
    gsapLib.from(".map-preview", { y: 10, autoAlpha: 0, duration: 0.32, delay: 0.12, ease: "power2.out" });
  }

  function setView(view) {
    const isMap = view === "map";
    body.classList.toggle("view-map", isMap);
    document.querySelectorAll("[data-view-btn]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.viewBtn === view);
    });
    window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
    if (!canAnimate) return;
    const target = isMap ? document.querySelector(".map-layout") : document.querySelector(".discover-layout");
    if (target) {
      gsapLib.fromTo(target, { autoAlpha: 0, y: 12 }, { autoAlpha: 1, y: 0, duration: 0.32, ease: "power2.out" });
    }
    if (isMap) playMapEntrance();
  }

  function setChipState(chip, pressed) {
    chip.setAttribute("aria-pressed", String(pressed));
    chip.classList.toggle("is-selected", pressed);
  }

  function selectedChipValues(group) {
    return Array.from(document.querySelectorAll(`[data-chip-group="${group}"][aria-pressed="true"]`))
      .map((chip) => chip.dataset.value)
      .filter(Boolean);
  }

  function applyBudget(value) {
    if (budgetInput) budgetInput.value = value;
    document.querySelectorAll('[data-chip-group="budget"]').forEach((chip) => {
      setChipState(chip, chip.dataset.value === value);
    });
  }

  function applyCuisine(value) {
    if (cuisineInput) cuisineInput.value = value;
    document.querySelectorAll('[data-chip-group="cuisine"]').forEach((chip) => {
      setChipState(chip, chip.dataset.value.toLowerCase() === (value || "").toLowerCase());
    });
  }

  function applyLocationChip(value) {
    if (locationInput) locationInput.value = value;
    document.querySelectorAll('[data-chip-group="location"]').forEach((chip) => {
      setChipState(chip, chip.dataset.value.toLowerCase() === value.toLowerCase());
    });
  }

  function syncVibePrompt() {
    if (!promptInput) return;
    const vibes = selectedChipValues("vibe");
    const pool = (promptInput.dataset.vibePool || "").split("|");
    const existing = promptInput.value
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean)
      .filter((part) => !pool.includes(part.toLowerCase()));
    promptInput.value = [...existing, ...vibes].join(", ");
  }

  document.querySelectorAll("[data-view-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.viewBtn === "map" && btn.hasAttribute("disabled")) return;
      setView(btn.dataset.viewBtn);
    });
  });

  document.querySelectorAll('[data-chip-group="budget"]').forEach((chip) => {
    chip.addEventListener("click", () => {
      applyBudget(chip.dataset.value);
      animateChip(chip);
    });
  });

  document.querySelectorAll('[data-chip-group="cuisine"]').forEach((chip) => {
    chip.addEventListener("click", () => {
      const pressed = chip.getAttribute("aria-pressed") === "true";
      applyCuisine(pressed ? "" : chip.dataset.value);
      animateChip(chip);
    });
  });

  document.querySelectorAll('[data-chip-group="location"]').forEach((chip) => {
    chip.addEventListener("click", () => {
      applyLocationChip(chip.dataset.value);
      animateChip(chip);
    });
  });

  document.querySelectorAll('[data-chip-group="vibe"]').forEach((chip) => {
    chip.addEventListener("click", () => {
      const pressed = chip.getAttribute("aria-pressed") === "true";
      setChipState(chip, !pressed);
      syncVibePrompt();
      animateChip(chip);
    });
  });

  if (cuisineInput) {
    cuisineInput.addEventListener("input", () => applyCuisine(cuisineInput.value));
  }

  if (form) {
    form.addEventListener("submit", () => {
      body.classList.add("is-loading");
      if (loadingMask) loadingMask.hidden = false;
      const submit = form.querySelector('button[type="submit"]');
      if (submit) submit.disabled = true;
      if (canAnimate) {
        gsapLib.fromTo(".loading-mask", { autoAlpha: 0 }, { autoAlpha: 1, duration: 0.2, ease: "power1.out" });
        gsapLib.fromTo(
          ".loading-card",
          { y: 16, scale: 0.98, autoAlpha: 0 },
          { y: 0, scale: 1, autoAlpha: 1, duration: 0.28, ease: "power2.out" }
        );
        if (submit) gsapLib.to(submit, { scale: 0.98, duration: 0.12, ease: "power1.out" });
      }
    });
  }

  const cards = Array.from(document.querySelectorAll("[data-result-id]"));
  const pins = Array.from(document.querySelectorAll("[data-pin-id]"));

  function selectResult(id) {
    cards.forEach((card) => card.classList.toggle("is-selected", card.dataset.resultId === id));
    pins.forEach((pin) => pin.classList.toggle("is-selected", pin.dataset.pinId === id));
    const source = document.querySelector(`[data-result-id="${id}"]`);
    if (!source) return;
    const previewTitle = document.getElementById("preview-title");
    const previewMeta = document.getElementById("preview-meta");
    const previewRating = document.getElementById("preview-rating");
    const previewImg = document.getElementById("preview-img");
    if (previewTitle) previewTitle.textContent = source.dataset.name || "";
    if (previewMeta) previewMeta.textContent = source.dataset.meta || "";
    if (previewRating) previewRating.textContent = source.dataset.ratingLabel || "";
    if (previewImg && source.dataset.image) {
      previewImg.src = source.dataset.image;
      previewImg.alt = source.dataset.name || "Selected restaurant";
    }
    if (!canAnimate) return;
    const selectedPin = document.querySelector(`.map-pin[data-pin-id="${id}"]`);
    const preview = document.querySelector(".map-preview");
    if (selectedPin) {
      gsapLib.fromTo(selectedPin, { scale: 1 }, { scale: 1.12, duration: 0.16, yoyo: true, repeat: 1, ease: "power1.out" });
    }
    if (preview) {
      gsapLib.fromTo(preview, { autoAlpha: 0.45, y: 6 }, { autoAlpha: 1, y: 0, duration: 0.24, ease: "power2.out" });
    }
  }

  pins.forEach((pin, index) => {
    const pos = pinPositions[index % pinPositions.length];
    pin.style.top = `${pos[0]}%`;
    pin.style.left = `${pos[1]}%`;
    pin.addEventListener("click", () => selectResult(pin.dataset.pinId));
  });

  cards.forEach((card) => {
    card.addEventListener("click", () => selectResult(card.dataset.resultId));
  });

  if (budgetInput) applyBudget(budgetInput.value || "medium");
  if (cuisineInput && cuisineInput.value) applyCuisine(cuisineInput.value);
  if (locationInput) {
    document.querySelectorAll('[data-chip-group="location"]').forEach((chip) => {
      setChipState(chip, chip.dataset.value.toLowerCase() === locationInput.value.toLowerCase());
    });
  }

  if (cards.length) selectResult(cards[0].dataset.resultId);

  const params = new URLSearchParams(window.location.search);
  if (params.get("view") === "map" && cards.length) setView("map");
  else playEntrance();

  const resultsTitle = document.querySelector(".results-title");
  const searched = resultsTitle && !/Restaurant matches/i.test(resultsTitle.textContent || "");
  if (searched && window.matchMedia("(max-width: 1024px)").matches) {
    document.querySelector(".results-pane")?.scrollIntoView({
      block: "start",
      behavior: reduceMotion ? "auto" : "smooth",
    });
  }
})();
