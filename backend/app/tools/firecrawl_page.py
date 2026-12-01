"""Fetch one discovered product page through the configured Firecrawl service."""
import json
from http.client import HTTPException
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def local_candidate(url, country):
    try:
        parsed = urlsplit(url)
        return (parsed.scheme == "https" and not parsed.username and not parsed.password
                and (parsed.hostname or "").endswith("." + country.lower())
                and parsed.path.strip("/") != "")
    except ValueError:
        return False


def scrape(url, key):
    request = Request("https://api.firecrawl.dev/v2/scrape", method="POST",
        headers={"Authorization":"Bearer "+key,"Content-Type":"application/json"},
        data=json.dumps({"url":url,"formats":["html","markdown"],"onlyMainContent":False,
                         "timeout":20000}).encode())
    try:
        with urlopen(request,timeout=25) as response:
            payload=json.loads(response.read(4000001))
        data=payload.get("data") or {}
        metadata=data.get("metadata") or {}
        if not payload.get("success") or int(metadata.get("statusCode") or 200)>=400:
            return "",url,"page_error"
        final=metadata.get("url") or metadata.get("sourceURL") or url
        content="\x1e".join(str(data.get(k) or "")[:240000] for k in ("markdown","html"))
        return content,final,"received" if content.strip() else "empty"
    except HTTPError as exc:
        return "",url,f"http_{exc.code}"
    except (URLError,TimeoutError,HTTPException,ValueError,TypeError,AttributeError):
        return "",url,"provider_error"
