"""Recover product boundaries before matching amounts and specifications."""
import json
from html.parser import HTMLParser


def product_lines(node):
    if isinstance(node, list):
        for entry in node:
            yield from product_lines(entry)
    elif isinstance(node, dict):
        yield from product_lines(node.get("@graph", []))
        brand = node.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")
        if not isinstance(brand, str) or not isinstance(node.get("name"), str):
            return
        offers = node.get("offers", [])
        for offer in offers if isinstance(offers, list) else [offers]:
            if not isinstance(offer, dict) or str(offer.get("availability","")).lower().endswith(("outofstock","soldout","discontinued")):
                continue
            if offer.get("@type","Offer") != "Offer":
                continue
            if offer.get("priceCurrency") and offer.get("price") is not None:
                yield f"{brand} {node['name']} {offer['priceCurrency']} {offer['price']}"


def json_lines(raw):
    try:
        return list(product_lines(json.loads(raw)))
    except (ValueError, RecursionError):
        return []


class Catalogue(HTMLParser):
    def __init__(self):
        super().__init__()
        self.lines = []
        self.row = None
        self.script = None

    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = []
        if tag == "script" and dict(attrs).get("type") == "application/ld+json":
            self.script = []

    def handle_data(self, data):
        if self.script is not None:
            self.script.append(data)
        elif self.row is not None:
            self.row.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "tr" and self.row is not None:
            self.lines.append(" ".join(self.row))
            self.row = None
        if tag == "script" and self.script is not None:
            self.lines.extend(json_lines("".join(self.script)))
            self.script = None
