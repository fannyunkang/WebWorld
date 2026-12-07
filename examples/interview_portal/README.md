# 面试展示入口

在同一父目录中取得三个项目的演示分支，然后启动本机展示服务。运行环境为 Python 3.11 或 3.12。

```powershell
git clone -b interview/agent-workbenches-20261130 https://github.com/fannyunkang/WebWorld.git
git clone -b interview/agent-workbenches-20261130 https://github.com/fannyunkang/lnxx-hr-agent.git
git clone -b interview/agent-workbenches-20261130 https://github.com/fannyunkang/LLaMA-Factory.git
python WebWorld/examples/interview_portal/interview_portal.py
```

浏览器打开 [面试首页](http://127.0.0.1:8766/)。首页可以进入 HR 同题对照、网页轨迹检查器和银行材料核对台。历史回放使用仓库内的样例。项目放在不同位置时，可通过 `HR_AGENT_REPO` 和 `BANK_AGENT_REPO` 指向对应仓库的根目录。

在 Windows 上准备好 HR 仓库的 Java、Python 和前端依赖后，双击本目录的 `打开面试展示.cmd` 可以一起启动首页、员工工作台和评测控制台。

## 三项目冒烟总览

从面试首页点击「一键运行三项冒烟」，或用「面试测试总览」查看最近一次。一次运行依次调用 HR 原配对执行器（薪酬、年假、多轮追问，各跑规则和 Qwen）、网页原执行器及独立评分器（9001、9002、9005，每题两种策略），最后用银行 Skill 通过 HTTP 执行 10 条标注序列。运行中的重复请求返回同一批次。运行和复盘均在本机首页进行。

百分比的分母是已产生判定的条目，页面同时显示计划数与未判定数。HR 主指标使用原业务断言并检查每轮 Trace 是否留存，严格断言单列。网页看独立评分，银行看材料判定、退回原因、双产品状态和条款证据。执行器异常单独列出。

[打开修复前 42 项实测](http://127.0.0.1:8766/live/smoke.html?run=9953bd983f2d43cead82d6f6eec8f084)。结果为 HR 12/12（严格 8/12）、网页 5/6、银行 24/24。展开任一行可追到同批次的原始回答与 Trace、浏览器实拍或补件回执。归档保存在本目录的 `smoke-runs/<批次>/`。

用 Playwright 从首页执行并核验所有证据入口，可在本目录运行 `python verify_smoke_ui.py`。只验已归档批次时加 `--run <批次编号>`。默认使用 Edge，可通过 `--channel chrome` 切换浏览器。

### 9005 修复对照

打开[修复前后对照](http://127.0.0.1:8766/live/smoke.html?run=cd9d9109a55c4b5dad1776ff3ab09144#verse)。修复前两边的首屏相同，菜单中有 Poetry。直接策略无法将 verse 映射到菜单，记录一个结束步骤，评分 0。检索辅助命中 Poetry，两步完成，评分 1。修复扩充直接策略的体裁词匹配，保持当前菜单唯一匹配约束。复跑两侧均为两步、评分 1，提交 A Light in the Attic。轨迹中直接策略没有检索，检索辅助实际查询了一次。网页通过率从 5/6 到 6/6，三项目业务通过率从 41/42 到 42/42。

总览使用逐步回放的同一套对齐逻辑。两侧依次对齐首屏观察、业务动作和独立评分。出现分歧时展示该步实拍，动作一致时展示第一步实拍。后续已完成批次也可以与同一修复前批次比较。

## 网页策略测试工作台

在首页的 WebWorld 卡片选择任务，点击「进入网页测试工作台」。工作台提供 8 道书店题和 4 道 Magento 题。开始运行前可以查看输入、预期和来源。书店参考值来自冻结页面，商城参考值从 WebArena-Verified 1.2.3 的独立评测定义提取，包括响应值和任务要求的导航路径。Magento 现场执行需要启动本机 7780 端口的已初始化商城。

点击「现场运行两种策略」会创建一个新批次。在独立浏览器上下文中执行后，按初始观察、业务动作序号、独立评分同步回放。两侧可切换操作前后实拍，展开页面元素、定位器、参数和执行反馈。「定位首次分歧」比较动作标签、主要动作及参数、目标页面、状态、结果和评分；耗时、截图编码、内部调用 ID 和检索实现细节不参与分歧判定。某侧提前结束时保留空位。直接打开含 `task` 和 `run` 的链接可以复现同一批次。

本次实拍样例已归档。任务 [9005 的第一个分歧](http://127.0.0.1:8766/live/web-test.html?task=9005&run=workbench-check) 中，直接策略未能匹配 verse，检索辅助在第二步读到 *A Light in the Attic*。[9002 的一致轨迹](http://127.0.0.1:8766/live/web-test.html?task=9002&run=workbench-check) 中，两侧均用两步读出 47.82。归档仅保留展示所需的标准化轨迹、引用截图和来源批次。

## HR 同题对照

在首页 HR 卡片选择薪酬、年假数值或多轮追问。点击“现场运行”会创建新批次，自动进入逐题结果页；“查看该模块实测”打开归档结果。现场运行使用同级 HR 仓库中的 Skill、角色和本机 Qwen 服务。回放直接读取已提交的批次。

## 网页策略评测与回放

从首页的 WebWorld 卡片选任务和布局，点击“打开逐步对照”。报告顶部可以切换成功率、平均步数与平均耗时，任务区可跳到两条轨迹的首次分歧。查看 [64 次执行的原始结果](web-demo/benchmarks/interview/phase2/results.json) 或 [实验条件与复跑命令](../arena_lab/README.md)。

## 网页现场运行

在安装了 Chrome 的机器上，进入 WebWorld 根目录，安装浏览器与评分依赖并生成书店快照。若评分器使用独立的 Python 环境，将 `WEBARENA_PYTHON` 指向该环境的解释器。

```powershell
python -m pip install playwright requests beautifulsoup4 webarena-verified==1.2.3
python examples/arena_lab/freeze_pages.py
```

在网页工作台选择书店任务并启动两种策略。点击步骤圆圈查看该步的页面元素、调用参数、执行反馈与截图。公开归档保留标准化轨迹与截图，原始浏览器 Trace 和 HAR 可在自己的现场运行目录中查看。商城环境、WebMCP 和评分口径见[实验说明](../arena_lab/README.md)。

## 银行材料验收

在银行卡片选择企业后进入现场补件，或点击“材料验收实测与错误率”查看独立标注的逐次结果。虚构企业档案、验收 Skill 与报告随同级 LLaMA-Factory 面试分支提供。

## 第四期性能与回归

从首页点击“性能与回归总览”，查看三个项目的业务通过率、Locust 分档时延、HR SSE 逐次事件，以及网页作业提交至评分的时间。[复跑与基线比较](performance/README.md)

首页的「持续失败修复对照」展示 Qwen 年假明细和网页 9002 的修复前后对照。任选一轮，展开服务端 Trace 节点或切换截图、页面元素、动作参数和评分回执。[打开归档目录](web-demo/benchmarks/interview/repairs) · [同机复跑记录](performance/README.md#两项持续失败修复)

首页的「Qwen 年假耗时对照」并排列出首个有效输出、完整回答、通过率与每轮工具回执。在左侧可切换上次 8.33 秒基线和本次同机优化前复测，右侧展示优化后的真实 Qwen 回答。三个仓库按上面的目录结构检出后，运行 `python examples/interview_portal/performance/build_leave_latency.py` 可从 HR 原始记录重新生成对照数据。[对照页面](web-demo/benchmarks/interview/leave-latency/index.html)

### 网页 9002 提交至评分耗时

首页「9002 网页耗时对照」可选本次同机复测或历史 7.28 秒基线，切换轮次、策略和步骤，查看书架导航、真实截图及独立评分回执。9002 在历史、同期优化前、优化后三批的端到端 P50 分别为 7276.36、6751.24、4802.49 ms。各批每种策略均为 3/3，通过路径为打开 Mystery 分类、读取首本书价格 47.82，共两步。[并排展示数据](web-demo/benchmarks/interview/book-latency/data.json)

| 同机三轮阶段 P50（ms） | 浏览器启动 | 直接策略 | 检索辅助 | 独立评分器加载 | 评分与结果归档 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 优化前 | 776.06 | 955.50 | 1792.54 | 1732.62 | 55.82 |
| 优化后 | 817.18 | 972.99 | 1995.11 | 2303.06 | 62.22 |

门户在当前书店作业开始后即创建独立评分进程。评分依赖的加载与浏览器执行重叠，浏览器成功退出后才通过标准输入发出评分信号。快照 HTTP 服务的关闭检查间隔也从 500 ms 调整为 50 ms。每轮仍重新启动 Chrome，两种策略使用独立上下文，真实生成 HAR、Playwright Trace 和官方评分结果。各阶段计时有重叠，页面按实际时间戳绘制。历史批次没有新增的阶段探针。

在运行中的面试门户上，从 WebWorld 根目录执行 `python examples/arena_lab/performance/web_job.py --tasks 9001 9002 --rounds 3 --out runs/new-book-batch.json`。每批共六个作业；目标任务的三次正式结果之外，另有独立冒烟验证：9002 再次通过双策略评分，重复提交返回 409。负向检查中，缺少浏览器完成信号时评分器中止，在临时副本中把提交值改为 35.88 时评分为 0。[本次优化前后批次及环境](../arena_lab/performance/book-latency)

在保留三批原始 live-runs 的机器上，执行 `python examples/interview_portal/performance/build_book_latency.py --run-root <live-runs目录>` 重建展示数据。仓库附带标准化轨迹、截图、独立评分回执和原始 Trace/HAR 的 SHA-256，可直接回放；“本机原始 Trace”入口读取采样机器上的原始文件。

### 9002 检索辅助策略

首页「检索辅助性能剖析」并排展示三轮策略总耗时、检索、页面操作、归档、步数及独立评分。可切换直接策略作参照，展开实际 Top-3 命中和分段 Trace，逐步查看当次浏览器画面。[页面数据](web-demo/benchmarks/interview/retrieval-latency/data.json) · [原始实测、换序对照和函数剖析](../arena_lab/performance/retrieval-latency)

| 三轮 P50（ms） | 检索辅助优化前 | 检索辅助优化后 | 直接策略优化前 | 直接策略优化后 |
| --- | ---: | ---: | ---: | ---: |
| 策略总耗时 | 2348.65 | 1286.36 | 1039.60 | 969.56 |
| 索引查询 | 52.26 | 4.22 | 0 | 0 |
| 页面操作 | 797.88 | 556.90 | 526.82 | 471.23 |
| 截图及轨迹归档 | 1118.28 | 492.38 | 329.17 | 338.70 |
| 其中首张截图 | 750.63 | 170.60 | 59.66 | 64.58 |

各列为独立中位数，策略总耗时还包括上下文创建、事件及其他工作。索引构建在两个策略之前单独计时。9002 默认先执行检索辅助；旧实现中交换顺序后，直接策略 P50 为 5584.68 ms，检索辅助为 1137.08 ms。首轮截图存在较大波动，换序诊断单列。优化后检索排序、分数和可见菜单校验均保留；三轮两种策略均为两步、47.82、独立评分 1。两批端到端 P50 分别为 5547.63 和 4049.47 ms。

分词器每个进程选择一次 jieba 或现有回退。Windows 无界面书店快照使用软件渲染，快照服务复用 HTTP 连接并直接识别常见 MIME 类型；真实 JPEG 以原质量和分辨率写入并原子替换。逐项分段位于每条现场轨迹的 strategy-spans.json。归档中的原生 Trace/HAR 哈希用于复核。

从 WebWorld 根目录运行 `python examples/arena_lab/performance/web_job.py --tasks 9001 9002 --rounds 3 --out runs/new-retrieval.json`。可通过 `python examples/arena_lab/performance/order_control.py --run-root <live-runs目录> --out runs/new-order.json --scorer-python <评分解释器>` 复测当前版本的相反顺序。随仓库发布的 order-control.json 是改动前测得的诊断批次。运行 `python examples/interview_portal/performance/build_retrieval_latency.py --run-root <live-runs目录>` 可由三个已归档批次和原始轨迹重建页面。

### 9002 交替顺序评测

从面试首页 WebWorld 项目卡片打开「9002 交替顺序评测」。可按策略、先跑或后跑、轮次和步骤筛选，查看两版真实截图、动作参数、评分回执和分段耗时。[展示页面](web-demo/benchmarks/interview/order-gap/index.html) · [两批原始计时和环境](../arena_lab/performance/order-gap)

每个版本各 20 轮。奇数轮直接先跑，偶数轮检索辅助先跑；每轮启动新浏览器，两种策略使用独立上下文。每种策略各有 10 次先跑和 10 次后跑。80 次真实执行均用两步提交 47.82，通过 WebArena-Verified 独立评分。

| 策略总耗时 | 优化前 P50 | 优化后 P50 | 优化前 P95 | 优化后 P95 |
| --- | ---: | ---: | ---: | ---: |
| 直接操作 | 1190.64 ms | 1143.30 ms | 1530.18 ms | 1328.16 ms |
| 检索辅助 | 1152.99 ms | 1110.46 ms | 1406.08 ms | 1303.68 ms |

先前固定顺序的三轮 P50 差约 317 ms。交替后，优化前同一轮「检索 − 直接」的平均值在检索先跑组为 +294.31 ms，在直接先跑组为 −324.91 ms。两组均值再平均为 −15.30 ms，两组之差的一半给出的先跑开销估计为 309.61 ms。其中首屏截图 116.79 ms、页面操作 85.74 ms、检索 0.14 ms，其余归档及其他工作合计 106.94 ms。检索辅助每次查询累计平均 4.35 ms。

快照包含同步加载的公网 jQuery。保留原始 HTML 和金标哈希，从快照服务返回 HTML 时把该引用指向本机相同版本、经 SHA-256 校验的发布文件。两批各 40 份 HAR 内的首次脚本请求 P50 从 165.66 降到 26.25 ms。优化后的先跑开销仍有 277.04 ms，首屏截图贡献 124.44 ms。两批按版本先后执行，这些观测值受主机及网络状态影响。

复跑时使用两个包含相同源页面的独立 arena_lab 副本。对照副本使用原始快照（无 vendor/jquery-1.9.1.min.js），优化副本先执行其 freeze_pages.py，生成并校验本机资源。保留相同 Chrome、评分器与快照清单。确保 Python 可运行 Playwright，评分解释器已安装 webarena-verified。分别用两个副本替换下列命令中的 LAB，以不同、尚不存在的输出文件名运行两次。

```text
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER_PYTHON --alternate --rounds 20 --out BATCH.json
```

已发布的两批 ID 和计时在 examples/arena_lab/performance/order-gap。使用保留原始目录的 RUNS 执行下列命令可重建报告。仓库包含 80 条标准化轨迹、独立评分、分段时间与真实截图。原始 Playwright ZIP 和 HAR 保留在采样机器上，其哈希位于每次执行的证据 JSON 中。

```text
python examples/interview_portal/performance/build_order_gap.py --run-root RUNS
```

### 9002 首屏截图

面试首页 WebWorld 卡片中的「9002 首屏截图对照」提供合计与单策略分位数、先跑开销和评分，并排显示对应轮次的真实首图。放大书封下的评分星形与库存对勾，可看出字体成功加载后的画面变化。[展示页](web-demo/benchmarks/interview/first-frame/index.html) · [原始批次与两次主机记录](../arena_lab/performance/first-frame)

同机优化前后各 20 轮，两个策略分别先跑 10 次。80 次均用两步提交 47.82，通过 WebArena-Verified 验收。

| 合并两种策略，每版 40 次 | 优化前（毫秒） | 优化后（毫秒） |
| --- | ---: | ---: |
| 首屏截图 P50 / P95 | 118.41 / 241.36 | 71.99 / 92.82 |
| 首屏截图先跑开销 | 162.20 | 23.83 |
| 策略总耗时 P50 / P95 | 1104.03 / 1403.71 | 1094.53 / 1268.40 |
| 策略先跑开销 | 367.29 | 223.37 |
| 首次内容绘制 P50 / P95 | 176 / 260 | 202 / 260 |

原生截图 Trace 中的字体等待先跑开销为 125.21 ms，修复后为 0.35 ms。CSS 请求的字体文件名含字面量 %3F，快照保留了该拼写，HTTP 文件服务却将此字符解码。修复仅将已冻结的字体文件映射到对应 URL，并提供正确的字体 MIME 类型。两个批次的 40 次首次字体请求分别全部返回 404 和 200。Playwright 保留默认字体就绪检查、1280 × 850 视口、JPEG 质量 62 与原子写入。FCP 来自浏览器 Paint Timing，与截图可能重叠。调用中的字体等待来自 trace.zip，落盘计时止于文件替换返回。先跑开销是先跑和后跑的平均耗时之差。

在已生成书店快照的原环境，使用下列两条命令复测。将 LAB、RUNS 和 SCORER_PYTHON 换成具体路径。评分器和快照准备方式与上期相同。

```text
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER_PYTHON --alternate --rounds 20 --original-font-paths --out control.json
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER_PYTHON --alternate --rounds 20 --out optimized.json
```

用原始归档重建发布数据可执行 `python examples/interview_portal/performance/build_first_frame.py --run-root RUNS`。重建新批次时，以 `--source` 传入包含 control.json、optimized.json 和对应 control-host.json、optimized-host.json 的目录（主机记录由 host_metadata.py 生成）。仓库内可查逐次计时、标准化轨迹、截图、原生字体等待日志、字体请求及评分回执。本机原始 Trace 链接指向采样机器上对应的 ZIP。

### 9002 先跑开销分解

[面试对照页](web-demo/benchmarks/interview/stage-latency/index.html)可切换直接操作、检索辅助或合并统计，查看各阶段 P50、P95、先跑开销和独立评分；按轮次回放原图、元素、动作参数与执行反馈。[原始批次及环境记录](../arena_lab/performance/stage-latency)

上期 223.4 ms 先跑开销中，原生 newPage 占 66.5 ms，导航至菜单就绪 51.6 ms，首屏截图 23.8 ms，页面操作与检索 34.2 ms，后续归档 33.1 ms，其余 14.1 ms。此次增加了上下文、Trace 初始化、标签页和浏览器 Navigation Timing 探针。正式同机对照每版 20 轮，直接与检索各先跑 10 次。

| 合计，每版 40 次 | 优化前 P50 / P95 / 先跑开销（ms） | 优化后 P50 / P95 / 先跑开销（ms） |
| --- | ---: | ---: |
| 策略总耗时 | 1015.6 / 1247.0 / 198.3 | 978.5 / 1260.3 / 147.1 |
| 上下文、Trace 和建页 | 189.9 / 235.1 / 65.7 | 180.0 / 222.1 / 48.6 |
| 首屏导航至菜单就绪 | 268.0 / 320.3 / 35.9 | 249.2 / 304.3 / 20.5 |
| 首屏截图 | 75.5 / 94.5 / 28.6 | 71.7 / 91.1 / 41.6 |
| 检索与页面操作 | 183.0 / 222.6 / 31.1 | 176.7 / 218.7 / 12.4 |
| 后续截图与轨迹归档 | 275.2 / 332.3 / 32.2 | 277.4 / 323.1 / 21.4 |
| 其他 | 24.7 / 31.3 / 4.8 | 23.3 / 28.5 / 2.6 |

单独试过延后原生 Trace 到建页之后，20 轮初始化先跑开销为 67.4 ms。本次采用评分进程复用。门户按需启动独立进程加载 WebArena-Verified，首轮冷启动纳入统计。后续 19 轮复用依赖，每轮重新读取当前提交与 HAR，重新创建配置、reader 和 evaluator，重新评分和归档。浏览器仍然每轮重启，策略使用独立上下文。评分器导入与先跑策略的重叠均值从 1023 ms 降至 47 ms，80 次均以两步、47.82 通过。策略 P95 有 13.3 ms 回升；尾部样本与整体中位数走向不同。

上期 FCP P50 为 176 → 202 ms，主文档完成时间基本相同，主样式表返回到 FCP 的中位间隔为 149.5 → 172.2 ms。额外 16 轮使用「原字体 / 修复 / 修复 / 原字体」四轮区组，两个版本和两种先跑顺序等量。各版本 16 次 FCP 的 P50 为 176 → 186 ms，四个区组的中位差分别为 −18、+22、+14、+2 ms。该对照支持字体加载路径影响部分样本，无法将历史的全部 26 ms 归因于字体。当前正式批次一直使用修复后的字体。

从仓库根目录运行下列命令。LAB 为准备好冻结书店资源的实验目录，RUNS 为归档目录，SCORER 为 WebArena-Verified 的解释器。每条命令的输出文件须使用新路径。

```text
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER --alternate --rounds 20 --out control.json
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER --alternate --rounds 20 --reuse-scorer --out optimized.json
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER --alternate --rounds 16 --font-crossover --out font-crossover.json
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER --alternate --rounds 20 --trace-at-navigation --out navigation-trace.json
python examples/interview_portal/performance/build_stage_latency.py --run-root RUNS
```

重建发布批次需保留上期 first-frame 和本期四批次的原始运行目录；新批次可用 --source 指定包含四个清单与两份 host_metadata.py 输出的目录。仓库附带完整展示数据、真实截图与逐次评分，本机保留原始 Trace ZIP 和 HAR。

### 9002 尾延迟与真实慢轮回放

面试首页 WebWorld 卡片的「9002 尾延迟回放」可按总耗时或 FCP 排序，切换慢轮与正常轮、优化前后同一排名，逐步核对真实图片、动作参数和独立评分。[展示页](web-demo/benchmarks/interview/tail-latency/index.html) · [三批实测与同机环境](../arena_lab/performance/tail-latency)

上期改为复用评分器后，两个指标最慢的三次均为第 16 轮检索先跑、第 1 轮直接先跑、第 11 轮直接先跑。第 16 轮截图日志显示，字体就绪后至截图返回为 461.1 ms，同策略同位置的正常第 2 轮为 52.2 ms；导航反而快了约 26 ms。决定两个 P95 的第 11 轮，导航至菜单就绪为 354.5 ms，对照第 17 轮为 260.8 ms；后续归档为 348.0 对 297.8 ms。首帧交付延后与多阶段同时变慢都可能形成尾部。原生录屏与截图日志没有记录足以识别具体合成线程阻塞原因的调度数据。

只针对 Windows 无界面本机 9002 书店单任务，在现有 Chrome 软件渲染配置上启用 `--run-all-compositor-stages-before-draw`。此开关使合成器等待各阶段完成再结束一帧。冻结页面、动作、JPEG 质量、完整 Trace、评分器及两种策略的独立上下文沿用原配置。[Chromium 开关定义](https://chromium.googlesource.com/chromium/src/+/HEAD/components/viz/common/switches.cc)

| 每版 40 次执行 | 优化前 P50 / P95 / 先跑开销（ms） | 优化后 P50 / P95 / 先跑开销（ms） |
| --- | ---: | ---: |
| 策略总耗时 | 1013.9 / 1236.8 / 113.8 | 994.2 / 1123.3 / 129.0 |
| FCP | 188 / 240 / 47.8 | 194 / 216 / 46.4 |

正式批次各 20 轮，分别包含首次评分器冷启动，直接和检索辅助各先跑 10 次，80 次均以两步提交 47.82 并通过。总耗时最大值 1340.32 → 1453.71 ms。另做 16 轮「默认 / 修改 / 修改 / 默认」交错复核，每组 16 次执行，全部通过。该诊断中总耗时 P95 为 1324.33 → 1099.25 ms，FCP 为 600 → 220 ms；每组的 P95 此时等于最大值，且唯一冷启动在默认模式。

展示页按 nearest rank 选出达到 P95 的全部执行（含并列）。正常轮在同策略和执行位置中选最接近该组中位数的实测样本，优先同冷、热状态；缺少同状态样本时页面说明差异。分段条使用相同刻度，导航时钟的 FCP 和原生录屏首帧分别标示。代码仓库附带截图、轨迹、官方评分、原始 ZIP/HAR 哈希；原始 ZIP 可在采样机器的回放页打开。

使用同一个准备好快照的 LAB、真实 Chrome 和 SCORER 评分解释器，运行目录 RUNS 指向原始轨迹存放位置。每条命令使用尚不存在的输出文件。

```text
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER --alternate --rounds 20 --reuse-scorer --default-frame-pipeline --out control.json
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER --alternate --rounds 20 --reuse-scorer --out optimized.json
python examples/arena_lab/performance/order_control.py --lab LAB --run-root RUNS --scorer-python SCORER --alternate --rounds 16 --reuse-scorer --frame-crossover --out crossover.json
python examples/interview_portal/performance/build_tail_latency.py --run-root RUNS
```

重建发布页面需要本次三批和上一期 stage-latency 的原始运行目录。可用 --source 指向新的三批清单及 control-host.json、optimized-host.json；环境文件使用 host_metadata.py 采集。
