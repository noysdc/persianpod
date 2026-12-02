/* PersianPod: ترتیب روزانه‌ی دسته‌های صفحه‌ی اصلی.
   این فایل اجرا می‌شود بعد از ماژول PPOrder و ترتیب دسته‌ها در طول روز ثابت است. */
(function () {
  "use strict";
  var root = document.getElementById("pd-results");
  if (!root || !window.PPOrder) return;

  var sections = Array.prototype.filter.call(root.children, function (node) {
    return node.classList && node.classList.contains("pd-group");
  });
  if (sections.length < 2) return;

  var byCategory = {};
  sections.forEach(function (section) {
    byCategory[section.getAttribute("data-cat") || section.getAttribute("aria-label") || ""] = section;
  });

  var orderedKeys = window.PPOrder.orderKeys(Object.keys(byCategory), "home:categories");
  var fragment = document.createDocumentFragment();
  orderedKeys.forEach(function (key) {
    if (byCategory[key]) fragment.appendChild(byCategory[key]);
  });
  root.insertBefore(fragment, root.firstChild);
})();