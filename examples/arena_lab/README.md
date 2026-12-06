# 网页操作 Agent 面试实验

## 第二期四组配对实验

在面试首页的 WebWorld 卡片选择任务与布局，点击“打开逐步对照”。报告也可从网页工作台的“四组实测与分歧回放”进入。顶部显示实验设计和可切换的成功率、步数、耗时图。每道题下方可以查看四种方法的提交值，再展开两条 Agent 轨迹，检查它们第一次执行不同动作或得到不同反馈的位置。

- 8 项原书店任务复用相同输入和冻结的 `book_gold.json`。固定脚本预先知道任务对应分类；Agent 仅接收任务描述中的提示。运行前校验 8 份答案来源页面的 SHA-256。
- 两种页面由同一份快照提供，新布局变换见 `phase2_layout.html`。它将侧栏移到顶部、重排分类，将 Mystery 和 Romance 分别改成 Crime & Mystery 和 Romantic Fiction，商品顺序和业务事实保留。报告记录布局文件和参考答案文件哈希。
- 每项任务在每个布局运行 Selenium 固定脚本、Playwright 固定脚本、Playwright 直接策略及 Playwright 检索辅助各一次。浏览器会话隔离，按任务和布局轮换运行顺序。设定 8 步预算和 2 秒控件等待。返回值与独立参考答案精确比对。提前终止和失败动作都计入步数。
- 组间耗时从打开首页起算，包含导航、决策、等待和读值，扣除所有方式均有的截图、编码与写盘时间。原始结果保留含取证时间的 `wallMs`。单次执行可用于复现失败，耗时排序需多轮复验。
- 按同序号比较策略动作标签（包含目标或字段），然后比较执行状态、目标页面路径和读值。截图和动作持续时间只作为证据。轨迹一致时也独立检查最终答案。

在 WebWorld 根目录复跑。将 ChromeDriver 路径替换为与本机 Chrome 匹配的驱动，输出目录使用新名称。首次运行先按下文准备书店快照；普通回放无需安装浏览器驱动。

```powershell
python -m pip install playwright selenium pillow
python examples/arena_lab/phase2_benchmark.py --driver C:/tools/chromedriver.exe --out runs/bookstore-phase2-new
```

输出包含 `results.json` 和去重的 `frames/`。本批[原始结果](../interview_portal/web-demo/benchmarks/interview/phase2/results.json)与截图随仓库发布。浏览器端从同目录读取数据并渲染对比图与回放。

## 查看和导出标准化轨迹

在面试首页打开网页卡片的「轨迹检查器」。选择批次、任务、策略与步骤，切换操作前后快照，点击右侧调用选择框检查一次策略动作内部的多个 Playwright 调用。每条策略轨迹可以下载 JSON。

`trajectory.schema.json` 定义本项目的 Trajectory v1。每步包含任务阶段与页面地址、从实际定位日志提取的页面元素、调用方法与参数、返回值或错误和相对截图文件名。初始观察和最终验收单列。无 DOM 的工具操作保留空元素列表；日志没有记录的属性保留缺失。长返回文本截取 260 字符，集合最多展示 12 项，完整内容可回查同目录的 trace.zip。

浏览器录制结束后生成未评分的 trajectory.json；独立评分完成后补入任务结论。重建既有批次可运行 `python examples/arena_lab/trajectory.py <批次目录>`。每次截图界定一个策略步骤，两个截图间的原始调用保留 Playwright call ID。该格式覆盖本项目的录制方式。

在 WebWorld 根目录运行。浏览器阶段使用 Python Playwright、Chrome 和项目的 mm_webagent 检索器。评分阶段使用 Python 3.11+ 与 webarena-verified==1.2.3。首次采集公开书店参考或更新快照时另外需要 requests 和 beautifulsoup4。代码仓库提供参考答案与采集哈希。在 WebWorld 根目录运行 python examples/arena_lab/freeze_pages.py 生成本地快照，再执行书店现场任务。

## 启动与复跑

本机使用 WSL Ubuntu-20.04 和 Docker。官方 Magento 镜像为 am1n3e/webarena-verified-shopping_admin，固定清单摘要为 sha256:d0531dd27ed98d0c459ff9e88118bf2ed8b660b0ed99c38837db46c065a5be13。已安装的本地镜像标签为 webworld/interview-shopping-admin:verified，容器为 webworld-interview-magento，端口映射为 127.0.0.1:7780 到容器的 80。首次部署需要用官方 env-ctrl init --base-url http://localhost:7780 初始化；已初始化的实例可直接使用。重新启动已停止的容器可以在单独终端运行以下命令。

```powershell
wsl -d Ubuntu-20.04 -- docker start --attach webworld-interview-magento
```

在 WebWorld 项目目录执行以下命令，可以加 --headed 观看。每次使用新批次目录；程式会拒绝覆盖已有任务集。访问官方后台时采用基准镜像自带演示账号，仅执行只读任务。截图、Trace、HAR、答案、事件与评分结果位于输出目录。当前展示使用 web-demo/benchmarks/interview 归档，全部回放可断网播放。

```powershell
$out = Join-Path 'examples/interview_portal/web-demo/benchmarks' (Get-Date -Format 'yyyyMMdd-HHmmss')
$env:PYTHONUTF8 = '1'
$env:NO_PROXY = 'localhost,127.0.0.1'
python examples/arena_lab/bench.py --book-snapshot --out $out
python examples/arena_lab/score.py $out
```

## 如何解释结果

- **官方 WebArena-Verified** 使用原商城及原任务 157、344、374、375。读取评论总数经过结构化答案验收；三个导航任务还需要匹配 HAR 中的实际访问事件。策略只读取目标、可见菜单和通用模块手册；标准答案只进入评分阶段。
- **书店** 有 8 条自建只读任务。用户意图在任务文件中用类别提示、字段、页码表示；这批实验评估页面决策与执行。直接策略按可见菜单匹配。检索策略另外查询 WebWorld 的 OperationMemoryRetriever，从分类说明中取候选项并核对它在当前页面是否可见。公开书店第一轮出现网络错误；后续使用相同的上游 HTML 快照重跑。改进版根据同一批数据排查了候选菜单干扰，因此这些数字属于开发回归。
- **WebMCP** 对同一份在售库存执行 3 项自建任务，比较 DOM 控件与原生 document.modelContext 注册、发现和调用。WebMCP 调用结果也进入独立评分器。控制台里的步数是可观察的策略动作或提交次数；原生工具决策将发现、调用和结果提取计为一步，不能直接解释为底层操作数或时延。
- 每条任务每种策略执行一次，步数预算 8。所有上下文相互隔离。检索采用仓库内存索引、字段 BM25、轻量打分和通用手册；本批没有调用 LLM。报告分别显示全样本和成功样本的平均步数，包括提前停止情况。官方任务成功率、自建任务成功率分别统计。

实验后可用 `wsl -d Ubuntu-20.04 -- docker stop webworld-interview-magento` 停止本机商城。离线报告可以继续使用。[官方评测器](https://github.com/ServiceNow/webarena-verified) · [公开练习书店](https://books.toscrape.com/) · [WebMCP 原生接口](https://developer.chrome.com/docs/ai/webmcp/imperative-api)

## 9002 冷热最慢轮

面试首页 WebWorld 卡片的「9002 冷热最慢轮」可回放历史异常、交错复核和各次验证。选择实验后可比较配置间最大值、P95、P50 与独立评分通过率，也可固定配置、策略和先后位置对照冷轮与热轮。逐步证据和最慢轮原始 Playwright Trace 随仓库发布。

准备上述冻结书店、Chrome、Playwright 与独立评分环境后，从仓库根目录运行下列命令。使用新的清单文件名。每 5 轮重启评分器，Chrome 每轮重启，两种策略使用独立上下文。40 轮包含 A、B 各 20 轮，共 80 次策略执行。

```powershell
python examples/arena_lab/performance/order_control.py --run-root runs/cold-max --out runs/cold-max/balanced.json --rounds 40 --alternate --reuse-scorer --cold-comparison capture --candidate viewport
```

配置 A 复现上期设置。配置 B 可选 `continuous`（动作后直接截图并保留连续录屏）、`steps`（逐步真实截图和原生 DOM、动作 Trace）、`network`（从原生 Trace 导出 HAR）、`bundled`（额外合并固定站点的 CSS 与脚本）或 `viewport`（首屏菜单就绪检查与封面按视口加载）。复核历史两种合成调度时使用 `--cold-comparison frames`。每轮运行 ID 对应输出目录中的评分回执、三张截图、Trace、HAR 和阶段计时。发布页所用清单位于 `performance/cold-max/`。

最终交错验证中，上期配置与视口加载候选的策略最大值为 1371.99 / 1239.62 ms，策略 P95 为 1272.20 / 1173.65 ms，FCP P95 为 244 / 200 ms。每版 40/40 次独立评分通过，全部两步提交 47.82，三张截图与历史像素归档的 SHA-256 一致。上期策略 P95 门槛为 1123.28 ms，因此现场工作台继续默认使用上期配置。

## 9002 策略 P95 验收

从面试首页选择「9002 策略 P95 验收」。上期第 7 轮的 1173.65 ms 是 40 次执行的第 38 个顺序统计量。与其位置、策略相同的其他热轮共 7 次，真实中位轮为第 19 轮。回放可查看这对 Trace、本批两版各自的 P95 与正常热轮，以及两版最大值。

新配置将两页反复内嵌的样式移到同一份可预加载、可缓存的 CSS 中。策略计时仍覆盖独立上下文、两步实际操作及完整归档。原配置保留为 viewport，新默认 shared-css 仅用于 Windows 本机无头 Chrome 的冻结书店 9002。复跑时使用不同的输出文件名。

    python examples/arena_lab/performance/order_control.py --run-root runs/p95 --out runs/p95/shared-css.json --rounds 40 --alternate --reuse-scorer --cold-comparison capture --control viewport --candidate shared-css

本次同机前后 P95 为 1074.02 / 971.24 ms，FCP P95 为 180 / 172 ms，每版 40 次均两步答对 47.82。候选三张逐步截图全部与参考 SHA-256 一致（120/120），对照组为 119/120，原始差异图随报告保留。门槛是策略 P95 ≤ 1123.28 ms、FCP P95 ≤ 200 ms，以及完整通过评分和截图校验。

## 9002 首屏截图核验

面试首页的「9002 首屏截图核验」并排展示旧对照的异常实拍、同轮参考图和二值像素差异图。切换完整首屏或局部放大，可对照封面请求失败与截图调用区间，下载原始 Trace，查看两次独立批次的性能、截图哈希与评分回执。

每批原用例 A/B 共 40 轮。A 显式指定 viewport，B 省略浏览器配置参数，运行后核实实际采用 shared-css。两批分别判定门槛。准备原有 Chrome、Playwright、冻结书店和评分器，在仓库根目录复跑：

    python examples/arena_lab/performance/order_control.py --run-root runs/frame-audit --out runs/frame-audit/first.json --rounds 40 --alternate --reuse-scorer --cold-comparison capture --control viewport --candidate default
    python examples/arena_lab/performance/order_control.py --run-root runs/frame-audit --out runs/frame-audit/second.json --rounds 40 --alternate --reuse-scorer --cold-comparison capture --control viewport --candidate default

单资源诊断从归档的成功 Trace 读取页面和封面，补用同一份冻结脚本，分别交付和阻断一张 JPEG。两次截图在真实浏览器中完成，不参与性能统计：

    python examples/arena_lab/performance/replay_cover.py --trace examples/interview_portal/web-demo/benchmarks/interview/cold-max/traces/498508b305df47acbf5019f0b054ff14-retrieval.zip --out runs/frame-audit

发布页的汇总脚本为 examples/interview_portal/performance/build_frame_audit.py。重建完整历史报告需要原始 498508b305df47acbf5019f0b054ff14 运行目录和新批次的原始运行目录。浏览归档报告只需启动面试首页服务。

本次两批新默认的策略 P95 为 1991.24 / 1043.50 ms，FCP P95 为 180 / 184 ms。80 次均两步提交 47.82 并通过评分，240 张截图全部匹配。第一批决定 P95 的执行在一次截图写文件上花了 939.3 ms。因此分批性能门槛通过 1/2。历史缺图则由单张封面请求报 net::ERR_NO_BUFFER_SPACE 导致，单资源回放复现了两张完整 JPEG 的哈希。

## 9002 截图写入对照

面试首页的「9002 截图写入对照」可以回放历史第 3 轮与同条件第 13 轮，也可以分别选择两批的 P95、最大值和暂存最慢的执行。策略总计时包含真实截图和同步原子发布。在本轮中，只有新捕获 JPEG 的字节与已发布的不可变帧完全一致时才创建硬链接。文件系统不支持硬链接时会退回完整写入。不同运行之间不共享索引。

准备冻结书店、Playwright 和独立评分器，在仓库根目录执行两次交错实验，使用新的清单文件名。每个批次中每种配置各跑 20 轮。

    python examples/arena_lab/performance/order_control.py --run-root runs/write --out runs/write/first.json --rounds 40 --alternate --reuse-scorer --cold-comparison capture --control shared-css --candidate linked-frames
    python examples/arena_lab/performance/order_control.py --run-root runs/write --out runs/write/second.json --rounds 40 --alternate --reuse-scorer --cold-comparison capture --control shared-css --candidate linked-frames

writeMs 包括写临时文件或建立硬链接的全过程；openMs、payloadMs、closeMs、linkMs 是新增的主机调用计时，replaceMs 单独记录。它们均为墙钟耗时，不测量设备持久化延迟。原始历史报告没有打开、写入、关闭的独立探针。批次清单见 performance/frame-write，逐轮数据和可下载 Trace 见展示页。

两批优化后策略 P95 分别为 1013.20 / 1058.92 ms，两批 FCP P95 均为 176 ms。同期优化前策略 P95 为 1046.19 / 1031.18 ms。候选 80 次均两步答对 47.82，240/240 张截图完全一致。每批 80 次以硬链接发布，40 次写入新文件。完成双批验收后，冻结书店 9002 的默认配置切换为 linked-frames。
