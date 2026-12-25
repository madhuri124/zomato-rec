---
name: "Obsidian Saffron — Zomato Rec"
description: "A dark-mode editorial dining concierge design system pairing warm saffron amber and chili coral accents with Newsreader serif headlines and pillowy, borderless dark surfaces."
---

## Overview

Obsidian Saffron is built for **Zomato Rec**, an AI-powered restaurant discovery and table-booking concierge for urban solo diners and neighborhood food explorers. The aesthetic blends the quiet warmth of an upscale late-night bistro with the clarity of a modern editorial dining guide: deep obsidian-charcoal surfaces (`#121316`) eliminate harsh glare, warm saffron amber (`#FFC665` / `#E5A93C`) highlights AI match confidence and primary booking actions, and chili coral (`#E2535A` / `#FFB3B2`) nods subtly to Zomato's culinary heritage for live availability, trending cravings, and dietary callouts.

## Colors

The palette is exclusively dark-mode, calibrated to avoid pure `#000000` halation while preserving crisp legibility on food photography and tabular pricing. Elevation is communicated through tonal surface steps rather than heavy borders.

- **Primary (Saffron Amber):** Guides focus to AI match scores, active prompt chips, and primary table-reservation actions.
- **Secondary (Chili Coral):** Signals live table scarcity, trending local spots, and culinary spice/craving highlights.
- **Success:** Reserved strictly for confirmed table slots and instant-booking availability.

```yaml
colors:
  primary: "#FFC665"
  on-primary: "#432C00"
  primary-container: "#E5A93C"
  on-primary-container: "#281900"
  secondary: "#FFB3B2"
  on-secondary: "#680013"
  secondary-container: "#911525"
  on-secondary-container: "#FFDAD9"
  accent: "#E2535A"
  success: "#6DD58C"
  on-success: "#003919"
  warning: "#FABC4D"
  on-warning: "#432C00"
  error: "#FFB4AB"
  on-error: "#690005"
  error-container: "#93000A"
  on-error-container: "#FFDAD6"
  background: "#121316"
  on-background: "#E3E2E6"
  surface: "#121316"
  surface-dim: "#0D0E11"
  surface-bright: "#38393C"
  surface-container-lowest: "#0D0E11"
  surface-container-low: "#1B1B1F"
  surface-container: "#1F1F23"
  surface-container-high: "#292A2D"
  surface-container-highest: "#343538"
  on-surface: "#E3E2E6"
  surface-variant: "#392F20"
  on-surface-variant: "#D4C4B0"
  outline: "#9D8F7C"
  outline-variant: "#343538"
  inverse-surface: "#E3E2E6"
  inverse-on-surface: "#2F3034"
  scrim: "#000000"
```

## Typography

A high-contrast editorial pairing: **Newsreader** brings magazine warmth and culinary authority to restaurant names and AI-curated headlines, **Lato** ensures effortless scannability across filter chips, AI reasoning snippets, and time slots, and **Source Code Pro** anchors INR pricing, distances, and match percentages with `tabular-nums` precision.

```yaml
typography:
  display-lg:
    fontFamily: "Newsreader"
    fontSize: 44px
    fontWeight: 600
    lineHeight: 52px
    letterSpacing: -0.5px
  display-lg-mobile:
    fontFamily: "Newsreader"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 38px
    letterSpacing: -0.25px
  headline-lg:
    fontFamily: "Newsreader"
    fontSize: 34px
    fontWeight: 600
    lineHeight: 42px
    letterSpacing: -0.25px
  headline-lg-mobile:
    fontFamily: "Newsreader"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.2px
  headline-md:
    fontFamily: "Newsreader"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: 0px
  headline-sm:
    fontFamily: "Newsreader"
    fontSize: 20px
    fontWeight: 500
    lineHeight: 26px
    letterSpacing: 0px
  title-lg:
    fontFamily: "Lato"
    fontSize: 18px
    fontWeight: 700
    lineHeight: 24px
    letterSpacing: 0px
  title-md:
    fontFamily: "Lato"
    fontSize: 16px
    fontWeight: 700
    lineHeight: 22px
    letterSpacing: 0.1px
  body-lg:
    fontFamily: "Lato"
    fontSize: 16px
    fontWeight: 400
    lineHeight: 24px
    letterSpacing: 0.15px
  body-md:
    fontFamily: "Lato"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0.15px
  label-lg:
    fontFamily: "Lato"
    fontSize: 14px
    fontWeight: 700
    lineHeight: 18px
    letterSpacing: 0.25px
  label-md:
    fontFamily: "Lato"
    fontSize: 12px
    fontWeight: 700
    lineHeight: 16px
    letterSpacing: 0.4px
  label-sm:
    fontFamily: "Lato"
    fontSize: 12px
    fontWeight: 700
    lineHeight: 14px
    letterSpacing: 0.5px
  mono-md:
    fontFamily: "Source Code Pro"
    fontSize: 13px
    fontWeight: 600
    lineHeight: 18px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Source Code Pro"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop-first **Split Concierge Workspace** on a 12-column fluid grid (max content width `1440px`), anchored by a persistent 360px–380px AI prompt & guided filter rail on the left and a generous curated recommendation canvas on the right. Spacing follows a strict `4px` base unit (`8px`, `16px`, `24px`, `32px`).

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 32px
```

## Elevation & Depth

**Tonal Layering & Soft Ambient Elevation.** Cards and prompt containers step outward from `surface` (`#121316`) to `surface-container-low` (`#1B1B1F`) and `surface-container` (`#1F1F23`) without harsh 1px borders. Interactive hover states elevate to `surface-container-high` (`#292A2D`) with a subtle, diffused dark shadow (`0 12px 32px rgba(0, 0, 0, 0.4)`).

## Shapes

**Pillowy Lounge.** Generous, welcoming radii soften the dark interface: `24px` (`xl`) for restaurant cards and featured AI panels, `16px` (`lg`) for the AI prompt input box and map container, `12px` (`md`) for time-slot buttons and thumbnails, and `9999px` (`full`) for mood/craving filter chips and primary CTA buttons.

```yaml
rounded:
  sm: 8px
  DEFAULT: 12px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Motion is tactile, unhurried, and never distracting. Chip toggles and button hovers respond within `120ms`, while recommendation cards and detail drawers settle smoothly over `240ms` using an ease-out deceleration curve. Only `transform`, `opacity`, and `background-color` are animated.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 240ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 160ms
    delay: 0ms
    timingFunction: cubic-bezier(0.3, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone of voice:** Opinionated, sensory, and concise — like a well-traveled local food critic texting you a spot. Avoid generic hype ("elevate", "unforgettable"); name the actual dish, seating vibe, and why it fits ("Counter seat by the wood-fired oven, quiet enough to read, killer charred leek ramen").
- **Capitalisation:** Sentence case for AI prompts, filter chips, and action buttons; Title Case for restaurant names and neighborhood labels.
- **Button and action labels:** Action-oriented verbs with concrete outcomes (`Reserve 8:30 PM`, `Refine with AI`, `View AI Match`).
- **Numbers & currency:** Indian Rupee (`₹1,400 for two`), 12-hour dining slots (`8:30 PM`), distances in `km` (`1.2 km`), and match percentages (`97% match`) rendered with `tabular-nums`.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Input Field** → `@components/input-field.html` — `input-field-text`, `input-field-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
