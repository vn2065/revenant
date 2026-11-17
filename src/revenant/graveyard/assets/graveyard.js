/*
 * spec-graveyard Requirements 1 and 12.2: one headstone for each finding, its status word, and the
 * start offset of a wandering ghost. Task 2.1 draws the headstones in one list. Grouping (task 2.3),
 * the detail panel (task 2.4) and the keyboard (task 2.5) follow.
 */
(function () {
  "use strict";

  /* Static drawings. Only fixed markup goes through innerHTML; finding text is set with textContent. */
  var ART = {
    ALIVE:
      '<svg class="art-svg" viewBox="0 0 96 120" aria-hidden="true" focusable="false">' +
      '<path class="stone-body" d="M16 110 V46 Q16 8 48 8 Q80 8 80 46 V110 Z"/>' +
      "</svg>",
    HAUNTED:
      '<svg class="art-svg" viewBox="0 0 96 120" aria-hidden="true" focusable="false">' +
      '<path class="stone-body" d="M16 110 V46 Q16 8 48 8 Q80 8 80 46 V110 Z"/>' +
      '<g class="ghost"><path class="ghost-body" d="M30 70 Q30 44 48 44 Q66 44 66 70 V96 L59 88 L52 96 L48 88 L44 96 L37 88 L30 96 Z"/></g>' +
      "</svg>",
    DEAD:
      '<svg class="art-svg" viewBox="0 0 96 120" aria-hidden="true" focusable="false">' +
      '<rect class="soil" x="6" y="106" width="84" height="10"/>' +
      '<rect class="grave" x="14" y="100" width="68" height="12"/>' +
      '<path class="stone-body" d="M16 100 V46 Q16 8 48 8 Q80 8 80 46 V100 Z"/>' +
      '<path class="crack" d="M44 14 L50 34 L42 48 L52 66 L46 84"/>' +
      "</svg>",
    GHOST:
      '<svg class="art-svg" viewBox="0 0 96 120" aria-hidden="true" focusable="false">' +
      '<path class="spirit-body" d="M16 70 Q16 26 48 26 Q80 26 80 70 V98 L70 88 L60 98 L48 88 L36 98 L26 88 L16 98 Z"/>' +
      "</svg>"
  };

  /* FNV-1a, 32 bits, over the UTF-8 bytes of the finding ID. The result is in the range 0 to 0.999. */
  function wanderOffset(text) {
    var bytes = new TextEncoder().encode(text);
    var hash = 0x811c9dc5;
    for (var index = 0; index < bytes.length; index += 1) {
      hash = (hash ^ bytes[index]) >>> 0;
      hash = Math.imul(hash, 0x01000193) >>> 0;
    }
    return (hash % 1000) / 1000;
  }

  function headstone(finding) {
    var button = document.createElement("button");
    button.type = "button";
    button.className = "headstone status-" + finding.status.toLowerCase() + " severity-" + finding.severity;
    button.setAttribute("data-id", finding.id);
    button.style.setProperty("--wander-offset", String(wanderOffset(finding.id)));

    var art = document.createElement("span");
    art.className = "art";
    art.innerHTML = ART[finding.status];

    var word = document.createElement("span");
    word.className = "status-word";
    word.textContent = finding.status;

    var subject = document.createElement("span");
    subject.className = "subject";
    subject.textContent = finding.subject;

    button.append(art, word, subject);
    return button;
  }

  var data = JSON.parse(document.getElementById("revenant-data").textContent);
  var list = document.createElement("div");
  list.className = "headstones";
  data.report.findings.forEach(function (finding) {
    list.appendChild(headstone(finding));
  });
  document.getElementById("graveyard").appendChild(list);
})();
