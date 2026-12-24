  // Tapping a character inside the definitions shows its own dictionary entry.
  (function (cardRuntime) {
    var popup = null;

    function closePopup() {
      if (!popup) return;
      popup.remove();
      popup = null;
      document.querySelectorAll(".popup-character").forEach(function (element) {
        element.classList.remove("popup-character");
      });
    }

    // On the front of a Write card, an entry could give away the answer.
    function isAnswerVisible() {
      return !document.querySelector(".hanzi-write:not(.writer-complete)") || !!document.getElementById("back");
    }

    function openPopup(character) {
      var forms = window.hanziCharacterMeanings[character.textContent];
      if (!forms) return;
      var matchingForms = forms.filter(function (form) {
        return form.readings.includes(character.dataset.pinyin);
      });
      // Neutral tones inside words often have no entry of their own.
      if (!matchingForms.length) matchingForms = forms;

      popup = document.createElement("div");
      popup.className = "meaning-card character-popup tappable";
      popup.innerHTML = matchingForms.map(function (form) { return form.html; }).join("");
      document.querySelector(".hanzi-screen").appendChild(popup);
      character.classList.add("popup-character");
      placePopup(character.getBoundingClientRect());
    }

    function placePopup(anchor) {
      var margin = 8;
      var left = Math.min(anchor.left, window.innerWidth - popup.offsetWidth - margin);
      var top = anchor.bottom + margin;
      if (top + popup.offsetHeight > window.innerHeight - margin) {
        top = anchor.top - popup.offsetHeight - margin;
      }
      popup.style.left = Math.max(margin, left) + "px";
      popup.style.top = Math.max(margin, top) + "px";
    }

    cardRuntime.listen(document, "click", function (event) {
      var character = event.target.closest("#char_meaning [data-pinyin]");
      var wasOpen = character && character.classList.contains("popup-character");
      closePopup();
      if (character && !wasOpen && isAnswerVisible()) openPopup(character);
    });
    cardRuntime.listen(document.getElementById("char_meaning"), "scroll", closePopup);
    cardRuntime.listen(window, "resize", closePopup);
  })(window.hanziCardRuntime);
