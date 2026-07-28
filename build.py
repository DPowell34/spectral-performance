#!/usr/bin/env python3
"""Static site generator for spectralperformance.com replacement.

Reads data/all-products.json (scraped from the live Shopify store) and emits a
complete static site into dist/. No dependencies beyond the stdlib.

Usage: python3 build.py
"""
import json
import html
import os
import re
import shutil
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.abspath(__file__))
DIST = os.path.join(ROOT, os.environ.get("SP_OUT", "dist"))
DATA = os.path.join(ROOT, "data")

# Base path prefix for hosting under a subpath (e.g. GitHub Pages project
# sites: SP_BASE=/spectral-performance). Empty for root-domain hosting.
BASE = os.environ.get("SP_BASE", "").rstrip("/")

# Root-relative URL attributes in generated HTML that need the base prefix.
_HTML_URL_RE = re.compile(r'\b(href|src|action|poster)="/(?!/)')
# Root-relative string literals in the site's own JS.
_JS_URL_RE = re.compile(r'(["\'])/(static|products|shop|vehicles|brands|cart|contact|policies)/')


def rebase(content, kind):
    if not BASE:
        return content
    if kind == "html":
        return _HTML_URL_RE.sub(lambda m: '{}="{}/'.format(m.group(1), BASE), content)
    if kind == "js":
        return _JS_URL_RE.sub(lambda m: '{}{}/{}/'.format(m.group(1), BASE, m.group(2)), content)
    return content

SITE_NAME = "Spectral Performance"
PHONE = "407-243-8208"
EMAIL = "Support@spectralperformance.com"
ADDRESS = "1215 West Jefferson Street, Orlando, Florida 32805"

PLACEHOLDER_IMG = "/static/img/placeholder.svg"

HUBS = {
    "brz-86": {
        "title": "BRZ / 86 / FR-S (2013–2020)",
        "short": "BRZ / 86",
        "blurb": "Subaru BRZ 2013–2020, Toyota 86 2017–2020, and Scion FR-S 2013–2016 — the first-gen ZN6/ZC6 twins.",
    },
    "gr86-brz": {
        "title": "GR86 / BRZ (2022+)",
        "short": "GR86 / BRZ",
        "blurb": "Toyota GR86 and Subaru BRZ 2022+ — the second-gen ZN8/ZD8 platform.",
    },
    "wrx-sti": {
        "title": "WRX / STI (2015–2021)",
        "short": "WRX / STI",
        "blurb": "Subaru WRX and WRX STI 2015–2021 (VA chassis).",
    },
}

CATEGORY_CLEAN = {
    "Brakes- Rotors & Pads": "Brakes",
    "Exhaust- Mufflers & Tips": "Exhaust",
    "Wheels & Tires- Lugs & Spacers": "Wheels & Tires",
}


def slugify(s):
    s = re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")
    return s or "misc"


def esc(s):
    return html.escape(s or "", quote=True)


def money(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return ""
    return "${:,.2f}".format(f)


# ---------------------------------------------------------------- fitment ----

FIT_RE = re.compile(r"^fits_(.+)$")


def parse_fits(tag):
    """Yield (start_year, end_year, make, model) from a fits_ tag."""
    m = FIT_RE.match(tag)
    if not m:
        return
    for seg in m.group(1).split("~"):
        parts = seg.split("`")
        if len(parts) < 3:
            continue
        years, make, model = parts[0], parts[1], parts[2]
        ym = re.match(r"(\d{4})(?:-(\d{4}))?", years)
        if not ym:
            continue
        y1 = int(ym.group(1))
        y2 = int(ym.group(2)) if ym.group(2) else y1
        yield (y1, y2, make.strip(), model.strip())


def hubs_for(fits):
    hubs = set()
    for y1, y2, make, model in fits:
        ml = model.lower()
        if make == "Scion" and "fr-s" in ml:
            hubs.add("brz-86")
        elif make == "Toyota" and ml == "86":
            hubs.add("brz-86")
        elif make == "Toyota" and ml == "gr86":
            hubs.add("gr86-brz")
        elif make == "Subaru" and ml == "brz":
            if y1 <= 2020:
                hubs.add("brz-86")
            if y2 >= 2022:
                hubs.add("gr86-brz")
        elif make == "Subaru" and ml in ("wrx", "wrx sti") and y2 >= 2015 and y1 <= 2021:
            hubs.add("wrx-sti")
    return hubs


def fitment_display(fits):
    """Dedupe and render fitment lines like '2013–2016 Scion FR-S'."""
    agg = {}
    for y1, y2, make, model in fits:
        key = (make, model)
        if key in agg:
            agg[key] = (min(agg[key][0], y1), max(agg[key][1], y2))
        else:
            agg[key] = (y1, y2)
    lines = []
    for (make, model), (y1, y2) in sorted(agg.items()):
        yr = str(y1) if y1 == y2 else "{}–{}".format(y1, y2)
        lines.append("{} {} {}".format(yr, make, model))
    return lines


# ------------------------------------------------------------ load catalog ----

def load_products():
    with open(os.path.join(DATA, "all-products.json")) as f:
        raw = json.load(f)
    products = []
    for p in raw:
        fits = []
        cat = sub = None
        for t in p["tags"]:
            if t.startswith("fits_"):
                fits.extend(parse_fits(t))
            elif ">" in t and ":" not in t:
                c, _, s = t.partition(">")
                cat, sub = c.strip(), s.strip()
        if not cat and p["product_type"]:
            cat, sub = "Other", p["product_type"]
        if not cat:
            cat, sub = "Other", "Miscellaneous"
        cat = CATEGORY_CLEAN.get(cat, cat)
        variants = p["variants"]
        prices = sorted(float(v["price"]) for v in variants)
        compare = max(
            (float(v["compare_at_price"]) for v in variants
             if v.get("compare_at_price")), default=None)
        img = p["images"][0]["src"] if p["images"] else None
        products.append({
            "id": p["id"],
            "handle": p["handle"],
            "title": p["title"],
            "vendor": p["vendor"],
            "type": p["product_type"] or sub,
            "cat": cat,
            "sub": sub or (p["product_type"] or "Miscellaneous"),
            "body": p["body_html"] or "",
            "fits": fits,
            "hubs": sorted(hubs_for(fits)),
            "variants": variants,
            "price_min": prices[0],
            "price_max": prices[-1],
            "compare_at": compare,
            "available": any(v["available"] for v in variants),
            "image": img,
            "images": [i["src"] for i in p["images"]],
        })
    return products


# ---------------------------------------------------------------- layout ----

def head(title, desc, path):
    return """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="https://spectralperformance.com{path}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=Chakra+Petch:wght@500;600;700&family=Inter:wght@400;500;600;700&display=swap" rel="stylesheet">
<link rel="stylesheet" href="/static/css/style.css">
<link rel="icon" type="image/png" sizes="32x32" href="/static/img/favicon-32.png">
<link rel="icon" type="image/png" sizes="192x192" href="/static/img/favicon-192.png">
<link rel="icon" type="image/png" sizes="512x512" href="/static/img/favicon-512.png">
<link rel="apple-touch-icon" href="/static/img/apple-touch-icon.png">
<script defer src="/static/js/site.js"></script>
</head>
<body>
""".format(title=esc(title), desc=esc(desc), path=esc(path))


def header(active=""):
    def cls(k):
        return ' class="active"' if k == active else ""
    return """
<header class="site-header">
  <div class="container header-inner">
    <a class="logo" href="/"><img class="logo-mark" src="/static/img/favicon-192.png" alt="Spectral Performance ghost badge" width="38" height="38"><span class="logo-text">SPECTRAL<em>PERFORMANCE</em></span></a>
    <nav class="main-nav" id="main-nav">
      <a href="/vehicles/brz-86/"{a1}>BRZ / 86</a>
      <a href="/vehicles/gr86-brz/"{a2}>GR86 / BRZ</a>
      <a href="/vehicles/wrx-sti/"{a3}>WRX / STI</a>
      <a href="/brands/"{a4}>Brands</a>
      <a href="/shop/"{a5}>All Parts</a>
      <a href="/contact/"{a6}>Contact</a>
      <form class="search-form nav-search" action="/shop/" method="get">
        <input type="search" name="q" placeholder="Search parts…" aria-label="Search parts">
      </form>
    </nav>
    <div class="header-actions">
      <form class="search-form header-search" action="/shop/" method="get">
        <input type="search" name="q" placeholder="Search parts…" aria-label="Search parts">
      </form>
      <a href="/cart/" class="cart-link" aria-label="Cart">Cart <span class="cart-count" data-cart-count>0</span></a>
      <button class="nav-toggle" aria-label="Menu" data-nav-toggle>&#9776;</button>
    </div>
  </div>
</header>
<div class="value-bar">
  <div class="container value-bar-inner">
    <span>Free Shipping Over $250</span><span>Authorized Dealer</span><span>Expert Support</span><span>Easy Returns</span>
  </div>
</div>
""".format(a1=cls("brz-86"), a2=cls("gr86-brz"), a3=cls("wrx-sti"),
           a4=cls("brands"), a5=cls("shop"), a6=cls("contact"))


def footer():
    return """
<footer class="site-footer">
  <div class="container footer-grid">
    <div>
      <div class="logo-text footer-logo">SPECTRAL<em>PERFORMANCE</em></div>
      <p>Authorized dealer for 30+ performance brands. Parts for BRZ, 86, GR86, FR-S, WRX &amp; STI.</p>
      <p>{address}<br><a href="tel:{phone_digits}">{phone}</a><br><a href="mailto:{email}">{email}</a></p>
    </div>
    <div>
      <h4>Shop</h4>
      <a href="/vehicles/brz-86/">BRZ / 86 / FR-S 2013–2020</a>
      <a href="/vehicles/gr86-brz/">GR86 / BRZ 2022+</a>
      <a href="/vehicles/wrx-sti/">WRX / STI 2015–2021</a>
      <a href="/brands/">All Brands</a>
      <a href="/shop/">All Parts</a>
    </div>
    <div>
      <h4>Support</h4>
      <a href="/contact/">Contact Us</a>
      <a href="/policies/shipping-policy/">Shipping Policy</a>
      <a href="/policies/refund-policy/">Returns &amp; Refunds</a>
      <a href="/policies/privacy-policy/">Privacy Policy</a>
      <a href="/policies/terms-of-service/">Terms of Service</a>
    </div>
  </div>
  <div class="container footer-bottom">&copy; Spectral Performance. All prices USD.</div>
</footer>
<script defer src="/static/js/cart.js"></script>
</body></html>
""".format(address=esc(ADDRESS), phone=PHONE,
           phone_digits=re.sub(r"\D", "", PHONE), email=EMAIL)


def write_page(path, content):
    out = os.path.join(DIST, path.lstrip("/"))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    if path.endswith((".html", ".htm")):
        content = rebase(content, "html")
    with open(out, "w", encoding="utf-8") as f:
        f.write(content)


def product_card(p):
    img = p["image"] or PLACEHOLDER_IMG
    price = money(p["price_min"])
    if p["price_max"] > p["price_min"]:
        price = "From " + price
    badge = "" if p["available"] else '<span class="badge oos">Special Order</span>'
    sale = ""
    if p["compare_at"] and p["compare_at"] > p["price_min"]:
        sale = '<span class="compare">{}</span>'.format(money(p["compare_at"]))
    return """<a class="card" href="/products/{handle}/">
  <div class="card-img"><img loading="lazy" src="{img}" alt="{title}" onerror="this.src='{ph}'">{badge}</div>
  <div class="card-body">
    <span class="card-vendor">{vendor}</span>
    <span class="card-title">{title}</span>
    <span class="card-price">{price} {sale}</span>
  </div>
</a>""".format(handle=esc(p["handle"]), img=esc(img), ph=PLACEHOLDER_IMG,
               title=esc(p["title"]), vendor=esc(p["vendor"]),
               price=price, sale=sale, badge=badge)


# ----------------------------------------------------------------- pages ----

def build_home(products, by_hub, vendors):
    hub_cards = ""
    for slug, h in HUBS.items():
        hub_cards += """<a class="hub-card" href="/vehicles/{slug}/">
      <h3>{title}</h3><p>{blurb}</p><span class="hub-count">{n} parts &rarr;</span>
    </a>""".format(slug=slug, title=esc(h["title"]), blurb=esc(h["blurb"]),
                   n=len(by_hub[slug]))
    top_vendors = sorted(vendors.items(), key=lambda kv: -len(kv[1]))[:12]
    brand_links = "".join(
        '<a class="brand-chip" href="/brands/{}/">{}</a>'.format(slugify(v), esc(v))
        for v, _ in top_vendors)
    body = """
<section class="hero">
  <video class="hero-bg" playsinline autoplay muted loop preload="metadata" poster="/static/video/hero-poster.jpg">
    <source src="/static/video/hero-cars.mp4" type="video/mp4">
  </video>
  <div class="hero-shade"></div>
  <div class="container hero-content">
    <h1>Performance Parts.<br><span class="grad">Precision Fitment.</span></h1>
    <p>Authorized dealer for 30+ brands — suspension, brakes, exhaust, and drivetrain for the BRZ / 86 platform and WRX / STI. {n} parts in catalog.</p>
    <div class="hero-cta">
      <a class="btn btn-primary" href="/shop/">Shop All Parts</a>
      <a class="btn btn-ghost" href="/contact/">Talk to a Specialist</a>
    </div>
  </div>
</section>
<section class="container section">
  <h2>Shop by Vehicle</h2>
  <div class="hub-grid">{hubs}</div>
</section>
<section class="container section">
  <h2>Top Brands</h2>
  <div class="brand-row">{brands}</div>
  <p class="section-more"><a href="/brands/">See all brands &rarr;</a></p>
</section>
<section class="container section about-strip">
  <h2>Orlando-Based. Enthusiast-Run.</h2>
  <p>Spectral Performance is an authorized dealer — every part we sell carries full manufacturer warranty. Questions about fitment or setup? Call <a href="tel:4072438208">{phone}</a> before you buy.</p>
</section>
""".format(n=len(products), hubs=hub_cards, brands=brand_links, phone=PHONE)
    write_page("index.html", head(
        SITE_NAME + " — Performance Parts for BRZ, 86, GR86 & WRX STI",
        "Authorized dealer for 30+ performance brands. Suspension, brakes, exhaust and more for Subaru BRZ, Toyota 86/GR86, Scion FR-S and WRX STI.",
        "/") + header() + body + footer())


def build_hub(slug, prods):
    h = HUBS[slug]
    cats = defaultdict(list)
    for p in prods:
        cats[p["cat"]].append(p)
    cat_cards = ""
    for cat in sorted(cats, key=lambda c: -len(cats[c])):
        cat_cards += """<a class="cat-card" href="/vehicles/{slug}/{cslug}/">
      <h3>{cat}</h3><span>{n} parts</span></a>""".format(
            slug=slug, cslug=slugify(cat), cat=esc(cat), n=len(cats[cat]))
    body = """
<section class="page-head"><div class="container">
  <h1>{title}</h1><p>{blurb}</p>
</div></section>
<section class="container section">
  <div class="cat-grid">{cats}</div>
</section>
""".format(title=esc(h["title"]), blurb=esc(h["blurb"]), cats=cat_cards)
    write_page("vehicles/{}/index.html".format(slug), head(
        h["title"] + " Parts — " + SITE_NAME,
        "Performance parts for " + h["title"] + ": " + ", ".join(sorted(cats)) + ".",
        "/vehicles/{}/".format(slug)) + header(slug) + body + footer())
    for cat, plist in cats.items():
        build_category(slug, h, cat, plist)


def build_category(hub_slug, h, cat, plist):
    subs = defaultdict(list)
    for p in plist:
        subs[p["sub"]].append(p)
    chips = "".join(
        '<button class="chip" data-filter="{s}">{s} ({n})</button>'.format(
            s=esc(s), n=len(subs[s]))
        for s in sorted(subs, key=lambda s: -len(subs[s])))
    cards = "".join(
        '<div class="card-wrap" data-sub="{}">{}</div>'.format(esc(p["sub"]), product_card(p))
        for p in sorted(plist, key=lambda p: (not p["available"], p["vendor"], p["title"])))
    body = """
<section class="page-head"><div class="container">
  <nav class="crumbs"><a href="/vehicles/{hub}/">{hubname}</a> / {cat}</nav>
  <h1>{cat} <span class="count">({n})</span></h1>
</div></section>
<section class="container section">
  <div class="chip-row"><button class="chip active" data-filter="*">All</button>{chips}</div>
  <div class="grid" id="product-grid">{cards}</div>
</section>
""".format(hub=hub_slug, hubname=esc(h["short"]), cat=esc(cat),
           n=len(plist), chips=chips, cards=cards)
    write_page("vehicles/{}/{}/index.html".format(hub_slug, slugify(cat)), head(
        "{} — {} — {}".format(cat, h["short"], SITE_NAME),
        "{} for {}: {} parts from authorized dealers.".format(cat, h["title"], len(plist)),
        "/vehicles/{}/{}/".format(hub_slug, slugify(cat))) +
        header(hub_slug) + body + footer())


def build_product(p):
    imgs = p["images"] or [PLACEHOLDER_IMG]
    main_img = imgs[0]
    thumbs = "".join(
        '<img class="thumb" loading="lazy" src="{0}" data-full="{0}" alt="">'.format(esc(i))
        for i in imgs[:8]) if len(imgs) > 1 else ""
    fit_lines = fitment_display(p["fits"])
    fit_html = ""
    if fit_lines:
        fit_html = "<h3>Fitment</h3><ul class='fit-list'>" + "".join(
            "<li>{}</li>".format(esc(l)) for l in fit_lines) + "</ul>"
    variant_opts = "".join(
        '<option value="{id}" data-price="{price}" {dis}>{title} — {m}{soldout}</option>'.format(
            id=v["id"], price=v["price"], title=esc(v["title"]),
            m=money(v["price"]),
            dis="" if v["available"] else 'data-oos="1"',
            soldout="" if v["available"] else " (Special Order)")
        for v in p["variants"])
    variant_sel = ""
    if len(p["variants"]) > 1:
        variant_sel = '<label class="variant-label">Option<select id="variant-select">{}</select></label>'.format(variant_opts)
    compare = ""
    if p["compare_at"] and p["compare_at"] > p["price_min"]:
        compare = '<span class="compare">{}</span>'.format(money(p["compare_at"]))
    avail_note = "" if p["available"] else \
        '<p class="oos-note">Special order — contact us for lead time.</p>'
    pjson = json.dumps({
        "handle": p["handle"], "title": p["title"], "vendor": p["vendor"],
        "image": p["image"], "variants": [
            {"id": v["id"], "title": v["title"], "price": v["price"],
             "available": v["available"]} for v in p["variants"]],
    }).replace("</", "<\\/")
    body = """
<section class="container section product-page">
  <nav class="crumbs"><a href="/shop/">All Parts</a> / <a href="/brands/{vslug}/">{vendor}</a></nav>
  <div class="product-layout">
    <div class="product-gallery">
      <img id="main-image" src="{img}" alt="{title}" onerror="this.src='{ph}'">
      <div class="thumb-row">{thumbs}</div>
    </div>
    <div class="product-info">
      <span class="card-vendor">{vendor}</span>
      <h1>{title}</h1>
      <div class="price-line"><span class="price" id="price">{price}</span> {compare}</div>
      {avail_note}
      {variant_sel}
      <div class="buy-row">
        <button class="btn btn-primary" id="add-to-cart">Add to Cart</button>
        <a class="btn btn-ghost" href="tel:4072438208">Call to Order</a>
      </div>
      <p class="trust-line">Authorized dealer · Free shipping over $250 · 60-day returns</p>
      {fit}
    </div>
  </div>
  <div class="product-desc">{desc}</div>
</section>
<script type="application/json" id="product-data">{pjson}</script>
""".format(vslug=slugify(p["vendor"]), vendor=esc(p["vendor"]), img=esc(main_img),
           ph=PLACEHOLDER_IMG, title=esc(p["title"]), thumbs=thumbs,
           price=money(p["price_min"]), compare=compare, avail_note=avail_note,
           variant_sel=variant_sel, fit=fit_html, desc=p["body"], pjson=pjson)
    write_page("products/{}/index.html".format(p["handle"]), head(
        p["title"] + " — " + SITE_NAME,
        "{} by {} — {}. Authorized dealer.".format(p["title"], p["vendor"], money(p["price_min"])),
        "/products/{}/".format(p["handle"])) + header() + body + footer())


def build_brands(vendors):
    items = "".join(
        '<a class="brand-card" href="/brands/{slug}/"><h3>{v}</h3><span>{n} parts</span></a>'.format(
            slug=slugify(v), v=esc(v), n=len(ps))
        for v, ps in sorted(vendors.items(), key=lambda kv: -len(kv[1])))
    body = """
<section class="page-head"><div class="container"><h1>Brands</h1>
<p>Authorized dealer for every brand below — full manufacturer warranty on all parts.</p></div></section>
<section class="container section"><div class="cat-grid">{}</div></section>
""".format(items)
    write_page("brands/index.html", head(
        "Brands — " + SITE_NAME,
        "Authorized dealer for Brembo, Cusco, Whiteline, BC Racing, Tomei and 30+ more performance brands.",
        "/brands/") + header("brands") + body + footer())
    for v, ps in vendors.items():
        cards = "".join(product_card(p) for p in sorted(
            ps, key=lambda p: (not p["available"], p["title"])))
        body = """
<section class="page-head"><div class="container">
  <nav class="crumbs"><a href="/brands/">Brands</a> / {v}</nav>
  <h1>{v} <span class="count">({n})</span></h1>
</div></section>
<section class="container section"><div class="grid">{cards}</div></section>
""".format(v=esc(v), n=len(ps), cards=cards)
        write_page("brands/{}/index.html".format(slugify(v)), head(
            v + " — " + SITE_NAME,
            "{} performance parts — authorized dealer, {} products.".format(v, len(ps)),
            "/brands/{}/".format(slugify(v))) + header("brands") + body + footer())


def build_shop(products):
    body = """
<section class="page-head"><div class="container"><h1>All Parts</h1>
<p><span id="result-count">{n}</span> parts — search and filter the full catalog.</p></div></section>
<section class="container section">
  <div class="shop-controls">
    <input type="search" id="shop-search" placeholder="Search by name, brand, or type…">
    <select id="shop-hub"><option value="">All Vehicles</option>
      <option value="brz-86">BRZ / 86 / FR-S 2013–2020</option>
      <option value="gr86-brz">GR86 / BRZ 2022+</option>
      <option value="wrx-sti">WRX / STI 2015–2021</option></select>
    <select id="shop-cat"><option value="">All Categories</option></select>
    <select id="shop-sort"><option value="rel">Sort: Relevance</option>
      <option value="price-asc">Price: Low to High</option>
      <option value="price-desc">Price: High to Low</option>
      <option value="brand">Brand A–Z</option></select>
  </div>
  <div class="grid" id="shop-grid"></div>
  <p class="section-more"><button class="btn btn-ghost" id="shop-more" hidden>Load more</button></p>
</section>
""".format(n=len(products))
    write_page("shop/index.html", head(
        "All Parts — " + SITE_NAME,
        "Search all {} performance parts for BRZ, 86, GR86, FR-S and WRX STI.".format(len(products)),
        "/shop/") + header("shop") + body + footer())


def build_cart():
    body = """
<section class="page-head"><div class="container"><h1>Your Cart</h1></div></section>
<section class="container section">
  <div id="cart-contents"></div>
  <div class="cart-footer" id="cart-footer" hidden>
    <div class="cart-total">Total: <span id="cart-total"></span></div>
    <button class="btn btn-primary" id="checkout-btn">Checkout</button>
    <p class="trust-line">Checkout is processed securely. Questions? Call {phone}.</p>
  </div>
  <div id="checkout-fallback" hidden>
    <h3>Complete your order</h3>
    <p>Online checkout is being upgraded. To place this order now, call
    <a href="tel:4072438208">{phone}</a> or email
    <a href="mailto:{email}">{email}</a> — reference the parts in your cart and
    we’ll process it same-day with the same free-shipping-over-$250 terms.</p>
  </div>
</section>
""".format(phone=PHONE, email=EMAIL)
    write_page("cart/index.html", head(
        "Cart — " + SITE_NAME, "Your shopping cart.", "/cart/") +
        header() + body + footer())


def build_contact():
    body = """
<section class="page-head"><div class="container"><h1>Contact Us</h1>
<p>Fitment questions, order status, or setup advice — talk to a real enthusiast.</p></div></section>
<section class="container section contact-grid">
  <div>
    <h3>Call</h3><p><a href="tel:4072438208">{phone}</a></p>
    <h3>Email</h3><p><a href="mailto:{email}">{email}</a></p>
    <h3>Location</h3><p>{address}</p>
  </div>
  <div>
    <h3>Send a message</h3>
    <form class="contact-form" action="mailto:{email}" method="post" enctype="text/plain">
      <label>Name<input type="text" name="name" required></label>
      <label>Email<input type="email" name="email" required></label>
      <label>Vehicle<input type="text" name="vehicle" placeholder="e.g. 2023 GR86"></label>
      <label>Message<textarea name="message" rows="5" required></textarea></label>
      <button class="btn btn-primary" type="submit">Send</button>
    </form>
  </div>
</section>
""".format(phone=PHONE, email=EMAIL, address=esc(ADDRESS))
    write_page("contact/index.html", head(
        "Contact — " + SITE_NAME,
        "Contact Spectral Performance — Orlando, FL. " + PHONE + ".",
        "/contact/") + header("contact") + body + footer())


def build_policies():
    titles = {
        "refund-policy": "Returns & Refunds",
        "shipping-policy": "Shipping Policy",
        "privacy-policy": "Privacy Policy",
        "terms-of-service": "Terms of Service",
    }
    for slug, title in titles.items():
        src = os.path.join(DATA, "policies", slug + ".html")
        content = open(src, encoding="utf-8").read() if os.path.exists(src) else "<p>Policy coming soon.</p>"
        body = """
<section class="page-head"><div class="container"><h1>{title}</h1></div></section>
<section class="container section policy-body">{content}</section>
""".format(title=esc(title), content=content)
        write_page("policies/{}/index.html".format(slug), head(
            title + " — " + SITE_NAME, title + " for Spectral Performance.",
            "/policies/{}/".format(slug)) + header() + body + footer())


def build_404():
    body = """
<section class="page-head"><div class="container"><h1>Page not found</h1>
<p>That page doesn’t exist — try <a href="/shop/">searching all parts</a> or head <a href="/">home</a>.</p></div></section>
"""
    write_page("404.html", head("Not Found — " + SITE_NAME, "Page not found.", "/404") +
               header() + body + footer())


def build_search_index(products):
    idx = [{
        "h": p["handle"], "t": p["title"], "v": p["vendor"],
        "c": p["cat"], "s": p["sub"], "hubs": p["hubs"],
        "p": p["price_min"], "i": p["image"], "a": p["available"],
    } for p in products]
    out = os.path.join(DIST, "static", "search-index.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w") as f:
        json.dump(idx, f)


def build_sitemap(products, vendors, hub_cats):
    urls = ["/", "/shop/", "/brands/", "/contact/", "/cart/"]
    urls += ["/vehicles/{}/".format(s) for s in HUBS]
    urls += ["/vehicles/{}/{}/".format(s, slugify(c)) for s, cs in hub_cats.items() for c in cs]
    urls += ["/brands/{}/".format(slugify(v)) for v in vendors]
    urls += ["/products/{}/".format(p["handle"]) for p in products]
    urls += ["/policies/{}/".format(s) for s in
             ("refund-policy", "shipping-policy", "privacy-policy", "terms-of-service")]
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    xml += "".join("<url><loc>https://spectralperformance.com{}</loc></url>\n".format(u) for u in urls)
    xml += "</urlset>\n"
    write_page("sitemap.xml", xml)
    write_page("robots.txt", "User-agent: *\nAllow: /\nSitemap: https://spectralperformance.com/sitemap.xml\n")


# ------------------------------------------------------------------ main ----

def main():
    products = load_products()
    by_hub = defaultdict(list)
    vendors = defaultdict(list)
    hub_cats = defaultdict(set)
    for p in products:
        vendors[p["vendor"]].append(p)
        for hslug in p["hubs"]:
            by_hub[hslug].append(p)
            hub_cats[hslug].add(p["cat"])

    if os.path.exists(DIST):
        shutil.rmtree(DIST)
    shutil.copytree(os.path.join(ROOT, "static"), os.path.join(DIST, "static"))
    if BASE:
        jsdir = os.path.join(DIST, "static", "js")
        for fn in os.listdir(jsdir):
            fp = os.path.join(jsdir, fn)
            with open(fp, encoding="utf-8") as f:
                src = f.read()
            with open(fp, "w", encoding="utf-8") as f:
                f.write(rebase(src, "js"))

    build_home(products, by_hub, vendors)
    for slug in HUBS:
        build_hub(slug, by_hub[slug])
    for p in products:
        build_product(p)
    build_brands(vendors)
    build_shop(products)
    build_cart()
    build_contact()
    build_policies()
    build_404()
    build_search_index(products)
    build_sitemap(products, vendors, hub_cats)

    n_pages = sum(len(fs) for _, _, fs in os.walk(DIST))
    print("Built {} products | hubs: {} | brands: {} | files: {}".format(
        len(products),
        {k: len(v) for k, v in by_hub.items()},
        len(vendors), n_pages))


if __name__ == "__main__":
    sys.exit(main())
