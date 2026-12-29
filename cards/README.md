# Cards

This directory contains the HTML, JavaScript, CSS, and images of the cards.
Each side of a card has its own file, such as `write_front.html`, and `parts/` contains what several cards have in common.

Files include others with `<!-- include parts/sidebar.html -->` in HTML and `/* include scripts/sidebar.js */` in scripts.
The build generates the included files in `data/`, which contain the card settings, stroke data, and dictionary entries.

## Layout

Definitions scroll independently beside the practice area on wider screens and below it on phones.

On wider screens, Write cards reserve 60% of the layout for the writing area and controls; definitions occupy the remaining 40%.
On phones, definitions and controls sit below the writing area in that order.
Once the word is complete or the card is flipped, a field with the written characters and the score replaces the writing area.
Its color is that of the suggested answer button.
Write cards show the Pinyin only above the definitions, or on its own if the configuration hides the definitions.

The entire Write card surface is `tappable`, opting out of AnkiMobile's tap-to-answer gestures.
Use Anki's native **Show Answer** control (keep the bottom bar enabled on AnkiMobile).
Tapping the other card types flips them as usual.
Rotating the device resizes the writing area without starting again.

## Scripts

`scripts/card_lifecycle.js` owns each card's global listeners and delayed callbacks, disposing them when Anki replaces the card or leaves the reviewer.
The Writer adapter in `scripts/write/managed_writer.js` also releases quizzes and animations when the practice writers are replaced.
It adapts private hooks of the pinned Hanzi Writer 3.7.3, which has no public disposal API; recheck these hooks on library upgrades.

## Height

On AnkiMobile, card height subtracts the native reviewer toolbar insets from the full viewport.
It follows orientation and inset changes through CSS, independently of scroll position.
On small viewports the Writer's practice and definitions panes can scroll independently, leaving the controls visible.

Without native insets, card height uses the visual viewport and the reviewer's top offset.
On display, resize, and return from the background, five extra measurements over two seconds catch delayed webview layout changes.
Unchanged heights do not rewrite the layout.
Card disposal cancels pending measurements.
Scroll and pinch zoom do not trigger measurements unless the viewport reports a resize at normal scale.
