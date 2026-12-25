# Cards

This directory contains the HTML, JavaScript, CSS, and images of the cards, with one HTML file for the front and back of each card type.
Files include others with `<!-- include parts/sidebar.html -->` in HTML and `/* include scripts/sidebar.js */` in scripts.
The build generates the included files in `data/`, which contain the card settings, stroke data, and dictionary entries.

## Layout

Definitions scroll independently beside the practice area on wider screens and below it on phones.
Card data and note identities are independent of this layout.

On wider screens, Write cards reserve 60% of the layout for practice, score, and controls; definitions occupy the remaining 40%.
On phones, definitions, score, and controls sit below the writing area in that order.
Writer Pinyin appears only in the definitions panel, with the separate prompt retained as a fallback when definitions are hidden by configuration.

The entire Write card surface is `tappable`, opting out of AnkiMobile's tap-to-answer gestures.
Use Anki's native **Show Answer** control (keep the bottom bar enabled on AnkiMobile).
The template does not emulate a tap zone or grade a card.
Other card types retain their normal tap behaviour.
Hint targets are larger, with a slower stroke animation.
Resizing the Writer updates existing instances without starting the quiz again.

`scripts/card_lifecycle.js` owns each card's global listeners and delayed callbacks, disposing them when Anki replaces the card or leaves the reviewer.
The Writer adapter in `scripts/write/managed_writer.js` also releases quizzes and animations when practice writers or thumbnails are replaced.
It adapts private hooks of the pinned Hanzi Writer 3.7.3, which has no public disposal API; recheck these hooks on library upgrades.

On AnkiMobile, card height subtracts the native reviewer toolbar insets from the full viewport.
It follows orientation and inset changes through CSS, independently of scroll position.
On small viewports the Writer's practice and definitions panes can scroll independently, leaving the score and controls visible.

Without native insets, card height uses the visual viewport and the reviewer's top offset.
On display, resize, and return from the background, five extra measurements over two seconds catch delayed webview layout changes.
Unchanged heights do not rewrite the layout.
Card disposal cancels pending measurements.
Scroll and pinch zoom do not trigger measurements unless the viewport reports a resize at normal scale.
