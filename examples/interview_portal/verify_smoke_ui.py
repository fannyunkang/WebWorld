"""Exercise the homepage and follow every smoke evidence link with a real browser."""
import argparse
from urllib.parse import parse_qs, urlsplit

from playwright.sync_api import expect, sync_playwright


def verify(page, base, run):
    page.goto(base + "/")
    if run:
        page.get_by_role("link", name="面试测试总览", exact=True).click()
        page.goto(base + "/live/smoke.html?run=" + run)
    else:
        page.get_by_role("link", name="一键运行三项冒烟").click()
        page.wait_for_url("**/smoke.html?run=*")
        run = parse_qs(urlsplit(page.url).query)["run"][0]
    expect(page.locator("#coverage")).to_contain_text("已判定 42 / 42", timeout=900000)
    response = page.request.get(f"{base}/smoke-runs/{run}/status.json")
    assert response.ok
    data = response.json()
    for key, project in data["projects"].items():
        assert not project["errors"] and len(project["rows"]) == project["planned"]
        card = page.locator("#" + key)
        card.locator("summary").click()
        links = card.locator("details a")
        assert links.count() == len(project["rows"])
        detail = page.context.new_page()
        for i, row in enumerate(project["rows"]):
            link = links.nth(i).get_attribute("href")
            assert link == row["link"]
            detail.goto(base + link)
            query = parse_qs(urlsplit(link).query)
            if key == "hr":
                expect(detail.locator("#model")).to_have_value(query["model"][0])
                expect(detail.locator("#identity")).to_have_text(row["case"])
                detail.locator('[data-tab="raw"]').click()
                expect(detail.locator("#panel")).to_contain_text(query["run"][0])
                expect(detail.locator("#panel")).to_contain_text('"traceNodes"')
            elif key == "web":
                expect(detail.locator("#status")).to_contain_text(run)
                expect(detail.locator("#panes")).to_contain_text(str(row["answer"] or "未提交"))
                detail.wait_for_function(
                    """() => {const imgs=[...document.querySelectorAll('#panes img')];
                    return imgs.length>0 && imgs.every(i=>i.complete && i.naturalWidth>0)}""")
            else:
                expect(detail.locator("#sequence")).to_have_value(query["case"][0])
                item = detail.locator("#caseSteps > details[open]")
                expect(item.locator("summary").first).to_contain_text("第 "+query["step"][0]+" 次")
                expect(item.locator("pre")).to_contain_text('"issues"')
                assert item.locator(".clause").count() == 2
        detail.close()
        print(key, len(project["rows"]), "evidence links OK", flush=True)
    comparison = page.locator("#verse-pair article")
    expect(comparison).to_have_count(2)
    for column in comparison.all():
        link = column.get_by_role("link", name="逐步对照两种策略 →")
        replay = page.context.new_page()
        replay.goto(base + link.get_attribute("href"))
        verdict = column.locator(".verdict").inner_text()
        expect(replay.locator("#delta")).to_contain_text(
            "未发现分歧" if "分歧 · 无" in verdict else verdict.split(" · ")[1].split("，")[0])
        replay.close()
    page.wait_for_function("""() => {
        const shots = Array.from(document.querySelectorAll('#verse-pair img'));
        return shots.length === 4 && shots.every(i => i.complete && i.naturalWidth > 0);
    }""")
    page.reload()
    expect(page.locator("#batch")).to_contain_text(run)
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    print(run, page.locator("#total").inner_text(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", help="verify an existing batch; omit to start from the homepage")
    parser.add_argument("--base", default="http://127.0.0.1:8766")
    parser.add_argument("--channel", default="msedge")
    args = parser.parse_args()
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=args.channel)
        context = browser.new_context()
        verify(context.new_page(), args.base, args.run)
        context.close()
        browser.close()
