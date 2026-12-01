# 智能实训评价系统

> 第十五届中国软件杯 · B 组赛题 B1
> **基于大模型技术的软件实训教学结果检查评价与报表系统**

学生交成果，教师只看结论与证据，中间四步由系统完成。

---

## 这是什么

一套 B/S 架构的实训成果验收系统：学生上传报告 / 源码 / 界面截图，系统自动解析、逐条核查实训要求、按可配置指标评分，并一键导出报告与统计数据。

| 赛题要求 | 系统落点 |
|---|---|
| ① 本地或云端大模型 + 可视化界面 | 标准 OpenAI 协议，兼容 DeepSeek / 通义 / 智谱 / 豆包 / vLLM / Ollama；浏览器即界面 |
| ② 多格式成果上传与自动解析 | Word / PDF / 20+ 种代码后缀 / 界面截图，一次多文件提交 |
| ③ 智能核查 | 要求覆盖度、步骤完整性、六类逻辑漏洞，逐条给出证据片段 |
| ④ 多维度评价管理 | 指标与权重可自定义，大模型评分 + **教师主观评分入口**，加权融合 |
| ⑤ 报表生成与导出 | 单份报告 PDF、科目统计 PDF、Excel（3 工作表含柱状图） |

非功能约束：**纯 Python 实现，零 C 扩展**，可直接迁移到 LoongArch + 麒麟高级服务器版，源码零改动。

---

## 快速开始

### Windows

```bat
cd train-eval-system
run.bat
```

脚本会自动创建 `.venv`、安装依赖、打开浏览器。

### 麒麟 / Linux（含 LoongArch）

```bash
cd train-eval-system
./run.sh
```

### 手动

```bash
cd train-eval-system
python -m venv .venv
.venv/Scripts/pip install -r requirements.txt   # Linux: .venv/bin/pip
.venv/Scripts/python run.py                     # Linux: .venv/bin/python run.py
```

访问 <http://127.0.0.1:8000>。**无需配置任何大模型密钥即可完整运行**——系统会自动使用本地规则引擎。

---

## 目录结构

```
.
├── train-eval-system/              应用系统
│   ├── run.py / run.bat / run.sh   启动脚本（Windows / 麒麟；端口自动避让）
│   ├── doctor.py                   环境自检（依赖/权限/字体/端口/大模型）
│   ├── requirements.txt            7 个纯 Python 依赖
│   ├── app/
│   │   ├── main.py                 FastAPI 路由（28 接口）+ 上传文件名安全清洗
│   │   ├── db.py                   SQLite 数据层（无 ORM）+ 环境变量配置覆盖
│   │   ├── parsers.py              Word / PDF / 代码 / 图片解析（多编码兜底）
│   │   ├── evaluator.py            评价引擎：覆盖率、完整性、漏洞、评分（LLM + 规则双引擎）
│   │   ├── llm.py                  OpenAI 协议客户端 + 7 家服务商预设 + 错误中文化
│   │   ├── reports.py              Excel / PDF 报表与图表（三级中文字体兜底）
│   │   └── static/                 原生 HTML/CSS/JS（零构建、可离线）
│   ├── data/                       演示数据库与上传文件（已随仓库提交）
│   ├── docs/                       部署文档、模块说明、参赛文档提纲、演示视频分镜脚本
│   └── samples/                    可直接上传的示例成果
└── 实训评价系统答辩演示/            答辩演示 PPT（12 页）与源文件
```

---

## 文档

| 文档 | 路径 |
|---|---|
| 产品说明与接口表 | [train-eval-system/README.md](train-eval-system/README.md) |
| **模块说明（每个文件/函数在干什么）** | [train-eval-system/docs/模块说明.md](train-eval-system/docs/模块说明.md) |
| 部署文档（Windows / 麒麟双路径 + 排障表） | [train-eval-system/docs/部署文档.md](train-eval-system/docs/部署文档.md) |
| 参赛文档提纲（5 份文档 + PPT + 视频） | [train-eval-system/docs/参赛文档提纲.md](train-eval-system/docs/参赛文档提纲.md) |
| 演示视频分镜脚本（7 分钟） | [train-eval-system/docs/演示视频分镜脚本.md](train-eval-system/docs/演示视频分镜脚本.md) |

---

## 评分公式

```
AI 总分 = Σ(指标分 × 权重) / Σ权重

① 教师只填单指标      → 用教师分替换该项 AI 分后重新加权 = 最终成绩
② 单指标 + 教师总分   → 调整后 AI 分 × (1 − w) + 教师总分 × w
③ 只填教师总分        → AI 总分 × (1 − w) + 教师总分 × w
④ 都不填              → 最终成绩 = AI 总分
```

`w` 默认 0.3，可在「系统设置」中调整。**教师单指标评分真正参与计算**：哪项被教师改了分，就用教师分替换该项 AI 分再重新加权，得到「调整后 AI 分」（`ai_adjusted`），与原始 AI 分并列留档，报表中单独成列可对照。

教师只慢调整个别指标、不想给总分时，走情形 ①，单指标加权值直接作为最终成绩，不必额外填总分。

---

## 技术栈

- **后端**：FastAPI + Uvicorn，单进程同时提供 REST API 与静态页面
- **存储**：SQLite（Python 内置模块），免装数据库、免运维
- **解析**：python-docx / pypdf / openpyxl / reportlab
- **前端**：原生 HTML + CSS + JS，无框架、无 CDN、无构建步骤
- **大模型**：仅用标准库 `urllib.request` 直连 `/chat/completions`

---

## 许可

本项目为第十五届中国软件杯参赛作品，仅供赛题评审与学习交流使用。
