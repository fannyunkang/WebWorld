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
