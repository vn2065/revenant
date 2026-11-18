/*
 * spec-graveyard Requirements 1 to 7, 12.2, 17, 18 and 19: plots and signs, stones by kind, the
 * headline and tally, filters, search, the keyboard, the drawer, copy actions and, in live mode,
 * Resurrect. Ported from reference/graveyard-prototype.html. The data comes from the element with
 * id revenant-data; no other data is read.
 */
(function () {
  "use strict";

  var data = JSON.parse(document.getElementById("revenant-data").textContent);
  var live = data.live === true;
  var messages = data.messages || {};
  var report = data.report;
  var reduced = window.matchMedia("(prefers-reduced-motion: reduce)");

  var WORDS = { ALIVE: "Alive", HAUNTED: "Haunted", DEAD: "Dead", GHOST: "Ghost" };
  var COLOURS = { ALIVE: "var(--lichen)", HAUNTED: "var(--ecto)", DEAD: "var(--oxblood)", GHOST: "var(--wisp)" };
  var RANK = { DEAD: 0, HAUNTED: 1, ALIVE: 2, GHOST: 3 };
  var SEVERITY = { high: 0, medium: 1, low: 2, none: 3 };
  var GLYPH = { function: "\u0192", method: "\u0192", class: "C", model: "{ }", requirement: "\u00a7" };
  var SHAPE = {
    function: "M6 92 V30 A28 28 0 0 1 62 30 V92 Z",
    method: "M6 92 V30 A28 28 0 0 1 62 30 V92 Z",
    class: "M4 92 V18 L10 10 H58 L64 18 V92 Z",
    model: "M4 92 V18 L10 10 H58 L64 18 V92 Z",
    requirement: "M14 92 V58 Q14 50 22 50 H46 Q54 50 54 58 V92 Z"
  };
  var POLL_MS = 2000; /* Requirement 11.1 */
  var RELEASE_MS = 300; /* the ectoplasm lifts away from the haunted stone */
  var RISE_MS = 500; /* then the stone settles, ALIVE: 0.8 s in all (Requirement 15.2) */
  var NUMBERS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];

  var state = { showAlive: true, query: "", status: "", spec: "", open: null, opener: null, direction: "code", selected: null };

  function items() {
    return report.findings;
  }

  function find(id) {
    return items().find(function (finding) {
      return finding.id === id;
    });
  }

  function esc(text) {
    return String(text).replace(/[&<>"']/g, function (character) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[character];
    });
  }

  function ticks(text) {
    return esc(text).replace(/`([^`]+)`/g, "<code>$1</code>");
  }

  /* Names break only after an underscore (Requirement 18.2). */
  function nameHTML(text) {
    return esc(text).replace(/_/g, "_<wbr>");
  }

  /* A long name with no underscore cannot break, so it takes a smaller size instead of clipping (Requirement 18.5). */
  function nameSize(text) {
    if (text.indexOf("_") !== -1) {
      return "";
    }
    if (text.length > 20) {
      return " len-xlong";
    }
    return text.length > 14 ? " len-long" : "";
  }

  function requirementParts(id) {
    return id.replace("REQ-", "").split(".").map(Number);
  }

  function compareRequirements(first, second) {
    var a = requirementParts(first);
    var b = requirementParts(second);
    for (var index = 0; index < Math.max(a.length, b.length); index += 1) {
      var difference = (a[index] || 0) - (b[index] || 0);
      if (difference !== 0) {
        return difference;
      }
    }
    return 0;
  }

  /* FNV-1a, 32 bits, over the UTF-8 bytes of the finding ID. The result is in the range 0 to 0.999. */
  function offsetOf(text) {
    var bytes = new TextEncoder().encode(text);
    var hash = 0x811c9dc5;
    for (var index = 0; index < bytes.length; index += 1) {
      hash = (hash ^ bytes[index]) >>> 0;
      hash = Math.imul(hash, 0x01000193) >>> 0;
    }
    return (hash % 1000) / 1000;
  }

  function plotsOf(list) {
    var plots = {};
    list.forEach(function (finding) {
      if (finding.status === "GHOST") {
        return;
      }
      var lowest = finding.requirement_ids.slice().sort(compareRequirements)[0];
      var number = requirementParts(lowest)[0];
      var key = finding.spec + "/REQ-" + number;
      if (!plots[key]) {
        plots[key] = { key: key, spec: finding.spec, number: number, items: [] };
      }
      plots[key].items.push(finding);
    });
    return Object.keys(plots).map(function (key) {
      var plot = plots[key];
      plot.worst = Math.min.apply(null, plot.items.map(function (finding) {
        return RANK[finding.status];
      }));
      plot.severity = Math.min.apply(null, plot.items.map(function (finding) {
        return SEVERITY[finding.severity];
      }));
      return plot;
    });
  }

  /* Problems first: the worst status, then the highest severity, then the numeric requirement ID (Requirement 4.2). */
  function problemsFirst(first, second) {
    return first.worst - second.worst || first.severity - second.severity || first.number - second.number;
  }

  /* One section per spec, headed by its name, in name order (Requirement 4.1). */
  function sectionsHTML(list) {
    var bySpec = {};
    plotsOf(list).forEach(function (plot) {
      bySpec[plot.spec] = (bySpec[plot.spec] || []).concat([plot]);
    });
    /* Sections sort problems first: by their worst plot, then the highest severity among their plots, then by name. */
    function sectionRank(spec) {
      return {
        worst: Math.min.apply(null, bySpec[spec].map(function (plot) { return plot.worst; })),
        severity: Math.min.apply(null, bySpec[spec].map(function (plot) { return plot.severity; }))
      };
    }
    return Object.keys(bySpec).sort(function (first, second) {
      var a = sectionRank(first);
      var b = sectionRank(second);
      return a.worst - b.worst || a.severity - b.severity || (first < second ? -1 : first > second ? 1 : 0);
    }).map(function (spec, index) {
      var plotList = bySpec[spec].sort(problemsFirst);
      return (
        '<section class="spec" aria-labelledby="spec-heading-' + index + '">' +
        '<h2 class="spec-name" id="spec-heading-' + index + '">' + esc(spec) + "</h2>" +
        '<div class="spec-plots">' + plotList.map(plotHTML).join("") + "</div></section>"
      );
    }).join("");
  }

  function orderWithin(list) {
    return list.slice().sort(function (first, second) {
      return (
        RANK[first.status] - RANK[second.status] ||
        SEVERITY[first.severity] - SEVERITY[second.severity] ||
        (first.subject < second.subject ? -1 : first.subject > second.subject ? 1 : 0)
      );
    });
  }

  function stoneSVG(finding) {
    var moss = finding.status === "ALIVE" ? '<ellipse class="moss" cx="18" cy="91" rx="10" ry="2.5"/><ellipse class="moss" cx="50" cy="91.5" rx="7" ry="2"/>' : "";
    var crack = finding.status === "DEAD" ? '<path class="crack" d="M36 14 L30 34 L39 48 L31 66 L37 84"/>' : "";
    var glyphY = finding.kind === "requirement" ? 76 : 52;
    return (
      '<svg width="68" height="94" viewBox="0 0 68 94" aria-hidden="true" focusable="false">' +
      '<path class="slab" d="' + SHAPE[finding.kind] + '"/>' +
      '<text class="glyph" x="34" y="' + glyphY + '">' + GLYPH[finding.kind] + "</text>" +
      moss +
      crack +
      "</svg>"
    );
  }

  function graveHTML(finding, index) {
    var classes = ["grave", "status-" + finding.status.toLowerCase()];
    if (finding.status === "HAUNTED") {
      classes.push("sev-" + finding.severity);
    }
    var label = finding.subject + ": " + WORDS[finding.status].toLowerCase() + ", " + finding.kind;
    if (finding.status === "HAUNTED" || finding.status === "DEAD") {
      label += ", " + finding.severity + " severity";
    }
    return (
      '<button type="button" class="' + classes.join(" ") + '" style="--i:' + index + ";--offset:" + offsetOf(finding.id) + '" data-id="' + esc(finding.id) + '" aria-label="' + esc(label) + '">' +
      (finding.status === "HAUNTED" ? '<span class="ecto" aria-hidden="true"></span>' : "") +
      stoneSVG(finding) +
      (finding.status === "DEAD" ? '<span class="pit" aria-hidden="true"></span>' : "") +
      '<span class="name' + nameSize(finding.subject) + '">' + nameHTML(finding.subject) + "</span>" +
      '<span class="status-word' + (finding.status === "ALIVE" ? " visually-hidden" : "") + '">' + WORDS[finding.status] + "</span></button>"
    );
  }

  function wispHTML(finding) {
    var claims = finding.requirement_ids.join(", ");
    return (
      '<button type="button" class="grave wisp status-ghost" style="--offset:' + offsetOf(finding.id) + '" data-id="' + esc(finding.id) +
      '" aria-label="' + esc(finding.subject + ": ghost, claims " + claims) + '">' +
      '<span class="orb" aria-hidden="true"></span>' +
      '<span><span class="name">' + nameHTML(finding.subject) + "<small>claims " + esc(claims) + "</small></span>" +
      '<span class="status-word">' + WORDS.GHOST + "</span></span></button>"
    );
  }

  function plotHTML(plot) {
    var title = (report.requirement_titles || {})[plot.key];
    var stones = orderWithin(plot.items).map(graveHTML).join("");
    return (
      '<div class="plot" data-plot="' + esc(plot.key) + '">' +
      '<div class="plot-stones">' + stones + "</div>" +
      '<div class="ground" aria-hidden="true"></div>' +
      '<div class="sign"><b>REQ-' + plot.number + "</b>" + (title ? "<span>" + esc(title) + "</span>" : "") +
      (isEnforced(plot.key) ? '<em class="seal"><i class="seal-ring" aria-hidden="true"></i>Enforced</em>' : "") +
      "</div></div>"
    );
  }

  /* Requirement-level findings are "requirements"; every other kind is an "interface" (Requirement 19.5). */
  function nounOf(finding) {
    return finding.kind === "requirement" ? "requirement" : "interface";
  }

  function headline() {
    if (report.errors && report.errors.length) {
      return "The scan has errors, so no findings are shown.";
    }
    var groups = {};
    var ghosts = 0;
    items().forEach(function (finding) {
      if (finding.status === "GHOST") {
        ghosts += 1;
      } else if (finding.status === "HAUNTED" || finding.status === "DEAD") {
        var key = finding.status + "|" + nounOf(finding);
        groups[key] = (groups[key] || 0) + 1;
      }
    });
    var clauses = [];
    var stated = null;
    ["HAUNTED", "DEAD"].forEach(function (status) {
      ["interface", "requirement"].forEach(function (noun) {
        var count = groups[status + "|" + noun] || 0;
        if (count) {
          var verb = count === 1 ? " is " : " are ";
          var plural = count === 1 ? noun : noun + "s";
          /* the noun is stated once: a later clause with the same noun drops it (Requirement 19.5) */
          clauses.push(stated === noun ? word(count) + verb + status.toLowerCase() : word(count) + " " + plural + verb + status.toLowerCase());
          stated = noun;
        }
      });
    });
    if (ghosts) {
      clauses.push(word(ghosts) + (ghosts === 1 ? " ghost wanders" : " ghosts wander") + " outside the fence");
    }
    if (clauses.length === 0) {
      return "Everything is alive. Rest easy.";
    }
    var sentence = clauses.length === 1 ? clauses[0] : clauses.slice(0, -1).join(", ") + (clauses.length === 2 ? " and " : ", and ") + clauses[clauses.length - 1];
    return sentence.charAt(0).toUpperCase() + sentence.slice(1) + ".";
  }

  function word(count) {
    return count <= 10 ? NUMBERS[count] : String(count);
  }

  function countsOf() {
    var counts = { ALIVE: 0, HAUNTED: 0, DEAD: 0, GHOST: 0 };
    items().forEach(function (finding) {
      counts[finding.status] += 1;
    });
    return counts;
  }

  /* The tally numbers are built once, so that their changes can be tweened. */
  function buildTally() {
    var line = document.getElementById("tally");
    line.innerHTML =
      ["ALIVE", "HAUNTED", "DEAD", "GHOST"]
        .map(function (status) {
          return '<span><i style="background:' + COLOURS[status] + '"></i><b data-count="' + status + '">0</b> ' + WORDS[status].toLowerCase() + "</span>";
        })
        .join("") +
      '<span class="enforced-tally" id="enforced-tally" hidden><i class="seal-ring" aria-hidden="true"></i><b data-count="ENFORCED">0</b> enforced</span>';
  }

  /* Contracts (contracts Requirement 7): the criteria that a runtime contract enforces. */
  function enforced() {
    return report.enforced || [];
  }

  function enforcedCriteria() {
    var ids = [];
    enforced().forEach(function (item) {
      if (ids.indexOf(item.requirement_id) === -1) {
        ids.push(item.requirement_id);
      }
    });
    return ids;
  }

  function isEnforced(plotKey) {
    return enforced().some(function (item) {
      return item.requirement_id === plotKey || item.requirement_id.indexOf(plotKey + ".") === 0;
    });
  }

  function contractsOf(finding) {
    if (!finding.code_location) {
      return [];
    }
    return enforced().filter(function (item) {
      return item.subject === finding.subject && item.location.file === finding.code_location.file;
    });
  }

  /* The untraced count is a disclosure: a button that opens the list of IDs (Requirements 3.5 and 20.2). */
  function buildUntraced() {
    document.getElementById("untraced").innerHTML =
      '<button type="button" class="disclosure" id="untraced-toggle" aria-expanded="false" aria-controls="untraced-list">Untraced: <b data-count="UNTRACED">0</b> <span id="untraced-word">requirements</span></button>' +
      '<ul class="untraced-list" id="untraced-list" hidden></ul>';
    document.getElementById("untraced-toggle").addEventListener("click", function (event) {
      var open = event.currentTarget.getAttribute("aria-expanded") !== "true";
      event.currentTarget.setAttribute("aria-expanded", String(open));
      document.getElementById("untraced-list").hidden = !open;
    });
  }

  function setCount(element, value, animate) {
    var from = Number(element.textContent) || 0;
    if (!animate || reduced.matches || from === value) {
      element.textContent = String(value);
      return;
    }
    var started = performance.now();
    function frame(now) {
      var progress = Math.min(1, (now - started) / 400);
      element.textContent = String(Math.round(from + (value - from) * progress));
      if (progress < 1) {
        requestAnimationFrame(frame);
      }
    }
    requestAnimationFrame(frame);
  }

  function updateHeader(animate) {
    var counts = countsOf();
    document.getElementById("epitaph").textContent = headline();
    Object.keys(counts).forEach(function (status) {
      setCount(document.querySelector('[data-count="' + status + '"]'), counts[status], animate);
    });
    setCount(document.querySelector('[data-count="UNTRACED"]'), report.summary.untraced, animate);
    var enforcedCount = enforcedCriteria().length;
    document.getElementById("enforced-tally").hidden = enforcedCount === 0;
    setCount(document.querySelector('[data-count="ENFORCED"]'), enforcedCount, animate);
    document.getElementById("untraced-word").textContent = report.summary.untraced === 1 ? "requirement" : "requirements";
    document.getElementById("untraced-list").innerHTML = (report.summary.untraced_requirements || []).map(function (id) {
      return "<li>" + esc(id) + "</li>";
    }).join("");
  }

  function visibleStones() {
    return Array.prototype.slice.call(document.querySelectorAll(".grave")).filter(function (element) {
      return !element.classList.contains("filtered");
    });
  }

  function applyFilters() {
    var query = state.query.trim().toLowerCase();
    var shown = 0;
    document.querySelectorAll(".grave").forEach(function (element) {
      var finding = find(element.dataset.id);
      var haystack = (finding.subject + " " + finding.requirement_ids.join(" ") + " " + finding.id + " " + (finding.code_location ? finding.code_location.file : "")).toLowerCase();
      var hidden =
        (!state.showAlive && finding.status === "ALIVE") ||
        (state.status !== "" && finding.status !== state.status) ||
        (state.spec !== "" && finding.spec !== state.spec) ||
        (query !== "" && haystack.indexOf(query) === -1);
      element.classList.toggle("filtered", hidden);
      if (!hidden) {
        shown += 1;
      }
    });
    document.querySelectorAll(".plot").forEach(function (plot) {
      plot.classList.toggle("filtered", plot.querySelector(".grave:not(.filtered)") === null);
    });
    document.getElementById("count").textContent = shown + " of " + items().length + " findings shown";
    rovingFocus();
  }

  /* One stone or wisp is in the tab order. The arrow keys move it through the visible ones. */
  function rovingFocus() {
    var stones = visibleStones();
    var selected = stones.find(function (element) {
      return element.dataset.id === state.selected;
    }) || stones[0];
    document.querySelectorAll(".grave").forEach(function (element) {
      element.tabIndex = element === selected ? 0 : -1;
    });
    state.selected = selected ? selected.dataset.id : null;
  }

  /* A scan with errors shows the errors in place of the findings, as the CLI does (Requirement 11.6). */
  function errorsHTML() {
    return (
      '<div class="scan-errors" role="alert"><p>Revenant could not read the project. Fix these, and the graveyard comes back on its own.</p><ul>' +
      report.errors.map(function (error) {
        var where = error.location ? error.location.file + ":" + error.location.line : "";
        return "<li>" + (where ? "<code>" + esc(where) + "</code> " : "") + ticks(error.message) + "</li>";
      }).join("") +
      "</ul></div>"
    );
  }

  function render(entrance) {
    var plots = document.getElementById("plots");
    plots.innerHTML = report.errors && report.errors.length ? errorsHTML() : sectionsHTML(items());
    var ghosts = items().filter(function (finding) {
      return finding.status === "GHOST";
    });
    document.getElementById("wisps").innerHTML = ghosts.length ? ghosts.map(wispHTML).join("") : '<p class="empty-fence">No ghosts tonight.</p>';
    document.getElementById("graveyard-yard").classList.toggle("no-ghosts", ghosts.length === 0);
    document.getElementById("graveyard-yard").classList.toggle("settled", !entrance);
    applyFilters();
  }

  function diffHTML(text) {
    return text
      .split("\n")
      .filter(function (line, index, lines) {
        return !(index === lines.length - 1 && line === "");
      })
      .map(function (line) {
        var kind = /^(\+\+\+|---|@@)/.test(line) ? "meta" : line.charAt(0) === "+" ? "add" : line.charAt(0) === "-" ? "del" : "";
        return '<div class="' + kind + '">' + (esc(line) || " ") + "</div>";
      })
      .join("");
  }

  function drawerHTML(finding) {
    var reqs = finding.requirement_ids.join(", ");
    var detail = finding.status === "ALIVE" || finding.severity === "none" ? "" : ", " + finding.severity + " severity";
    var body =
      '<button type="button" class="close" id="d-close" aria-label="Close">\u2715</button>' +
      '<div class="state"><i style="background:' + COLOURS[finding.status] + '"></i>' + WORDS[finding.status] + detail + "</div>" +
      '<h2 id="d-title">' + nameHTML(finding.subject) + "</h2>" +
      '<p class="where">' + (finding.status === "GHOST" ? "Claims " : "Implements ") + esc(reqs) + (finding.spec ? " in " + esc(finding.spec) : "") + "</p>";
    var sentences = messages[finding.id] || [];
    if (finding.status === "HAUNTED" && sentences.length) {
      body += "<h3>What drifted</h3><ul class=\"changes\">" + sentences.map(function (sentence) {
        return "<li>" + ticks(sentence) + "</li>";
      }).join("") + "</ul>";
    }
    if (finding.hint) {
      body += "<h3>What to do</h3><p class=\"hint\">" + ticks(finding.hint) + "</p>";
    }
    body += "<h3>Where</h3><div class=\"locs\">";
    if (finding.spec_location) {
      body += "<span>Spec</span><code>" + esc(finding.spec_location.file) + ":" + finding.spec_location.line + "</code>";
    }
    if (finding.code_location) {
      body += "<span>Code</span><code>" + esc(finding.code_location.file) + ":" + finding.code_location.line + "</code>";
    }
    body += "</div>";
    var contracts = contractsOf(finding);
    if (contracts.length) {
      body += '<h3>Contracts</h3><ul class="contracts">' + contracts.map(function (item) {
        return "<li>" + (item.kind === "requires" ? "Precondition" : "Postcondition") + " enforces <code>" + esc(item.requirement_id) + "</code></li>";
      }).join("") + "</ul>";
    }
    if (finding.status === "HAUNTED" && finding.fixes.length) {
      body +=
        "<h3>Bring it back</h3>" +
        '<div class="choice" role="group" aria-label="Which side is right?">' +
        '<button type="button" data-direction="code" aria-pressed="true">Update code<small>The spec is right</small></button>' +
        '<button type="button" data-direction="spec" aria-pressed="false">Update spec<small>The code is right</small></button>' +
        "</div>" +
        '<div class="diff" id="d-diff"></div>' +
        '<div class="notes" id="d-notes"></div>' +
        '<p class="command" id="d-command"></p>' +
        '<div class="actions">' +
        (live
          ? '<button type="button" class="primary" id="d-resurrect">Resurrect</button>'
          : '<button type="button" class="ghostbtn" id="d-copy-command">Copy command</button>' +
            '<button type="button" class="ghostbtn" id="d-copy-diff">Copy diff</button>') +
        "</div>";
    }
    return body;
  }

  function proposalFor(finding) {
    return finding.fixes.find(function (fix) {
      return fix.direction === state.direction;
    });
  }

  function showDirection(finding) {
    var fix = proposalFor(finding);
    if (!fix) {
      return;
    }
    document.getElementById("d-diff").innerHTML = diffHTML(fix.diff);
    document.getElementById("d-notes").innerHTML = fix.notes.map(function (note) {
      return "<p>" + ticks(note) + "</p>";
    }).join("");
    document.getElementById("d-command").innerHTML = "<code>revenant fix " + esc(finding.id) + " --direction " + state.direction + " --apply</code>";
    document.querySelectorAll("#drawer .choice button").forEach(function (button) {
      button.setAttribute("aria-pressed", String(button.dataset.direction === state.direction));
    });
  }

  function openDrawer(id, opener) {
    var finding = find(id);
    if (!finding) {
      return;
    }
    state.open = id;
    state.opener = opener;
    var drawer = document.getElementById("drawer");
    drawer.innerHTML = drawerHTML(finding);
    drawer.classList.add("open");
    document.getElementById("veil").classList.add("open");
    drawer.focus();
    document.getElementById("d-close").addEventListener("click", closeDrawer);
    if (finding.status === "HAUNTED" && finding.fixes.length) {
      document.querySelectorAll("#drawer .choice button").forEach(function (button) {
        button.addEventListener("click", function () {
          state.direction = button.dataset.direction;
          showDirection(finding);
        });
      });
      showDirection(finding);
      bindActions(finding);
    }
  }

  function bindActions(finding) {
    if (live) {
      document.getElementById("d-resurrect").addEventListener("click", function (event) {
        resurrect(finding, event.currentTarget);
      });
      return;
    }
    document.getElementById("d-copy-command").addEventListener("click", function () {
      copy("revenant fix " + finding.id + " --direction " + state.direction + " --apply", "Command");
    });
    document.getElementById("d-copy-diff").addEventListener("click", function () {
      copy(proposalFor(finding).diff, "Diff");
    });
  }

  function closeDrawer() {
    document.getElementById("drawer").classList.remove("open");
    document.getElementById("veil").classList.remove("open");
    state.open = null;
    if (state.opener && document.contains(state.opener)) {
      state.opener.focus();
    }
  }

  function copy(text, label) {
    if (!navigator.clipboard || !navigator.clipboard.writeText) {
      toast("The clipboard is not available here. The text is on the page.");
      return;
    }
    navigator.clipboard.writeText(text).then(
      function () {
        toast(label + " copied.");
      },
      function () {
        toast("The clipboard refused the copy. The text is on the page.");
      }
    );
  }

  /* Live mode only: the server applies the fix and returns the rescanned report (Requirement 10.1). */
  function resurrect(finding, button) {
    button.disabled = true;
    fetch("/api/fix", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Revenant-Token": data.token },
      body: JSON.stringify({ finding_id: finding.id, direction: state.direction, version: data.version })
    })
      .then(function (response) {
        return response.json().then(function (body) {
          return { ok: response.ok, status: response.status, body: body };
        });
      })
      .then(function (result) {
        if (!result.ok || !result.body.report) {
          toast(refusal(result));
          button.disabled = false;
          if (result.status === 409) {
            closeDrawer();
            refreshNow().catch(function () {
              /* the next poll tries again */
            });
          }
          return;
        }
        var direction = state.direction;
        var stone = stoneFor(finding.id);
        closeDrawer();
        var swap = function () {
          applyReport(result.body);
          var now = find(finding.id);
          if (now && now.status === "ALIVE") {
            toast(finding.subject + " is alive again. " + (direction === "code" ? "The code" : "The spec") + " was updated.");
          }
        };
        if (stone && !reduced.matches) {
          stone.classList.add("releasing");
          setTimeout(swap, RELEASE_MS);
        } else {
          swap();
        }
      })
      .catch(function () {
        toast("The fix did not reach the server.");
        button.disabled = false;
      });
  }

  function refusal(result) {
    if (result.status === 409) {
      return "The files changed since this page last scanned. The graveyard now shows them as they are.";
    }
    if (result.status === 403) {
      return "The server refused the request.";
    }
    return result.body.message || "The fix could not be applied.";
  }

  function stoneFor(id) {
    return document.querySelector('.grave[data-id="' + CSS.escape(id) + '"]');
  }

  /* Live mode: take a rescanned report. Findings whose status changed are animated; the rest stay as they are (Requirement 11.5). */
  function applyReport(next) {
    var before = {};
    items().forEach(function (finding) {
      before[finding.id] = finding.status;
    });
    report = next.report;
    messages = next.messages || {};
    data.version = next.version;
    if (state.open !== null) {
      var open = find(state.open);
      if (!open || open.status !== before[state.open]) {
        closeDrawer();
      }
    }
    fillSelects();
    document.getElementById("status-filter").value = state.status;
    document.getElementById("spec-filter").value = state.spec;
    updateHeader(true);
    render(false);
    items().forEach(function (finding) {
      if (before[finding.id] === undefined || before[finding.id] === finding.status) {
        return;
      }
      var stone = stoneFor(finding.id);
      if (!stone || reduced.matches) {
        return;
      }
      var effect = finding.status === "ALIVE" ? "rising" : "changed";
      stone.classList.add(effect);
      setTimeout(function () {
        stone.classList.remove(effect);
      }, RISE_MS);
    });
  }

  /* Live mode: ask whether any project file changed, and fetch the report only when it did (Requirements 11.1 to 11.4). */
  var lastStamp = null;
  var polling = false;

  function getJSON(url) {
    return fetch(url, { cache: "no-store" }).then(function (response) {
      if (!response.ok) {
        throw new Error(url + " answered " + response.status);
      }
      return response.json();
    });
  }

  function refreshNow() {
    return getJSON("/api/report").then(function (next) {
      if (next.version !== data.version) {
        applyReport(next);
      }
    });
  }

  function poll() {
    if (polling) {
      return;
    }
    polling = true;
    getJSON("/api/layout")
      .then(function (body) {
        if (body.stamp === lastStamp) {
          return null;
        }
        lastStamp = body.stamp;
        return refreshNow();
      })
      .catch(function () {
        /* The server may be restarting; the next poll tries again. */
      })
      .then(function () {
        polling = false;
      });
  }

  function startPolling() {
    setInterval(function () {
      if (!document.hidden) {
        poll();
      }
    }, POLL_MS);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) {
        poll();
      }
    });
    poll();
  }

  var toastTimer = null;
  function toast(message) {
    var element = document.getElementById("toast");
    element.textContent = message;
    element.classList.add("show");
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () {
      element.classList.remove("show");
    }, 3200);
  }

  /* Move from the stone that has focus, so the arrow keys follow the reader's position. */
  function moveSelection(from, step) {
    var stones = visibleStones();
    if (stones.length === 0) {
      return;
    }
    var index = stones.indexOf(from);
    var next = stones[(Math.max(index, 0) + step + stones.length) % stones.length];
    state.selected = next.dataset.id;
    rovingFocus();
    next.focus();
  }

  function bindControls() {
    var yard = document.getElementById("graveyard-yard");
    yard.addEventListener("click", function (event) {
      var stone = event.target.closest(".grave");
      if (stone) {
        openDrawer(stone.dataset.id, stone);
      }
    });
    yard.addEventListener("keydown", function (event) {
      if (event.target.classList && event.target.classList.contains("grave") && (event.key === "ArrowDown" || event.key === "ArrowUp")) {
        event.preventDefault();
        moveSelection(event.target, event.key === "ArrowDown" ? 1 : -1);
      }
    });
    document.addEventListener("keydown", function (event) {
      var tag = document.activeElement ? document.activeElement.tagName : "";
      if (event.key === "Escape" && state.open !== null) {
        closeDrawer();
      } else if (event.key === "/" && tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT") {
        event.preventDefault();
        document.getElementById("search").focus();
      }
    });
    document.getElementById("veil").addEventListener("click", closeDrawer);
    document.getElementById("search").addEventListener("input", function (event) {
      state.query = event.target.value;
      applyFilters();
    });
    document.getElementById("status-filter").addEventListener("change", function (event) {
      state.status = event.target.value;
      applyFilters();
    });
    document.getElementById("spec-filter").addEventListener("change", function (event) {
      state.spec = event.target.value;
      applyFilters();
    });
    document.getElementById("toggle-alive").addEventListener("click", function (event) {
      state.showAlive = !state.showAlive;
      event.currentTarget.setAttribute("aria-pressed", String(!state.showAlive));
      applyFilters();
    });
  }

  function fillSelects() {
    var statuses = [["", "All statuses"], ["ALIVE", "Alive"], ["HAUNTED", "Haunted"], ["DEAD", "Dead"], ["GHOST", "Ghost"]];
    document.getElementById("status-filter").innerHTML = statuses
      .map(function (option) {
        return '<option value="' + option[0] + '">' + option[1] + "</option>";
      })
      .join("");
    var specs = [];
    items().forEach(function (finding) {
      if (finding.spec && specs.indexOf(finding.spec) === -1) {
        specs.push(finding.spec);
      }
    });
    specs.sort();
    document.getElementById("spec-filter").innerHTML = ['<option value="">All specs</option>']
      .concat(specs.map(function (spec) {
        return '<option value="' + esc(spec) + '">' + esc(spec) + "</option>";
      }))
      .join("");
    document.getElementById("brand-spec").textContent = specs.length ? "watching " + specs.join(", ") : "watching";
  }

  fillSelects();
  buildTally();
  buildUntraced();
  bindControls();
  render(true);
  updateHeader(false);
  if (live) {
    startPolling();
  }
})();
