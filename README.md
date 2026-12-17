# AI SEO, GEO (ChatGPT/Perplexity), llms.txt & Schema Audit

Audit any list of URLs or client domains for **AI Search & LLM Citation Readiness (GEO: ChatGPT, Perplexity, Claude & Gemini)**, **Technical On-Page SEO**, **Broken Links**, and **JSON-LD Schema.org Rich Results** at **$5.00 per 1,000 URLs** — powered by fast async HTTP (`256 MB` RAM, zero browser bloat).

> **Free Tier & Zero-Key Local CLI**: Apify's **$5.00/mo free Starter credit** covers **1,000 full AI SEO / GEO page audits/month** (the prefilled 1-Click test costs **~$0.015**). Need an instant single-URL GEO & `/llms.txt` check in Claude Code or Cursor? Run `uvx apify-b2b-rag-mcp-server` or `uvx shopify-price-ai-seo-mcp`, then batch-audit full client sitemaps here on Apify Cloud.

> **Zero-Config 1-Click Test**: Click **Start** to run a complete `0–100` GEO + Technical SEO + Schema.org audit and generate client-ready fix recommendations in seconds.

## Real Output Sample (Audit Scorecard + JSON)

| URL | Grade | Overall | GEO Score | SEO Score | `/llms.txt` | AI Bots Allowed | Schema.org Types | Broken Links |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `https://apify.com/` | **A** | `89/100` | `92/100` | `86/100` | `true` | `10/10` (`GPTBot`, `ClaudeBot`, `PerplexityBot`...) | `Organization`, `WebSite` | `0` |

```json
{
  "url": "https://apify.com/",
  "domain": "apify.com",
  "statusCode": 200,
  "responseTimeMs": 310,
  "grade": "A",
  "overallScore": 89,
  "geoScore": 92,
  "seoScore": 86,
  "hasLlmsTxt": true,
  "allowedAiBotsCount": 10,
  "blockedAiBots": [],
  "schemaTypes": ["Organization", "WebSite"],
  "brokenLinksCount": 0,
  "criticalIssuesCount": 0,
  "warningIssuesCount": 1,
  "issues": [
    {
      "severity": "opportunity",
      "category": "GEO",
      "code": "ADD_FAQ_SCHEMA",
      "message": "Adding FAQPage JSON-LD or Q&A H2 headings increases direct citation pickup in ChatGPT Search and Perplexity."
    }
  ]
}
```

## What It Audits & Scores (`0–100`)

1. **AI Search & Generative Engine Optimization (`geoScore`, `0–100`)**:
   - **10 AI Crawler `robots.txt` Matrix**: Tests `GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`, `Applebot-Extended`, `CCBot`, `Amazonbot`, and `Bytespider`.
   - **`/llms.txt` & `/llms-full.txt` Validation**: Distinguishes real Markdown LLM indexes from SPA soft-404 HTML shells and detects `noai` meta blocks.
   - **SSR Citation Density**: Measures initial server-rendered word count, semantic `<main>`/`<article>` landmarks, Q&A headings, and structured tables.
2. **Technical On-Page SEO & Live Broken-Link Scan (`seoScore`, `0–100`)**:
   - HTTP status, redirect chains, TTFB latency, `<title>`, meta description, canonical tag, `<h1>`–`<h3>` hierarchy, image `alt` coverage %, OpenGraph/Twitter cards, `/sitemap.xml`, HSTS/CSP headers, and `4xx/5xx` broken links.
3. **JSON-LD Schema.org Rich-Result Validator**:
   - Parses nested `@graph` entities, flags malformed JSON-LD syntax, and audits required fields for `Organization`, `WebSite`, `Article`, `Product`, `SoftwareApplication`, `FAQPage`, and `BreadcrumbList`.

## Transparent Pay-Per-Event (PPE) Pricing

| Event | Unit Price | Per 1,000 Units | When Charged |
| :--- | :--- | :--- | :--- |
| `page-geo-seo-audited` | `$0.005` | `$5.00` | Per URL audited for AI Search (GEO), Technical SEO & Schema.org rich results |
| `broken-link-health-scan` | `$0.001` | `$1.00` | Per page when live broken-link verification (`checkBrokenLinks`) is enabled |

## Quick Start: Python SDK & Apify MCP Server

```python
from apify_client import ApifyClient

client = ApifyClient("YOUR_APIFY_API_TOKEN")
run = client.actor("ponderable_zeitgeist/ai-seo-geo-schema-auditor").call(run_input={
    "startUrls": [{"url": "https://apify.com"}],
    "maxPagesPerDomain": 3,
    "checkBrokenLinks": True,
})
for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item["url"], item["grade"], item["geoScore"], item["seoScore"], item["issues"])
```

Connect directly to **Claude Desktop, Cursor, Windsurf, or agency reporting pipelines** via Apify MCP (`https://mcp.apify.com/sse?actors=ponderable_zeitgeist/ai-seo-geo-schema-auditor`).

### 1-Command Claude Code CLI Setup
```bash
claude mcp add --transport sse apify-ai-seo-geo-schema-auditor "https://mcp.apify.com/sse?actors=ponderable_zeitgeist/ai-seo-geo-schema-auditor" --header "Authorization: Bearer YOUR_APIFY_API_TOKEN"
```
