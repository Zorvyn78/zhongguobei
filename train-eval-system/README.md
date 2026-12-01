# 智能实训评价系统（TrainEval）

> 第十五届中国软件杯 B 组赛题 B1 —— **基于大模型技术的软件实训教学结果检查评价与报表系统**
> 出题企业：龙芯中科技术股份有限公司

一套 B/S 架构的实训成果智能评价平台：学生上传 Word/PDF/代码/截图成果 → 系统自动解析 → 大模型（或本地规则引擎）核查要求覆盖度、步骤完整性与逻辑漏洞 → 按自定义指标与权重打分 → 教师可补充主观评分 → 一键导出 Excel / PDF 报表。

---

## 一、功能与赛题要求对照

| 赛题要求 | 本系统实现 |
| --- | --- |
| ① 支持本地/云端大模型，具备 Web 可视化界面 | 兼容 OpenAI 协议，可接 DeepSeek、通义千问、豆包、智谱、vLLM、Ollama、龙芯本地模型；原生 Web 界面，零构建 |
| ② 多格式成果上传与自动解析 | Word（标题/段落/表格）、PDF（逐页文本）、代码（静态特征）、文本；界面截图除分辨率外，**开启视觉识别后可由多模态大模型描述界面功能点**（qwen-vl / glm-4v / gpt-4o 等）|
| ③ 智能核查 | 实训要求逐条覆盖度核查、步骤完整性判定、逻辑漏洞规则+语义识别（TODO、SQL 拼接、硬编码口令、静默异常、缺测试/结论）；支持**按任务/状态筛选、姓名学号搜索与一键批量评价** |
| ④ 多维度评价管理 | 指标与权重可视化自定义，AI 加权评分，**教师主观评分入口**（总分 + 单指标 + 评语），最终成绩按权重融合 |
| ⑤ 报表生成与导出 | 单份评价报告 PDF（含柱状图）、科目统计报表 PDF（含成绩分布图）、评价汇总 Excel（3 个工作表 + 原生图表）|
| 非功能：界面美观、操作便捷、稳定 | 单页应用、抽屉式详情、图表可视化、无外部 CDN 依赖，可完全离线运行 |

**离线兜底**：未配置 API Key 或大模型调用异常时，自动降级为可解释的本地规则引擎（基于文档/代码静态特征打分），保证在完全无外网的麒麟服务器上也能演示完整流程。

---

## 二、技术栈

- 后端：Python 3.9+ / FastAPI / Uvicorn
- 存储：SQLite（单文件，零安装）+ 本地文件目录
- 前端：原生 HTML/CSS/JS（无框架、无构建、无 CDN）
- 解析：python-docx、pypdf
- 报表：openpyxl（Excel + 原生图表）、reportlab（PDF + 矢量柱状图）

> 全部依赖均有 LoongArch（麒麟软件源 / PyPI）可用版本，代码零平台相关 API，**Windows 与 LoongArch 使用同一套源码**。

---

## 三、Windows 快速启动

```bat
:: 方式一：双击 run.bat（首次自动建虚拟环境、装依赖，之后直接启动）
run.bat

:: 方式二：手动
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
.venv\Scripts\python run.py 8000
```

浏览器访问 <http://127.0.0.1:8000> ，默认已内置 1 个实训任务、1 套评价指标体系与 3 份演示成果。

**遇到任何启动问题，先跑环境自检：**

```bat
.venv\Scripts\python doctor.py
```

它会逐项检查 Python 版本、依赖、目录写权限、**中文字体（PDF 是否变方块）**、端口占用、大模型配置，并给出可照做的修复建议。

`run.bat` 已处理的 Windows 常见故障：

| 故障 | 处理 |
| --- | --- |
| 没装 Python / 没加 PATH | 自动尝试 `python` → `py -3` 启动器兜底，都没有则提示安装方法 |
| pip 镜像不通 | 清华 → 阿里云 → 官方源三级回退 |
| 端口被占用 | `run.py` 自动向后找空闲端口，控制台打印真实地址 |
| 报错窗口一闪而过 | 所有失败路径都有 `pause` 等待按键 |
| 中文乱码 | 内置 `chcp 65001` |
| 上传文件名含非法字符 | 服务端自动清洗（`\ / : * ? " < > \|`、`CON/PRN`、超长名） |

> 远程桌面/服务器场景可禁止自动弹浏览器：`set NO_BROWSER=1` 或 `python run.py 8000 --no-browser`。

**已配置好环境的情况下**，直接执行：

```bat
.venv\Scripts\python run.py 8000
```

## 四、麒麟 + LoongArch 部署（赛题硬性要求）

```bash
chmod +x run.sh
./run.sh            # 自动建 venv 并用国内镜像装依赖，监听 8000
```

详见 [`docs/部署文档.md`](docs/部署文档.md)。

---

## 五、使用流程

1. **实训任务**：新建任务，逐行填写"实训要求"（系统据此逐条核查覆盖度），绑定一套评价指标体系。
2. **成果上传**：选择任务 → 填姓名学号 → 拖拽多个文件 → 上传后自动解析。
3. **智能核查与评价**：点击"智能评价"逐个评价，或点"一键评价待评"批量处理整个班；数秒内产出指标得分、核查清单与综合评语；在详情抽屉"教师评分"中补充主观分。
4. **报表中心**：导出 Excel 汇总表 / 单份 PDF 报告 / 科目统计 PDF。
5. **系统设置**：配置大模型服务（Base URL + API Key + 模型名），可一键测试连通性。

### 大模型配置示例

在「系统设置」页可直接选择**服务商预设**，地址与模型自动填充：

| 服务 | Base URL | 模型名 | 视觉模型 |
| --- | --- | --- | --- |
| DeepSeek | `https://api.deepseek.com/v1` | `deepseek-chat` | — |
| 通义千问（百炼） | `https://dashscope.aliyuncs.com/compatible-mode/v1` | `qwen-plus` | `qwen-vl-max` |
| 智谱 GLM | `https://open.bigmodel.cn/api/paas/v4` | `glm-4-flash` | `glm-4v-flash` |
| 豆包（火山方舟） | `https://ark.cn-beijing.volces.com/api/v3` | `doubao-pro-32k` | `doubao-vision-lite` |
| Kimi | `https://api.moonshot.cn/v1` | `moonshot-v1-8k` | — |
| Ollama（本机） | `http://127.0.0.1:11434/v1` | `qwen2.5:7b` | `llava:7b` |
| vLLM（龙芯内网） | `http://<ip>:8000/v1` | 自定 | — |

**环境变量方式（推荐服务器部署，密钥不落盘）**

```bat
set TRAINEVAL_API_KEY=sk-你的密钥
set TRAINEVAL_ENABLED=1
set TRAINEVAL_BASE_URL=https://api.deepseek.com/v1
set TRAINEVAL_MODEL=deepseek-chat
```

全部可用环境变量：`TRAINEVAL_API_KEY` / `TRAINEVAL_BASE_URL` / `TRAINEVAL_MODEL` / `TRAINEVAL_ENABLED` / `TRAINEVAL_VISION_MODEL` / `TRAINEVAL_VISION_ENABLED` / `TRAINEVAL_TEACHER_WEIGHT` / `TRAINEVAL_TIMEOUT`。优先级：环境变量 > `data/config.json` > 内置默认值。

> 配置模板见 [`.env.example`](.env.example)，复制后填入自己的密钥即可。

> ⚠ **密钥安全**：`data/config.json` 已在 `.gitignore` 中排除，不会随仓库提交；但仍建议服务器部署用环境变量，让密钥彻底不落盘。

### 实测结果（DeepSeek / deepseek-chat）

在 3 份演示成果上实测，评价引擎切换为 `llm`，单份耗时约 5 秒：

| 成果 | 规则引擎 | 大模型 | 大模型给出的关键依据（节选） |
| --- | --- | --- | --- |
| 李思远 | 83.6 | 62.4 | 「结构清晰、命名规范，但仅 28 行片段，注释率 21%，异常仅 print，缺连接关闭与参数校验」 |
| 王雨桐 | 63.0 | 36.5 | 「归还功能未实现、模块不足 3 个；代码存在 SQL 拼接注入风险、无异常处理与连接关闭，注释率仅 6.2%」 |
| 陈子豪 | 46.9 | 35.0 | 「成果仅 79 字，仅实现录入与查询 2 个功能，未达 3 模块要求；四阶段过程无法复现」 |

差异点：规则引擎只能报「覆盖 2/6 项」这类计数结论，大模型能逐条引用**具体证据**（行数、注释率、缺失的具体功能、具体的代码缺陷），这正是赛题要求的「评价必须引用成果中的具体证据，不得空泛」。

> 错误提示已中文化：401 提示 Key 无效、404 提示 Base URL 漏 `/v1`、连接被拒绝提示本地 Ollama 未启动、证书错误提示代理或系统时间。不再需要猜 HTTP 状态码含义。

---

## 六、目录结构

```
train-eval-system/
├── app/
│   ├── main.py          # FastAPI 路由（成果/任务/指标/评价/报表/设置）+ 上传文件名清洗
│   ├── db.py            # SQLite 建表、初始化种子数据、配置读写（含环境变量覆盖）
│   ├── parsers.py       # Word/PDF/代码/截图 解析与静态特征提取
│   ├── evaluator.py     # 覆盖度核查、步骤核查、漏洞规则、评分引擎（LLM + 规则）
│   ├── llm.py           # OpenAI 协议客户端 + 7 家服务商预设 + 错误中文化
│   ├── reports.py       # Excel / PDF 报表生成（含图表与三级中文字体兜底）
│   └── static/          # index.html / style.css / app.js
├── data/                # 运行期生成：train_eval.db、uploads/、config.json
├── samples/             # 演示成果（Word / Python / txt / 截图）
├── docs/                # 部署文档、模块说明、参赛文档提纲、界面截图
├── doctor.py            # 环境自检（Python/依赖/权限/字体/端口/大模型）
├── run.py               # 启动入口（端口自动避让、可选免开浏览器）
├── run.bat / run.sh     # Windows / 麒麟 一键启动
└── requirements.txt     # (+ requirements-loongarch.txt 龙芯专用)
```

> 想快速搞懂每个文件在干什么、各函数职责是什么，看 [`docs/模块说明.md`](docs/模块说明.md)（含完整数据流图与 28 个接口表）。

## 七、主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/dashboard` | 总览统计（成绩分布、指标均分、核查概况）|
| GET/POST/PUT/DELETE | `/api/tasks` | 实训任务 CRUD（含要求条目）|
| GET/POST/PUT/DELETE | `/api/rubrics` | 指标体系与权重自定义 |
| POST | `/api/submissions` | 上传成果（multipart，多文件）|
| POST | `/api/submissions/{id}/evaluate` | 单份智能核查与评分 |
| POST | `/api/submissions/batch-evaluate` | 批量评价（传 ids 或 task_id）|
| POST | `/api/submissions/{id}/teacher` | 教师主观评分（总分/单指标/评语）|
| GET | `/api/report/excel` | 导出 Excel 汇总（可按 task_id 过滤）|
| GET | `/api/report/pdf/{id}` | 导出单份评价报告 PDF |
| GET | `/api/report/task-pdf?task_id=` | 导出科目统计报表 PDF |
| GET/POST | `/api/settings`、`/api/settings/test` | 大模型配置与连通性测试 |

交互式接口文档：<http://127.0.0.1:8000/docs>

---

## 八、评分说明

- **AI 总分** = Σ(指标得分 × 权重) / Σ权重
- **教师单指标评分参与计算**：教师在详情抽屉「教师评分」里改哪一项，就用教师分替换该项 AI 分后重新加权，得到「调整后 AI 分」（字段 `ai_adjusted`），与原始 AI 分并列留档
- **最终成绩的四种情形**：

| 教师填写情况 | 最终成绩 |
| --- | --- |
| 只填了单指标分 | 调整后 AI 分（教师分已逐项融入） |
| 单指标分 + 教师总分 | 调整后 AI 分 × (1 − w) + 教师总分 × w |
| 只填教师总分 | AI 总分 × (1 − w) + 教师总分 × w |
| 都没填 | AI 总分 |

- `w` 为"教师评分权重"，默认 0.3，可在系统设置中调整
- 重新执行智能评价时，**教师已打的评分会被保留**，不会因重跑 AI 而丢失
- 等级：≥90 优秀、80-89 良好、70-79 中等、60-69 及格、<60 不及格
- 导出报表中，「纠偏后AI」单独成列（Excel 汇总表）/ 在加权总分行标注（PDF 报告），教师改过哪些指标一目了然

## 九、常见问题

- **端口被占用**：`python run.py 8080` 换端口。
- **PDF 中文变方块**：程序会自动查找 `C:\Windows\Fonts\msyh.ttc`、`simhei.ttf` 或 Linux 的 Noto/文泉驿字体；若服务器缺字体，安装 `fonts-wqy-zenhei` 即可。
- **大模型调用失败**：界面会提示具体错误并自动降级为规则引擎，不影响流程。
- **截图识别不生效**：需在系统设置里同时开启"启用大模型评价"与"界面截图视觉识别"，且所选模型为多模态模型（如 `qwen-vl-max`、`glm-4v`、`gpt-4o`）；识别失败会自动跳过，不影响评分。
- **重置演示数据**：删除 `data/train_eval.db` 与 `data/uploads/` 后重启即可重建。
