#!/usr/bin/env python3
"""
build.py - static site generator for the India Modular Kitchen & Home Interior
Cost Calculator.

Reads  : data.csv  (expected ~10,000 rows)
Writes : dist/     (index, 50 city hubs, 10,000 landing pages, 5 sitemaps,
                    sitemap index, robots.txt, shared assets)

Standard library only: csv, os, json, html, datetime, collections, math.

data.csv columns (header names are case-insensitive; aliases in brackets):
    city            (required)  e.g. "Bhubaneswar"
    locality        (required)  [area, neighbourhood, name]
    pincode         (required)
    price_range     (optional)  e.g. "Rs 75,000 - Rs 1,40,000"; computed if blank
    slug            (optional)  URL slug; generated if blank
    city_slug       (optional)  generated from city if blank
    state           (optional)
    city_multiplier (optional)  price multiplier for the live calculator (default 1.0)

Run:  python build.py
"""

import csv
import datetime
import html
import json
import math
import os
from collections import OrderedDict, defaultdict

# --------------------------------------------------------------------------
# LOCKED CONSTANTS
# --------------------------------------------------------------------------
SITE_URL = "https://interior-cost-finder.pages.dev"
SITE_NAME = "India Modular Kitchen & Home Interior Cost Calculator"
DEFAULT_PHONE = "919827060887"
DISPLAY_PHONE = "+91 9827060887"
VIP_COUPON = "VIP150HOME"

SCHEMA_PHONE = "+" + DEFAULT_PHONE          # "+919827060887"
WA_BASE = "https://wa.me/" + DEFAULT_PHONE  # "https://wa.me/919827060887"

DATA_FILE = "data.csv"
OUT_DIR = "dist"
SITEMAP_COUNT = 5
SERVICE = "Modular Kitchen & Home Interior"

# Edit this list to link your sister portals from the homepage.
# Format: ("Portal name", "https://portal-url/")
SISTER_PORTALS = [
    # ("Example Portal", "https://example.pages.dev/"),
]

RESERVED_SLUGS = {"assets", "sitemap", "robots", "index", "dist"}
TODAY = datetime.date.today()
TODAY_ISO = TODAY.isoformat()
TODAY_HUMAN = TODAY.strftime("%d %B %Y")


# --------------------------------------------------------------------------
# HELPERS
# --------------------------------------------------------------------------
def esc(s):
    return html.escape(str(s), quote=True)


def slugify(text):
    out, prev_dash = [], False
    for ch in str(text).lower().strip():
        if ch.isalnum() and ch.isascii():
            out.append(ch)
            prev_dash = False
        elif not prev_dash and out:
            out.append("-")
            prev_dash = True
    return "".join(out).strip("-")


def inr(n):
    """Indian digit grouping, e.g. 140000 -> 1,40,000."""
    n = int(round(n))
    s = str(abs(n))
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts + [tail])
    return ("-" if n < 0 else "") + s


def json_ld(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")


def trunc(text, n=158):
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "\u2026"


def clean_dir(path):
    if not os.path.isdir(path):
        return
    for root, dirs, files in os.walk(path, topdown=False):
        for f in files:
            os.remove(os.path.join(root, f))
        for d in dirs:
            os.rmdir(os.path.join(root, d))


def write(path, content):
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(content)


def page_url(slug):
    return "%s/%s/" % (SITE_URL, slug)


def city_url(city_slug):
    return "%s/city-%s/" % (SITE_URL, city_slug)


# --------------------------------------------------------------------------
# DATA LOADING
# --------------------------------------------------------------------------
def pick(row, *names):
    for n in names:
        v = row.get(n)
        if v is not None and str(v).strip():
            return str(v).strip()
    return ""


def load_rows():
    if not os.path.isfile(DATA_FILE):
        raise SystemExit("ERROR: %s not found next to build.py" % DATA_FILE)

    rows, used = [], set()
    with open(DATA_FILE, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        for raw in reader:
            row = {(k or "").strip().lower(): (v or "") for k, v in raw.items()}
            city = pick(row, "city")
            locality = (
                pick(row, "locality", "area", "neighbourhood", "neighborhood", "name")
                or " ".join(filter(None, (
                    pick(row, "service"),
                    pick(row, "modifier")
                )))
                or pick(row, "category")
            )
            if not city or not locality:
                continue
            city_slug = slugify(pick(row, "city_slug") or city)
            slug = slugify(pick(row, "slug")) or slugify(
                "modular-kitchen-interior-cost-%s-%s" % (locality, city))
            if not slug or slug in RESERVED_SLUGS or slug.startswith("city-"):
                slug = "cost-" + (slug or slugify(locality + "-" + city))
            base, n = slug, 2
            while slug in used:
                slug = "%s-%d" % (base, n)
                n += 1
            used.add(slug)

            try:
                mult = float(pick(row, "city_multiplier", "multiplier") or 1.0)
            except ValueError:
                mult = 1.0
            if mult <= 0:
                mult = 1.0

            price_range = pick(row, "price_range")
            if not price_range:
                lo, hi = 75000 * mult, 140000 * mult
                price_range = "\u20b9%s \u2013 \u20b9%s" % (inr(lo), inr(hi))

            rows.append({
                "slug": slug,
                "city": city,
                "city_slug": city_slug,
                "locality": locality,
                "pincode": pick(row, "pincode", "pin", "pin_code") or "NA",
                "price_range": price_range,
                "state": pick(row, "state"),
                "mult": mult,
            })
    return rows


# --------------------------------------------------------------------------
# SHARED ASSETS
# --------------------------------------------------------------------------
CSS = """
:root{--bg:#fff;--fg:#1c1b1f;--muted:#5f6368;--card:#f6f7f9;--line:#e2e5ea;--brand:#b4531d;--brand2:#8f3f14;--ok:#128c7e;--ink:#fff}
@media(prefers-color-scheme:dark){:root{--bg:#121212;--fg:#ececec;--muted:#a0a4aa;--card:#1d1e21;--line:#2c2e33;--brand:#e0793f;--brand2:#f09a68;--ink:#111}}
*{box-sizing:border-box}html{scroll-behavior:smooth}
body{margin:0;font:16px/1.55 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;background:var(--bg);color:var(--fg);padding-bottom:72px}
a{color:var(--brand)}
.wrap{max-width:860px;margin:0 auto;padding:0 16px}
header.top{border-bottom:1px solid var(--line);padding:12px 0}
header.top .wrap{display:flex;justify-content:space-between;align-items:center;gap:12px}
header.top a.logo{font-weight:700;color:var(--fg);text-decoration:none;font-size:15px}
.btn{display:inline-block;border:0;border-radius:10px;padding:12px 18px;font:600 15px system-ui;cursor:pointer;text-decoration:none;background:var(--brand);color:var(--ink)}
.btn.wa{background:#25d366;color:#06361b}.btn.ghost{background:transparent;color:var(--brand);border:1px solid var(--brand)}
.btn.sm{padding:8px 12px;font-size:14px}
nav.crumbs{font-size:14px;color:var(--muted);margin:14px 0}nav.crumbs a{color:var(--muted)}
h1{font-size:1.7rem;line-height:1.25;margin:.3em 0}h2{font-size:1.25rem;margin:1.6em 0 .6em}
.badge{display:inline-block;background:var(--card);border:1px solid var(--line);border-radius:99px;padding:3px 12px;font-size:13px;color:var(--muted)}
.badge b{color:var(--ok)}
.answer{background:var(--card);border-left:4px solid var(--brand);border-radius:8px;padding:14px 16px;margin:16px 0}
.box{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px;margin:18px 0}
.row{margin:14px 0}.row label{display:flex;justify-content:space-between;font-weight:600;margin-bottom:4px}
input[type=range]{width:100%;accent-color:var(--brand)}
input[type=text],select{width:100%;padding:11px;border-radius:8px;border:1px solid var(--line);background:var(--bg);color:var(--fg);font:inherit}
.tiers,.chips{display:flex;gap:8px;flex-wrap:wrap}
.tier,.chip{border:1px solid var(--line);background:var(--bg);color:var(--fg);border-radius:99px;padding:8px 14px;cursor:pointer;font:600 14px system-ui}
.tier.on,.chip.on{background:var(--brand);border-color:var(--brand);color:var(--ink)}
.total{font-size:1.9rem;font-weight:800;color:var(--brand);margin:8px 0 2px}
.small{font-size:13px;color:var(--muted)}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14.5px}
th,td{border:1px solid var(--line);padding:9px 10px;text-align:left;vertical-align:top}th{background:var(--card)}
.sponsor{border:2px dashed var(--brand)}
.voucher{display:none;font:800 1.4rem monospace;letter-spacing:2px;background:var(--bg);border:2px dashed var(--ok);padding:10px;text-align:center;border-radius:10px;margin-top:10px}
details{border-bottom:1px solid var(--line);padding:10px 0}summary{cursor:pointer;font-weight:600}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(200px,1fr));gap:10px;padding:0;list-style:none}
.grid a{display:block;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:10px 12px;text-decoration:none;color:var(--fg)}
.grid a small{display:block;color:var(--muted)}
.err{color:#d93025;font-size:13px;min-height:18px}
footer{border-top:1px solid var(--line);margin-top:36px;padding:20px 0;font-size:14px;color:var(--muted)}
.sticky{display:none;position:fixed;left:0;right:0;bottom:0;z-index:50;background:var(--bg);border-top:1px solid var(--line);padding:8px;gap:8px}
.sticky a{flex:1;text-align:center;padding:12px;border-radius:10px;font-weight:700;text-decoration:none}
.sticky .call{background:var(--brand);color:var(--ink)}.sticky .wa{background:#25d366;color:#06361b}
@media(max-width:720px){.sticky{display:flex}h1{font-size:1.45rem}}
@media(min-width:721px){body{padding-bottom:0}}
"""

SPONSORS_JS = """/*
 * B2B City-Exclusive Designer Sponsor overrides.
 * Key = city_slug (whole city, e.g. 200-page monopoly) or a single page slug.
 * Example:
 *   SPONSORS["bhubaneswar"] = {
 *     name: "Acme Interiors",
 *     phone: "919800000000",          // digits only, with country code
 *     tagline: "Premium modular kitchens in Bhubaneswar",
 *     url: "https://acme.example/"    // optional
 *   };
 */
var SPONSORS = {};
"""

APP_JS = r"""(function () {
  'use strict';
  var DEFAULT_PHONE = '919827060887';
  var DISPLAY_PHONE = '+91 9827060887';
  var VIP_COUPON = 'VIP150HOME';
  var WA_BASE = 'https://wa.me/';

  var el = document.getElementById('page-data');
  var P = el ? JSON.parse(el.textContent) : {};

  function $(s, r) { return (r || document).querySelector(s); }
  function $all(s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); }
  function inr(n) { return '\u20b9' + Math.round(n).toLocaleString('en-IN'); }

  function sponsor() {
    try {
      if (typeof SPONSORS === 'undefined') return null;
      return SPONSORS[P.slug] || SPONSORS[P.city_slug] || null;
    } catch (e) { return null; }
  }
  function phone() {
    var s = sponsor();
    var p = s && s.phone ? String(s.phone).replace(/\D/g, '') : '';
    return p || DEFAULT_PHONE;
  }
  function waLink(msg) {
    return WA_BASE + phone() + '?text=' + encodeURIComponent(msg);
  }
  function openWA(msg) { window.open(waLink(msg), '_blank', 'noopener'); }

  /* live date badge */
  var d = $('#live-date');
  if (d) {
    var now = new Date();
    d.textContent = now.toLocaleDateString('en-IN', { day: 'numeric', month: 'long', year: 'numeric' });
    d.setAttribute('datetime', now.toISOString().slice(0, 10));
  }

  /* sponsor box + contact overrides */
  var sp = sponsor();
  var sbox = $('#sponsor-box');
  if (sp && sbox) {
    var name = String(sp.name || 'Exclusive Designer');
    sbox.innerHTML = '';
    var h = document.createElement('h2'); h.textContent = 'Exclusive Designer Partner for ' + P.city;
    var p1 = document.createElement('p'); p1.innerHTML = '<strong></strong>';
    p1.firstChild.textContent = name;
    if (sp.tagline) { p1.appendChild(document.createTextNode(' \u2014 ' + sp.tagline)); }
    var a = document.createElement('a'); a.className = 'btn wa';
    a.href = waLink('Hi ' + name + ', I found you on ' + P.url + ' and want a quote for ' + P.locality + ', ' + P.city + '.');
    a.target = '_blank'; a.rel = 'noopener'; a.textContent = 'Chat with ' + name;
    sbox.appendChild(h); sbox.appendChild(p1); sbox.appendChild(a);
  }
  if (sp) {
    var pn = phone();
    $all('[data-call]').forEach(function (n) { n.href = 'tel:+' + pn; });
    $all('[data-wa]').forEach(function (n) { n.href = WA_BASE + pn; });
  }
  var claim = $('#sponsor-claim');
  if (claim) {
    claim.addEventListener('click', function () {
      openWA('Hi, I want the City-Exclusive Designer Sponsor slot for ' + P.city + ' (' + (P.city_pages || '200') + ' pages). Please share details.');
    });
  }

  /* cost calculator */
  var RATES = {
    'Laminate': { sqft: 1100, rft: 7500 },
    'Acrylic': { sqft: 1500, rft: 10500 },
    'PU Finish': { sqft: 1900, rft: 14000 }
  };
  var tier = 'Acrylic';
  var area = $('#area'), kit = $('#kitchen');
  var mult = Number(P.mult) || 1;

  function quote() {
    var r = RATES[tier];
    var a = Number(area.value), k = Number(kit.value);
    var interior = a * r.sqft * mult, kitchen = k * r.rft * mult;
    return { a: a, k: k, interior: interior, kitchen: kitchen, total: interior + kitchen };
  }
  function render() {
    if (!area || !kit) return;
    var q = quote();
    $('#area-val').textContent = q.a.toLocaleString('en-IN') + ' sq ft';
    $('#kit-val').textContent = q.k + ' ft';
    $('#total').textContent = inr(q.total);
    $('#breakdown').textContent = 'Home interior ' + inr(q.interior) + ' + Modular kitchen ' + inr(q.kitchen);
  }
  if (area && kit) {
    area.addEventListener('input', render);
    kit.addEventListener('input', render);
    $all('.tier').forEach(function (b) {
      b.addEventListener('click', function () {
        tier = b.getAttribute('data-tier');
        $all('.tier').forEach(function (x) { x.classList.toggle('on', x === b); });
        render();
      });
    });
    render();
    $('#quote-btn').addEventListener('click', function () {
      var q = quote();
      var msg = 'Hi, I want a quote.\n' +
        'Location: ' + P.locality + ', ' + P.city + ' (' + P.pincode + ')\n' +
        'Carpet area: ' + q.a + ' sq ft\n' +
        'Kitchen length: ' + q.k + ' ft\n' +
        'Finish: ' + tier + '\n' +
        'Estimated total: ' + inr(q.total) + '\n' +
        'Page: ' + P.url;
      openWA(msg);
    });
  }

  /* 2-step lead builder */
  var lead = {};
  $all('.chips').forEach(function (group) {
    var key = group.getAttribute('data-key');
    $all('.chip', group).forEach(function (c) {
      c.addEventListener('click', function () {
        lead[key] = c.textContent;
        $all('.chip', group).forEach(function (x) { x.classList.toggle('on', x === c); });
      });
    });
  });
  var s1 = $('#lead-s1'), s2 = $('#lead-s2'), err = $('#lead-err');
  var next = $('#lead-next'), back = $('#lead-back'), send = $('#lead-send');
  if (next) {
    next.addEventListener('click', function () {
      if (!lead.need || !lead.bhk) { err.textContent = 'Please pick what you need and your home size.'; return; }
      err.textContent = ''; s1.hidden = true; s2.hidden = false;
    });
    back.addEventListener('click', function () { s2.hidden = true; s1.hidden = false; });
    send.addEventListener('click', function () {
      if (!lead.budget || !lead.when) { err.textContent = 'Please pick a budget and timeline.'; return; }
      var nm = ($('#lead-name').value || '').trim();
      var msg = 'Hi, I am ' + (nm || 'interested') + '.\n' +
        'Need: ' + lead.need + '\nHome: ' + lead.bhk + '\n' +
        'Budget: ' + lead.budget + '\nStart: ' + lead.when + '\n' +
        'Location: ' + P.locality + ', ' + P.city + ' (' + P.pincode + ')';
      openWA(msg);
    });
  }

  /* viral share unlock */
  var shareBtn = $('#share-btn'), voucher = $('#voucher');
  function unlock() {
    if (!voucher) return;
    voucher.textContent = VIP_COUPON;
    voucher.style.display = 'block';
    var n = $('#share-note');
    if (n) n.textContent = 'Unlocked! Show this code on WhatsApp to claim your free 3D design voucher.';
  }
  try { if (localStorage.getItem('vip_unlocked') === '1') unlock(); } catch (e) {}
  if (shareBtn) {
    shareBtn.addEventListener('click', function () {
      var msg = 'Check this interior & kitchen cost calculator for ' + P.locality + ', ' + P.city + ': ' + P.url;
      window.open('https://wa.me/?text=' + encodeURIComponent(msg), '_blank', 'noopener');
      setTimeout(function () {
        unlock();
        try { localStorage.setItem('vip_unlocked', '1'); } catch (e) {}
      }, 3000);
    });
  }
})();
"""

HOME_JS = r"""(function () {
  'use strict';
  var q = document.getElementById('q');
  var cards = Array.prototype.slice.call(document.querySelectorAll('#cities a'));
  var out = document.getElementById('results');
  var none = document.getElementById('nocity');
  var idx = null, loading = false;
  function esc(s) { return s.replace(/[&<>"']/g, function (c) { return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]; }); }
  function run() {
    var t = q.value.toLowerCase().trim(), shown = 0;
    cards.forEach(function (a) {
      var ok = !t || a.getAttribute('data-name').indexOf(t) > -1;
      a.style.display = ok ? '' : 'none';
      if (ok) shown++;
    });
    none.hidden = shown > 0;
    if (t.length < 3) { out.innerHTML = ''; return; }
    if (!idx) {
      if (!loading) {
        loading = true;
        fetch('/assets/search-index.json').then(function (r) { return r.json(); }).then(function (d) {
          idx = d.map(function (e) { return [e[0], e[1], e[1].toLowerCase()]; });
          run();
        }).catch(function () { loading = false; });
      }
      return;
    }
    var m = [];
    for (var i = 0; i < idx.length && m.length < 40; i++) {
      if (idx[i][2].indexOf(t) > -1) m.push(idx[i]);
    }
    out.innerHTML = m.length ? m.map(function (e) {
      return '<li><a href="/' + e[0] + '/">' + esc(e[1]) + '</a></li>';
    }).join('') : '<li class="small">No matching locality found.</li>';
  }
  q.addEventListener('input', run);
})();
"""


# --------------------------------------------------------------------------
# HTML BUILDING BLOCKS
# --------------------------------------------------------------------------
def head(title, desc, canonical, ld_blocks, extra_scripts=""):
    ld = "".join('<script type="application/ld+json">%s</script>\n' % json_ld(b)
                 for b in ld_blocks)
    return """<!DOCTYPE html>
<html lang="en-IN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>%s</title>
<meta name="description" content="%s">
<link rel="canonical" href="%s">
<meta name="robots" content="index,follow,max-snippet:-1,max-image-preview:large">
<meta property="og:type" content="website">
<meta property="og:site_name" content="%s">
<meta property="og:title" content="%s">
<meta property="og:description" content="%s">
<meta property="og:url" content="%s">
<meta name="theme-color" content="#b4531d">
<link rel="stylesheet" href="/assets/style.css">
%s%s</head>
<body>
""" % (esc(title), esc(desc), esc(canonical), esc(SITE_NAME), esc(title), esc(desc),
       esc(canonical), ld, extra_scripts)


def top_header():
    return """<header class="top"><div class="wrap">
<a class="logo" href="/">%s</a>
<a class="btn sm" data-call href="tel:%s">Call %s</a>
</div></header>
""" % (esc(SITE_NAME), SCHEMA_PHONE, esc(DISPLAY_PHONE))


def footer():
    return """<footer><div class="wrap">
<p>&copy; %d %s. Estimates are indicative; final quotes depend on site measurement, materials and brand.</p>
<p>Call <a data-call href="tel:%s">%s</a> &middot; <a data-wa href="%s" rel="noopener">WhatsApp</a></p>
</div></footer>
""" % (TODAY.year, esc(SITE_NAME), SCHEMA_PHONE, esc(DISPLAY_PHONE), WA_BASE)


def sticky_bar():
    return """<div class="sticky">
<a class="call" data-call href="tel:%s">Call Now</a>
<a class="wa" data-wa href="%s" rel="noopener">WhatsApp</a>
</div>
""" % (SCHEMA_PHONE, WA_BASE)


def breadcrumb_ld(items):
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": n, "item": u}
            for i, (n, u) in enumerate(items)
        ],
    }


def local_business_ld(url, city, state, locality="", pincode=""):
    addr = {"@type": "PostalAddress", "addressLocality": locality or city,
            "addressCountry": "IN"}
    if state:
        addr["addressRegion"] = state
    if pincode and pincode != "NA":
        addr["postalCode"] = pincode
    return {
        "@context": "https://schema.org",
        "@type": "LocalBusiness",
        "name": SITE_NAME,
        "url": url,
        "telephone": SCHEMA_PHONE,
        "priceRange": "\u20b9\u20b9",
        "address": addr,
        "areaServed": {"@type": "City", "name": city},
        "contactPoint": {"@type": "ContactPoint", "telephone": SCHEMA_PHONE,
                         "contactType": "sales", "areaServed": "IN",
                         "availableLanguage": ["English", "Hindi"]},
    }


# --------------------------------------------------------------------------
# PAGE BUILDERS
# --------------------------------------------------------------------------
def faqs_for(r):
    loc, city, pin, pr = r["locality"], r["city"], r["pincode"], r["price_range"]
    return [
        ("What is the modular kitchen and home interior cost in %s, %s?" % (loc, city),
         "In %s, %s (pincode %s), modular kitchen and home interior projects typically cost %s "
         "depending on carpet area, kitchen length and finish (Laminate, Acrylic or PU)." % (loc, city, pin, pr)),
        ("Which finish is best for a modular kitchen in %s?" % city,
         "Laminate is the most budget-friendly, Acrylic gives a high-gloss modern look, and PU finish "
         "is the premium option with the smoothest, most durable surface."),
        ("Is buying direct from the factory cheaper than hiring a contractor?",
         "Direct-from-factory orders usually avoid middleman margins and give you clear material and "
         "hardware specifications, which often brings the total cost down."),
        ("How can I get an exact quote for %s (%s)?" % (loc, pin),
         "Use the calculator on this page and tap the WhatsApp quote button, or call %s. "
         "Mention code %s to claim a free 3D design voucher." % (DISPLAY_PHONE, VIP_COUPON)),
    ]


def build_landing(r, related):
    slug, city, loc = r["slug"], r["city"], r["locality"]
    pin, pr = r["pincode"], r["price_range"]
    url = page_url(slug)
    title = "Interior & Kitchen Cost in %s, %s %s | %s" % (loc, city, pin, pr)
    desc = trunc("Modular kitchen & home interior cost in %s, %s (%s): %s. Free calculator for "
                 "Laminate, Acrylic and PU finish. Get an instant WhatsApp quote." % (loc, city, pin, pr))

    faq = faqs_for(r)
    faq_ld = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [{"@type": "Question", "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faq],
    }
    crumbs = [("Home", SITE_URL + "/"), (city, city_url(r["city_slug"])), (loc, url)]
    page_data = {
        "slug": slug, "city": city, "city_slug": r["city_slug"], "locality": loc,
        "pincode": pin, "price_range": pr, "mult": r["mult"], "url": url,
        "city_pages": r.get("city_pages", 0),
    }

    h = head(title, desc, url,
             [faq_ld, local_business_ld(url, city, r["state"], loc, pin), breadcrumb_ld(crumbs)])
    h += top_header()
    h += '<main class="wrap">\n'
    h += ('<nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> &rsaquo; '
          '<a href="/city-%s/">%s</a> &rsaquo; <span>%s</span></nav>\n'
          % (esc(r["city_slug"]), esc(city), esc(loc)))
    h += ('<h1>Modular Kitchen &amp; Home Interior Cost in %s, %s</h1>\n'
          '<p><span class="badge"><b>&#9679;</b> Updated: <time id="live-date" datetime="%s">%s</time></span></p>\n'
          % (esc(loc), esc(city), TODAY_ISO, TODAY_HUMAN))
    h += ('<div class="answer" id="quick-answer"><strong>Quick Answer:</strong> '
          'The modular kitchen and home interior cost in %s, %s (pincode <strong>%s</strong>) is '
          '<strong>%s</strong>. Final price depends on carpet area, kitchen length and finish '
          '(Laminate, Acrylic or PU).</div>\n'
          % (esc(loc), esc(city), esc(pin), esc(pr)))

    # Calculator
    h += """<section class="box" id="calculator" aria-labelledby="calc-h">
<h2 id="calc-h" style="margin-top:0">Interior &amp; Kitchen Cost Calculator</h2>
<div class="row"><label for="area"><span>Carpet Area</span><span id="area-val">1,000 sq ft</span></label>
<input type="range" id="area" min="400" max="3000" step="50" value="1000"></div>
<div class="row"><label for="kitchen"><span>Kitchen Length</span><span id="kit-val">10 ft</span></label>
<input type="range" id="kitchen" min="6" max="20" step="1" value="10"></div>
<div class="row"><label>Finish Tier</label><div class="tiers" role="group" aria-label="Finish tier">
<button type="button" class="tier" data-tier="Laminate">Laminate</button>
<button type="button" class="tier on" data-tier="Acrylic">Acrylic</button>
<button type="button" class="tier" data-tier="PU Finish">PU Finish</button></div></div>
<div class="total" id="total">&#8377;0</div>
<div class="small" id="breakdown"></div>
<p><button type="button" class="btn wa" id="quote-btn">Get This Quote on WhatsApp</button></p>
<p class="small">Indicative estimate for %s. Exact price after free site measurement.</p>
</section>
""" % esc(loc)

    # Lead builder
    h += """<section class="box" id="lead" aria-labelledby="lead-h">
<h2 id="lead-h" style="margin-top:0">Get a Free Design Quote in 2 Steps</h2>
<div id="lead-s1"><p class="small">Step 1 of 2 &mdash; Your requirement</p>
<div class="row"><label>What do you need?</label><div class="chips" data-key="need">
<button type="button" class="chip">Full Home Interior</button><button type="button" class="chip">Modular Kitchen</button>
<button type="button" class="chip">Wardrobes</button><button type="button" class="chip">Renovation</button></div></div>
<div class="row"><label>Home size</label><div class="chips" data-key="bhk">
<button type="button" class="chip">1 BHK</button><button type="button" class="chip">2 BHK</button>
<button type="button" class="chip">3 BHK</button><button type="button" class="chip">4 BHK+</button></div></div>
<button type="button" class="btn" id="lead-next">Next &rarr;</button></div>
<div id="lead-s2" hidden><p class="small">Step 2 of 2 &mdash; Budget &amp; timeline</p>
<div class="row"><label>Budget</label><div class="chips" data-key="budget">
<button type="button" class="chip">Under &#8377;3L</button><button type="button" class="chip">&#8377;3&ndash;6L</button>
<button type="button" class="chip">&#8377;6&ndash;10L</button><button type="button" class="chip">&#8377;10L+</button></div></div>
<div class="row"><label>When to start?</label><div class="chips" data-key="when">
<button type="button" class="chip">Immediately</button><button type="button" class="chip">Within 1 month</button>
<button type="button" class="chip">Within 3 months</button></div></div>
<div class="row"><label for="lead-name">Your name (optional)</label><input type="text" id="lead-name" maxlength="60" autocomplete="name"></div>
<button type="button" class="btn ghost" id="lead-back">&larr; Back</button>
<button type="button" class="btn wa" id="lead-send">Send on WhatsApp</button></div>
<div class="err" id="lead-err" role="alert"></div>
</section>
"""

    # Sponsor box
    n_pages = r.get("city_pages", 0)
    h += """<section class="box sponsor" id="sponsor-box" aria-label="Designer sponsor">
<h2 style="margin-top:0">Are You a Designer or Factory in %s?</h2>
<p>Become the <strong>City-Exclusive Designer Sponsor</strong> for %s and receive every lead from
all <strong>%s</strong> locality pages in the city &mdash; no competitor listed beside you.</p>
<button type="button" class="btn" id="sponsor-claim">Claim %s Exclusivity</button>
</section>
""" % (esc(city), esc(city), esc(n_pages or 200), esc(city))

    # Comparison table
    h += """<section aria-labelledby="cmp-h"><h2 id="cmp-h">Direct Factory vs Contractor</h2>
<div class="tw"><table>
<thead><tr><th>Factor</th><th>Direct Factory</th><th>Local Contractor</th></tr></thead>
<tbody>
<tr><td>Pricing</td><td>Factory rate, no middleman margin</td><td>Includes contractor and vendor margins</td></tr>
<tr><td>Material &amp; hardware specs</td><td>Written, brand-wise BOQ</td><td>Often verbal or vague</td></tr>
<tr><td>Timeline</td><td>Fixed schedule with factory production</td><td>Varies; frequent delays</td></tr>
<tr><td>Quality control</td><td>Machine-cut, edge-banded in factory</td><td>Mostly on-site carpentry</td></tr>
<tr><td>Warranty</td><td>Written warranty on carcass and hardware</td><td>Usually limited or none</td></tr>
<tr><td>3D design</td><td>Included before you pay</td><td>Extra charge or not offered</td></tr>
</tbody></table></div></section>
"""

    # Share unlock
    h += """<section class="box" id="share-box">
<h2 style="margin-top:0">Unlock a Free 3D Design Voucher</h2>
<p>Share this calculator in one WhatsApp group (family, society, friends) and unlock your
<strong>free 3D design voucher</strong>.</p>
<button type="button" class="btn wa" id="share-btn">Share on WhatsApp Group</button>
<p class="small" id="share-note">Tap share, then your voucher code appears here.</p>
<div class="voucher" id="voucher" aria-live="polite"></div>
</section>
"""

    # FAQ
    h += '<section aria-labelledby="faq-h"><h2 id="faq-h">Frequently Asked Questions</h2>\n'
    for q, a in faq:
        h += "<details><summary>%s</summary><p>%s</p></details>\n" % (esc(q), esc(a))
    h += "</section>\n"

    # Related
    if related:
        h += '<section aria-labelledby="rel-h"><h2 id="rel-h">More Areas in %s</h2><ul class="grid">\n' % esc(city)
        for x in related:
            h += '<li><a href="/%s/">%s<small>%s &middot; %s</small></a></li>\n' % (
                esc(x["slug"]), esc(x["locality"]), esc(x["pincode"]), esc(x["price_range"]))
        h += "</ul></section>\n"

    h += "</main>\n" + footer() + sticky_bar()
    h += '<script id="page-data" type="application/json">%s</script>\n' % json_ld(page_data)
    h += '<script src="/assets/sponsors.js"></script>\n<script src="/assets/app.js"></script>\n'
    h += "</body>\n</html>\n"
    return h


def build_city(city_slug, items):
    first = items[0]
    city, state = first["city"], first["state"]
    url = city_url(city_slug)
    title = "Modular Kitchen & Interior Cost in %s \u2013 %d Areas" % (city, len(items))
    desc = trunc("Compare modular kitchen and home interior cost across %d localities in %s. "
                 "Free calculator and instant WhatsApp quote. Call %s." % (len(items), city, DISPLAY_PHONE))
    crumbs = [("Home", SITE_URL + "/"), (city, url)]
    coll = {
        "@context": "https://schema.org", "@type": "CollectionPage",
        "name": title, "url": url,
        "hasPart": [{"@type": "WebPage", "name": x["locality"], "url": page_url(x["slug"])}
                    for x in items[:50]],
    }
    h = head(title, desc, url,
             [coll, local_business_ld(url, city, state), breadcrumb_ld(crumbs)])
    h += top_header() + '<main class="wrap">\n'
    h += ('<nav class="crumbs" aria-label="Breadcrumb"><a href="/">Home</a> &rsaquo; <span>%s</span></nav>\n'
          % esc(city))
    h += ('<h1>Modular Kitchen &amp; Home Interior Cost in %s</h1>\n'
          '<p><span class="badge"><b>&#9679;</b> Updated: <time id="live-date" datetime="%s">%s</time></span></p>\n'
          % (esc(city), TODAY_ISO, TODAY_HUMAN))
    h += ('<div class="answer"><strong>Quick Answer:</strong> Pick your locality below to see the '
          'exact price range and pincode for %s, then use the calculator for an instant quote. '
          'Call <a data-call href="tel:%s">%s</a>.</div>\n'
          % (esc(city), SCHEMA_PHONE, esc(DISPLAY_PHONE)))
    h += '<h2>All %d Areas in %s</h2>\n<ul class="grid">\n' % (len(items), esc(city))
    for x in sorted(items, key=lambda z: z["locality"].lower()):
        h += '<li><a href="/%s/">%s<small>%s &middot; %s</small></a></li>\n' % (
            esc(x["slug"]), esc(x["locality"]), esc(x["pincode"]), esc(x["price_range"]))
    h += "</ul>\n</main>\n" + footer() + sticky_bar()
    h += '<script src="/assets/sponsors.js"></script>\n'
    h += ("<script>(function(){var d=document.getElementById('live-date');if(d){var n=new Date();"
          "d.textContent=n.toLocaleDateString('en-IN',{day:'numeric',month:'long',year:'numeric'});}"
          "})();</script>\n")
    h += "</body>\n</html>\n"
    return h


def build_home(cities):
    """cities: OrderedDict city_slug -> list of rows"""
    url = SITE_URL + "/"
    title = "%s | Direct Factory Prices" % SITE_NAME
    desc = trunc("Free modular kitchen and home interior cost calculator for %d Indian cities and "
                 "%s localities. Laminate, Acrylic, PU finish. Instant WhatsApp quote." % (
                     len(cities), inr(sum(len(v) for v in cities.values()))))
    site_ld = {
        "@context": "https://schema.org", "@type": "WebSite",
        "name": SITE_NAME, "url": url,
    }
    h = head(title, desc, url, [site_ld, local_business_ld(url, "India", "")])
    h += top_header() + '<main class="wrap">\n'
    h += '<h1>%s</h1>\n' % esc(SITE_NAME)
    h += ('<p><span class="badge"><b>&#9679;</b> Updated: <time id="live-date" datetime="%s">%s</time></span></p>\n'
          % (TODAY_ISO, TODAY_HUMAN))
    h += ('<div class="answer"><strong>Quick Answer:</strong> Search your city or locality to see '
          'modular kitchen and full-home interior costs, then get an instant quote on WhatsApp '
          'at <a data-wa href="%s" rel="noopener">%s</a>.</div>\n' % (WA_BASE, esc(DISPLAY_PHONE)))
    h += ('<div class="box"><label for="q"><strong>Search city or locality</strong></label>'
          '<input type="text" id="q" placeholder="e.g. Bhubaneswar, Patia, 751024" autocomplete="off">'
          '<ul id="results" class="grid" style="margin-top:12px"></ul></div>\n')
    h += '<h2>City Hubs (%d)</h2>\n<ul class="grid" id="cities">\n' % len(cities)
    for cs, items in cities.items():
        name = items[0]["city"]
        h += '<li><a href="/city-%s/" data-name="%s">%s<small>%s areas</small></a></li>\n' % (
            esc(cs), esc(name.lower()), esc(name), inr(len(items)))
    h += '</ul>\n<p id="nocity" class="small" hidden>No city matches. Try a locality name above.</p>\n'
    if SISTER_PORTALS:
        h += '<h2>Our Sister Portals</h2>\n<ul class="grid">\n'
        for n, u in SISTER_PORTALS:
            h += '<li><a href="%s" rel="noopener">%s</a></li>\n' % (esc(u), esc(n))
        h += "</ul>\n"
    h += "</main>\n" + footer() + sticky_bar()
    h += '<script src="/assets/sponsors.js"></script>\n<script src="/assets/home.js"></script>\n'
    h += ("<script>(function(){var d=document.getElementById('live-date');if(d){var n=new Date();"
          "d.textContent=n.toLocaleDateString('en-IN',{day:'numeric',month:'long',year:'numeric'});}"
          "})();</script>\n")
    h += "</body>\n</html>\n"
    return h


# --------------------------------------------------------------------------
# SITEMAPS
# --------------------------------------------------------------------------
def build_sitemaps(urls):
    per_file = max(1, math.ceil(len(urls) / SITEMAP_COUNT))
    for i in range(SITEMAP_COUNT):
        chunk = urls[i * per_file:(i + 1) * per_file]
        body = ['<?xml version="1.0" encoding="UTF-8"?>',
                '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
        for u in chunk:
            body.append("<url><loc>%s</loc><lastmod>%s</lastmod></url>" % (html.escape(u), TODAY_ISO))
        body.append("</urlset>")
        write(os.path.join(OUT_DIR, "sitemap-%d.xml" % (i + 1)), "\n".join(body) + "\n")

    idx = ['<?xml version="1.0" encoding="UTF-8"?>',
           '<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for i in range(SITEMAP_COUNT):
        idx.append("<sitemap><loc>%s/sitemap-%d.xml</loc><lastmod>%s</lastmod></sitemap>"
                   % (SITE_URL, i + 1, TODAY_ISO))
    idx.append("</sitemapindex>")
    write(os.path.join(OUT_DIR, "sitemap.xml"), "\n".join(idx) + "\n")
    write(os.path.join(OUT_DIR, "robots.txt"),
          "User-agent: *\nAllow: /\n\nSitemap: %s/sitemap.xml\n" % SITE_URL)
    return per_file


# --------------------------------------------------------------------------
# MAIN
# --------------------------------------------------------------------------
def main():
    rows = load_rows()
    if not rows:
        raise SystemExit("ERROR: no valid rows in %s" % DATA_FILE)

    cities = defaultdict(list)
    for r in rows:
        cities[r["city_slug"]].append(r)
    cities = OrderedDict(sorted(cities.items(), key=lambda kv: kv[1][0]["city"].lower()))
    for items in cities.values():
        for r in items:
            r["city_pages"] = len(items)

    clean_dir(OUT_DIR)
    os.makedirs(OUT_DIR, exist_ok=True)

    # assets
    write(os.path.join(OUT_DIR, "assets", "style.css"), CSS.strip() + "\n")
    write(os.path.join(OUT_DIR, "assets", "app.js"), APP_JS)
    write(os.path.join(OUT_DIR, "assets", "home.js"), HOME_JS)
    write(os.path.join(OUT_DIR, "assets", "sponsors.js"), SPONSORS_JS)
    write(os.path.join(OUT_DIR, "assets", "search-index.json"),
          json.dumps([[r["slug"], "%s, %s %s" % (r["locality"], r["city"], r["pincode"])]
                      for r in rows], ensure_ascii=False, separators=(",", ":")))

    urls = [SITE_URL + "/"]

    # home
    write(os.path.join(OUT_DIR, "index.html"), build_home(cities))

    # city hubs
    for cs, items in cities.items():
        write(os.path.join(OUT_DIR, "city-" + cs, "index.html"), build_city(cs, items))
        urls.append(city_url(cs))

    # landing pages
    for cs, items in cities.items():
        n = len(items)
        for i, r in enumerate(items):
            related = [items[(i + k) % n] for k in range(1, min(9, n))]
            write(os.path.join(OUT_DIR, r["slug"], "index.html"), build_landing(r, related))
            urls.append(page_url(r["slug"]))

    per_file = build_sitemaps(urls)

    print("Built %d landing pages, %d city hubs, 1 homepage." % (len(rows), len(cities)))
    print("Sitemaps: %d files x up to %d URLs (%d URLs total)." % (SITEMAP_COUNT, per_file, len(urls)))
    print("Output: %s/" % OUT_DIR)


if __name__ == "__main__":
    main()
