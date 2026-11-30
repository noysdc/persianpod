#!/usr/bin/env node
"use strict";

// Regression tests for the shared PersianPod search engine.
// Run: node tools/test_search_core.js
global.window = {};
global.document = {};
require("../assets/js/pp-search-core.js");

const assert = require("node:assert/strict");
const search = window.PPSearch.create();

const podcasts = [
  { slug: "crime", title: "پادکست جنایی", category: "جنایی", description: "روایت پرونده‌های واقعی", tags: ["جنایی"], status: "active", length: 45, episodes: 80, start: 1400 },
  { slug: "book", title: "کتاب صوتی", category: "ادبیات و کتاب", description: "خوانش کتاب و ادبیات", tags: ["کتاب"], status: "active", length: 30, episodes: 12, start: 1402 },
  { slug: "short", title: "روایت کوتاه", category: "مستند و روایت", description: "داستان‌های کوتاه", tags: ["روایت"], status: "active", length: 10, episodes: 8, start: 1404 }
];

search.build(podcasts);

assert.equal(search.search("پادکست").order.length, podcasts.length,
  "generic stopword-only query should not narrow the directory");
assert.equal(search.search("پادکست فارسی").order.length, podcasts.length,
  "a query made only of generic stopwords should return the full directory");
assert.equal(search.search("جنایی").order.length, 1,
  "meaningful terms must still filter results");
assert.equal(search.search("کوتاه").order.length, 1,
  "natural-language intent parsing must still work");
const literal = search.search("کوتاه", { intents: false });
assert.equal(literal.order.length, 1,
  "disabling intent parsing should preserve the meaningful literal term");
assert.equal(literal.ignoredIntents, true,
  "the UI should still know that an intent was deliberately ignored");

console.log("search core regression tests: 6 passed");
