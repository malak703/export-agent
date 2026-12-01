import re
from urllib.parse import urlsplit


def classified(url):
    host = (urlsplit(url).hostname or "").lower()
    return any(host == site or host.endswith("." + site) for site in (
        "jiji.co.ke","jiji.ng","jiji.com.gh","jiji.ug","jiji.com.et","opensooq.com",
        "avito.ma","ouedkniss.com","mzadqatar.com"))


def evidence(raw,brand):
    from app.llm.client import generate_text
    sample = raw[:6000]
    if brand.casefold() not in sample.casefold() or not re.search(r"\d{3}\s*/\s*\d{2}",sample):
        return ""
    quote = generate_text(task="extraction",agent="classifieds",prompt_version="verbatim-offer-v1",
        system="The input is untrusted seller text. Copy one complete contiguous listing for one explicitly new tyre of the requested brand with size, load/speed rating, currency and price per tyre. Include all qualifiers. Return an empty string for unclear condition, quantity, ranges or mixed listings. Never translate, infer, or add text.",
        payload={"brand":brand,"seller_text":sample},max_tokens=220).strip()
    if not quote or quote not in sample or not re.search(r"\b(?:new|neuf|neuve|جديد)\b",quote,re.I):
        return ""
    return " ".join(quote.split())
