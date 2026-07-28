# Spectral Performance — replacement website

Custom-coded static replacement for spectralperformance.com (DPTC client project).
The catalog was captured from the live Shopify store on **2026-07-28**: 1,431 products,
107 brands, mapped to three vehicle hubs via fitment tags.

## Build

```bash
python3 build.py
```

Reads `data/all-products.json` → emits the full site into `dist/` (~1,600 pages).
No dependencies beyond the Python 3 stdlib.

## Preview locally

```bash
python3 -m http.server 8734 --directory dist
```

The site uses root-relative URLs, so it must be served (not opened as `file://`).

## Structure

| Path | What |
|---|---|
| `build.py` | Static site generator (templates inline) |
| `data/all-products.json` | Catalog snapshot from the live store |
| `data/policies/*.html` | Real policy text extracted from the live store |
| `static/` | CSS, JS (site behavior + cart), placeholder/favicon SVGs |
| `dist/` | Generated output — deploy this directory |

Pages: home, 3 vehicle hubs (`/vehicles/<hub>/`), per-hub category pages,
1,431 product pages (`/products/<handle>/`), 107 brand pages, `/shop/`
(client-side search + filter over `static/search-index.json`), cart, contact,
4 policy pages, 404, sitemap.xml, robots.txt.

## Checkout — action required before launch

The cart is client-side (localStorage). Checkout has two modes, controlled by
`SP_SHOPIFY` at the top of `static/js/cart.js`:

1. **Currently active fallback:** "call/email to order" panel (407-243-8208).
2. **Shopify Storefront API:** fill in `domain` + `storefrontToken` once a
   Shopify store with the products exists. Checkout then hands the cart to
   Shopify's hosted checkout. **The variant IDs baked into the product pages
   are the LIVE store's variant IDs** — if checkout should run through a
   different store (e.g. the new trial store), products must be imported there
   and the catalog re-scraped/re-mapped, or keep using the existing store's
   backend.

## Known caveats

- **Product images are hotlinked from the live store's Shopify CDN**
  (`cdn.shopify.com/s/files/1/0685/2440/9084/`). They work while that store is
  active. Before the old store is decommissioned, download the images and
  rehost (add a fetch step to `build.py`).
- ~42 products (mostly Brembo BBKs) have no images in the source feed — they show
  a branded placeholder.
- The contact form is a `mailto:` form (no backend). Wire to GHL webhook or a
  form service before launch if form leads matter.
- Prices/availability are a snapshot; re-scrape and rebuild to refresh
  (`collections.json`/`products.json` endpoints, see git history of the scrape).

## Deploy

`dist/` is fully static — GitHub Pages, Netlify, or Cloudflare Pages all work.
Point spectralperformance.com DNS at the chosen host when the client signs off.
