# 网页操作 Agent 面试实验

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
