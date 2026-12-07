#!/usr/bin/env python3
"""King Solomon · Project Journal — static builder.

Usage:
    python3 build.py              # build every edition in editions/
    python3 build.py 122026       # build (and archive-index) a single edition + index

Output (dist/):
    site/       -> upload to the document root of updates.sivaninvestgroup.com
    preview/    -> self-contained copy of the latest edition with relative paths (local / artifact preview)
    resend/     -> Resend template "עידכון משקיעים חודשי" (+ variables per edition), filled email, plain text, WhatsApp
Content lives in editions/<MMYYYY>/edition.json; design lives in templates/ + static/. A new month never touches design.
"""
from __future__ import annotations
import re
from markupsafe import Markup, escape

import datetime as dt
import hashlib
import html
import json
import shutil
import subprocess
import sys
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parent
EDITIONS = ROOT / "editions"
STATIC = ROOT / "static"
DIST = ROOT / "dist"
SITE_URL = "https://www.updates.sivaninvestgroup.com"
HE_MONTHS = ["ינו׳", "פבר׳", "מרץ", "אפר׳", "מאי", "יוני", "יולי", "אוג׳", "ספט׳", "אוק׳", "נוב׳", "דצמ׳"]

env = Environment(loader=FileSystemLoader(ROOT / "templates"), autoescape=select_autoescape(["html", "html.j2"]),
                  trim_blocks=True, lstrip_blocks=True)

_NUMRUN = re.compile(r"\d(?:[\d.,:/]*\d)?(?:\s?[–-]\s?\d(?:[\d.,:/]*\d)?)+|\d{1,2}\.\d{1,2}(?:\.\d{4})?")


def bidi(text) -> Markup:
    """Isolate numeric ranges/dates (e.g. 2.5–3.8, 24.11) so RTL text never reverses them."""
    out = _NUMRUN.sub(lambda m: f'<bdi dir="ltr">{m.group(0)}</bdi>', str(escape(text)))
    return Markup(out)


env.filters["bidi"] = bidi
env.globals["group"] = json.loads((ROOT / "group.json").read_text("utf8"))


def dlabel(iso: str) -> str:
    d = dt.date.fromisoformat(iso)
    return f"{d.day}.{d.month}.{d.year}"


# ---------------------------------------------------------------- images
def save_variant(src: Path, out: Path, width: int | None, fmt: str, quality: int, crop: tuple[int, int] | None = None):
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        with Image.open(out) as im:
            return im.size
    with Image.open(src) as im:
        im = ImageOps.exif_transpose(im).convert("RGB")
        if crop:
            im = ImageOps.fit(im, crop, Image.LANCZOS, centering=(0.5, 0.5))
        elif width and im.width > width:
            im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        kw = {"quality": quality}
        if fmt == "JPEG":
            kw.update(optimize=True, progressive=True)
        else:
            kw.update(method=6)
        im.save(out, fmt, **kw)
        return im.size


class Media:
    def __init__(self, ed_dir: Path, out_assets: Path, url_assets: str):
        self.src = ed_dir / "source"
        self.out = out_assets
        self.url = url_assets
        self.meta = {Path(m["file"]).stem: m for m in json.loads((self.src / "media.json").read_text("utf8"))}

    def photo(self, key: str) -> dict:
        m = self.meta[key]
        src = self.src / "photos" / f"{key}.jpg"
        with Image.open(src) as im:
            W, H = im.size
        sm = save_variant(src, self.out / "img" / f"{key}-800.webp", 800, "WEBP", 78)
        lg = save_variant(src, self.out / "img" / f"{key}-1600.webp", 1600, "WEBP", 80)
        save_variant(src, self.out / "img" / f"{key}-1600.jpg", 1600, "JPEG", 82)
        u = f"{self.url}img/{key}"
        return {"key": key, "w800": f"{u}-800.webp", "w1600": f"{u}-1600.webp",
                "srcset": f"{u}-800.webp {sm[0]}w, {u}-1600.webp {lg[0]}w",
                "jpg": f"{u}-1600.jpg", "full": f"{u}-1600.webp", "w": lg[0], "h": lg[1], "portrait": H > W,
                "caption": m["caption"], "alt": m["caption"], "date": m["date"], "dateLabel": dlabel(m["date"]),
                "label": "צילום שטח", "source": m["source"]}

    def render(self, rel: str, name: str, alt: str, label: str) -> dict:
        src = self.src / rel
        for w in (800, 1600, 2000):
            save_variant(src, self.out / "img" / f"{name}-{w}.webp", w, "WEBP", 80)
        size = save_variant(src, self.out / "img" / f"{name}-2000.jpg", 2000, "JPEG", 80)
        u = f"{self.url}img/{name}"
        return {"w800": f"{u}-800.webp", "w1600": f"{u}-1600.webp", "w2000": f"{u}-2000.webp", "jpg": f"{u}-2000.jpg",
                "w": size[0], "h": size[1], "alt": alt, "caption": label, "label": label, "date": None}


def faststart(src: Path, out: Path):
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        return
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c", "copy", "-movflags", "+faststart", str(out)])
    if r.returncode != 0:
        shutil.copy2(src, out)


# ---------------------------------------------------------------- edition
def build_edition(slug: str, mode: str) -> dict:
    """mode = 'site' (root-absolute URLs under /<slug>/) or 'preview' (relative URLs)."""
    ed_dir = EDITIONS / slug
    e = json.loads((ed_dir / "edition.json").read_text("utf8"))
    if mode == "site":
        out_dir = DIST / "site" / slug
        shared, assets, archive_href, robots = "/_shared/", f"/{slug}/assets/", "/", "index, follow, max-image-preview:large"
    else:
        out_dir = DIST / "preview"
        shared, assets, archive_href, robots = "shared/", "assets/", SITE_URL + "/", "noindex, nofollow"
    out_assets = out_dir / "assets"
    md = Media(ed_dir, out_assets, assets)

    hero = md.render(e["hero"]["image"], "hero", e["hero"]["imageAlt"], e["hero"]["imageLabel"])
    villas = md.render("renders/villas-pools.jpg", "villas", "הדמיה אדריכלית של וילות הפרויקט עם בריכות פרטיות", "הדמיה אדריכלית")

    def media_for(key: str) -> dict:
        if key == "render:villas":
            return villas
        if key == "render:hero":
            return hero
        return md.photo(key)

    # gallery newest → oldest (stable by file number)
    keys = sorted(md.meta, key=lambda k: (-dt.date.fromisoformat(md.meta[k]["date"]).toordinal(), k))
    gallery = [md.photo(k) for k in keys]
    counts = {}
    for p in gallery:
        counts[p["date"]] = counts.get(p["date"], 0) + 1
    gallery_json = json.dumps([{k: p[k] for k in ("full", "srcset", "caption", "date", "dateLabel")} for p in gallery],
                              ensure_ascii=False).replace("</", "<\\/")

    # videos (lossless remux with faststart) + posters
    videos = []
    for v in e["videos"]:
        s = ed_dir / "source" / v["file"]
        faststart(s, out_assets / "video" / s.name)
        p = ed_dir / "source" / v["poster"]
        save_variant(p, out_assets / "video" / p.name, 720, "JPEG", 80)
        videos.append({**v, "src": f"{assets}video/{s.name}", "poster": f"{assets}video/{p.name}", "dateLabel": dlabel(v["date"])})

    # charts
    (out_assets / "charts").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ed_dir / "source" / e["engineeringDiagram"]["image"], out_assets / "charts" / "engineering.svg")
    eng_svg = f"{assets}charts/engineering.svg"

    c = e["scheduleChart"]
    a, b = dt.date.fromisoformat(c["start"]), dt.date.fromisoformat(c["end"])
    span = (b - a).days
    pct = lambda iso: round((dt.date.fromisoformat(iso) - a).days / span * 100, 2)
    ticks, d = [], dt.date(a.year, a.month, 1)
    while d <= b:
        if d > a:
            ticks.append({"pct": pct(d.isoformat()), "label": HE_MONTHS[d.month - 1] + (f" {str(d.year)[2:]}" if d.month == 1 else "")})
        d = dt.date(d.year + (d.month // 12), d.month % 12 + 1, 1)
    chart = {"ticks": ticks, "today_pct": pct(c["today"]),
             "rows": [{**r, "pct": round(pct(r["to"]) - pct(r["from"]), 2)} for r in c["rows"]]}

    # OG + email images (production URLs always)
    save_variant(ed_dir / "source" / e["hero"]["image"], out_assets / "og.jpg", None, "JPEG", 82, crop=(1200, 630))
    save_variant(ed_dir / "source" / e["hero"]["image"], out_assets / "email" / "hero.jpg", None, "JPEG", 80, crop=(1184, 666))
    for k in e["email"]["photos"]:
        save_variant(ed_dir / "source" / "photos" / f"{k}.jpg", out_assets / "email" / f"{k}.jpg", None, "JPEG", 80, crop=(368, 460))
    og_image = f"{SITE_URL}/{slug}/assets/og.jpg"

    nav = [{"id": s["id"], "num": s["num"], "label": s["nav"]} for s in e["sections"]]
    nav += [{"id": e["gallery"]["id"], "num": e["gallery"]["num"], "label": e["gallery"]["nav"]},
            {"id": e["milestones"]["id"], "num": e["milestones"]["num"], "label": e["milestones"]["nav"]},
            {"id": e["cta"]["id"], "num": e["cta"]["num"], "label": e["cta"]["nav"]}]

    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "Article", "headline": e["hero"]["title"],
        "description": e["seo"]["description"], "inLanguage": "he", "datePublished": e["dateAsOf"],
        "dateModified": e["dateAsOf"], "mainEntityOfPage": e["canonical"], "image": [og_image],
        "author": {"@type": "Organization", "name": "Sivan Invest Group", "url": "https://sivaninvestgroup.com"},
        "publisher": {"@type": "Organization", "name": "Sivan Invest Group", "url": "https://sivaninvestgroup.com",
                      "logo": {"@type": "ImageObject", "url": f"{SITE_URL}/_shared/brand/sig-dark.png"}},
        "about": {"@type": "Place", "name": "King Solomon, Kalyves, Chania, Crete"},
    }, ensure_ascii=False).replace("</", "<\\/")

    page = env.get_template("page.html.j2").render(
        e=e, nav=nav, hero=hero, media_for=media_for, gallery=gallery, gallery_json=gallery_json, counts=counts,
        videos=videos, chart=chart, eng_svg=eng_svg, shared=shared, version=VERSION, og_image=og_image,
        jsonld=jsonld, robots=robots, archive_href=archive_href)
    (out_dir / "index.html").write_text(page, "utf8")

    if mode == "site":
        build_email(e, slug, out_dir)
    return {"slug": slug, "edition": e["edition"], "title": e["hero"]["title"], "monthEn": e["monthLabelEn"],
            "asof": e["dateAsOfLabel"], "href": f"/{slug}", "thumb": f"/{slug}/assets/img/hero-800.webp",
            "alt": e["hero"]["imageAlt"], "og": og_image, "date": e["dateAsOf"], "status": e.get("status"),
            "thumb1600": f"/{slug}/assets/img/hero-1600.webp", "thumbJpg": f"/{slug}/assets/img/hero-2000.jpg",
            "subtitle": e["hero"]["subtitle"], "monthHe": e["monthLabel"], "kpis": e["kpis"],
            "dek": e["email"]["lead"], "media": e.get("modules", {}).get("media")}


# ---------------------------------------------------------------- email
TEMPLATE_KEYS = ["SUBJECT", "PREHEADER", "EDITION_NUMBER", "EDITION_MONTH_EN", "DATE_AS_OF", "LOGO_URL", "SIG_LOGO_URL",
                 "HERO_IMAGE_URL", "HERO_ALT", "HERO_LABEL", "HEADLINE", "SUBHEAD", "LEAD",
                 "KPI_1_VALUE", "KPI_1_LABEL", "KPI_2_VALUE", "KPI_2_LABEL", "KPI_3_VALUE", "KPI_3_LABEL",
                 "PHOTO_1_URL", "PHOTO_1_CAPTION", "PHOTO_1_DATE", "PHOTO_2_URL", "PHOTO_2_CAPTION", "PHOTO_2_DATE",
                 "PHOTO_3_URL", "PHOTO_3_CAPTION", "PHOTO_3_DATE",
                 "CLOSING", "CTA_URL", "CTA_LABEL", "SIGNOFF", "DISCLAIMER", "ARCHIVE_URL"]


def email_vars(e: dict, slug: str) -> dict:
    em = e["email"]
    meta = {Path(m["file"]).stem: m for m in json.loads((EDITIONS / slug / "source" / "media.json").read_text("utf8"))}
    base = f"{SITE_URL}/{slug}/assets/email/"
    v = {"SUBJECT": em["subject"], "PREHEADER": em["preheader"], "EDITION_NUMBER": f"{e['edition']:02d}",
         "EDITION_MONTH_EN": e["monthLabelEn"].upper(), "DATE_AS_OF": dlabel(e["dateAsOf"]),
         "LOGO_URL": f"{SITE_URL}/_shared/brand/solomon-light.png", "SIG_LOGO_URL": f"{SITE_URL}/_shared/brand/sig-light.png",
         "HERO_IMAGE_URL": base + "hero.jpg", "HERO_ALT": e["hero"]["imageAlt"], "HERO_LABEL": e["hero"]["imageLabel"],
         "HEADLINE": em["headline"], "SUBHEAD": em["subhead"], "LEAD": em["lead"],
         "CLOSING": em["closing"], "CTA_URL": f"{e['canonical']}?{em['utm']}", "CTA_LABEL": em["ctaLabel"],
         "SIGNOFF": em["signoff"], "DISCLAIMER": em["disclaimer"], "ARCHIVE_URL": SITE_URL + "/"}
    for i, k in enumerate(em["kpis"], 1):
        v[f"KPI_{i}_VALUE"], v[f"KPI_{i}_LABEL"] = k["value"], k["label"]
    for i, k in enumerate(em["photos"], 1):
        v[f"PHOTO_{i}_URL"], v[f"PHOTO_{i}_CAPTION"], v[f"PHOTO_{i}_DATE"] = base + f"{k}.jpg", meta[k]["caption"], dlabel(meta[k]["date"])
    assert set(v) == set(TEMPLATE_KEYS), set(TEMPLATE_KEYS) ^ set(v)
    return v


def render_email(v: dict, unsub: str) -> tuple[str, str]:
    hv = {k: html.escape(x).replace("\n", "<br>") for k, x in v.items()}
    hv["UNSUBSCRIBE_URL"] = unsub
    tpl = env.get_template("newsletter.html.j2")
    # values are pre-escaped -> mark safe via a wrapper
    from markupsafe import Markup, escape
    h = tpl.render(v={k: Markup(x) for k, x in hv.items()}, brand_base=f"{SITE_URL}/_shared/brand/")
    t = env.get_template("newsletter.txt.j2").render(v={**v, "UNSUBSCRIBE_URL": unsub})
    return h, t


def build_email(e: dict, slug: str, out_dir: Path):
    v = email_vars(e, slug)
    rdir = DIST / "resend"
    rdir.mkdir(parents=True, exist_ok=True)
    # 1) filled edition (web version + archive)
    h, t = render_email(v, "{{{RESEND_UNSUBSCRIBE_URL}}}")
    (rdir / f"newsletter-{slug}.html").write_text(h, "utf8")
    (rdir / f"newsletter-{slug}.txt").write_text(t, "utf8")
    web_h, web_t = render_email(v, f"mailto:support@kingsolomoncrete.com?subject=unsubscribe")
    (out_dir / "newsletter.html").write_text(web_h.replace("<head>", '<head>\n<meta name="robots" content="noindex">', 1), "utf8")
    # 2) reusable Resend template with variables
    placeholders = {k: "{{{" + k + "}}}" for k in TEMPLATE_KEYS}
    th, tt = render_email(placeholders, "{{{RESEND_UNSUBSCRIBE_URL}}}")
    (rdir / "template-monthly-investor-update.html").write_text(th, "utf8")
    (rdir / "template-monthly-investor-update.txt").write_text(tt, "utf8")
    (rdir / f"variables-{slug}.json").write_text(json.dumps(v, ensure_ascii=False, indent=2), "utf8")
    wa = EDITIONS / slug / "source" / "copy" / "WHATSAPP.txt"
    if wa.exists():
        shutil.copy2(wa, rdir / f"whatsapp-{slug}.txt")


# ---------------------------------------------------------------- site-level
def copy_shared(dest: Path):
    (dest / "brand").mkdir(parents=True, exist_ok=True)
    for f in ("journal.css", "journal.js"):
        shutil.copy2(STATIC / f, dest / f)
    for f in (STATIC / "brand").iterdir():
        shutil.copy2(f, dest / "brand" / f.name)
    (dest / "archive").mkdir(parents=True, exist_ok=True)
    for f in (STATIC / "archive").iterdir():
        shutil.copy2(f, dest / "archive" / f.name)


def archive_modules(slug: str) -> dict:
    e = json.loads((EDITIONS / slug / "edition.json").read_text("utf8"))
    m = e.get("modules", {})
    return {"media": m.get("media"), "why": m.get("why"), "cta": e["cta"], "footer": e["footer"]}


def archive_jsonld(live: list[dict]) -> Markup:
    data = {"@context": "https://schema.org", "@type": "CollectionPage", "name": "יומן הפרויקט · King Solomon",
            "url": SITE_URL + "/", "inLanguage": "he",
            "hasPart": [{"@type": "Article", "headline": x["title"], "url": f"{SITE_URL}/{x['slug']}",
                         "datePublished": x["date"], "image": x["og"]} for x in live]}
    return Markup(json.dumps(data, ensure_ascii=False).replace("</", "<\\/"))


def write_site_files(editions: list[dict]):
    site = DIST / "site"
    live = sorted([x for x in editions], key=lambda x: x["date"], reverse=True)
    (site / "index.html").write_text(env.get_template("index.html.j2").render(
        editions=live, site=SITE_URL, shared="/_shared/", version=VERSION, latest_og=live[0]["og"],
        robots="index, follow", jsonld=archive_jsonld(live), **archive_modules(live[0]["slug"])), "utf8")
    urls = [f"  <url><loc>{SITE_URL}/</loc><lastmod>{live[0]['date']}</lastmod></url>"]
    urls += [f"  <url><loc>{SITE_URL}/{x['slug']}</loc><lastmod>{x['date']}</lastmod></url>" for x in live]
    (site / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "\n".join(urls) + "\n</urlset>\n", "utf8")
    (site / "robots.txt").write_text(f"User-agent: *\nDisallow: /*/newsletter.html\nSitemap: {SITE_URL}/sitemap.xml\n", "utf8")
    shutil.copy2(ROOT / "deploy" / "htaccess-journal.conf", site / "htaccess-journal.conf")


def version() -> str:
    h = hashlib.sha1()
    for f in ("journal.css", "journal.js", "../group.json"):
        h.update((STATIC / f).read_bytes())
    return h.hexdigest()[:8]


VERSION = version()

if __name__ == "__main__":
    slugs = sys.argv[1:] or sorted(p.name for p in EDITIONS.iterdir() if (p / "edition.json").exists())
    all_slugs = sorted(p.name for p in EDITIONS.iterdir() if (p / "edition.json").exists())
    copy_shared(DIST / "site" / "_shared")
    infos = []
    for s in all_slugs:
        info = build_edition(s, "site") if s in slugs else None
        if info is None:  # still need index metadata for untouched editions
            info = build_edition(s, "site")
        infos.append(info)
    latest = max(infos, key=lambda x: x["date"])["slug"]
    if (DIST / "preview").exists():
        shutil.rmtree(DIST / "preview")
    copy_shared(DIST / "preview" / "shared")
    build_edition(latest, "preview")
    write_site_files(infos)
    print(f"built {', '.join(i['slug'] for i in infos)} · css/js v{VERSION} · preview={latest}")
