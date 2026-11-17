/*
 * spec-graveyard Requirements 3 to 6 and 11: the layout, filters, search, keyboard use, the detail
 * panel and polling. Task 1.1 reads the embedded data and records the finding count on the page.
 */
(function () {
  "use strict";
  var data = JSON.parse(document.getElementById("revenant-data").textContent);
  document.getElementById("graveyard").setAttribute("data-findings", String(data.report.findings.length));
})();
