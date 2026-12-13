# Project UI rules

## Form controls

- Style every `select` with the shared global theme in `web/styles.css`: dark background, themed border and text, consistent 36 px minimum height, readable padding, and the shared inset chevron. Do not leave browser default select styling visible.
- Keep select controls aligned with neighboring inputs and buttons. Use full-width sizing inside filter grids and provide enough right padding so the selected text does not overlap the chevron.
- If a select needs a different size or layout, add a scoped override while preserving the shared colors, border, focus treatment, and chevron.
- Check new and changed form controls at desktop and narrow viewport widths; labels, selected values, and focus states must remain legible and unclipped.

## Spacing and visual hierarchy

- Preserve clear spacing between section headings, explanatory text, grouped controls, and content. Use a consistent spacing rhythm based on 8 px steps (8, 16, 24 px), with 4 px only for tightly related details.
- Give each logical group enough inner padding and separation from neighboring groups. Do not let controls, cards, labels, or helper text appear crowded or touch section edges.
- Keep repeated layouts aligned and consistent; use grid or flex `gap` instead of ad hoc margins where possible.
- Recheck spacing at desktop and narrow widths so wrapped controls remain separated and readable.

## Voice library terminology and flow

- Keep three concepts distinct in labels and explanations: a source voice reference from the game, a saved sample in the project library, and the active voice currently used for a character.
- Make the current character and the target of any assignment visible near the relevant controls. Never make a global sample action depend on an unexplained implicit selection.
- Present character-owned samples, shared project samples, and game references as separate scopes. Explain what each list contains before showing its controls.
- Keep the main workflow visible: choose a character, preview available audio, then assign or activate it. Put sample creation and import behind a clearly labeled secondary action when they are not the immediate task.
