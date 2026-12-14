from __future__ import annotations

import asyncio
from typing import Any

import httpx
from apify import Actor

from .auditor import DEFAULT_HEADERS, audit_single_page, normalize_url
from .billing import PPEBillingManager


def _extract_urls(raw_list: list[Any]) -> list[str]:
    urls: list[str] = []
    for item in raw_list or []:
        if isinstance(item, str) and item.strip():
            urls.append(normalize_url(item))
        elif isinstance(item, dict):
            u = normalize_url(str(item.get("url") or ""))
            if u:
                urls.append(u)
    return [u for u in dict.fromkeys(urls) if u]


async def main() -> None:
    async with Actor:
        billing = PPEBillingManager("ponderable_zeitgeist/ai-seo-geo-schema-auditor")
        actor_input = await Actor.get_input() or {}
        start_urls = _extract_urls(actor_input.get("startUrls") or [{"url": "https://apify.com"}])
        if not start_urls:
            await Actor.fail(status_message="No valid startUrls provided in input.")
            return

        crawl_internal = bool(actor_input.get("crawlInternalPages", False))
        max_pages = max(1, min(25, int(actor_input.get("maxPagesPerDomain", 3))))
        check_broken = bool(actor_input.get("checkBrokenLinks", True))
        max_links = max(1, min(40, int(actor_input.get("maxLinksToCheck", 10))))

        proxy_url: str | None = None
        proxy_cfg_in = actor_input.get("proxyConfiguration")
        if isinstance(proxy_cfg_in, dict) and (proxy_cfg_in.get("useApifyProxy") or proxy_cfg_in.get("proxyUrls")):
            proxy_cfg = await Actor.create_proxy_configuration(actor_proxy_input=proxy_cfg_in)
            if proxy_cfg:
                proxy_url = await proxy_cfg.new_url()

        Actor.log.info(
            f"Starting GEO + Technical SEO + Schema.org Audit on {len(start_urls)} seed URL(s) "
            f"(crawlInternalPages={crawl_internal}, maxPagesPerDomain={max_pages}, billing={billing.billing_mode})..."
        )

        domain_cache: dict[str, dict[str, Any]] = {}
        audited_count = 0
        sem = asyncio.Semaphore(5)
        lock = asyncio.Lock()

        client_kwargs: dict[str, Any] = {
            "headers": DEFAULT_HEADERS,
            "follow_redirects": True,
            "timeout": httpx.Timeout(20.0, connect=10.0),
            "verify": True,
        }
        if proxy_url:
            client_kwargs["proxy"] = proxy_url

        async def _push_and_charge(rec: dict[str, Any]) -> bool:
            nonlocal audited_count
            async with lock:
                if billing.budget_limit_reached:
                    return False
                u_key = str(rec.get("url") or audited_count)
                ok = await billing.charge_event("page-geo-seo-audited", count=1, idempotency_key=f"audit:{u_key}")
                await Actor.push_data(rec)
                audited_count += 1
                if ok and check_broken:
                    ok = await billing.charge_event(
                        "broken-link-health-scan",
                        count=1,
                        idempotency_key=f"links:{u_key}",
                    )
                return ok

        async with httpx.AsyncClient(**client_kwargs) as client:
            async def _audit_domain_seed(seed_url: str) -> None:
                async with sem:
                    if billing.budget_limit_reached:
                        return
                    rec, disc_internal = await audit_single_page(
                        client,
                        seed_url,
                        domain_cache,
                        check_broken_links=check_broken,
                        max_links_to_check=max_links,
                    )
                    keep_going = await _push_and_charge(rec)
                    Actor.log.info(
                        f"Audited {rec.get('url')} -> Grade {rec.get('grade')} "
                        f"(Overall={rec.get('overallScore')}, GEO={rec.get('geoScore')}, SEO={rec.get('seoScore')})"
                    )
                    if not keep_going:
                        return

                    if crawl_internal and max_pages > 1 and disc_internal:
                        seen = {seed_url, rec.get("url")}
                        extra: list[str] = []
                        for cand in disc_internal:
                            if cand not in seen and not any(cand.lower().endswith(ext) for ext in (".pdf", ".png", ".jpg", ".zip", ".xml")):
                                seen.add(cand)
                                extra.append(cand)
                            if len(extra) >= max_pages - 1:
                                break
                        for sub_u in extra:
                            if billing.budget_limit_reached:
                                break
                            sub_rec, _ = await audit_single_page(
                                client,
                                sub_u,
                                domain_cache,
                                check_broken_links=check_broken,
                                max_links_to_check=max_links,
                            )
                            if not await _push_and_charge(sub_rec):
                                break

            await asyncio.gather(*[_audit_domain_seed(u) for u in start_urls])

        bill_summary = await billing.flush_telemetry()
        await Actor.set_status_message(
            f"Completed GEO + SEO + Schema.org audit for {audited_count} page(s) [{bill_summary['billingMode']}]."
        )
