  // Hanzi Writer needs plain color values, so read them from the stylesheet.
  function cssColor(name) {
    return getComputedStyle(document.querySelector(".hanzi-screen")).getPropertyValue(name).trim();
  }

  var stroke_color = cssColor("--stroke");
  var outline_color = cssColor("--outline");
  var drawing_color = cssColor("--drawing");

  // The definitions start with the word in its tone colors: one element per character, and plain text for punctuation.
  var coloredWord = document.getElementById("char-sim-id");
  var characterTones = Array.from(coloredWord.childNodes).flatMap(function (node) {
    return node.textContent.split("").map(function () {
      return node.className || "tone0";
    });
  });

  function applyToneColors() {
    document.getElementById("char_sim").innerHTML = coloredWord.innerHTML.trim();
    document.getElementById("char_pinyin").innerHTML = Array.from(
      document.querySelectorAll("#char_meaning > .pinYinWrapper"),
      function (reading) {
        return reading.outerHTML;
      },
    ).join(" / ");
  }

  function setStrokeColor(i) {
    if (!WRITE_SETTINGS.stroke_tone_color) return;
    var tone = characterTones[i];
    stroke_color = cssColor(tone === "tone0" ? "--stroke" : tone.replace("tone", "--tone-"));
    drawing_color = stroke_color;
  }

  applyToneColors();
