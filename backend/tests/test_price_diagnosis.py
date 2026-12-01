"""Controlled source examples. Regression fixtures from the system audit."""
import pytest
from app.tools.verified_offers import extract

SPEC = {("205/55R16","91","V",False,False)}
BASE = "Hankook 205/55R16 91V "


@pytest.mark.parametrize("raw,code,currency,url,expected", [
    (BASE+"AED 320","AE","AED","https://shop.ae/item",320),
    ("Hankook 205/55 ZR16 91V\nAED 320","AE","AED","https://shop.ae/item",320),
    ("| "+BASE+"| KSh 12,500 |","KE","KES","https://shop.ke/item",12500),
    (BASE+"320 BHD","BH","BHD","https://shop.bh/item",320),
    (BASE+"no stock","AE","AED","https://shop.ae/item",None),
    (BASE+"AED 0","AE","AED","https://shop.ae/item",None),
    (BASE+"GBP 320","AE","AED","https://shop.ae/item",None),
    (BASE.replace("91V","94V")+"AED 320","AE","AED","https://shop.ae/item",None),
    (BASE+"XL AED 320","AE","AED","https://shop.ae/item",None),
    (BASE+"AED 320","AE","AED","https://shop.de/item",None),
    ("<script>renderProduct()</script>","AE","AED","https://shop.ae/item",None),
    ("","AE","AED","https://shop.ae/item",None),
    pytest.param("<table><tr><td>Hankook</td><td>205/55R16</td><td>91V</td><td>AED 320</td></tr></table>","AE","AED","https://shop.ae/item",320),
    pytest.param('{"brand":"Hankook","name":"205/55R16 91V","offers":{"priceCurrency":"AED","price":"320"}}',"AE","AED","https://shop.ae/item",320),
    pytest.param("Hankook\n205/55R16\n91V\nAED 320","AE","AED","https://shop.ae/item",320),
    (BASE+"AED 320\u2013450","AE","AED","https://shop.ae/item",None),
])
def test_source(raw,code,currency,url,expected):
    offers=extract(raw,url,code,currency,"Hankook",["Hankook","Michelin"],SPEC)
    assert [o[1] for o in offers] == ([] if expected is None else [expected])

def test_fitted_price_requires_corroborating_set_total():
    raw = "![Hankook Kinergy 205/55R16 91 V 2026](image.png) [Fitted Price](info) AED 404.04 AED 488.89Set of 4: AED 1,616.16"
    args = ("https://shop.ae/item","AE","AED","Hankook",["Hankook"],SPEC)
    assert [o[1] for o in extract(raw,*args)] == [404.04]
    assert extract(raw.replace("1,616.16","1,500.00"),*args) == []

@pytest.mark.parametrize("price,expected", [("MAD 1.234,50",1234.5),("MAD 1 234,50",1234.5),
    ("MAD 320,50",320.5),("MAD 1,234.50",1234.5)])
def test_localized_amounts(price,expected):
    offers=extract(BASE+price,"https://shop.ma/list","MA","MAD","Hankook",["Hankook"],SPEC)
    assert [o[1] for o in offers]==[expected]

def test_invalid_source_or_body_is_rejected():
    for raw,url in [(BASE+"AED 320","https://[missing"),(None,"https://shop.ae/item")]:
        assert not extract(raw,url,"AE","AED","Hankook",["Hankook"],SPEC)

def test_out_of_stock_structured_offer_is_excluded():
    raw='{"brand":"Hankook","name":"205/55R16 91V","offers":{"availability":"https://schema.org/OutOfStock","priceCurrency":"AED","price":320}}'
    assert not extract(raw,"https://shop.ae/item","AE","AED","Hankook",["Hankook"],SPEC)
