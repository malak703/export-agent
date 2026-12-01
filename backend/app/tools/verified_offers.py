"""Read unambiguous, single-product offers from provider-extracted page text."""
import re
from decimal import Decimal
from urllib.parse import urlsplit

SIZE = re.compile(r"(?<!\d)(\d{3})\s*/\s*(\d{2})\s*Z?R\s*(\d{2})(?!\d)", re.I)
RATING = re.compile(r"^\s*[-(]?\s*0?(\d{2,3})\s*([A-Z])\b", re.I)
NUMBER = r"(?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?|\d{1,3}(?:\.\d{3})+,\d{1,2}|\d{1,3}(?:,\d{3})+(?:\.\d{1,2})?|\d+(?:[.,]\d{1,2})?)"


def decimal_amount(value):
    value = "".join(value.split())
    if "," in value and "." in value and value.rfind(",") > value.rfind("."):
        value = value.replace(".", "").replace(",", ".")
    elif "," in value and "." not in value and len(value.rsplit(",",1)[1]) < 3:
        value = value.replace(",", ".")
    else:
        value = value.replace(",", "")
    return Decimal(value)
ALIASES = {"AED":["Dhs"],"SAR":["SR"],"KES":["KSh","KShs"],"NGN":["₦"],"GHS":["GH₵"],"DZD":["DA"],"MAD":["DH"]}


def extract(raw, url, country_code, currency, brand, brands, specs, market="", title="", reasons=None):
    def reject(reason):
        if reasons is not None:
            reasons[reason] = reasons.get(reason, 0) + 1

    try:
        address = urlsplit(url)
        host = (address.hostname or "").lower()
        if address.scheme not in {"https","http"} or not host or address.username or address.password:
            raise ValueError("invalid public source address")
    except ValueError:
        reject("invalid_url")
        return []
    local_domain = host.endswith("." + country_code.lower())
    local_title = market and re.search(r"\b"+re.escape(market)+r"\b",title,re.I)
    if country_code == "AE":
        local_title = local_title or re.search(r"\b(?:UAE|Dubai|Abu Dhabi)\b",title,re.I)
    if not currency or not (local_domain or local_title):
        reject("currency_or_market_unconfirmed")
        return []
    currencies = "|".join(re.escape(x) for x in [currency,*ALIASES.get(currency,[])])
    price_pattern = re.compile(rf"(?<!\w)(?:{currencies})\s*({NUMBER})(?![\d.,])|(?<![\d.,])({NUMBER})\s*(?:{currencies})(?!\w)", re.I)
    results = []
    if not isinstance(raw,str):
        reject("invalid_content")
        return []
    lines = raw[:250000].splitlines()
    from app.tools.catalogue import Catalogue, json_lines
    candidates = list(lines)
    content = raw[:250000].strip()
    if content.startswith(("{","[")):
        candidates.extend(json_lines(content))
    if "<tr" in content.lower() or "application/ld+json" in content:
        parser = Catalogue()
        parser.feed(content)
        candidates.extend(parser.lines)
    # A product heading can be followed by its price on the next nonempty line.
    compact = [s.strip() for s in lines if s.strip()]
    for label,size,rating,amount in zip(compact, compact[1:], compact[2:], compact[3:]):
        if label.casefold() == brand.casefold() and SIZE.fullmatch(size) and RATING.fullmatch(rating) and price_pattern.fullmatch(amount):
            candidates.append(" ".join((label,size,rating,amount)))
    for heading, price_line in zip(compact,compact[1:]):
        if SIZE.search(heading) and not price_pattern.search(heading) and price_pattern.fullmatch(price_line.strip("* ")):
            candidates.append(heading+" "+price_line.strip("* "))
    # Fitted-price cards publish a unit amount, list amount, and four-tyre total.
    # Require the total to corroborate the unit amount before dropping other prices.
    card = re.compile(r"!\[([^\]]+)\]\([^)]*\)\s*\[Fitted Price\]\([^)]*\)\s*"
                      + rf"{re.escape(currency)}\s*({NUMBER})\s+{re.escape(currency)}\s*({NUMBER})\s*"
                      + rf"Set of 4:\s*{re.escape(currency)}\s*({NUMBER})(?![\d.,])", re.I)
    for line in lines:
        for label, unit, listed, total in card.findall(line):
            unit_value = decimal_amount(unit)
            if unit_value <= decimal_amount(listed) and unit_value*4 == decimal_amount(total):
                candidates.append(f"{label} Fitted Price {currency} {unit}")
    for line in candidates:
        if len(line)>1600 or re.search(r"\d\s*[-\u2013\u2014]\s*\d",line) or re.search(r"\b(?:monthly|installment|deposit|pair|set of|used|from)\b|/month|~~",line,re.I):
            reject("ambiguous_or_excluded_line")
            continue
        line = re.sub(r"\[([^\]]+)\]\([^)]*\)",r"\1",line).replace("**","")
        matched_brands = [b for b in brands if re.search(r"\b"+re.escape(b)+r"\b",line,re.I)]
        sizes = list(SIZE.finditer(line))
        amounts = list(price_pattern.finditer(line))
        if matched_brands != [brand] or len(sizes)!=1 or len(amounts)!=1:
            reject("brand_size_or_price_not_unique")
            continue
        size = sizes[0]
        rating = RATING.match(line[size.end():])
        if not rating:
            reject("missing_rating")
            continue
        key = (f"{size[1]}/{size[2]}R{size[3]}",str(int(rating[1])),rating[2].upper())
        flags = (bool(re.search(r"\bXL\b",line,re.I)),bool(re.search(r"\b(?:RFT|ZP|RUN[- ]?FLAT)\b",line,re.I)))
        if (*key,*flags) not in specs:
            reject("specification_mismatch")
            continue
        amount = decimal_amount(amounts[0][1] or amounts[0][2])
        if 0 < amount < 1000000000:
            results.append((key,float(amount),line.strip()))
        else:
            reject("invalid_amount")
    return results


def variant(description):
    xl = bool(re.search(r"\bXL\b",description,re.I))
    flat = bool(re.search(r"\b(?:RFT|ZP|RUN[- ]?FLAT)\b",description,re.I))
    return f"xl={int(xl)};runflat={int(flat)}"
