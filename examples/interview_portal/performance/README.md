# 性能与回归基线

## 两项持续失败修复

首页「持续失败修复对照」使用本次同机重新采集的修复前、后各三轮。第四期原始报告仍可通过首页「性能与回归总览」查看。对照沿用原账户、用例、Qwen 模型清单、书店快照、步数上限和独立评分器。每版正式样本包含 24 次 HR 问答与 6 个双策略作业。网页页面测量双策略作业总耗时，并展示直接策略的动作耗时和真实截图。

Qwen 明细题从 0/3 到 3/3。旧 Trace 的路由已选择 LeaveAgent，但首轮模型输出的工具调用数为零；模型连接器对余额数值请求改用 required，工具仍由注册表按登录身份执行。新 Trace 包含首次模型调用、成功的余额工具节点与收到回执后的第二次模型调用。网页 9002 的旧轨迹从 Short Stories 读出 35.88，新轨迹从 Mystery 读出 47.82。直接策略用本地题材同义词匹配可见菜单，无需操作记忆索引。题材词表的覆盖范围仍会影响新问法。

取证期间出现一次 Windows 状态文件替换冲突，未完成的诊断批次单列排除；门户已对临时占用进行有限重试。HR 重启后有一批采样包含 Qwen 加载期间的失败，排除后使用已加载模型重新采集完整三轮。HR 探针现在会在预热没有收到完整回答时中止。独立冒烟再次执行 36 条，34 条保持通过、两条已修复，另验重复提交 HTTP 409。

按下方原始性能采样命令，分别在修复前后版本运行 hr_stream.py 与 web_job.py，生成各自的 `performance/repairs/before.json` 和 `after.json`。保留网页 live-runs 目录中的 trajectory.json 与 JPG。将独立冒烟输出 smoke.json 归档为网页 repairs/regression.json，并用 host_metadata.py 采集本批 host.json。运行 `python WebWorld/examples/interview_portal/performance/build_repairs.py --run-root <live-runs目录>` 可重建面试页面的数据与图片。构建时校验主机、模型和快照指纹、每轮 Trace、作业 ID、轨迹提交值和评分。

在面试首页点击“性能与回归总览”。三个项目共用同一台机器，各项目顺序运行。页面分为银行入口负载、HR 答案流和网页双策略评分。原始 JSON 保留逐请求或逐事件证据，展示页另外给出独立冒烟复跑与本批基线的差异。

## 执行条件

三个面试分支按统一首页说明并排检出。在 Windows 启动面试首页（8766）、HR 同题对照的演示后端（18581）与 Qwen 模型服务，确认书店快照和 WebArena 评分 Python 环境就绪。冒烟脚本使用 Python 3.10+ 和 httpx；银行压测在单独的虚拟环境安装 `locust==2.46.0`。三个项目的业务端口及浏览器任务沿用各自工作台的运行路径。以下命令在三个仓库的共同父目录执行。

```powershell
python WebWorld/examples/interview_portal/performance/run_smoke.py --out runs/smoke-01
```

每次用新目录。银行跑 24 次材料标注；HR 两种模式分别跑 4 道业务题，网页对 9001、9002 各提交一次双策略作业。冒烟期间对第一个作业额外检查同类重复提交应返回 HTTP 409，单独统计这一接口契约。用例逐项与随仓库发布的基线断言比较。冒烟输出 `smoke.json` 与各项目原始记录。新增失败、失败原因变化、缺失用例或执行器中断会返回非零退出码。历史持续失败单列显示。可将此命令接入具备三项目运行环境的本机回归流程。

## 复跑完整性能采样

本次独立复跑的[逐项差异](smoke.json)与[网页评分及重复提交回执](../../arena_lab/performance/smoke.json)随门户归档。HR 仓库的 `examples/interview/performance/smoke.json` 保留本轮答案与 Trace，银行仓库的 `LLaMA-Factory/examples/interview/performance/smoke-rerun.json` 保留本轮材料回执。

选择新的批次名与目录，预先建好父目录。项目串行运行；在 HR 与网页均完成后执行银行压力测试。

```powershell
$batch = 'runs/perf-01'
New-Item -ItemType Directory -Path $batch
python lnxx-hr-agent/examples/interview/performance/hr_stream.py --rounds 3 --out "$batch/hr.json"
python WebWorld/examples/arena_lab/performance/web_job.py --rounds 3 --tasks 9001 9002 --out "$batch/web.json"
python LLaMA-Factory/.agents/skills/bank-material-eval/scripts/run_acceptance.py --portal http://127.0.0.1:8766 --out "$batch/bank-smoke.json"
python -m venv .perf-locust
.perf-locust/Scripts/python.exe -m pip install locust==2.46.0
.perf-locust/Scripts/python.exe LLaMA-Factory/LLaMA-Factory/examples/interview/performance/bank_load.py --users 1 5 10 --warmup 5 --seconds 300 --out "$batch/bank.json"
python WebWorld/examples/interview_portal/performance/run_smoke.py --out "$batch/regression"
```

### 三项指标的边界

- 银行使用 Locust 本地 Runner，闭环用户等待 0.5–1 秒。每名用户轮换单份有效、缺签章、修正补交、60 份、61 份五类输入；单份有效和修正各占轮换表中两项。61 份应返回 400 且提示上限。错误率包含业务断言与意外 HTTP 状态。每档按预热之后、300 秒内完成的请求汇总；页面还显示三个连续 100 秒窗口的请求数和 P95。资源数据每 10 秒采样，RSS 指门户进程，CPU 为整机。该负载覆盖吞吐与交互正确性；容量极限和长时耐久需单独测量。
- HR 从客户端开始 POST 计时。忽略 route、工具事件及空文本。首个非空 synthesis_delta / answer_delta，或仅返回最终 answer 时的正文，记为首个有效输出。最终非空 answer 记为完整回答，done 单独记录。登录、两次预热排除。每轮各用例用新会话，两种模式在相邻轮次交换先后顺序。Qwen 已载入内存，本批不计冷加载。业务验收覆盖模型身份、Trace、工具、薪酬引用权限及年假字段。
- 网页每个 POST 启动两条真实浏览器策略。主指标为同机 UTC 提交起点到任务清单写入 done 的时间差，包含运行、独立评分和结果归档；客户端另用单调时钟记录接受请求耗时及轮询发现完成的耗时。轮询间隔 200 ms。核查每个策略的独立分数与轨迹是否存在。每轮都新建运行目录，两道题交换顺序。时间覆盖子进程与浏览器启动，业务失败仍有评分完成时刻。
- 时延汇总使用最近秩 P50/P95。报告包含实际样本数、失败和缺测。HR 单模式 12 次、网页 6 个作业，P95 对单个慢样本敏感。

### 生成同机报告和对比

`host_metadata.py --help` 列出环境采集参数。对新批次传入**实际服务**使用的网页运行器、评分器、银行材料服务、HR 启动器、一次成功的网页运行目录、模型日志与模型/快照清单。脚本仅保存版本、硬件概况、线程数与文件哈希。该脚本依赖 psutil、httpx。主机和运行条件见本目录的 host.json。可比性检查使用硬件与环境字段；环境发生变化时需重新建立参照。

```powershell
python WebWorld/examples/interview_portal/performance/build_baseline.py --bank "$batch/bank.json" --bank-smoke "$batch/bank-smoke.json" --hr "$batch/hr.json" --web "$batch/web.json" --host "$batch/host.json" --regression "$batch/regression/smoke.json" --out "$batch/data.json"
python WebWorld/examples/interview_portal/performance/compare_latency.py WebWorld/examples/interview_portal/web-demo/benchmarks/interview/performance/data.json "$batch/data.json"
```

在保持配置及样本组成一致时，可依次提供两个候选批次。单批 P95 超过基线 20% 标记为观察，连续两批才触发调查；缺测单列。20% 为此演示设置的回归调查阈值。首次采样不对自身宣称性能提升。将独立归档目录中的 index.html、performance.js、performance.css 与候选 data.json 放在同一目录，通过本机 HTTP 即可查看候选可视化。
