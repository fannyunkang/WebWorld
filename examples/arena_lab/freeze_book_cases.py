"""Prepare independent reference answers from the catalog before running either policy."""
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

HERE = Path(__file__).resolve().parent
BASE = "https://books.toscrape.com/"
SHELVES = ["Travel", "Mystery", "Poetry", "Romance", "Poetry", "Science Fiction", "Travel", "Mystery"]


def main():
    session = requests.Session()
    hashes = {}
    def get(url):
        response = session.get(url, timeout=25)
        response.raise_for_status()
        hashes[url] = sha256(response.content).hexdigest()
        return BeautifulSoup(response.content, "html.parser", from_encoding="utf-8")

    home = get(BASE)
    cats = {a.get_text(strip=True): urljoin(BASE, a["href"]) for a in home.select(".side_categories a")}
    tasks = json.loads((HERE/"tasks.json").read_text(encoding="utf8"))
    gold = {}
    for task, category in zip(tasks, SHELVES, strict=True):
        url = cats[category]
        doc = get(url)
        if task["page"] == 2:
            url = urljoin(url, doc.select_one("li.next a")["href"])
            doc = get(url)
        items = doc.select("article.product_pod")
        link = items[0].select_one("h3 a")
        field = task["field"]
        if field == "title":
            value = link["title"]
        elif field == "min_price":
            value = str(min(Decimal(x.select_one(".price_color").get_text(strip=True).lstrip("£")) for x in items))
        elif field == "price":
            value = items[0].select_one(".price_color").get_text(strip=True).lstrip("£")
        else:
            url = urljoin(url, link["href"])
            table = get(url)
            value = next(row.td.get_text(strip=True) for row in table.select("table tr") if row.th.get_text(strip=True)==field)
        gold[str(task["id"])] = {"value": value, "source_url": url, "sha256": hashes[url]}
    (HERE/"book_gold.json").write_text(json.dumps({"captured_utc": datetime.now(timezone.utc).isoformat(),"cases":gold}, ensure_ascii=False, indent=2),encoding="utf8")

if __name__ == "__main__":
    main()
