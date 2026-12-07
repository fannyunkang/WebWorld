from contextlib import nullcontext
import json
import re
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent


class NoMatch(Exception):
    pass


def memory_index(records):
    from mm_webagent.rag.operation_retriever import OperationMemoryRetriever
    from mm_webagent.rag.schema import RagDocument
    return OperationMemoryRetriever([RagDocument(label, label+" "+notes, "handbook", "ui_guide") for label, notes in records.items()])


def choose_visible(query, labels, index, log, measure=None):
    words = set(re.findall(r"\w+", query.lower()))
    exact = next((s for s in labels if s.casefold()==query.casefold()), None)
    if exact:
        return exact
    if index:
        # A long list of unrelated shelf labels dilutes the task in query rewriting.
        # Use site context for retrieval; validate the returned target against the live menu.
        with measure("retrieval", "query_index") if measure else nullcontext():
            hits = index.retrieve(query, "Bookstore subject navigation", top_k=3)
        log.append([{"document":h.document.id, "score":round(h.final_score,5)} for h in hits])
        # Require lexical support in the retrieved passage as well as a visible destination.
        for hit in hits:
            if hit.document.id in labels and words.issubset(set(re.findall(r"\w+",hit.document.text.lower()))):
                return hit.document.id
    # In a subject menu, form words such as "stories" say nothing about genre.
    # Normalize subject vocabulary, then require an unambiguous visible label.
    subjects = {"detective": "mystery", "whodunit": "mystery", "whodunits": "mystery",
                "mysteries": "mystery"}
    if index is None:
        # Direct navigation grounds genre vocabulary in the current menu only.
        subjects.update(dict.fromkeys(("verse", "poem", "poems"), "poetry"))
    def genre_tokens(tokens):
        return {subjects.get(word, word) for word in tokens
                if word not in {"book", "books", "story", "stories", "shelf"}}

    subject = genre_tokens(words)
    votes = [(len(subject & genre_tokens(re.findall(r"\w+", label.casefold()))), label)
             for label in labels]
    best = max((score for score, _ in votes), default=0)
    winners = [label for score, label in votes if best and score == best]
    if len(winners) == 1:
        return winners[0]
    raise NoMatch(f"无法将请求中的「{query}」映射到可见入口")


def bookstore(ep, task, index):
    page = ep.page
    menu = page.locator(".side_categories a")
    measure = getattr(ep, "measure", None)
    with measure("page", "read_shelf_menu") if measure else nullcontext():
        labels = [s.strip() for s in menu.all_inner_texts()]
    shelf = choose_visible(task["shelf"],labels,index,ep.hits,measure)
    ep.step("打开分类 "+shelf, lambda: page.locator(".side_categories").get_by_role("link",name=shelf,exact=True).click())
    if task["page"]==2:
        ep.step("打开下一页",lambda: page.locator("li.next a").click())
    cards = page.locator("article.product_pod")
    first = cards.first
    field = task["field"]
    if field in ("UPC","Availability"):
        ep.step("打开首本书的商品详情",lambda: first.locator("h3 a").click())
        def read():
            # The upstream markup uses th without a scope attribute in individual rows.
            return page.locator("table tr").filter(has=page.locator("th",has_text=re.compile("^"+field+"$"))).locator("td").inner_text()
    elif field=="min_price":
        def read():
            values=cards.locator(".price_color").all_inner_texts()
            return str(min(Decimal(v.strip().lstrip("£")) for v in values))
    elif field=="price":
        def read(): return first.locator(".price_color").inner_text().strip().lstrip("£")
    else:
        def read(): return first.locator("h3 a").get_attribute("title")
    return ep.step("读取页面并提交 "+field,read)


def stock_task(ep,task,use_tool):
    page=ep.page
    args={"kind":task["kind"],"cap":task["cap"]}
    if use_tool:
        def invoke():
            result=page.evaluate("""async args=>{
              const api=document.modelContext;
              if(!api) throw Error('WebMCP unavailable');
              const tools=await api.getTools(); const tool=tools.find(t=>t.name==='search_stock');
              if(!tool)throw Error('search_stock was not registered');
              const result=await api.executeTool(tool,args);
              return {tools:tools.map(t=>t.name),result};
            }""",args)
            ep.tool_calls.append({"api":"document.modelContext.executeTool","arguments":args,**result})
            raw=result["result"]
            if isinstance(raw,str): raw=json.loads(raw)
            if "content" in raw: raw=json.loads(raw["content"][0]["text"])
            return raw[0]["sku"] if raw else "NO_MATCH"
        return ep.step("发现并调用 search_stock，提交最低价在售 SKU",invoke)
    ep.step("选择商品类别 "+args["kind"],lambda:page.get_by_label("Product type").select_option(args["kind"]))
    ep.step("填写价格上限 "+str(args["cap"]),lambda:page.get_by_label("Maximum price").fill(str(args["cap"])))
    ep.step("查询库存",lambda:page.get_by_role("button").click())
    def read():
        products=page.locator("output article")
        return products.first.get_attribute("data-sku") if products.count() else "NO_MATCH"
    return ep.step("从结果提交最低价在售 SKU",read)
