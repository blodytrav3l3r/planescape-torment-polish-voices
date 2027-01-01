# Project UI rules

## Katalog projektu

- Domyślnym i kanonicznym katalogiem roboczym projektu jest `E:\Github\Planescape Torment AI Voices`.
- Wprowadzaj wszystkie zmiany w tym katalogu.

## Raportowanie lokalizacji zmian

- W każdym raporcie końcowym podaj dokładny dysk i katalog, w którym zmieniono pliki.

## Visual identity and consistency

- Every new or changed UI element must visibly belong to the existing Planescape: Torment Voice Studio design system. Reuse shared colors, typography, surfaces, borders, radii, spacing, focus states, and button treatments from `web/styles.css` and the nearest component stylesheet; do not ship browser-default controls or one-off visual styles.
- Treat native controls that browsers render independently (especially file pickers, selects, date inputs, and range controls) as part of the design. Style their visible shell and subcontrols to match the application, or provide an accessible styled wrapper while retaining native keyboard and screen-reader behavior.
- Keep custom controls visually aligned in height and spacing with neighboring fields and buttons. Verify hover, focus, disabled, selected, and error states as applicable.
- Before finishing a UI change, compare it with adjacent application components at desktop and narrow widths. Correct any mismatch, overlap, clipping, inconsistent density, or spacing that makes the new element look imported from another product.

## Form controls

- Style every `select` with the shared global theme in `web/styles.css`: dark background, themed border and text, consistent 36 px minimum height, readable padding, and the shared inset chevron. Do not leave browser default select styling visible.
- Keep select controls aligned with neighboring inputs and buttons. Use full-width sizing inside filter grids and provide enough right padding so the selected text does not overlap the chevron.
- If a select needs a different size or layout, add a scoped override while preserving the shared colors, border, focus treatment, and chevron.
- Check new and changed form controls at desktop and narrow viewport widths; labels, selected values, and focus states must remain legible and unclipped.
- Style file inputs to match the shared dark field and button system, including the visible file-selection button. Do not leave platform-default gray file picker chrome in the interface.

## Spacing and visual hierarchy

- Preserve clear spacing between section headings, explanatory text, grouped controls, and content. Use a consistent spacing rhythm based on 8 px steps (8, 16, 24 px), with 4 px only for tightly related details.
- Give each logical group enough inner padding and separation from neighboring groups. Do not let controls, cards, labels, or helper text appear crowded or touch section edges.
- Keep repeated layouts aligned and consistent; use grid or flex `gap` instead of ad hoc margins where possible.
- Recheck spacing at desktop and narrow widths so wrapped controls remain separated and readable.

## Component consistency

- Before adding or restyling a component, inspect nearby components and reuse the shared tokens, typography, borders, radii, surfaces, focus states, and button patterns from `web/styles.css` and the relevant component stylesheet.
- Keep each component's visual hierarchy clear: heading, explanation, status, controls, and result content should have distinct roles and consistent alignment. Remove repeated helper copy and avoid narrow text columns beside large unused areas.
- Use the project's dark layered surfaces and semantic accent colors. Do not introduce one-off colors, shadows, radii, or decorative treatments when an existing pattern fits.
- Lay out related content with grid or flex `gap` on the 8 px spacing rhythm. Keep nested panels visually subordinate to their parent and give controls and text enough inner padding.
- Define desktop and narrow-screen layouts for every new or changed component. Check that content wraps without overlap, truncation, or controls touching card edges.

## Voice library terminology and flow

- Keep three concepts distinct in labels and explanations: a source voice reference from the game, a saved sample in the project library, and the active voice currently used for a character.
- Make the current character and the target of any assignment visible near the relevant controls. Never make a global sample action depend on an unexplained implicit selection.
- Present character-owned samples, shared project samples, and game references as separate scopes. Explain what each list contains before showing its controls.
- Keep the main workflow visible: choose a character, preview available audio, then assign or activate it. Put sample creation and import behind a clearly labeled secondary action when they are not the immediate task.
