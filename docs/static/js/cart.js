/* Spectral Performance — cart (localStorage) + checkout.
 *
 * Checkout modes:
 *  1. Shopify Storefront API (preferred): fill in SP_SHOPIFY below once the
 *     backend store is populated and a Storefront access token is created
 *     (Shopify admin → Settings → Apps → Develop apps → Storefront API).
 *     Each catalog variant ID must exist in that store for cart handoff.
 *  2. Fallback (active until then): a call/email order panel.
 */
var SP_SHOPIFY = {
  domain: "",          // e.g. "gqkwec-qt.myshopify.com"
  storefrontToken: ""  // Storefront API access token
};

(function () {
  "use strict";
  var KEY = "sp_cart_v1";

  function load() {
    try { return JSON.parse(localStorage.getItem(KEY)) || []; }
    catch (e) { return []; }
  }
  function save(items) {
    localStorage.setItem(KEY, JSON.stringify(items));
    updateBadge(items);
  }
  function updateBadge(items) {
    items = items || load();
    var n = items.reduce(function (s, i) { return s + i.qty; }, 0);
    document.querySelectorAll("[data-cart-count]").forEach(function (el) {
      el.textContent = n;
    });
  }
  function money(n) {
    return "$" + Number(n).toLocaleString("en-US", { minimumFractionDigits: 2 });
  }

  updateBadge();

  // ---- product page: add to cart ----
  var addBtn = document.getElementById("add-to-cart");
  if (addBtn) {
    var data = JSON.parse(document.getElementById("product-data").textContent);
    var sel = document.getElementById("variant-select");
    var priceEl = document.getElementById("price");
    if (sel && priceEl) {
      sel.addEventListener("change", function () {
        var opt = sel.options[sel.selectedIndex];
        priceEl.textContent = money(opt.getAttribute("data-price"));
      });
    }
    addBtn.addEventListener("click", function () {
      var variant = data.variants[0];
      if (sel) {
        var id = Number(sel.value);
        variant = data.variants.filter(function (v) { return v.id === id; })[0] || variant;
      }
      var items = load();
      var existing = items.filter(function (i) { return i.variantId === variant.id; })[0];
      if (existing) existing.qty += 1;
      else items.push({
        variantId: variant.id,
        handle: data.handle,
        title: data.title,
        variantTitle: variant.title === "Default Title" ? "" : variant.title,
        vendor: data.vendor,
        price: Number(variant.price),
        image: data.image,
        qty: 1
      });
      save(items);
      addBtn.textContent = "Added ✓";
      setTimeout(function () { addBtn.textContent = "Add to Cart"; }, 1500);
    });
  }

  // ---- cart page ----
  var wrap = document.getElementById("cart-contents");
  if (!wrap) return;

  function renderCart() {
    var items = load();
    var footer = document.getElementById("cart-footer");
    if (!items.length) {
      wrap.innerHTML = '<p class="cart-empty">Your cart is empty. <a href="/spectral-performance/shop/">Browse all parts</a>.</p>';
      footer.hidden = true;
      return;
    }
    footer.hidden = false;
    wrap.innerHTML = items.map(function (i, idx) {
      return '<div class="cart-item">' +
        '<img src="' + (i.image || "/spectral-performance/static/img/placeholder.svg") + '" alt="">' +
        '<div><div class="cart-item-title"><a href="/spectral-performance/products/' + i.handle + '/">' + i.title + "</a></div>" +
        '<div class="cart-item-meta">' + i.vendor + (i.variantTitle ? " · " + i.variantTitle : "") + " · " + money(i.price) + "</div></div>" +
        '<input class="qty" type="number" min="1" value="' + i.qty + '" data-idx="' + idx + '">' +
        '<button class="remove" data-remove="' + idx + '">Remove</button></div>';
    }).join("");
    var total = items.reduce(function (s, i) { return s + i.price * i.qty; }, 0);
    document.getElementById("cart-total").textContent = money(total);
  }

  wrap.addEventListener("click", function (e) {
    var idx = e.target.getAttribute("data-remove");
    if (idx === null) return;
    var items = load();
    items.splice(Number(idx), 1);
    save(items); renderCart();
  });
  wrap.addEventListener("change", function (e) {
    var idx = e.target.getAttribute("data-idx");
    if (idx === null) return;
    var items = load();
    items[Number(idx)].qty = Math.max(1, Number(e.target.value) || 1);
    save(items); renderCart();
  });

  document.getElementById("checkout-btn").addEventListener("click", function () {
    if (SP_SHOPIFY.domain && SP_SHOPIFY.storefrontToken) {
      shopifyCheckout();
    } else {
      document.getElementById("checkout-fallback").hidden = false;
      document.getElementById("checkout-fallback").scrollIntoView({ behavior: "smooth" });
    }
  });

  function shopifyCheckout() {
    var items = load();
    var lines = items.map(function (i) {
      return { merchandiseId: "gid://shopify/ProductVariant/" + i.variantId, quantity: i.qty };
    });
    fetch("https://" + SP_SHOPIFY.domain + "/api/2024-07/graphql.json", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Shopify-Storefront-Access-Token": SP_SHOPIFY.storefrontToken
      },
      body: JSON.stringify({
        query: "mutation cartCreate($input: CartInput!) { cartCreate(input: $input) { cart { checkoutUrl } userErrors { message } } }",
        variables: { input: { lines: lines } }
      })
    }).then(function (r) { return r.json(); }).then(function (res) {
      var cart = res.data && res.data.cartCreate && res.data.cartCreate.cart;
      if (cart && cart.checkoutUrl) location.href = cart.checkoutUrl;
      else document.getElementById("checkout-fallback").hidden = false;
    }).catch(function () {
      document.getElementById("checkout-fallback").hidden = false;
    });
  }

  renderCart();
})();
