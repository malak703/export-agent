"""Bounded same-site discovery from the supplied market source directory."""
import json
import re
from functools import lru_cache
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlsplit


@lru_cache(maxsize=1)
def directory():
    return json.loads(Path(__file__).with_name("market_sources.json").read_text(encoding="utf-8"))


def host(url):
    try:
        parts = urlsplit(url)
        if parts.scheme in ("http", "https") and not parts.username and not parts.password and parts.port in (None, 80, 443):
            return (parts.hostname or "").lower().removeprefix("www.")
    except ValueError:
        pass
    return ""


def domains(code):
    supplied = [host(row["url"]) for row in sorted(directory(), key=lambda row: row["tier"])
                if row["market"] == code]
    return list(dict.fromkeys(supplied + {
        "QA":["rimrubber.qa"], "OM":["tyrescart.com"], "KW":["tyrescart.com"],
        "IQ":["tiremalliraq.com"], "MA":["emptmaroc.com"], "NG":["autofactorng.com"],
        "BH":["noon.com"]}.get(code, [])))


def brand_seeds(code, brand):
    return [row["url"] for row in directory() if row["market"] == code and row["tier"] in ("A","B")
            and brand.lower() in urlsplit(row["url"]).path.lower()]


def next_links(pages, allowed, seen, brand, specs):
    ranked = {}
    sizes = {re.sub(r"[^0-9]", "", spec[0]) for spec in specs}
    for page in pages:
        base = page["url"]
        domain = host(base)
        if not domain or domain not in allowed:
            continue
        for label, href in re.findall(r"\[([^\]\n]{0,300})\]\(([^\s()]{1,1500})\)", page["raw_content"]):
            try:
                url = urldefrag(urljoin(base, href)).url
            except ValueError:
                continue
            if url in seen or host(url) != domain:
                continue
            description = (label + " " + urlsplit(url).path).lower()
            digits = re.sub(r"[^0-9]", "", description)
            score = 3 * (brand.lower() in description) + 4 * any(size in digits for size in sizes)
            if score:
                ranked[url] = max(score, ranked.get(url, 0))
    return sorted(ranked, key=ranked.get, reverse=True)[:3]
