(() => {
  const body = document.body;
  const form = document.getElementById("prefs-form");
  const promptInput = document.getElementById("additional_preferences");
  const locationInput = document.getElementById("location");
  const cuisineInput = document.getElementById("cuisine");
  const budgetInput = document.getElementById("budget");
  const headerLocation = document.getElementById("header-location");
  const mapQuery = document.getElementById("map-query");
  const loadingMask = document.getElementById("loading-mask");

  const pinPositions = [
    [28, 26],
    [46, 58],
    [62, 44],
    [22, 64],
    [70, 30],
    [38, 72],
    [55, 22],
    [75, 55],
    [18, 48],
    [50, 50],
  ];

  function setView(view) {
    const isMap = view === "map";
    body.classList.toggle("view-map", isMap);
    document.querySelectorAll("[data-view-btn]").forEach((btn) => {
      btn.classList.toggle("is-active", btn.dataset.viewBtn === view);
    });
    if (isMap) {
      window.scrollTo({ top: 0, behavior: "smooth" });
    }
  }

  function syncHeaderLocation() {
    if (headerLocation && locationInput) {
      headerLocation.textContent = locationInput.value.trim() || "Set location";
    }
  }

  function selectedChipValues(group) {
    return Array.from(document.querySelectorAll(`[data-chip-group="${group}"][aria-pressed="true"]`))
      .map((chip) => chip.dataset.value)
      .filter(Boolean);
  }

  function setChipState(chip, pressed) {
    chip.setAttribute("aria-pressed", String(pressed));
    chip.classList.toggle("is-selected", pressed);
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
      setChipState(chip, chip.dataset.value.toLowerCase() === value.toLowerCase());
    });
  }

  function applyLocationChip(value) {
    if (locationInput) locationInput.value = value;
    document.querySelectorAll('[data-chip-group="location"]').forEach((chip) => {
      setChipState(chip, chip.dataset.value.toLowerCase() === value.toLowerCase());
    });
    syncHeaderLocation();
  }

  function syncVibePrompt() {
    if (!promptInput) return;
    const vibes = selectedChipValues("vibe");
    const existing = promptInput.value
      .split(",")
      .map((part) => part.trim())
      .filter(Boolean)
      .filter((part) => !promptInput.dataset.vibePool.split("|").includes(part.toLowerCase()));
    const next = [...existing, ...vibes];
    promptInput.value = next.join(", ");
  }

  document.querySelectorAll("[data-view-btn]").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (btn.dataset.viewBtn === "map" && btn.hasAttribute("disabled")) return;
      setView(btn.dataset.viewBtn);
    });
  });

  document.querySelectorAll('[data-chip-group="budget"]').forEach((chip) => {
    chip.addEventListener("click", () => applyBudget(chip.dataset.value));
  });

  document.querySelectorAll('[data-chip-group="cuisine"]').forEach((chip) => {
    chip.addEventListener("click", () => {
      const pressed = chip.getAttribute("aria-pressed") === "true";
      applyCuisine(pressed ? "" : chip.dataset.value);
    });
  });

  document.querySelectorAll('[data-chip-group="location"]').forEach((chip) => {
    chip.addEventListener("click", () => applyLocationChip(chip.dataset.value));
  });

  document.querySelectorAll('[data-chip-group="vibe"]').forEach((chip) => {
    chip.addEventListener("click", () => {
      const pressed = chip.getAttribute("aria-pressed") === "true";
      setChipState(chip, !pressed);
      syncVibePrompt();
    });
  });

  if (locationInput) {
    locationInput.addEventListener("input", syncHeaderLocation);
  }
  if (cuisineInput) {
    cuisineInput.addEventListener("input", () => applyCuisine(cuisineInput.value));
  }

  const headerChip = document.getElementById("header-location-chip");
  if (headerChip && locationInput) {
    headerChip.addEventListener("click", () => {
      setView("discover");
      locationInput.focus();
    });
  }

  if (form) {
    form.addEventListener("submit", () => {
      body.classList.add("is-loading");
      if (loadingMask) loadingMask.hidden = false;
      const submit = form.querySelector('button[type="submit"]');
      if (submit) submit.disabled = true;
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

  document.querySelectorAll("[data-why-btn]").forEach((btn) => {
    btn.addEventListener("click", (event) => {
      event.stopPropagation();
      const card = btn.closest("[data-explanation]");
      const copy = card ? card.querySelector("[data-explanation-text]") : null;
      if (copy) copy.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });

  if (mapQuery && promptInput) {
    mapQuery.textContent = promptInput.value.trim() || "Ranked restaurant matches";
  }

  if (budgetInput) applyBudget(budgetInput.value || "medium");
  if (cuisineInput && cuisineInput.value) applyCuisine(cuisineInput.value);
  if (locationInput) {
    document.querySelectorAll('[data-chip-group="location"]').forEach((chip) => {
      setChipState(chip, chip.dataset.value.toLowerCase() === locationInput.value.toLowerCase());
    });
  }
  syncHeaderLocation();

  if (cards.length) {
    selectResult(cards[0].dataset.resultId);
  }

  const params = new URLSearchParams(window.location.search);
  if (params.get("view") === "map" && cards.length) {
    setView("map");
  }
})();
