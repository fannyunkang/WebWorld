"""Read-only Magento navigation using observed menu labels and the original task intents."""
import json
import re
from urllib.parse import urlsplit
from policies import HERE, NoMatch, memory_index

MANUAL={
    "Customers":"Customers accounts and customer groups are managed here.",
    "Marketing":"Customer reviews, user content, promotions and search terms are managed in Marketing.",
    "Content":"Storefront design, themes, pages, blocks and widgets belong in Content.",
    "Sales":"Sales orders, invoices, shipments and credit memos.",
    "Catalog":"Products, inventory, attributes and category management.",
}

def panel(ep,goal,targets,idx):
    page=ep.page
    menu=page.locator("#nav > li:has(.submenu) > a")
    roots=[x.strip() for x in menu.all_inner_texts() if x.strip()]
    goal_words=set(re.findall(r"[a-z]+",goal.lower()))
    # Both policies search through the same visible menu hierarchy.
    roots.sort(key=lambda k:-len(set(k.lower().split())&goal_words))
    if idx:
        hits=idx.retrieve(goal,"Magento administration navigation",top_k=len(MANUAL))
        ep.hits.append([{"document":hit.document.id,"score":round(hit.final_score,4)} for hit in hits])
        order=[hit.document.id.lower() for hit in hits]
        roots.sort(key=lambda k:order.index(k.lower()) if k.lower() in order else len(order))
    for group in roots:
        parent=menu.filter(has_text=re.compile("^"+re.escape(group)+"$",re.I)).first
        visible=parent.locator("..").locator(".submenu a:visible")
        def open_group():
            parent.click()
            visible.first.wait_for(state="visible")
        ep.step("查看菜单 "+group,open_group)
        options=[x.strip() for x in visible.all_inner_texts()]
        for wanted in targets:
            match=next((s for s in options if s.lower()==wanted.lower()),None)
            if match:
                link=visible.filter(has_text=re.compile("^"+re.escape(match)+"$",re.I)).first
                ep.step("打开 "+match,lambda:link.click())
                return
    raise NoMatch("可见菜单未找到 "+"/".join(targets))

def operate(ep,task,index):
    page=ep.page
    query=task["goal"]
    if "customers" in query.lower():
        panel(ep,query,["All Customers"],index)
        ep.step("确认客户列表页面",lambda:page.get_by_role("heading",name=re.compile("Customers",re.I)).first.wait_for())
        return "客户列表"
    if "theme" in query.lower():
        target=re.search(r"Magento (.+?) theme",query,re.I).group(1)
        panel(ep,query,["Themes"],index)
        row=page.locator("tr").filter(has_text=re.compile(r"Magento\s+"+re.escape(target),re.I)).first
        ep.step("打开主题 "+target, lambda:row.get_by_text(re.compile(r"^Magento\s+"+re.escape(target)+"$",re.I)).first.click())
        ep.step("确认主题详情",lambda:page.wait_for_url("**/edit/id/**"))
        return "Magento "+target
    panel(ep,query,["All Reviews","Reviews"],index)
    def count():
        content=page.locator("body").inner_text()
        match=re.search(r"([\d,]+)\s+records?\s+found",content,re.I)
        if not match:raise NoMatch("页面未显示可验证的评论总数")
        return int(match.group(1).replace(",",""))
    return ep.step("读取评论列表总数",count)

def run_magento(browser,out,base,run_episode,task_id=None):
    if urlsplit(base).hostname not in ("localhost","127.0.0.1"): raise ValueError("预置演示凭据仅用于本机官方容器")
    bootstrap=browser.new_context()
    try:
        resp=bootstrap.request.get(base,headers={"X-M2-Admin-Auto-Login":"admin:admin1234"},timeout=60000)
        if not resp.ok:raise RuntimeError(f"Magento startup HTTP {resp.status}")
        storage=bootstrap.storage_state()
    finally: bootstrap.close()
    memory=memory_index(MANUAL)
    for i,t in enumerate(json.loads((HERE/"magento_tasks.json").read_text(encoding="utf8"))):
        if task_id is not None and t["id"]!=task_id: continue
        for strategy in (["direct","retrieval"] if i%2==0 else ["retrieval","direct"]):
            run_episode(browser,out,t,strategy,"magento",base,
                        lambda ep:operate(ep,t,memory if strategy=="retrieval" else None),storage)
