#!/usr/bin/env python3
"""Bouwt de meertalige site van antonwubben.nl.

Bron: templates/*.html met {{sleutels}} en strings/<taal>.json met de teksten.

Gebruik:  python3 _src/build.py
"""

import json
from html import escape
import posixpath
import re
from urllib.parse import parse_qsl, urlencode, urlsplit
from xml.etree import ElementTree
from pathlib import Path

SRC = Path(__file__).resolve().parent
OUT = SRC.parent
SITE = "https://antonwubben.nl"

LANGS = ["nl", "en", "de", "es", "fr", "it", "pt"]
DEFAULT = "nl"  # staat in de hoofdmap, zonder taalmap

# Pagina -> pad binnen een taalmap.
PAGES = {
    "home": "index.html",
    "wie": "wie/index.html",
    "glutenscan": "glutenscan/index.html",
    "privacy": "glutenscan/privacy.html",
    "glutenmaps": "glutenmaps/index.html",
    "gm_privacy": "glutenmaps/privacy.html",
}

GLOBE = (
    '<svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9"/>'
    '<path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/></svg>'
)

# De taalkiezer wijzigt de URL alleen na een expliciete keuze.
SCRIPT = """<script>
(function () {
  var sent = document.querySelector('.sent');
  if (sent && /[?&]sent=1/.test(location.search)) { sent.hidden = false; }
  document.querySelectorAll('.lang-switch select').forEach(function (select) {
    select.addEventListener('change', function () { location.href = this.value; });
    select.closest('.lang-switch').hidden = false;
  });
  document.querySelectorAll('.lang-links').forEach(function (fallback) {
    fallback.hidden = true;
  });

  var images = document.querySelectorAll('.image-reveal');
  if (!images.length || !('IntersectionObserver' in window) ||
      window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;

  // Afbeeldingen onder de vouw draaien pas in zodra ze zichtbaar en geladen zijn.
  var observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      var target = entry.target;
      observer.unobserve(target);
      var image = target.matches('img') ? target : target.querySelector('img');
      function reveal() { target.classList.add('is-visible'); }
      if (image.complete) reveal();
      else image.addEventListener('load', reveal, { once: true });
    });
  });
  images.forEach(function (image) { observer.observe(image); });
})();
</script>"""

# Gebruik de actuele Glutenmaps-privacy-HTML totdat de privacybron is gesynchroniseerd.
EXISTING_HTML_PAGES = {"gm_privacy"}


def page_path(lang: str, page: str) -> str:
    path = PAGES[page]
    if lang == DEFAULT:
        return path

    directory, filename = posixpath.split(path)
    stem, extension = posixpath.splitext(filename)
    localized_filename = f"{stem}_{lang}{extension}"
    return posixpath.join(directory, localized_filename) if directory else localized_filename


def relative(from_path: str, to_path: str) -> str:
    """Relatieve link van het ene uitvoerbestand naar het andere (werkt ook lokaal vanaf schijf)."""
    return posixpath.relpath(to_path, posixpath.dirname(from_path) or ".")


def root_prefix(from_path: str) -> str:
    depth = from_path.count("/")
    return "../" * depth


def load_strings() -> dict[str, dict[str, str]]:
    return {lang: json.loads((SRC / "strings" / f"{lang}.json").read_text(encoding="utf-8")) for lang in LANGS}


EVENT_POSITIONS = {"hero", "secondary_download", "footer", "cross_promotion", "homepage"}


def event_attributes(event: str, lang: str, page: str, *, app: str = "", position: str = "", **extra) -> str:
    """Geef vaste labels mee voor toekomstige meting, zonder iets te registreren."""
    if position and position not in EVENT_POSITIONS:
        raise ValueError(f"Onbekende meetpositie: {position}")
    fields = {"event": event, "language": lang, "page": page, "app": app, "position": position, **extra}
    return " ".join(f'data-{key.replace("_", "-")}="{escape(value)}"' for key, value in fields.items() if value)


def lang_switch(lang: str, page: str, strings: dict, floating: bool = False) -> str:
    here = page_path(lang, page)
    options = []
    links = []
    for other in LANGS:
        href = relative(here, page_path(other, page))
        name = strings[other]["lang_name"]
        selected = " selected" if other == lang else ""
        current = ' aria-current="page"' if other == lang else ""
        options.append(f'<option value="{href}"{selected} data-target-language="{other}">{name}</option>')
        event = event_attributes("language_change", lang, page, target_language=other)
        links.append(f'<li><a href="{href}" lang="{other}" hreflang="{other}"{current} {event}>{name}</a></li>')
    cls = "lang-switch floating" if floating else "lang-switch"
    label = strings[lang]["lang_label"]
    event = event_attributes("language_change", lang, page)
    return (
        f'<label class="{cls}" hidden>{GLOBE}<span>{lang.upper()}</span>'
        f'<select aria-label="{label}" {event}>{"".join(options)}</select></label>'
        f'<details class="lang-links"><summary aria-label="{label}">{GLOBE}<span>{lang.upper()}</span></summary>'
        f'<ul>{"".join(links)}</ul></details>'
    )


def page_url(lang: str, page: str) -> str:
    return f"{SITE}/{page_path(lang, page)}"


def canonical(lang: str, page: str) -> str:
    return f'<link rel="canonical" href="{page_url(lang, page)}">'


def alternates(page: str) -> str:
    lines = [f'<link rel="alternate" hreflang="{lang}" href="{page_url(lang, page)}">' for lang in LANGS]
    lines.append(f'<link rel="alternate" hreflang="x-default" href="{page_url(DEFAULT, page)}">')
    return "\n".join(lines)


def nav(lang: str, page: str, strings: dict) -> str:
    here = page_path(lang, page)
    s = strings[lang]
    # Op smalle schermen verdwijnen de links achter een knop met twee streepjes (zoals bij Apple); de
    # onzichtbare checkbox houdt bij of het menu open is, zodat er geen script voor nodig is.
    return (
        '<nav class="nav">\n'
        f'  <input type="checkbox" id="menu-toggle" class="menu-toggle" aria-label="{escape(s["nav_menu"])}" aria-controls="site-menu">\n'
        f'  <a class="brand" href="{relative(here, page_path(lang, "home"))}">Anton Wubben</a>\n'
        '  <ul class="nav-links" id="site-menu">\n'
        f'    <li><a href="{relative(here, page_path(lang, "wie"))}">{s["nav_wie"]}</a></li>\n'
        f'    <li><a href="{relative(here, page_path(lang, "glutenscan"))}">{s["nav_glutenscan"]}</a></li>\n'
        f'    <li><a href="{relative(here, page_path(lang, "glutenmaps"))}">{s["nav_glutenmaps"]}</a></li>\n'
        f"    <li>{lang_switch(lang, page, strings)}</li>\n"
        "  </ul>\n"
        '  <div class="nav-tools">\n'
        '    <label for="menu-toggle" class="menu-button"><span></span><span></span></label>\n'
        "  </div>\n"
        "</nav>"
    )


def ext(url: str, text: str) -> str:
    return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'


METADATA_PREFIXES = {
    "home": "home",
    "wie": "wie",
    "glutenscan": "gc",
    "privacy": "pv",
    "glutenmaps": "gm",
    "gm_privacy": "gp",
}
SOCIAL_LOCALES = {
    "nl": "nl_NL",
    "en": "en_GB",
    "de": "de_DE",
    "es": "es_ES",
    "fr": "fr_FR",
    "it": "it_IT",
    "pt": "pt_PT",
}
SOCIAL_IMAGES = {
    "home": ("wie/anton.jpg", "wie_portrait_alt"),
    "wie": ("wie/anton.jpg", "wie_portrait_alt"),
    "glutenscan": ("glutenscan/icon.png", "gc_icon_alt"),
    "privacy": ("glutenscan/icon.png", "gc_icon_alt"),
    "glutenmaps": ("glutenmaps/icon.png", "gm_icon_alt"),
    "gm_privacy": ("glutenmaps/icon.png", "gm_icon_alt"),
}


WEBSITE_ID = f"{SITE}/#website"
PERSON_ID = f"{SITE}/#person"
APPLE_DEVELOPER_PROFILE = "https://apps.apple.com/nl/developer/anton-wubben/id6824628989"
ASC_APP_IDS = {"glutenscan": "6824628987", "glutenmaps": "6830831651"}
APPLE_PROVIDER_TOKEN = "129638031"
APPLE_MEDIA_TYPE = "8"
CAMPAIGN_APP_NAMES = {"glutenscan": "GlutenScan", "glutenmaps": "GlutenMaps"}
APP_NAMES = {"glutenscan": "Glutenscan", "glutenmaps": "Glutenmaps"}
APP_SCREENSHOTS = {
    "glutenscan": ("scan.jpg", "resultaat.jpg", "uitleg.jpg", "zoeken.jpg"),
    "glutenmaps": tuple(f"{index:02}.webp" for index in range(1, 7)),
}
APP_FEATURES = {
    "glutenscan": ("gc_gallery_caption_1", "gc_gallery_caption_2", "gc_gallery_caption_4",
                   "gc_faq_15_answer", "gc_faq_19_answer"),
    "glutenmaps": ("gm_tagline", "gm_gallery_caption_2", "gm_gallery_caption_3",
                   "gm_gallery_caption_4", "gm_faq_7_answer", "gm_faq_11_answer",
                   "gm_faq_12_answer", "gm_faq_4_answer"),
}
PRIVACY_APPS = {"privacy": "glutenscan", "gm_privacy": "glutenmaps"}


def store_url(app: str, lang: str) -> str:
    storefront = ("gb" if lang == "en" else lang) + "/" if app == "glutenscan" else ""
    return f"https://apps.apple.com/{storefront}app/id{ASC_APP_IDS[app]}"


def campaign_url(app: str, lang: str = "", channel: str = "Website") -> str:
    # De officiële link voor Glutenscan geeft HTTP 404 in de standaardstorefront.
    # Gebruik voor de website de geverifieerde regionale bestemming met dezelfde campagne.
    base = store_url(app, lang) if app == "glutenscan" and lang else (
        f"https://apps.apple.com/app/apple-store/id{ASC_APP_IDS[app]}"
    )
    fields = {
        "pt": APPLE_PROVIDER_TOKEN,
        "ct": channel + CAMPAIGN_APP_NAMES[app],
        "mt": APPLE_MEDIA_TYPE,
    }
    parts = urlsplit(base)
    query = [(key, value) for key, value in parse_qsl(parts.query, keep_blank_values=True) if key not in fields]
    return parts._replace(query=urlencode([*query, *fields.items()])).geturl()


def screenshot_language(lang: str) -> str:
    return "nl" if lang == "nl" else "en"


def structured_data(lang: str, page: str, strings: dict) -> str:
    prefix = METADATA_PREFIXES[page]
    url = page_url(lang, page)
    description = strings[f"{prefix}_description"]
    website_ref = {"@id": WEBSITE_ID}
    person_ref = {"@id": PERSON_ID}
    app_refs = {app: {"@id": f"{SITE}/{app}/#app"} for app in ASC_APP_IDS}
    webpage = {
        "@type": "ProfilePage" if page == "wie" else "WebPage",
        "@id": f"{url}#webpage",
        "url": url,
        "name": strings[f"{prefix}_title"],
        "description": description,
        "inLanguage": lang,
        "isPartOf": website_ref,
    }
    person = {
        "@type": "Person",
        "@id": PERSON_ID,
        "name": "Anton Wubben",
        "url": page_url(DEFAULT, "wie"),
        "sameAs": APPLE_DEVELOPER_PROFILE,
    }
    graph = [webpage]
    if page == "home":
        graph.extend(({
            "@type": "WebSite",
            "@id": WEBSITE_ID,
            "name": "Anton Wubben",
            "url": f"{SITE}/",
            "description": {"@value": description, "@language": lang},
            "inLanguage": LANGS,
            "author": person_ref,
            "publisher": person_ref,
        }, person))
        webpage.update(about=person_ref, mentions=list(app_refs.values()))
    elif page == "wie":
        person.update(
            image=f"{SITE}/wie/anton.jpg",
            description={"@value": strings["wie_subtitle"], "@language": lang},
        )
        graph.append(person)
        webpage["mainEntity"] = person_ref
    elif page in ASC_APP_IDS:
        install = store_url(page, lang)
        directory = f"{SITE}/{page}/"
        graph.extend(({
            "@type": "MobileApplication",
            **app_refs[page],
            "name": APP_NAMES[page],
            "description": {"@value": description, "@language": lang},
            "url": directory,
            "identifier": ASC_APP_IDS[page],
            "operatingSystem": "iOS",
            "applicationCategory": "LifestyleApplication",
            "author": person_ref,
            "image": f"{directory}icon.png",
            "screenshot": [f"{directory}screenshots/{screenshot_language(lang)}/{file}"
                           for file in APP_SCREENSHOTS[page]],
            "installUrl": install,
            "inLanguage": LANGS,
            "offers": {"@type": "Offer", "price": 0, "url": install},
            "featureList": [{"@value": strings[key], "@language": lang}
                            for key in APP_FEATURES[page]],
        }, person))
        webpage["mainEntity"] = app_refs[page]
    else:
        webpage["about"] = app_refs[PRIVACY_APPS[page]]

    payload = json.dumps({"@context": "https://schema.org", "@graph": graph},
                         ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return '<script type="application/ld+json">' + payload.replace("<", r"\u003c") + "</script>"


def metadata(lang: str, page: str, strings: dict) -> str:
    prefix = METADATA_PREFIXES[page]
    title = strings[f"{prefix}_title"]
    description = strings[f"{prefix}_description"]
    image_path, alt_key = SOCIAL_IMAGES[page]
    image_url = f"{SITE}/{image_path}"
    image_alt = strings[alt_key]
    if page == "privacy":
        image_alt = image_alt.replace("Glutenscan", "GlutenScan")

    open_graph = [
        ("title", title),
        ("description", description),
        ("type", "website"),
        ("url", page_url(lang, page)),
        ("site_name", "Anton Wubben"),
        ("locale", SOCIAL_LOCALES[lang]),
        *[("locale:alternate", SOCIAL_LOCALES[other]) for other in LANGS if other != lang],
        ("image", image_url),
        ("image:alt", image_alt),
    ]
    twitter = [
        ("card", "summary"),
        ("title", title),
        ("description", description),
        ("image", image_url),
        ("image:alt", image_alt),
    ]
    lines = [f"<title>{escape(title, quote=False)}</title>", f'<meta name="description" content="{escape(description)}">']
    lines.extend(f'<meta property="og:{key}" content="{escape(value)}">' for key, value in open_graph)
    lines.extend(f'<meta name="twitter:{key}" content="{escape(value)}">' for key, value in twitter)
    lines.append(structured_data(lang, page, strings))
    return "\n".join(lines)



def product_faq(lang: str, page: str, strings: dict) -> str:
    """Render the same native disclosure component on both product pages."""
    prefix = "gc" if page == "glutenscan" else "gm"
    question_key = re.compile(rf"{prefix}_faq_(\d+)_question")
    numbers = sorted(int(match[1]) for key in strings if (match := question_key.fullmatch(key)))
    rows = []
    for number in numbers:
        question = escape(strings[f"{prefix}_faq_{number}_question"])
        answer = escape(strings[f"{prefix}_faq_{number}_answer"])
        event = event_attributes("faq_open", lang, page, app=page, faq=str(number))
        rows.append(
            f'    <details {event}>\n'
            f'      <summary>{question}<span class="faq-indicator" aria-hidden="true"></span></summary>\n'
            f'      <p>{answer}</p>\n'
            f'    </details>'
        )
    return "\n".join(rows)



def render(lang: str, page: str, templates: dict, strings: dict) -> str:
    here = page_path(lang, page)
    s = dict(strings[lang])
    root = root_prefix(here)

    # Links in lopende tekst.
    s["wie_p4"] = s["wie_p4"].replace("{haskoning}", ext("https://www.haskoning.com", "Haskoning"))
    s["wie_p6"] = s["wie_p6"].replace(
        "{glutenscan}", f'<a href="{relative(here, page_path(lang, "glutenscan"))}">Glutenscan</a>'
    )
    s["pv_off_p"] = (
        s["pv_off_p"]
        .replace("{off}", ext("https://world.openfoodfacts.org", "Open Food Facts"))
        .replace("{off_privacy}", ext("https://world.openfoodfacts.org/privacy", s["pv_off_privacy_text"]))
    )
    s["pv_usda_p"] = (
        s["pv_usda_p"]
        .replace("{usda}", ext("https://fdc.nal.usda.gov", "USDA FoodData Central"))
        .replace("{usda_privacy}", ext("https://www.usda.gov/privacy-policy", s["pv_usda_privacy_text"]))
    )
    s["pv_feedback_p"] = s["pv_feedback_p"].replace("{formsubmit}", ext("https://formsubmit.co", "FormSubmit"))
    s["pv_tips_p"] = s["pv_tips_p"].replace(
        "{apple_privacy}", ext("https://www.apple.com/legal/privacy/", s["pv_apple_privacy_text"])
    )

    s["gp_servers_p"] = s["gp_servers_p"].replace("{supabase}", ext("https://supabase.com/privacy", "Supabase"))
    s["gp_search_p"] = s["gp_search_p"].replace(
        "{apple_privacy}", ext("https://www.apple.com/legal/privacy/", s["gp_apple_privacy_text"])
    )
    s["gp_route_p"] = s["gp_route_p"].replace(
        "{apple_privacy}", ext("https://www.apple.com/legal/privacy/", s["gp_apple_privacy_text"])
    )
    s["gp_reviews_p"] = s["gp_reviews_p"].replace(
        "{google_privacy}", ext("https://policies.google.com/privacy", s["gp_google_privacy_text"])
    )
    s["gp_osm_p"] = s["gp_osm_p"].replace("{osm}", ext("https://www.openstreetmap.org", "OpenStreetMap"))

    s.update(
        metadata=metadata(lang, page, s),
        gc_screenshot_language=screenshot_language(lang),
        gc_app_store_url=escape(campaign_url("glutenscan", lang)),
        gm_app_store_url=escape(campaign_url("glutenmaps", lang)),
        gm_screenshot_language=screenshot_language(lang),
        product_faq=product_faq(lang, page, s) if page in {"glutenscan", "glutenmaps"} else "",
        lang=lang,
        root=root,
        canonical=canonical(lang, page),
        alternates=alternates(page),
        nav=nav(lang, page, strings),
        lang_switch_floating=lang_switch(lang, page, strings, floating=True),
        script=SCRIPT,
        url_home=relative(here, page_path(lang, "home")),
        url_wie=relative(here, page_path(lang, "wie")),
        url_glutenmaps=relative(here, page_path(lang, "glutenmaps")),
        url_glutenscan=relative(here, page_path(lang, "glutenscan")),
        url_privacy=relative(here, page_path(lang, "privacy")),
        url_gm_privacy=relative(here, page_path(lang, "gm_privacy")),
        page_url=page_url(lang, page),
    )

    if page in ASC_APP_IDS:
        other = "glutenmaps" if page == "glutenscan" else "glutenscan"
        s.update(
            view_event=event_attributes("product_page_view", lang, page, app=page),
            hero_event=event_attributes("app_store_click", lang, page, app=page, position="hero"),
            download_event=event_attributes("app_store_click", lang, page, app=page, position="secondary_download"),
            related_event=event_attributes("cross_promotion_click", lang, page, app=other, position="cross_promotion"),
            related_download_event=event_attributes("app_store_click", lang, page, app=other, position="cross_promotion"),
        )
    elif page == "home":
        for app in ASC_APP_IDS:
            s[f"{app}_tile_event"] = event_attributes("cross_promotion_click", lang, page, app=app, position="homepage")

    html = templates[page]

    def sub(match: re.Match) -> str:
        key = match.group(1)
        if key not in s:
            raise KeyError(f"Onbekende sleutel {{{{{key}}}}} in template {page} ({lang})")
        return escape(s[key]) if key.startswith(("gc_gallery", "gc_author", "gc_faq", "gc_maps", "gc_result_image", "gc_scan_image", "gc_rules_image", "gc_search_image", "gc_download_title", "gm_gallery_", "gm_author_", "gm_scan_", "gm_download_title", "gm_tagline")) else s[key]

    return re.sub(r"\{\{(\w+)\}\}", sub, html)


def update_existing_html(html: str, lang: str, page: str, strings: dict, css_version: str) -> str:
    """Ververs de gedeelde onderdelen zonder de privacytekst te herschrijven."""
    html = re.sub(r'^<link rel="canonical"[^>]*>\n', "", html, flags=re.MULTILINE)
    localized = strings[lang]
    replacements = (
        (r'^<title>[^<]*</title>(?:\n<meta (?:name="description"|property="og:[^"]+"|name="twitter:[^"]+")[^>]*>)*'
         r'(?:\n<script type="application/ld\+json">[^\n]*</script>)?',
         metadata(lang, page, localized)),
        (r'(?:^<link rel="alternate" hreflang="[^"]+" href="[^"]+">\n)+',
         canonical(lang, page) + "\n" + alternates(page) + "\n"),
        (r'<nav class="nav">.*?</nav>', nav(lang, page, strings).rstrip()),
        (r'<script>\n\(function \(\) \{.*?</script>', SCRIPT),
        (r'(?<=style\.css\?v=)[a-f0-9]+(?=")', css_version),
    )
    replacements += ((r'<h1>[^<]*</h1>', f'<h1>{escape(localized["gp_h1"])}</h1>'),)
    for pattern, replacement in replacements:
        html, count = re.subn(pattern, lambda _: replacement, html, flags=re.MULTILINE | re.DOTALL)
        if count != 1:
            raise ValueError(f"Verwacht één gedeeld HTML-onderdeel in {page_path(lang, page)}: {pattern}")
    return html


def sitemap(paths: list[str]) -> str:
    root = ElementTree.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    for path in sorted(paths):
        url = ElementTree.SubElement(root, "url")
        ElementTree.SubElement(url, "loc").text = f"{SITE}/{path}"
    ElementTree.indent(root, space="  ")
    return '<?xml version="1.0" encoding="UTF-8"?>\n' + ElementTree.tostring(root, encoding="unicode") + "\n"


def main() -> None:
    import hashlib

    strings = load_strings()
    templates = {page: (SRC / "templates" / f"{page}.html").read_text(encoding="utf-8") for page in PAGES}
    css_version = hashlib.sha1((OUT / "style.css").read_bytes()).hexdigest()[:8]
    templates = {page: html.replace('style.css"', f'style.css?v={css_version}"') for page, html in templates.items()}

    base = set(strings[DEFAULT])
    for lang in LANGS:
        missing = base - set(strings[lang])
        extra = set(strings[lang]) - base
        if missing or extra:
            raise SystemExit(f"{lang}.json: ontbreekt {sorted(missing)}, overbodig {sorted(extra)}")

    # Valideer en render alle pagina's voordat er bestaande uitvoer wordt vervangen.
    output = {}
    for lang in LANGS:
        for page in PAGES:
            path = page_path(lang, page)
            if page in EXISTING_HTML_PAGES:
                current = (OUT / path).read_text(encoding="utf-8")
                output[path] = update_existing_html(current, lang, page, strings, css_version)
            else:
                output[path] = render(lang, page, templates, strings)

    sitemap_xml = sitemap(list(output))
    for path, html in output.items():
        target = OUT / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding="utf-8")
    (OUT / "sitemap.xml").write_text(sitemap_xml, encoding="utf-8")

    print(f"{len(output)} pagina's geschreven:")
    for path in output:
        print("  " + path)


if __name__ == "__main__":
    main()
