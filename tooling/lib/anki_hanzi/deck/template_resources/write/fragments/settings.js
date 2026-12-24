  window.HANZI_CARD_SETTINGS = __HANZI_CARD_SETTINGS__;

  var WRITE_SETTINGS = window.HANZI_CARD_SETTINGS;
  var characters = "";

  /* __SHARED_VISIBILITY__ */

  // Definitions may contain the characters to write, such as "abbr. for 企业" for 企.
  // The stylesheet hides them until writing is complete.
  function markAnswerCharacters() {
    var hanzi = characters.match(/\p{Script=Han}/gu);
    if (!hanzi) return;

    var answerPattern = new RegExp("([" + hanzi.join("") + "])", "u");
    document.querySelectorAll("#char_meaning > ul").forEach(function (list) {
      var walker = document.createTreeWalker(list, NodeFilter.SHOW_TEXT);
      var textNodes = [];
      while (walker.nextNode()) textNodes.push(walker.currentNode);

      textNodes.forEach(function (node) {
        var parts = node.data.split(answerPattern);
        if (parts.length === 1) return;
        var nodes = parts.map(function (part, index) {
          if (index % 2 === 0) return part;
          var span = document.createElement("span");
          span.className = "answer-character";
          span.textContent = part;
          return span;
        });
        node.replaceWith.apply(node, nodes);
      });
    });
  }

  function initWriteSettings() {
    var isAnswer = !!document.getElementById("back");
    showHide("#char_pinyin", WRITE_SETTINGS.show_pinyin, "block");
    showHide("#char_meaning", WRITE_SETTINGS.show_meaning, "block");
    showHide("#char_sim", isAnswer, "block");
    showHide(".pinYinWrapper", WRITE_SETTINGS.show_pinyin);
    showHide("#char-sim-id", isAnswer);

    characters = document.getElementById("char_sim").textContent;
    if (!isAnswer) markAnswerCharacters();
  }

  /* __SHARED_SIDEBAR__ */

  initWriteSettings();
