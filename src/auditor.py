from __future__ import annotations

import asyncio
import json
import re
import time
from typing import Any
from urllib.parse import urljoin, urlparse

import httpx
from bs4 import BeautifulSoup

AI_BOTS = [
    "GPTBot",
    "OAI-SearchBot",
    "ChatGPT-User",
    "ClaudeBot",
    "PerplexityBot",
    "Google-Extended",
    "Applebot-Extended",
    "CCBot",
    "Amazonbot",
    "Bytespider",
]

SCHEMA_REQUIRED_PROPS: dict[str, list[str]] = {
    "Organization": ["name", "url"],
    "WebSite": ["name", "url"],
    "Article": ["headline", "author", "datePublished"],
    "NewsArticle": ["headline", "author", "datePublished"],
    "BlogPosting": ["headline", "author", "datePublished"],
    "Product": ["name", "offers"],
    "SoftwareApplication": ["name", "applicationCategory"],
    "FAQPage": ["mainEntity"],
    "BreadcrumbList": ["itemListElement"],
    "LocalBusiness": ["name", "address"],
}

DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; ApifyGEOSEOAuditor/1.0; +https://apify.com)",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}


def normalize_url(raw: str) -> str:
    u = raw.strip()
    if not u:
        return ""
    if not u.startswith(("http://", "https://")):
        u = "https://" + u
    return u


def parse_robots_for_bots(robots_txt: str, bots: list[str]) -> dict[str, str]:
    """Evaluate robots.txt rules for specific AI crawlers with wildcard (*) fallback."""
    if not robots_txt.strip():
        return {b: "allowed_no_robots" for b in bots}

    groups: list[tuple[list[str], list[tuple[str, str]]]] = []
    curr_agents: list[str] = []
    curr_rules: list[tuple[str, str]] = []

    for raw_line in robots_txt.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip().lower()
        val = v.strip()
        if key == "user-agent":
            if curr_rules:
                groups.append((curr_agents, curr_rules))
                curr_agents, curr_rules = [], []
            curr_agents.append(val.lower())
        elif key in ("allow", "disallow"):
            if not curr_agents:
                curr_agents = ["*"]
            curr_rules.append((key, val))
    if curr_agents or curr_rules:
        groups.append((curr_agents, curr_rules))

    def _eval_rules(rules: list[tuple[str, str]]) -> str:
        best_len = -1
        decision = "allowed"
        for directive, path_pat in rules:
            if path_pat == "":
                if directive == "disallow" and best_len < 0:
                    decision = "allowed"
                continue
            # Check root "/" impact
            if "/" .startswith(path_pat.rstrip("*")) or path_pat == "/":
                plen = len(path_pat)
                if plen >= best_len:
                    best_len = plen
                    decision = "blocked" if directive == "disallow" else "allowed"
        return decision

    wildcard_rules: list[tuple[str, str]] = []
    for agents, rules in groups:
        if "*" in agents:
            wildcard_rules.extend(rules)

    out: dict[str, str] = {}
    for bot in bots:
        bl = bot.lower()
        specific_rules: list[tuple[str, str]] = []
        for agents, rules in groups:
            if any(bl == a or bl in a for a in agents if a != "*"):
                specific_rules.extend(rules)
        if specific_rules:
            out[bot] = _eval_rules(specific_rules) + "_explicit"
        elif wildcard_rules:
            out[bot] = _eval_rules(wildcard_rules) + "_wildcard"
        else:
            out[bot] = "allowed_default"
    return out


def _flatten_jsonld_items(obj: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    if isinstance(obj, dict):
        if "@graph" in obj and isinstance(obj["@graph"], list):
            for sub in obj["@graph"]:
                items.extend(_flatten_jsonld_items(sub))
        else:
            items.append(obj)
    elif isinstance(obj, list):
        for sub in obj:
            items.extend(_flatten_jsonld_items(sub))
    return items


async def fetch_domain_intel(client: httpx.AsyncClient, origin: str) -> dict[str, Any]:
    """Fetch /robots.txt, /llms.txt, /llms-full.txt, and /sitemap.xml concurrently once per domain."""
    async def _probe(path: str, max_bytes: int = 120000) -> tuple[int, str]:
        try:
            r = await client.get(urljoin(origin, path), timeout=10.0, follow_redirects=True)
            ct = (r.headers.get("content-type") or "").lower()
            txt = r.text[:max_bytes] if r.status_code == 200 else ""
            # Guard against SPA soft-404 returning HTML shell for /llms.txt
            if path in ("/llms.txt", "/llms-full.txt") and ("<!doctype html" in txt[:300].lower() or "<html" in txt[:300].lower()):
                return (404, "")
            return (r.status_code, txt)
        except Exception:
            return (0, "")

    (rob_code, rob_txt), (llms_code, llms_txt), (llmsf_code, llmsf_txt), (sm_code, sm_txt) = await asyncio.gather(
        _probe("/robots.txt"),
        _probe("/llms.txt"),
        _probe("/llms-full.txt", 40000),
        _probe("/sitemap.xml", 150000),
    )

    has_robots = rob_code == 200 and len(rob_txt.strip()) > 0
    bot_matrix = parse_robots_for_bots(rob_txt if has_robots else "", AI_BOTS)
    sitemap_in_robots = bool(re.search(r"^sitemap\s*:", rob_txt, flags=re.I | re.M)) if has_robots else False
    has_sitemap = (sm_code == 200 and ("<urlset" in sm_txt.lower() or "<sitemapindex" in sm_txt.lower())) or sitemap_in_robots
    sitemap_url_count = len(re.findall(r"<loc>", sm_txt, flags=re.I)) if sm_code == 200 else 0

    return {
        "hasRobotsTxt": has_robots,
        "aiCrawlerAccess": bot_matrix,
        "hasLlmsTxt": llms_code == 200 and len(llms_txt.strip()) > 20,
        "llmsTxtLength": len(llms_txt) if llms_code == 200 else 0,
        "hasLlmsFullTxt": llmsf_code == 200 and len(llmsf_txt.strip()) > 20,
        "hasSitemapXml": has_sitemap,
        "sitemapLocCountSample": sitemap_url_count,
    }


async def audit_single_page(
    client: httpx.AsyncClient,
    target_url: str,
    domain_cache: dict[str, dict[str, Any]],
    *,
    check_broken_links: bool = True,
    max_links_to_check: int = 10,
) -> tuple[dict[str, Any], list[str]]:
    t0 = time.perf_counter()
    try:
        resp = await client.get(target_url, timeout=18.0, follow_redirects=True)
    except Exception as exc:
        return (
            {
                "url": target_url,
                "domain": urlparse(target_url).netloc.lower(),
                "statusCode": 0,
                "error": str(exc),
                "grade": "F",
                "overallScore": 0,
                "geoScore": 0,
                "seoScore": 0,
                "issues": [{"severity": "critical", "category": "SEO", "code": "FETCH_FAILED", "message": str(exc), "fix": "Verify DNS, TLS certificate, and firewall/WAF availability."}],
            },
            [],
        )

    elapsed_ms = int(round((time.perf_counter() - t0) * 1000))
    final_url = str(resp.url)
    parsed = urlparse(final_url)
    origin = f"{parsed.scheme}://{parsed.netloc}"
    domain = parsed.netloc.lower()

    if origin not in domain_cache:
        domain_cache[origin] = await fetch_domain_intel(client, origin)
    d_intel = domain_cache[origin]

    soup = BeautifulSoup(resp.text, "lxml")
    issues: list[dict[str, str]] = []

    # 1. Meta & On-Page SEO signals
    title_tag = soup.find("title")
    title = re.sub(r"\s+", " ", title_tag.get_text(strip=True)) if title_tag else ""
    title_len = len(title)

    meta_desc = ""
    md_tag = soup.find("meta", attrs={"name": re.compile(r"^description$", re.I)})
    if md_tag and md_tag.get("content"):
        meta_desc = re.sub(r"\s+", " ", str(md_tag["content"]).strip())
    desc_len = len(meta_desc)

    canon_tag = soup.find("link", attrs={"rel": lambda v: v and ("canonical" in ([x.lower() for x in v] if isinstance(v, list) else [str(v).lower()]))})
    canonical_url = urljoin(final_url, str(canon_tag["href"]).strip()) if (canon_tag and canon_tag.get("href")) else ""

    meta_robots_tag = soup.find("meta", attrs={"name": re.compile(r"^robots$", re.I)})
    meta_robots = str(meta_robots_tag.get("content", "")).lower() if meta_robots_tag else ""
    x_robots = (resp.headers.get("x-robots-tag") or "").lower()
    combined_robots_directives = f"{meta_robots} {x_robots}".strip()
    is_noindex = "noindex" in combined_robots_directives
    is_noai = "noai" in combined_robots_directives or "noimageai" in combined_robots_directives

    viewport_tag = soup.find("meta", attrs={"name": re.compile(r"^viewport$", re.I)})
    has_viewport = bool(viewport_tag and viewport_tag.get("content"))
    html_tag = soup.find("html")
    html_lang = str(html_tag.get("lang", "")).strip() if html_tag else ""

    hreflangs = [
        str(lk.get("hreflang", "")).strip()
        for lk in soup.find_all("link", attrs={"hreflang": True})
        if str(lk.get("hreflang", "")).strip()
    ]

    og_tags = {
        str(m.get("property", "")).lower(): str(m.get("content", "")).strip()
        for m in soup.find_all("meta", attrs={"property": re.compile(r"^og:", re.I)})
    }
    tw_tags = {
        str(m.get("name", m.get("property", ""))).lower(): str(m.get("content", "")).strip()
        for m in soup.find_all("meta", attrs={"name": re.compile(r"^twitter:", re.I)})
    }

    # Headings & Content Structure for GEO / AI Citation
    h1s = [re.sub(r"\s+", " ", h.get_text(" ", strip=True)) for h in soup.find_all("h1") if h.get_text(strip=True)]
    h2s = [re.sub(r"\s+", " ", h.get_text(" ", strip=True)) for h in soup.find_all("h2") if h.get_text(strip=True)]
    h3s = [re.sub(r"\s+", " ", h.get_text(" ", strip=True)) for h in soup.find_all("h3") if h.get_text(strip=True)]
    question_headings = sum(1 for h in (h2s + h3s) if h.endswith("?") or re.match(r"^(what|how|why|when|where|who|which|can|does|is)\b", h, re.I))

    tables_count = len(soup.find_all("table"))
    lists_count = len(soup.find_all(["ul", "ol"]))
    has_semantic_landmarks = bool(soup.find(["main", "article"]))

    # JSON-LD Schema.org Extraction BEFORE stripping script tags!
    jsonld_scripts = soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)})
    schema_types: list[str] = []
    schema_errors: list[str] = []
    missing_schema_props: list[str] = []

    for idx, sc in enumerate(jsonld_scripts):
        raw_json = (sc.string or sc.get_text() or "").strip()
        if not raw_json:
            continue
        try:
            parsed_json = json.loads(raw_json)
            for item in _flatten_jsonld_items(parsed_json):
                t_val = item.get("@type")
                t_list = t_val if isinstance(t_val, list) else ([t_val] if t_val else [])
                for t_name in t_list:
                    t_str = str(t_name).strip()
                    if t_str:
                        schema_types.append(t_str)
                        req_props = SCHEMA_REQUIRED_PROPS.get(t_str, [])
                        for rp in req_props:
                            if not item.get(rp):
                                missing_schema_props.append(f"{t_str}.{rp}")
        except Exception as je:
            schema_errors.append(f"Block #{idx + 1}: {str(je)[:100]}")

    unique_schema_types = sorted(set(schema_types))

    # Images & Links BEFORE stripping body
    imgs = soup.find_all("img")
    imgs_total = len(imgs)
    imgs_with_alt = sum(1 for im in imgs if im.get("alt") is not None and str(im.get("alt")).strip() != "")
    img_alt_pct = round((imgs_with_alt / imgs_total) * 100.0, 1) if imgs_total > 0 else 100.0

    internal_links: list[str] = []
    external_links: list[str] = []
    for a in soup.find_all("a", href=True):
        href = str(a["href"]).strip()
        if not href or href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        full_u = urljoin(final_url, href).split("#", 1)[0]
        up = urlparse(full_u)
        if up.scheme not in ("http", "https"):
            continue
        if up.netloc.lower() == domain:
            internal_links.append(full_u)
        else:
            external_links.append(full_u)

    unique_internal = list(dict.fromkeys(internal_links))
    unique_external = list(dict.fromkeys(external_links))

    # Optional broken-link sampling on internal links
    broken_internal_links: list[dict[str, Any]] = []
    if check_broken_links and unique_internal:
        sample_links = [u for u in unique_internal if u != final_url][:max_links_to_check]
        sem_lk = asyncio.Semaphore(5)

        async def _chk_link(lu: str) -> None:
            async with sem_lk:
                try:
                    r_lk = await client.head(lu, timeout=7.0, follow_redirects=True)
                    if r_lk.status_code in (403, 405):
                        r_lk = await client.get(lu, timeout=8.0, follow_redirects=True)
                    if r_lk.status_code >= 400:
                        broken_internal_links.append({"url": lu, "statusCode": r_lk.status_code})
                except Exception:
                    broken_internal_links.append({"url": lu, "statusCode": 0})

        await asyncio.gather(*[_chk_link(u) for u in sample_links])

    # Clean visible word count
    for noise in soup(["script", "style", "noscript", "svg"]):
        noise.decompose()
    body_text = re.sub(r"\s+", " ", (soup.body.get_text(" ", strip=True) if soup.body else soup.get_text(" ", strip=True)))
    word_count = len(body_text.split()) if body_text else 0

    # Security headers
    hdrs_lower = {k.lower(): v for k, v in resp.headers.items()}
    is_https = parsed.scheme == "https"
    has_hsts = "strict-transport-security" in hdrs_lower
    has_csp = "content-security-policy" in hdrs_lower
    has_xcto = "x-content-type-options" in hdrs_lower

    # 2. Compute Technical SEO Score (0-100) + Actionable Issues
    seo_score = 100
    if resp.status_code >= 400:
        seo_score -= 45
        issues.append({"severity": "critical", "category": "SEO", "code": "HTTP_ERROR", "message": f"Page returned HTTP {resp.status_code}.", "fix": "Restore HTTP 200 response or redirect permanently (301) to a live canonical URL."})
    if is_noindex:
        seo_score -= 35
        issues.append({"severity": "critical", "category": "SEO", "code": "NOINDEX_ACTIVE", "message": "Page has a noindex directive blocking search engine indexing.", "fix": "Remove 'noindex' from meta robots / X-Robots-Tag if this page should rank organically."})
    if not title:
        seo_score -= 18
        issues.append({"severity": "critical", "category": "SEO", "code": "MISSING_TITLE", "message": "Missing <title> tag.", "fix": "Add a unique 30-60 character <title> targeting primary user intent."})
    elif title_len < 20 or title_len > 65:
        seo_score -= 6
        issues.append({"severity": "warning", "category": "SEO", "code": "TITLE_LENGTH_SUBOPTIMAL", "message": f"Title length is {title_len} chars (recommended: 25-60).", "fix": "Keep <title> between 25 and 60 characters to prevent SERP truncation."})

    if not meta_desc:
        seo_score -= 12
        issues.append({"severity": "warning", "category": "SEO", "code": "MISSING_META_DESCRIPTION", "message": "Missing meta description.", "fix": "Add a 110-160 character meta description summarizing value proposition."})
    elif desc_len < 70 or desc_len > 170:
        seo_score -= 4
        issues.append({"severity": "opportunity", "category": "SEO", "code": "META_DESC_LENGTH", "message": f"Meta description length is {desc_len} chars (recommended: 110-160).", "fix": "Tune meta description to 110-160 characters for full SERP snippet display."})

    if not canonical_url:
        seo_score -= 8
        issues.append({"severity": "warning", "category": "SEO", "code": "MISSING_CANONICAL", "message": "No <link rel='canonical'> tag found.", "fix": "Add a self-referencing canonical URL to consolidate duplicate/query-param equity."})

    if len(h1s) == 0:
        seo_score -= 12
        issues.append({"severity": "warning", "category": "SEO", "code": "MISSING_H1", "message": "No <h1> heading detected on page.", "fix": "Include exactly one clear <h1> heading matching the primary page topic."})
    elif len(h1s) > 1:
        seo_score -= 4
        issues.append({"severity": "opportunity", "category": "SEO", "code": "MULTIPLE_H1", "message": f"Found {len(h1s)} <h1> headings.", "fix": "Use a single primary <h1> and demote sub-sections to <h2>/<h3>."})

    if not has_viewport:
        seo_score -= 8
        issues.append({"severity": "warning", "category": "SEO", "code": "MISSING_VIEWPORT", "message": "Missing mobile viewport meta tag.", "fix": "Add <meta name='viewport' content='width=device-width, initial-scale=1'>."})
    if not html_lang:
        seo_score -= 4
        issues.append({"severity": "opportunity", "category": "SEO", "code": "MISSING_HTML_LANG", "message": "Missing lang attribute on <html>.", "fix": "Declare <html lang='en'> (or target locale) for search and screen-reader localization."})
    if imgs_total >= 3 and img_alt_pct < 75.0:
        seo_score -= 6
        issues.append({"severity": "warning", "category": "SEO", "code": "LOW_IMAGE_ALT_COVERAGE", "message": f"Only {img_alt_pct}% of images ({imgs_with_alt}/{imgs_total}) have descriptive alt text.", "fix": "Add concise alt attributes to product and editorial images."})
    if not og_tags.get("og:title") or not og_tags.get("og:image"):
        seo_score -= 5
        issues.append({"severity": "opportunity", "category": "SEO", "code": "INCOMPLETE_OPENGRAPH", "message": "Incomplete OpenGraph (og:title / og:image) social preview tags.", "fix": "Add og:title, og:description, and og:image (1200x630) for social & Slack/LinkedIn unfurls."})
    if not d_intel["hasSitemapXml"]:
        seo_score -= 6
        issues.append({"severity": "warning", "category": "SEO", "code": "MISSING_SITEMAP", "message": "No XML sitemap detected at /sitemap.xml or in robots.txt.", "fix": "Publish /sitemap.xml and reference 'Sitemap: https://yourdomain/sitemap.xml' in robots.txt."})
    if broken_internal_links:
        seo_score -= min(15, 5 * len(broken_internal_links))
        issues.append({"severity": "critical", "category": "SEO", "code": "BROKEN_INTERNAL_LINKS", "message": f"Detected {len(broken_internal_links)} broken internal link(s) returning 4xx/5xx.", "fix": "Update or remove dead internal hrefs to preserve crawl budget and user flow."})
    if not is_https or not has_hsts:
        seo_score -= 4
        issues.append({"severity": "opportunity", "category": "SECURITY", "code": "MISSING_HSTS", "message": "Strict-Transport-Security (HSTS) header not detected.", "fix": "Enable HTTPS with Strict-Transport-Security header on your CDN/edge."})
    if elapsed_ms > 2500:
        seo_score -= 6
        issues.append({"severity": "warning", "category": "SEO", "code": "SLOW_TTFB", "message": f"HTML fetch took {elapsed_ms} ms.", "fix": "Enable edge caching or SSR caching to bring HTML response under 800 ms."})

    seo_score = max(0, min(100, seo_score))

    # 3. Compute AI Search / GEO Readiness Score (0-100)
    geo_score = 100
    bot_matrix = d_intel["aiCrawlerAccess"]
    allowed_ai_bots = [b for b, st in bot_matrix.items() if st.startswith("allowed")]
    blocked_ai_bots = [b for b, st in bot_matrix.items() if st.startswith("blocked")]

    if is_noai or is_noindex:
        geo_score -= 35
        issues.append({"severity": "critical", "category": "GEO", "code": "NOAI_OR_NOINDEX_DIRECTIVE", "message": "Meta/header directives block AI indexing or citation.", "fix": "Remove 'noai' / 'noindex' directives on public marketing and documentation pages you want cited by AI engines."})

    key_search_bots = ["OAI-SearchBot", "ChatGPT-User", "PerplexityBot", "ClaudeBot", "GPTBot"]
    blocked_key_bots = [b for b in key_search_bots if b in blocked_ai_bots]
    if blocked_key_bots:
        geo_score -= min(30, 7 * len(blocked_key_bots))
        issues.append({"severity": "critical", "category": "GEO", "code": "AI_SEARCH_BOTS_BLOCKED", "message": f"robots.txt blocks key AI answer crawlers: {', '.join(blocked_key_bots)}.", "fix": "Allow OAI-SearchBot, ChatGPT-User, PerplexityBot, and ClaudeBot in /robots.txt so AI search engines can cite your brand."})

    if not d_intel["hasLlmsTxt"]:
        geo_score -= 12
        issues.append({"severity": "opportunity", "category": "GEO", "code": "MISSING_LLMS_TXT", "message": "No /llms.txt machine-readable AI index found on domain.", "fix": "Publish a concise /llms.txt (and optional /llms-full.txt) mapping core product docs, pricing, and canonical facts for LLM agents."})

    if not unique_schema_types:
        geo_score -= 16
        issues.append({"severity": "warning", "category": "SCHEMA", "code": "NO_JSONLD_SCHEMA", "message": "Zero JSON-LD Schema.org structured data entities found.", "fix": "Embed Organization, WebSite, Product/SoftwareApplication, or FAQPage JSON-LD so LLMs and Google extract unambiguous entities."})
    else:
        if schema_errors:
            geo_score -= 10
            issues.append({"severity": "critical", "category": "SCHEMA", "code": "INVALID_JSONLD_SYNTAX", "message": f"{len(schema_errors)} malformed JSON-LD block(s) failed JSON parsing.", "fix": "Fix trailing commas or unescaped quotes in <script type='application/ld+json'>."})
        if missing_schema_props:
            geo_score -= 5
            issues.append({"severity": "opportunity", "category": "SCHEMA", "code": "INCOMPLETE_SCHEMA_PROPS", "message": f"Recommended Schema.org properties missing: {', '.join(sorted(set(missing_schema_props))[:5])}.", "fix": "Populate missing recommended fields to unlock rich snippets and entity graph linking."})

    if word_count < 200:
        geo_score -= 14
        issues.append({"severity": "warning", "category": "GEO", "code": "THIN_VISIBLE_TEXT", "message": f"Server-rendered HTML contains only {word_count} words (JS-only content is invisible to most fast AI crawlers).", "fix": "Ensure core product facts, FAQs, and specs are SSR/statically rendered in initial HTML."})

    if lists_count == 0 and tables_count == 0:
        geo_score -= 8
        issues.append({"severity": "opportunity", "category": "GEO", "code": "LOW_STRUCTURED_ANSWER_DENSITY", "message": "No HTML lists (<ul>/<ol>) or comparison <table> elements found.", "fix": "Add bullet summaries and comparison tables—AI answer engines disproportionately cite structured lists and tables."})

    if question_headings == 0 and "FAQPage" not in unique_schema_types:
        geo_score -= 6
        issues.append({"severity": "opportunity", "category": "GEO", "code": "NO_QA_HEADINGS_OR_FAQ", "message": "No question-style H2/H3 headings or FAQPage schema detected.", "fix": "Add an FAQ section with natural-language question headings matching conversational AI prompts."})

    if not has_semantic_landmarks:
        geo_score -= 4
        issues.append({"severity": "opportunity", "category": "GEO", "code": "MISSING_SEMANTIC_HTML5", "message": "No <main> or <article> semantic landmark wrapping primary content.", "fix": "Wrap core page copy in <main> / <article> to improve RAG/reader boilerplate stripping."})

    geo_score = max(0, min(100, geo_score))
    overall = int(round(0.52 * geo_score + 0.48 * seo_score))

    if overall >= 92:
        grade = "A+"
    elif overall >= 85:
        grade = "A"
    elif overall >= 75:
        grade = "B"
    elif overall >= 62:
        grade = "C"
    elif overall >= 48:
        grade = "D"
    else:
        grade = "F"

    crit_n = sum(1 for x in issues if x["severity"] == "critical")
    warn_n = sum(1 for x in issues if x["severity"] == "warning")
    opp_n = sum(1 for x in issues if x["severity"] == "opportunity")

    record = {
        "url": final_url,
        "requestedUrl": target_url,
        "domain": domain,
        "statusCode": resp.status_code,
        "redirectCount": len(resp.history),
        "responseTimeMs": elapsed_ms,
        "grade": grade,
        "overallScore": overall,
        "geoScore": geo_score,
        "seoScore": seo_score,
        "criticalIssuesCount": crit_n,
        "warningIssuesCount": warn_n,
        "opportunityCount": opp_n,
        "hasLlmsTxt": d_intel["hasLlmsTxt"],
        "hasLlmsFullTxt": d_intel["hasLlmsFullTxt"],
        "hasRobotsTxt": d_intel["hasRobotsTxt"],
        "hasSitemapXml": d_intel["hasSitemapXml"],
        "allowedAiBotsCount": len(allowed_ai_bots),
        "blockedAiBots": blocked_ai_bots,
        "aiCrawlerAccess": bot_matrix,
        "schemaTypes": unique_schema_types,
        "schemaErrors": schema_errors,
        "seoMetrics": {
            "title": title,
            "titleLength": title_len,
            "metaDescription": meta_desc,
            "metaDescriptionLength": desc_len,
            "canonicalUrl": canonical_url,
            "htmlLang": html_lang,
            "hreflangCount": len(hreflangs),
            "hasViewport": has_viewport,
            "isNoindex": is_noindex,
            "isNoai": is_noai,
            "h1Count": len(h1s),
            "h1Texts": h1s[:3],
            "h2Count": len(h2s),
            "h3Count": len(h3s),
            "questionHeadingsCount": question_headings,
            "wordCount": word_count,
            "listsCount": lists_count,
            "tablesCount": tables_count,
            "imagesTotal": imgs_total,
            "imageAltCoveragePct": img_alt_pct,
            "internalLinksCount": len(unique_internal),
            "externalLinksCount": len(unique_external),
            "brokenInternalLinks": broken_internal_links,
            "openGraphPresent": sorted(og_tags.keys()),
            "twitterCardPresent": sorted(tw_tags.keys()),
            "securityHeaders": {
                "https": is_https,
                "hsts": has_hsts,
                "csp": has_csp,
                "xContentTypeOptions": has_xcto,
            },
        },
        "issues": issues,
    }
    return (record, unique_internal)
