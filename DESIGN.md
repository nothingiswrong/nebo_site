# Design System Strategy: Atmospheric Weightlessness

## 1. Overview & Creative North Star
The Creative North Star for this design system is **"Atmospheric Weightlessness."** 

In an industry often defined by visual clutter, dark modes, and aggressive "hacker" aesthetics, this system takes the opposite approach. We are creating a digital environment that feels like oxygen—pure, expansive, and effortless. To achieve a high-end editorial feel, we move away from standard grid-bound layouts in favor of intentional asymmetry and "white space as a feature." 

This system breaks the "template" look by treating the screen as a canvas of light. We use vast internal margins, overlapping components, and extreme typographic scale to signal institutional trust through sophisticated restraint rather than complex decoration.

## 2. Colors & Surface Logic
The palette is derived from the transitions of a clear sky, utilizing a spectrum of cool blues and chromatic grays to define function.

### The "No-Line" Rule
Standard 1px borders are strictly prohibited for sectioning. They create visual "noise" that contradicts the concept of lightness. Boundaries must be defined solely through:
- **Tonal Shifts:** Moving from `surface` (#f6fafe) to `surface-container-low` (#eef4fa) to define a sidebar.
- **Negative Space:** Using the Spacing Scale to let the eye identify groupings naturally.

### Surface Hierarchy & Nesting
Treat the UI as physical layers of frosted glass. 
- **Base:** Use `background` (#f6fafe) for the global canvas.
- **Layer 1:** Use `surface-container-low` (#eef4fa) for large content areas.
- **Layer 2 (Floating):** Use `surface-container-lowest` (#ffffff) for primary interactive cards. This creates a "lifted" effect through color alone.

### The Glass & Gradient Rule
To prevent the UI from feeling "flat" or "cheap," apply a 15% linear gradient to primary CTAs, transitioning from `primary` (#1d61a4) to `primary-container` (#7eb6ff). For floating overlays (like mobile navigation or modal backdrops), use `surface` with a 70% opacity and a `20px backdrop-blur` to simulate high-end glassmorphism.

## 3. Typography: The Editorial Voice
We use **Manrope** for its geometric clarity and modern proportions. The goal is to create a rhythm of "High Contrast Hierarchy."

- **Display Scales:** Use `display-lg` (3.5rem) for balance statements or hero headlines. This conveys an authoritative, "big-picture" feeling.
- **Information Density:** Use `body-md` (0.875rem) for transactional data.
- **Labels:** Use `label-sm` (0.6875rem) in all-caps with 0.05em letter spacing for secondary metadata (e.g., "MARKET CAP" or "24H VOLUME").

By pairing a massive `display-lg` headline with a tiny but legible `label-sm`, we create a signature editorial look that feels curated.

## 4. Elevation & Depth
In this system, depth is a whisper, not a shout. We achieve hierarchy through **Tonal Layering** rather than structural scaffolding.

- **The Layering Principle:** Place `surface-container-lowest` cards on top of `surface-container` sections. The subtle shift from #e7eff5 to #ffffff provides all the separation necessary for a premium feel.
- **Ambient Shadows:** When a component must "float" (e.g., a dropdown or a primary action modal), use a shadow with a 32px blur and 4% opacity. The shadow color should not be black; use a tint of `on-surface` (#2a343a) to ensure the shadow feels like a natural lighting effect in a blue-tinted room.
- **The "Ghost Border" Fallback:** If a border is required for accessibility in input fields, use the `outline-variant` (#a9b3bb) at 20% opacity. Never use 100% opaque borders.
- **Glassmorphism:** Use semi-transparent `surface` tokens with backdrop blurs for "Over-the-Air" elements. This allows the sky-like background to bleed through, softening the edges of the interface.

## 5. Components

### Buttons
- **Primary:** `primary` (#1d61a4) background with `on-primary` (#f8f8ff) text. Use `rounded-full` (9999px) for a friendly, pill-shaped aesthetic.
- **Secondary:** `secondary-container` (#c7e7fa) background with `on-secondary-container` (#375665) text. 
- **States:** On hover, shift the background to `primary-dim` (#015497) with a subtle `2px` vertical lift.

### Cards & Data Lists
- **Rule:** Forbid the use of divider lines. 
- **Execution:** Separate list items using `8px` of vertical white space or by alternating background tones between `surface` and `surface-container-low`.
- **Crypto-Specific:** Use `surface-container-highest` (#d9e4ec) for sparklines or small data containers to give them a "recessed" look within a card.

### Input Fields
- **Container:** Use `surface-container-lowest` (#ffffff).
- **Corner Radius:** `md` (0.75rem).
- **States:** Focus state should not use a heavy border; instead, use a 2px outer glow using `primary-fixed` (#7eb6ff) at 30% opacity.

### Navigation / App Bar
- **Style:** Fully transparent background with `surface-bright` text. As the user scrolls, transition to a glassmorphic `surface` with backdrop blur. This maintains the "Atmospheric" North Star.

## 6. Do’s and Don’ts

### Do:
- **Embrace Asymmetry:** Place a large headline on the left and a small "ghosted" label on the far right to create a sophisticated, unbalanced layout.
- **Use "White Space" as a Border:** If two elements feel too close, increase the padding rather than adding a line.
- **Tint your Grays:** Ensure all grays have a hint of blue (using our `surface` and `secondary` tokens) to avoid a "dead" or clinical look.

### Don’t:
- **Don’t use pure black (#000000):** It shatters the sky-like illusion. Use `on-surface` (#2a343a) for maximum contrast.
- **Don’t use sharp corners:** Every interactive element must use at least `DEFAULT` (0.5rem) rounding to maintain the "friendly and intuitive" requirement.
- **Don’t crowd the data:** Crypto is complex. This design system demands room to breathe. If a screen feels full, it’s a sign to move elements to a sub-page or a progressive disclosure layer.