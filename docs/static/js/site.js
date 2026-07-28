/* Spectral Performance — page behavior (nav, filters, shop search, gallery) */
(function () {
  "use strict";

  // mobile nav
  var toggle = document.querySelector("[data-nav-toggle]");
  if (toggle) {
    toggle.addEventListener("click", function () {
      document.getElementById("main-nav").classList.toggle("open");
    });
  }

  // subcategory chips on category pages
  var chipRow = document.querySelector(".chip-row");
  if (chipRow && document.getElementById("product-grid")) {
    chipRow.addEventListener("click", function (e) {
      var btn = e.target.closest(".chip");
      if (!btn) return;
      chipRow.querySelectorAll(".chip").forEach(function (c) { c.classList.remove("active"); });
      btn.classList.add("active");
      var f = btn.getAttribute("data-filter");
      document.querySelectorAll("#product-grid .card-wrap").forEach(function (w) {
        w.style.display = (f === "*" || w.getAttribute("data-sub") === f) ? "" : "none";
      });
    });
  }

  // product gallery thumbs
  var mainImg = document.getElementById("main-image");
  if (mainImg) {
    document.querySelectorAll(".thumb").forEach(function (t) {
      t.addEventListener("click", function () {
        mainImg.src = t.getAttribute("data-full");
      });
    });
  }

  // ---- shop page: search + filter over the index ----
  var grid = document.getElementById("shop-grid");
  if (!grid) return;

  var PAGE = 48;
  var all = [], filtered = [], shown = 0;
  var searchEl = document.getElementById("shop-search");
  var hubEl = document.getElementById("shop-hub");
  var catEl = document.getElementById("shop-cat");
  var sortEl = document.getElementById("shop-sort");
  var moreBtn = document.getElementById("shop-more");
  var countEl = document.getElementById("result-count");

  function money(n) {
    return "$" + Number(n).toLocaleString("en-US", { minimumFractionDigits: 2 });
  }

  function card(p) {
    var img = p.i || "/spectral-performance/static/img/placeholder.svg";
    var badge = p.a ? "" : '<span class="badge oos">Special Order</span>';
    return '<a class="card" href="/spectral-performance/products/' + p.h + '/">' +
      '<div class="card-img"><img loading="lazy" src="' + img + '" alt="" ' +
      "onerror=\"this.src='/spectral-performance/static/img/placeholder.svg'\">" + badge + "</div>" +
      '<div class="card-body"><span class="card-vendor">' + p.v + "</span>" +
      '<span class="card-title">' + p.t + "</span>" +
      '<span class="card-price">' + money(p.p) + "</span></div></a>";
  }

  function render(reset) {
    if (reset) { grid.innerHTML = ""; shown = 0; }
    var next = filtered.slice(shown, shown + PAGE);
    grid.insertAdjacentHTML("beforeend", next.map(card).join(""));
    shown += next.length;
    moreBtn.hidden = shown >= filtered.length;
    if (countEl) countEl.textContent = filtered.length;
  }

  function apply() {
    var q = (searchEl.value || "").toLowerCase().trim();
    var hub = hubEl.value, cat = catEl.value;
    filtered = all.filter(function (p) {
      if (hub && p.hubs.indexOf(hub) === -1) return false;
      if (cat && p.c !== cat) return false;
      if (q) {
        var hay = (p.t + " " + p.v + " " + p.c + " " + p.s).toLowerCase();
        if (q.split(/\s+/).some(function (w) { return hay.indexOf(w) === -1; })) return false;
      }
      return true;
    });
    var s = sortEl.value;
    if (s === "price-asc") filtered.sort(function (a, b) { return a.p - b.p; });
    else if (s === "price-desc") filtered.sort(function (a, b) { return b.p - a.p; });
    else if (s === "brand") filtered.sort(function (a, b) { return a.v.localeCompare(b.v) || a.t.localeCompare(b.t); });
    render(true);
  }

  fetch("/spectral-performance/static/search-index.json")
    .then(function (r) { return r.json(); })
    .then(function (data) {
      all = data;
      // populate category dropdown
      var cats = {};
      all.forEach(function (p) { cats[p.c] = (cats[p.c] || 0) + 1; });
      Object.keys(cats).sort().forEach(function (c) {
        var o = document.createElement("option");
        o.value = c; o.textContent = c + " (" + cats[c] + ")";
        catEl.appendChild(o);
      });
      // seed search from ?q=
      var m = location.search.match(/[?&]q=([^&]*)/);
      if (m) searchEl.value = decodeURIComponent(m[1].replace(/\+/g, " "));
      apply();
    });

  var t;
  searchEl.addEventListener("input", function () { clearTimeout(t); t = setTimeout(apply, 180); });
  [hubEl, catEl, sortEl].forEach(function (el) { el.addEventListener("change", apply); });
  moreBtn.addEventListener("click", function () { render(false); });
})();
