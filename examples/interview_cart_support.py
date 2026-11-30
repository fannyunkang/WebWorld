from __future__ import annotations
import re
from dataclasses import dataclass
from playwright.sync_api import Page

HTML = """
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <title>Travel Gear Shop Agent Demo</title>
  <style>
    * { box-sizing: border-box; }
    :root {
      --ink: #172321;
      --muted: #657471;
      --line: #d8e3df;
      --panel: #ffffff;
      --page: #eef3f1;
      --brand: #145348;
      --brand-2: #1d7567;
      --accent: #e3b23c;
    }
    body {
      margin: 0;
      min-height: 100vh;
      font-family: Arial, sans-serif;
      background: var(--page);
      color: var(--ink);
    }
    header {
      display: grid;
      grid-template-columns: 1fr 420px;
      gap: 28px;
      align-items: end;
      padding: 30px 44px 28px;
      background: var(--brand);
      color: white;
    }
    h1, h2, h3, p { margin-top: 0; }
    h1 { margin-bottom: 8px; font-size: 30px; }
    h2 { margin-bottom: 16px; font-size: 20px; }
    h3 { margin-bottom: 6px; font-size: 18px; }
    .subtitle { margin: 0; color: #d7e7e3; line-height: 1.45; }
    .task-panel {
      padding: 16px;
      border: 1px solid rgba(255, 255, 255, 0.25);
      border-radius: 8px;
      background: rgba(255, 255, 255, 0.08);
    }
    .task-panel label {
      margin: 0 0 8px;
      color: #edf7f4;
      font-size: 13px;
      letter-spacing: 0.02em;
      text-transform: uppercase;
    }
    main {
      display: grid;
      grid-template-columns: 280px minmax(460px, 1fr) 330px;
      gap: 20px;
      padding: 24px 44px 44px;
    }
    aside, section {
      background: var(--panel);
      border: 1px solid var(--line);
      border-radius: 8px;
      padding: 20px;
      box-shadow: 0 8px 22px rgba(23, 35, 33, 0.06);
    }
    label {
      display: block;
      margin: 15px 0 6px;
      font-weight: 700;
      font-size: 14px;
    }
    input, select, button {
      font-size: 16px;
      border-radius: 6px;
      border: 1px solid #9fb0ad;
    }
    input, select {
      width: 100%;
      min-height: 42px;
      padding: 10px 12px;
      background: white;
      color: var(--ink);
    }
    input[readonly] {
      background: rgba(255, 255, 255, 0.94);
      color: var(--ink);
    }
    button {
      min-height: 42px;
      padding: 10px 14px;
      background: var(--brand-2);
      color: white;
      border-color: var(--brand-2);
      cursor: pointer;
      font-weight: 700;
    }
    button:hover { background: var(--brand); }
    .toolbar {
      display: grid;
      grid-template-columns: minmax(180px, 1fr) minmax(150px, 180px);
      gap: 12px;
      align-items: end;
    }
    .toolbar button {
      grid-column: 1 / -1;
      justify-self: end;
      width: 140px;
    }
    .check-row {
      display: flex;
      gap: 10px;
      align-items: center;
      min-height: 42px;
      margin-top: 14px;
    }
    .check-row input { width: auto; min-height: auto; }
    .status {
      margin-top: 18px;
      padding: 12px;
      border: 1px solid #c8ded8;
      border-radius: 8px;
      background: #f4faf8;
      color: var(--brand);
      font-weight: 700;
      line-height: 1.35;
    }
    .result-card {
      display: grid;
      grid-template-columns: 98px 1fr auto;
      gap: 16px;
      align-items: center;
      margin-top: 18px;
      padding: 16px;
      border: 1px solid var(--line);
      border-radius: 8px;
      background: #fbfdfc;
    }
    .product-art {
      width: 98px;
      height: 74px;
      border-radius: 8px;
      background:
        linear-gradient(135deg, rgba(255,255,255,0.3), rgba(255,255,255,0)),
        linear-gradient(135deg, #2a8f7a, #b8d95f);
      border: 1px solid #b8d2ca;
    }
    .price {
      display: inline-block;
      margin-top: 4px;
      color: var(--brand);
      font-size: 19px;
    }
    .summary-list {
      display: grid;
      gap: 10px;
      margin-top: 16px;
      color: var(--muted);
      line-height: 1.4;
    }
    .metric {
      display: flex;
      justify-content: space-between;
      gap: 16px;
      border-bottom: 1px solid #eef3f1;
      padding-bottom: 8px;
    }
    .metric strong { color: var(--ink); }
    .log {
      display: grid;
      gap: 10px;
      max-height: 390px;
      overflow: auto;
      padding-right: 4px;
    }
    .log-entry {
      border-left: 4px solid var(--accent);
      border-radius: 6px;
      padding: 10px 12px;
      background: #fff8e4;
      line-height: 1.35;
    }
    .log-entry strong { display: block; margin-bottom: 4px; }
    @media (max-width: 980px) {
      header, main { grid-template-columns: 1fr; padding-left: 20px; padding-right: 20px; }
      .toolbar, .result-card { grid-template-columns: 1fr; }
    }
  </style>
</head>
<body>
  <header>
    <div>
      <h1>Travel Gear Shop</h1>
      <p class="subtitle">A live browser page for demonstrating instruction-driven web-agent actions.</p>
    </div>
    <div class="task-panel">
      <label for="agentTask">Agent task</label>
      <input id="agentTask" aria-label="Agent task input" value="" placeholder="Waiting for task..." readonly />
    </div>
  </header>

  <main>
    <aside>
      <h2>Filters</h2>
      <label for="category">Category</label>
      <select id="category" aria-label="Category">
        <option value="all">All categories</option>
        <option value="outdoor">Outdoor</option>
        <option value="office">Office</option>
      </select>

      <div class="check-row">
        <input id="shipping" type="checkbox" aria-label="Free shipping only" />
        <span>Free shipping only</span>
      </div>

      <label for="quantity">Quantity</label>
      <input id="quantity" type="number" aria-label="Quantity" value="1" min="1" max="5" />

      <div id="cart" class="status" role="status">Cart is empty</div>

      <div class="summary-list">
        <div class="metric"><span>Inventory</span><strong>128 items</strong></div>
        <div class="metric"><span>Shipping</span><strong>2-4 days</strong></div>
        <div class="metric"><span>Support</span><strong>24/7</strong></div>
      </div>
    </aside>

    <section>
      <h2>Catalog Search</h2>
      <div class="toolbar">
        <div>
          <label for="query">Product</label>
          <input id="query" aria-label="Product search" placeholder="backpack, laptop, bottle, tent" />
        </div>
        <div>
          <label for="sort">Sort</label>
          <select id="sort" aria-label="Sort">
            <option value="recommended">Recommended</option>
            <option value="price">Lowest price</option>
            <option value="rating">Highest rating</option>
          </select>
        </div>
        <button id="search" onclick="runSearch()">Search</button>
      </div>

      <div id="status" class="status" role="status">Waiting for search</div>
      <div id="results"></div>
    </section>

    <section>
      <h2>Agent Run Log</h2>
      <div id="agentLog" class="log" aria-label="Agent run log">
        <div class="log-entry"><strong>Ready</strong>Waiting for the first observation.</div>
      </div>
    </section>
  </main>

  <script>
    function runSearch() {
      const value = document.querySelector('#query').value || 'nothing';
      const category = document.querySelector('#category').value;
      const sort = document.querySelector('#sort').value;
      const shipping = document.querySelector('#shipping').checked ? ' with free shipping' : '';
      const displayName = value.toLowerCase().includes('laptop')
        ? 'Office Laptop Stand'
        : value.toLowerCase().includes('bottle')
          ? 'Summit Water Bottle'
          : value.toLowerCase().includes('tent')
            ? 'CloudPeak Tent'
            : 'TrailPro Backpack';
      document.querySelector('#status').textContent =
        'Showing ' + category + ' results for ' + value + ', sorted by ' + sort + shipping;
      document.querySelector('#results').innerHTML = `
        <div class="result-card">
          <div class="product-art"></div>
          <div>
            <h3 id="productTitle">${displayName}</h3>
            <p class="match-description"></p>
            <strong class="price">$79.00</strong>
          </div>
          <button id="addCart" onclick="addToCart()">Add to cart</button>
        </div>`;
      document.querySelector(".match-description").textContent =
        `Top match for ${value}. 4.8 rating. Free shipping available.`;
    }

    function addToCart() {
      const qty = document.querySelector('#quantity').value;
      const title = document.querySelector('#productTitle').textContent;
      document.querySelector('#cart').textContent =
        'Cart: ' + qty + ' ' + title + ' ready for checkout';
    }

    function setAgentTask(text) {
      document.querySelector('#agentTask').value = text;
    }

    function appendAgentLog(step, reason, action) {
      const log = document.querySelector('#agentLog');
      if (step === 0) log.innerHTML = '';
      const item = document.createElement('div');
      item.className = 'log-entry';
      item.innerHTML = '<strong>Step ' + step + '</strong>' +
        reason + '<br><code>' + action + '</code>';
      log.appendChild(item);
      log.scrollTop = log.scrollHeight;
    }
  </script>
</body>
</html>
"""


@dataclass(frozen=True)
class TaskSpec:
    product: str = "backpack"
    category: str = "all"
    free_shipping: bool = False
    quantity: str = "1"
    sort: str = "recommended"
    add_to_cart: bool = True


def parse_task(instruction: str) -> TaskSpec:
    """Parse a small shopping task from Chinese or English instructions."""
    text = instruction.lower()
    category = "all"
    if any(word in text for word in ["outdoor", "\u6237\u5916", "\u9732\u8425", "\u65c5\u884c"]):
        category = "outdoor"
    elif any(word in text for word in ["office", "\u529e\u516c"]):
        category = "office"

    product = "backpack"
    product_aliases = [
        ("laptop", ["laptop", "\u7535\u8111", "\u7b14\u8bb0\u672c", "\u652f\u67b6"]),
        ("bottle", ["bottle", "\u6c34\u58f6", "\u6c34\u676f"]),
        ("tent", ["tent", "\u5e10\u7bf7"]),
        ("backpack", ["backpack", "\u80cc\u5305", "\u4e66\u5305"]),
    ]
    for value, aliases in product_aliases:
        if any(alias in text for alias in aliases):
            product = value
            break

    quantity = "1"
    quantity_match = re.search(r"(?:\u6570\u91cf|qty|quantity)\s*[:\uff1a]?\s*(\d+)", text)
    if not quantity_match:
        quantity_match = re.search(r"(\d+)\s*(?:\u4e2a|\u4ef6|pcs|items?)", text)
    if quantity_match:
        quantity = str(max(1, min(5, int(quantity_match.group(1)))))

    sort = "recommended"
    if any(word in text for word in ["\u6700\u4f4e\u4ef7", "\u4f4e\u4ef7", "lowest", "price"]):
        sort = "price"
    elif any(word in text for word in ["\u8bc4\u5206", "\u6700\u9ad8\u8bc4\u5206", "rating", "highest"]):
        sort = "rating"

    free_shipping = any(word in text for word in ["\u514d\u8fd0\u8d39", "\u514d\u8d39\u914d\u9001", "\u5305\u90ae", "free shipping"])
    add_to_cart = not any(word in text for word in ["\u4e0d\u52a0\u5165\u8d2d\u7269\u8f66", "\u4e0d\u8981\u52a0\u5165\u8d2d\u7269\u8f66", "no cart", "search only"])

    return TaskSpec(
        product=product,
        category=category,
        free_shipping=free_shipping,
        quantity=quantity,
        sort=sort,
        add_to_cart=add_to_cart,
    )


class InstructionPolicy:
    """Rule policy that demonstrates how user intent drives browser actions."""

    def __init__(self, instruction: str) -> None:
        self.instruction = instruction
        self.spec = parse_task(instruction)

    def __call__(self, page_state: str) -> str:
        spec = self.spec
        if spec.add_to_cart and "ready for checkout" in page_state:
            return self._response("The cart confirms the task is complete.", "send_msg_to_user('Done')")
        if not spec.add_to_cart and "Showing " in page_state:
            return self._response("The requested search results are visible.", "send_msg_to_user('Done')")

        category_bid = self._bid_for(page_state, "select 'Category'")
        shipping_bid = self._bid_for(page_state, "Free shipping only")
        quantity_bid = self._bid_for(page_state, "Quantity")
        product_bid = self._bid_for(page_state, "Product search")
        sort_bid = self._bid_for(page_state, "select 'Sort'")
        search_bid = self._bid_for(page_state, "button 'Search'")
        add_cart_bid = self._optional_bid_for(page_state, "button 'Add to cart'")

        if spec.category != "all" and f"value='{spec.category}'" not in self._line_for_bid(page_state, category_bid):
            return self._response(f"Select the requested {spec.category} category.", f"select_option({category_bid!r}, {spec.category!r})")
        if spec.free_shipping and "checked=True" not in self._line_for_bid(page_state, shipping_bid):
            return self._response("Enable the free shipping filter.", f"click({shipping_bid!r})")
        if f"value='{spec.quantity}'" not in self._line_for_bid(page_state, quantity_bid):
            return self._response(f"Set quantity to {spec.quantity}.", f"fill({quantity_bid!r}, {spec.quantity!r})")
        if f"value='{spec.product}'" not in self._line_for_bid(page_state, product_bid):
            return self._response(f"Type the product query {spec.product}.", f"fill({product_bid!r}, {spec.product!r})")
        if spec.sort != "recommended" and f"value='{spec.sort}'" not in self._line_for_bid(page_state, sort_bid):
            return self._response(f"Sort results by {spec.sort}.", f"select_option({sort_bid!r}, {spec.sort!r})")
        if "Showing " not in page_state:
            return self._response("Submit the catalog search.", f"click({search_bid!r})")
        if spec.add_to_cart and add_cart_bid:
            return self._response("Add the selected product to the cart.", f"click({add_cart_bid!r})")
        return self._response("The visible result satisfies the request.", "send_msg_to_user('Done')")

    @staticmethod
    def _optional_bid_for(page_state: str, marker: str) -> str | None:
        try:
            return InstructionPolicy._bid_for(page_state, marker)
        except ValueError:
            return None

    @staticmethod
    def _bid_for(page_state: str, marker: str) -> str:
        for line in page_state.splitlines():
            if marker in line:
                match = re.match(r"\[(\d+)\]", line)
                if match:
                    return match.group(1)
        raise ValueError(f"Could not find element for marker: {marker}")

    @staticmethod
    def _line_for_bid(page_state: str, bid: str) -> str:
        prefix = f"[{bid}] "
        return next((line for line in page_state.splitlines() if line.startswith(prefix)), "")

    @staticmethod
    def _response(reason: str, action: str) -> str:
        return f"<reason>{reason}</reason><action>{action}</action>"


def append_agent_log(page: Page, step: int, reason: str, action: str) -> None:
    page.evaluate(
        "({step, reason, action}) => window.appendAgentLog(step, reason, action)",
        {"step": step, "reason": reason, "action": action},
    )


def extract_reason(response: str) -> str:
    match = re.search(r"<reason>(.*?)</reason>", response or "", re.DOTALL | re.IGNORECASE)
    return " ".join(match.group(1).split()) if match else "Choose next browser action."
