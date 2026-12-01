from collections import defaultdict
from math import isfinite
from statistics import median, quantiles


def number(value):
    try:
        value = float(value)
    except (TypeError, ValueError):
        return None
    return value if isfinite(value) else None


def monthly_comparisons(observations, markets):
    """One latest observation per product link in a comparable monthly group."""
    groups = defaultdict(dict)
    for obs, market, brand in observations:
        month = obs.collected_on.strftime("%Y-%m")
        config = markets[market].config or {}
        price = obs.price
        basis = obs.price_type
        if obs.currency == markets[market].currency:
            fee = number(config.get("fitting_fee_per_tyre"))
            discount = number(config.get("asking_discount_pct"))
            if basis == "fitted" and fee is not None and 0 <= fee < price:
                price, basis = price-fee, "advertised"
            elif basis == "asking" and discount is not None and 0 <= discount < 100:
                price, basis = price*(1-discount/100), "advertised"
        key = (market,obs.size,obs.load_index,obs.speed_rating,obs.category,obs.currency,basis,month,brand)
        current = (obs.collected_on,obs.id,price)
        existing = groups[key].get(obs.source_url)
        if existing is None or current > existing:
            groups[key][obs.source_url] = current
    summaries = {}
    for key, records in groups.items():
        values = sorted(record[2] for record in records.values())
        retained = values
        if len(values)>=4:
            low,_,high = quantiles(values,n=4,method="inclusive")
            retained = [x for x in values if low-1.5*(high-low)<=x<=high+1.5*(high-low)]
        summaries[key] = (median(retained),len(retained),len(values)-len(retained))
    previous = {}
    for key in sorted(summaries, key=lambda k: tuple(str(x or "") for x in k)):
        market,_,_,_,_,currency,_,month,brand = key
        value, used, excluded = summaries[key]
        hankook = summaries.get((*key[:-1],"Hankook"))
        config = markets[market].config or {}
        fx_rates = config.get("local_per_usd_by_month") or {}
        fx = number(fx_rates.get(month)) if isinstance(fx_rates,dict) and currency==markets[market].currency else None
        usd = value if currency=="USD" else value/fx if fx and fx>0 else None
        series = (*key[:-2],brand)
        prior = previous.get(series)
        movement = 100*(value/prior[1]-1) if prior else None
        threshold = number(config.get("alert_threshold_pct"))
        flag = "Review price movement" if movement is not None and threshold is not None and threshold>0 and abs(movement)>=threshold else None
        yield [*key,used,excluded,value,usd,hankook[0] if hankook else None,
               100*(value/hankook[0]-1) if hankook else None,prior[0] if prior else None,movement,flag]
        previous[series] = month,value
