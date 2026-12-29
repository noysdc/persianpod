/* PersianPod: shuffle homepage categories and daily-order cards on first paint.
   Uses status classes already rendered into the HTML, so the correct order does not
   depend on search.json loading. The directory script later confirms the same order. */
(function () {
  "use strict";
  var root = document.getElementById("pd-results");
  if (!root) return;

  var sections = Array.prototype.filter.call(root.children, function (node) {
    return node.classList && node.classList.contains("pd-group");
  });
  if (!sections.length) return;

  // First sort the server-rendered cards immediately using their canonical status classes.
  // This also works when only one category is present.
  var orderer = window.PPOrder;
  if (orderer && typeof orderer.order === "function") {
    sections.forEach(function (section) {
      var row = section.querySelector(".pd-row");
      if (!row) return;
      var cards = Array.prototype.slice.call(row.querySelectorAll(".pd-card[data-podcast-slug]"));
      if (cards.length < 2) return;
      var items = cards.map(function (node) {
        var status = node.classList.contains("pd-card--active") ? "active" :
          node.classList.contains("pd-card--inactive") ? "inactive" :
          node.classList.contains("pd-card--stopped") ? "stopped" : "unknown";
        return { slug: node.getAttribute("data-podcast-slug"), status: status };
      });
      orderer.order(items, "home:" + (section.getAttribute("data-cat") || "all"))
        .forEach(function (item) {
          var node = cards.find(function (card) {
            return card.getAttribute("data-podcast-slug") === item.slug;
          });
          if (node) row.appendChild(node);
        });
    });
  }

  if (sections.length < 2) return;

  // Fisher-Yates: a fresh category order for this page view, shared by desktop and mobile.
  for (var i = sections.length - 1; i > 0; i--) {
    var j = Math.floor(Math.random() * (i + 1));
    var tmp = sections[i];
    sections[i] = sections[j];
    sections[j] = tmp;
  }

  var fragment = document.createDocumentFragment();
  sections.forEach(function (section) { fragment.appendChild(section); });
  root.insertBefore(fragment, root.firstChild);
})();