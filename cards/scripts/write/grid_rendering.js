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

// The written characters appear above the writing field one by one, and larger in the result.
// The stylesheet scales them, so they are drawn only once and at any size.
function drawWrittenCharacters(display) {
  var size = 100;
  var container = document.getElementById("onfinish-character-target-div");
  var columns =
    characters.length > 4
      ? Math.ceil(characters.length / 2)
      : characters.length;
  container.style.setProperty("--columns", columns);
  container.style.setProperty("--rows", Math.ceil(characters.length / columns));

  for (var i = 0; i < characters.length; i++) {
    var span = document.createElement("span");
    span.innerHTML = grid_data;
    span.style.display = display;
    var svg = span.children[0];
    svg.id = "onfinish-grid-background-target" + i;
    svg.setAttribute("viewBox", "0 0 " + size + " " + size);
    container.appendChild(span);
    setStrokeColor(i);
    var writer = createCardWriter(svg.id, characters[i], {
      width: size,
      height: size,
      padding: 7,
      strokeColor: stroke_color,
      outlineColor: outline_color,
      delayBetweenStrokes: 200,
      charDataLoader: bundleCharDataLoader,
    });
    showStrokeOrderOnTap(span, writer);
  }
}
