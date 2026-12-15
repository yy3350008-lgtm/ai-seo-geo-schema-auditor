# AI Search (GEO), Technical SEO & Schema.org Auditor

Audit any list of URLs or domains for **Generative Engine Optimization (GEO — ChatGPT, Perplexity, Claude & Gemini AI Search readiness)**, **Technical On-Page SEO**, and **JSON-LD Schema.org Structured Data** in seconds — powered by lightweight async HTTP (`256 MB` RAM, zero headless browser bloat, near-zero compute cost).

## What It Audits & Scores (`0–100`)

1. **AI Search & LLM Citation Readiness (`geoScore`, `0–100`)**:
   - **10 AI Crawler `robots.txt` Matrix**: Evaluates explicit and wildcard rules for `GPTBot`, `OAI-SearchBot`, `ChatGPT-User`, `ClaudeBot`, `PerplexityBot`, `Google-Extended`, `Applebot-Extended`, `CCBot`, `Amazonbot`, and `Bytespider`.
   - **`/llms.txt` & `/llms-full.txt` Verification**: Detects machine-readable LLM documentation indexes (filtering out SPA soft-404 HTML shells) and checks `noai` / `noimageai` directives.
   - **SSR Answer Density**: Audits initial server-rendered word count, conversational Q&A headings, HTML tables/lists, and `<main>` / `<article>` semantic landmarks that drive AI citation selection.
2. **Technical On-Page SEO & Broken Link Check (`seoScore`, `0–100`)**:
   - Audits HTTP status, redirect hops, response latency (`responseTimeMs`), `<title>`, meta description, canonical URL, `<h1>`–`<h3>` hierarchy, `hreflang`, viewport, image `alt` coverage %, OpenGraph & X/Twitter cards, `/sitemap.xml`, HTTPS/HSTS/CSP security headers, and live broken internal links (`4xx/5xx`).
3. **JSON-LD Schema.org Rich-Result Validator (`schemaTypes`, `schemaErrors`)**:
   - Extracts all `<script type="application/ld+json">` entities (including nested `@graph` arrays), catches JSON syntax errors, and checks recommended properties across `Organization`, `WebSite`, `Article`, `Product`, `SoftwareApplication`, `FAQPage`, and `BreadcrumbList`.
4. **Prioritized Fix Roadmap (`issues`)**:
   - Emits structured `critical`, `warning`, and `opportunity` findings with exact remediation instructions ready for agency client reports, Slack/Notion alerts, n8n/Make workflows, and MCP agents.

## Sample Output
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
  "criticalIssuesCount": 0,
  "warningIssuesCount": 1
}
```

## Transparent Pay-Per-Event (PPE) Pricing

| Event | Unit Price | Per 1,000 Units | When Charged |
| --- | --- | --- | --- |
| `page-geo-seo-audited` | `$0.005` | `$5.00` | Per URL audited for AI Search (GEO), Technical SEO & Schema.org rich results |
| `broken-link-health-scan` | `$0.001` | `$1.00` | Per page when live outbound broken-link verification (`checkBrokenLinks`) is enabled |

Every run outputs `BILLING_TELEMETRY.json` to Key-Value Store and automatically enforces your `Maximum cost per run` budget limit.

## Quick Start: API & MCP Agent Integration

### 1. Call via Python (`apify-client`)
```python
from apify_client import ApifyClient

client = ApifyClient("YOUR_APIFY_API_TOKEN")
run = client.actor("ponderable_zeitgeist/ai-seo-geo-schema-auditor").call(run_input={
  "startUrls": [
    {
      "url": "https://apify.com"
    }
  ],
  "maxPages": 3,
  "checkBrokenLinks": true
})

for item in client.dataset(run["defaultDatasetId"]).iterate_items():
    print(item)
```

### 2. Connect directly to Claude Desktop, Cursor, or Windsurf via Apify MCP
Every input field is strictly typed for zero-hallucination AI Agent tool calling via `https://mcp.apify.com`:
```json
{
  "mcpServers": {
    "apify-ai-seo-geo-schema-auditor": {
      "url": "https://mcp.apify.com/sse?actors=ponderable_zeitgeist/ai-seo-geo-schema-auditor",
      "headers": {
        "Authorization": "Bearer YOUR_APIFY_API_TOKEN"
      }
    }
  }
}
```

### 3. Scheduled Automation & Custom Enterprise Pipelines
- **n8n / Make / Zapier Webhooks**: Pair with Apify Schedules to push structured JSON alerts directly into Slack, HubSpot, Salesforce, Clay, or Airtable.
- **Search Tags**: AI SEO audit tool, Generative Engine Optimization (GEO) checker, GPTBot ClaudeBot PerplexityBot crawler readiness, llms.txt validator, JSON-LD Schema.org & technical SEO scraper.

