var gridClass = WRITE_SETTINGS.show_grid
  ? "grid-color show-grid"
  : "grid-color";

var grid_data = `<svg xmlns='http://www.w3.org/2000/svg' width='100%' height='100%' class='${gridClass}' id='grid-background-target'><g id="char_grid"><line x1='0' y1='0' x2='100%' y2='100%' /><line x1='100%' y1='0' x2='0' y2='100%' /><line x1='50%' y1='0' x2='50%' y2='100%' /><line x1='0' y1='50%' x2='100%' y2='50%' /></g></svg>`;

function showStrokeOrderOnTap(element, writer) {
  element.title = "Show stroke order";
  element.addEventListener("click", function () {
    writer.animateCharacter();
  });
}

function generateHanziOnFinishQuiz(style = "none", finish = false) {
  var drawGrid = document.getElementById("onfinish-character-target-div");
  if (!drawGrid) {
    return;
  }
  disposeWriters(thumbnailWriters);
  drawGrid.innerHTML = "";
  var size = finish ? 72 : 32;

  for (var i = 0; i < characters.length; i++) {
    var hanzi = characters[i];
    var span = document.createElement("span");
    span.innerHTML = grid_data;
    span.children[0].id = "onfinish-grid-background-target" + i;
    span.style.display = style;
    drawGrid.appendChild(span);
    setStrokeColor(i);
    var writer = createCardWriter(
      "onfinish-grid-background-target" + i,
      hanzi,
      {
        width: size,
        height: size,
        padding: 5,
        strokeColor: stroke_color,
        outlineColor: outline_color,
        delayBetweenStrokes: 200,
        charDataLoader: bundleCharDataLoader,
      },
    );
    thumbnailWriters.push(writer);
    showStrokeOrderOnTap(span, writer);
  }
}
