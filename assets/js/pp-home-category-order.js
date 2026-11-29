/* PersianPod: shuffle homepage category sections on every page load.
   Runs independently of the directory data request so the server-rendered
   homepage is reordered even if the search index is slow or unavailable. */
(function () {
  "use strict";
  var root = document.getElementById("pd-results");
  if (!root) return;

  var sections = Array.prototype.filter.call(root.children, function (node) {
    return node.classList && node.classList.contains("pd-group");
  });
  if (sections.length < 2) return;

  // Fisher-Yates: a fresh order for this page view, shared by desktop and mobile.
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