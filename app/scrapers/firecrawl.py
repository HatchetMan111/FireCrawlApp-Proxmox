import httpx

from .base import EXTRACTION_PROMPT, EXTRACTION_SCHEMA, ScrapeResult, parse_price_value


def _v2_base_url(api_url: str) -> str:
    """Basis-URL auf die v2-API normalisieren.

    Die v1-API wurde am 10.12.2026 abgeschaltet (HTTP 410 ENDPOINT_REMOVED).
    Altere .env-Dateien (z. B. auf CT 144) enthalten oft noch
    https://api.firecrawl.dev/v1 – das korrigieren wir hier defensiv,
    damit ein Update der App auch ohne .env-Anpassung funktioniert.
    """
    base = (api_url or "").rstrip("/")
    if base.endswith("/v1"):
        base = base[:-2] + "v2"
    return base or "https://api.firecrawl.dev/v2"


async def fetch(url: str, api_key: str, api_url: str = "https://api.firecrawl.dev/v2") -> ScrapeResult:
    res = ScrapeResult(source="firecrawl")
    # v2: Extraktion ist ein Format-Objekt {"type": "json", prompt, schema}
    # in "formats" (v1 war formats: ["extract"] + separates "extract"-Feld).
    payload = {
        "url": url,
        "formats": [
            {"type": "json", "prompt": EXTRACTION_PROMPT, "schema": EXTRACTION_SCHEMA}
        ],
    }
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    async with httpx.AsyncClient(timeout=120) as client:
        r = await client.post(f"{_v2_base_url(api_url)}/scrape", json=payload, headers=headers)
    if r.status_code != 200:
        res.error = f"HTTP {r.status_code}: {r.text[:300]}"
        return res
    data = r.json()
    if data.get("success") is False:
        res.error = str(data.get("error") or "unknown firecrawl error")
        return res
    inner = data.get("data") or {}
    # v2 liefert die Extraktion unter data.json (v1: data.extract) – beide
    # lesen, damit z. B. ein self-gehostetes Firecrawl (v1) weiter geht.
    extracted = inner.get("json") or inner.get("extract") or {}
    res.raw = {"extract": extracted, "metadata": inner.get("metadata") or {}}
    res.price = parse_price_value(extracted.get("price"))
    currency = str(extracted.get("currency") or "EUR")
    res.currency = currency.upper()[:8]
    res.availability = str(extracted.get("availability") or "")
    res.product_name = str(extracted.get("product_name") or "")
    if res.price is None:
        res.error = "no price found in extraction"
        return res
    res.ok = True
    return res
