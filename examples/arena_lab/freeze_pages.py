"""Capture the public workbook pages and local assets referenced by the paired tasks."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import re
from urllib.parse import urljoin,urlsplit
import requests
from bs4 import BeautifulSoup
from snapshot_asset import DIGEST, RELATIVE, REMOTE, pinned

HERE=Path(__file__).resolve().parent
BASE="https://books.toscrape.com/"
DEST=HERE/"book-snapshot"

def fetch(url):
    part=urlsplit(url)
    if part.netloc!="books.toscrape.com": return None
    rel=part.path.lstrip("/") or "index.html"
    target=DEST/rel
    if target.is_file(): return target
    last=None
    for _ in range(3):
        try:
            r=requests.get(url,timeout=25);r.raise_for_status()
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(r.content)
            return target
        except requests.RequestException as exc: last=exc
    raise last

def main():
    if not pinned(DEST):
        response = requests.get(REMOTE, timeout=25)
        response.raise_for_status()
        if sha256(response.content).hexdigest() != DIGEST:
            raise ValueError("Upstream jQuery differs from the pinned release")
        vendor = DEST / RELATIVE
        vendor.parent.mkdir(parents=True, exist_ok=True)
        vendor.write_bytes(response.content)
    home=BeautifulSoup(fetch(BASE).read_bytes(),"html.parser")
    urls={BASE}
    for a in home.select(".side_categories a"):
        if a.get_text(strip=True) in ["Travel","Mystery","Poetry","Romance","Science Fiction","Short Stories"]:
            urls.add(urljoin(BASE,a["href"]))
    for url in sorted(urls-{BASE}):
        doc=BeautifulSoup(fetch(url).read_bytes(),"html.parser")
        urls.add(urljoin(url,doc.select_one(".product_pod h3 a")["href"]))
        if doc.select_one(".next a"):
            urls.add(urljoin(url,doc.select_one(".next a")["href"]))
    assets=set()
    for url in sorted(urls):
        doc=BeautifulSoup(fetch(url).read_bytes(),"html.parser")
        for el,attr in [("img[src]","src"),("script[src]","src"),("link[href]","href")]:
            for tag in doc.select(el):
                resolved=urljoin(url,tag[attr])
                if urlsplit(resolved).netloc=="books.toscrape.com": assets.add(resolved)
    with ThreadPoolExecutor(max_workers=5) as pool: list(pool.map(fetch,sorted(assets)))
    for url in sorted(assets):
        if urlsplit(url).path.endswith(".css"):
            for match in re.findall(r"url\(['\"]?([^'\")]+)",fetch(url).read_text(encoding="utf8")):
                if not match.startswith(("data:","#")):
                    target=urlsplit(urljoin(url,match))
                    if target.netloc=="books.toscrape.com": fetch(target._replace(query="",fragment="").geturl())
    sources={url:sha256(fetch(url).read_bytes()).hexdigest() for url in sorted(urls)}
    gold=json.loads((HERE/"book_gold.json").read_text(encoding="utf8"))
    for case in gold["cases"].values():
        if sources.get(case["source_url"])!=case["sha256"]: raise ValueError("Reference page changed: "+case["source_url"])
    (DEST/"sources.json").write_text(json.dumps(sources,indent=2),encoding="utf8")
    print(len(urls),"verified HTML pages",len(assets),"referenced assets")
if __name__=="__main__": main()
