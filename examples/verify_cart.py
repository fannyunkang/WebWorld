"""Replay the local WebWorld shopping task and independently verify its DOM postconditions."""
import argparse
import json
from pathlib import Path
import sys
from datetime import datetime
from html import escape

from playwright.sync_api import sync_playwright


def run():
    parser = argparse.ArgumentParser()
    root = Path(__file__).resolve().parents[1]
    parser.add_argument("--project", type=Path, default=root)
    parser.add_argument("--channel", default="msedge")
    parser.add_argument("--headed", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent/"runs")
    args = parser.parse_args()
    sys.path.insert(0, str(args.project))
    from examples.interview_cart_support import HTML, InstructionPolicy, append_agent_log, extract_reason
    from mm_webagent.agent.action_parser import extract_action
    from mm_webagent.browser.executor import PlaywrightActionExecutor
    from mm_webagent.browser.observer import PlaywrightObserver

    instruction = "找一个户外背包，免运费，数量 2，按最低价排序，并加入购物车"
    folder = args.output / datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    observer = PlaywrightObserver(folder)
    policy = InstructionPolicy(instruction)
    steps, checks = [], {}
    error = ""
    with sync_playwright() as engine:
        browser = engine.chromium.launch(channel=args.channel, headless=not args.headed)
        context = browser.new_context(viewport={"width": 1440, "height": 940})
        context.tracing.start(snapshots=True, screenshots=True)
        page = context.new_page()
        try:
            page.set_content(HTML)
            page.evaluate("task => window.setAgentTask(task)", instruction)
            executor = PlaywrightActionExecutor(page)
            for index in range(12):
                obs = observer.observe(page, step_index=index)
                executor.element_registry = obs.element_registry
                response = policy(obs.page_state)
                action = extract_action(response)
                reason = extract_reason(response)
                append_agent_log(page, index, reason, action.raw)
                result = executor.execute(action)
                steps.append({"action": action.raw, "reason": reason, "ok": result.success,
                              "image": Path(obs.screenshot).name})
                if not result.success:
                    raise RuntimeError(result.message)
                if action.is_terminal:
                    break
            else:
                raise RuntimeError("超出 12 步预算")
            # Expected state is fixed independently of the policy and task parser.
            expected = {"购物车": "Cart: 2 TrailPro Backpack ready for checkout",
                        "筛选结果": "Showing outdoor results for backpack, sorted by price with free shipping"}
            for label, selector in [("购物车", "#cart"), ("筛选结果", "#status")]:
                actual = page.locator(selector).inner_text()
                checks[label] = {"actual": actual, "expected": expected[label], "passed": actual == expected[label]}
        except Exception as exc:
            error = str(exc)
        finally:
            context.tracing.stop(path=folder/"trace.zip")
            browser.close()
    passed = not error and len(checks) == 2 and all(item["passed"] for item in checks.values())
    report = {"instruction": instruction, "policy": "InstructionPolicy", "passed": passed,
              "steps": steps, "checks": checks, "error": error}
    (folder/"result.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    cards = "".join(f'<details><summary>{i+1:02}　{escape(s["action"])}</summary><p>{escape(s["reason"])}</p><img loading="lazy" src="{s["image"]}" alt="动作前的页面"></details>' for i,s in enumerate(steps))
    facts = "".join(f'<li>{escape(k)} · {"通过" if v["passed"] else "失败"}<br>预期　{escape(v["expected"])}<br>实测　{escape(v["actual"])}</li>' for k,v in checks.items())
    (folder/"index.html").write_text(f"""<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>购物任务回放</title>
<style>body{{font:16px/1.7 "Microsoft YaHei",sans-serif;background:#f5f5ef;color:#172e30;max-width:920px;margin:40px auto;padding:0 20px}}h1{{font-size:38px}}summary{{cursor:pointer;font:16px/2.6 Consolas,monospace}} details,li{{border-top:1px solid #cad5cc;padding:8px 0}}img{{max-width:100%}}a{{color:#17654d}}</style>
<h1>购物任务回放</h1><p>{escape(instruction)}</p><b>{"通过" if passed else "失败"} · {len(steps)} 次决策（含终止） · 本地规则策略 / {escape(args.channel)}</b>
<h2>终态验收</h2><ul>{facts}</ul><p>{escape(error)}</p><h2>逐步观察与执行</h2>{cards}<p><a href="result.json">查看原始结果</a>　<a href="trace.zip" download>下载 Playwright Trace</a></p></html>""",encoding="utf8")
    print(folder, passed, len(steps))
    return 0 if passed else 1

if __name__ == "__main__":
    raise SystemExit(run())
