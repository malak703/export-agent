from app.jobs.retail_catalogues import shop_line
from app.tools.verified_offers import extract


def test_kenyan_catalogue_uses_current_unit_price_and_exact_rating():
    site = "www.tyrechapchap.co.ke"
    item = {"name":"MICHELIN PRIMACY 4+ 205/55 R16 91V TL", "permalink":f"https://{site}/product/primacy",
            "type":"simple", "is_in_stock":True,
            "prices":{"price":"2557529","regular_price":"3000000","currency_code":"KES","currency_minor_unit":2}}
    _, url, line = shop_line(item,"KES",site)
    correct = ("205/55R16","91","V",False,False)
    assert extract(line,url,"KE","KES","Michelin",["Michelin"],{correct})[0][1] == 25575.29
    assert not extract(line,url,"KE","KES","Michelin",["Michelin"],{("205/55R16","94","V",True,False)})
    assert shop_line(item,"USD",site) is None
    assert shop_line(dict(item,is_in_stock=False),"KES",site) is None
    assert shop_line(dict(item,type="variable"),"KES",site) is None
