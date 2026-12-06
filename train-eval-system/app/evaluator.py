"""智能核查 + 多维度评价引擎
策略：优先调用大模型；未配置/调用异常时自动降级为可解释的本地规则引擎，
保证离线环境（例如麒麟服务器无外网）同样可以演示完整流程。
"""
import json
import re

from . import db, llm, parsers

STOP_PREFIX = ["完成", "实现", "提供", "支持", "包含", "提交", "不少于", "至少", "能够", "可以"]
NOISE = r"[，。；、,;：:\s（）()【】\[\]“”\"']"


def split_requirements(text):
    if not text:
        return []
    lines = []
    for raw in re.split(r"[\n\r]+", text):
        raw = raw.strip(" -·•\t")
        if raw:
            lines.append(raw)
    return lines


def key_terms(line):
    """把一条实训要求拆成可用于覆盖度核查的关键要素（去掉数量等约束词）"""
    s = re.sub(r"(不少于|至少|不超过|大于|小于|多于)\s*\d+\s*(个|项|条|份|名|张)?", "", line)
    s = re.sub(r"\d+", "", s)
    segs = [x.strip() for x in re.split(r"[，。；、,;：（）()【】\[\]“”\"'/并及或]", s)]
    terms = []
    for s in segs:
        for p in STOP_PREFIX:
            if s.startswith(p) and len(s) > len(p) + 1:
                s = s[len(p):]
        s = re.sub(r"\s+", "", s)
        s = re.sub(r"^[个项条份名张]", "", s)
        s = re.sub(r"(等功能|等|的|了)$", "", s)
        if len(s) >= 2:
            terms.append(s)
    return terms


SEMANTIC_HINTS = {
    "循环": ["for ", "for(", "while ", "while(", "range(", "遍历", "迭代", "循环"],
    "范围": ["越界", "范围校验", "校验", "<=", ">=", "<= ", ">= ", "小于", "大于", "超出"],
    "非整数": ["try:", "except", "ValueError", "非整数", "非法", "异常", "请输入整数"],
    "异常": ["try:", "except", "ValueError", "异常", "错误处理"],
    "提示": ["print(", "print (", "请输入", "提示", "错误"],
    "完整代码": ["def ", "print(", "input(", "return"],
    "代码": ["def ", "print(", "input(", "return"],
    "测试记录": ["预期", "实际", "通过", "用例", "测试"],
    "实现思路": ["思路", "方法", "做法", "算法", "步骤"],
    "报告": ["报告", "实验"],
    "斐波那契": ["斐波那契", "fibonacci", "fib"],
    "前项": ["前 n 项", "前n项", "前 n项", "前n 项", "项数", "输出"],
}


def _semantic_hit(term, text):
    """按关键词的语义特征判断，覆盖"代码实现了但没写对应文字"的情况"""
    for key, hints in SEMANTIC_HINTS.items():
        if key in term and any(h in text for h in hints):
            return True
    return False


def hit(term, text):
    if term in text:
        return True
    if _semantic_hit(term, text):
        return True
    if len(term) >= 4:
        if term[:4] in text:
            return True
        grams = {term[i:i + 2] for i in range(len(term) - 1)}
        if grams and sum(1 for g in grams if g in text) / len(grams) >= 0.6:
            return True
    return False


def check_coverage(requirements, text):
    items = []
    for req in requirements:
        terms = key_terms(req)
        if not terms:
            continue
        matched = [t for t in terms if hit(t, text)]
        ratio = len(matched) / len(terms)
        ok = ratio >= 0.5
        items.append({
            "requirement": req,
            "ratio": round(ratio, 2),
            "matched": matched[:5],
            "missing": [t for t in terms if t not in matched][:5],
            "ok": ok,
        })
    return items


def check_steps(text):
    numbered = re.findall(r"^\s*(?:\d+[\.、)]|[（(]\d+[）)]|[一二三四五六七八九十]+[、.])", text, re.M)
    heads = re.findall(r"^\s*\[#+\]", text, re.M) or re.findall(r"^#{1,3}\s", text, re.M)
    markers = sum(1 for k in ["步骤", "第一步", "首先", "然后", "接着", "最后", "截图"] if k in text)
    n = len(numbered) + len(heads)
    if n >= 8:
        level, score = "pass", 95
    elif n >= 4:
        level, score = "warn", 78
    elif n >= 2:
        level, score = "warn", 62
    else:
        level, score = "fail", 45
    return {
        "level": level, "score": score,
        "numbered": len(numbered), "headings": len(heads), "markers": markers,
    }


FLAW_RULES = [
    (r"\b(TODO|FIXME|待实现|未实现|暂未)\b", "high", "存在未完成标记", "文档/代码中出现 TODO、待实现等标记，说明功能未闭环。"),
    (r"(?:execute|executemany)\s*\(\s*(?:f[\"']|[^()]{0,60}\.format\s*\(|[\"'][^\"']*[\"']\s*%|[\"'][^\"']*[\"']\s*\+)",
     "high", "疑似 SQL 拼接注入风险", "SQL 语句由字符串拼接/格式化得到，建议改用参数化查询。"),
    (r"(?i)(sql|query|stmt|statement)\s*=\s*[\"'][^\n]*?\b(select|insert|update|delete)\b[^\n]*?[\"']\s*(%|\+|\.format)",
     "high", "疑似 SQL 拼接注入风险", "SQL 语句通过变量拼接生成，存在注入风险，应使用占位符传参。"),
    (r"(password|passwd|pwd)\s*=\s*[\"'][^\"']{4,}[\"']", "high", "硬编码口令", "代码中疑似硬编码账号口令，应改为配置文件或环境变量。"),
    (r"(except\s*:\s*pass|catch\s*\([^)]*\)\s*\{\s*\})", "mid", "异常被静默吞掉", "存在空异常处理，异常信息丢失，不利于排查。"),
    (r"(\bprint\(|console\.log\()", "low", "存在调试输出", "建议上线前清理调试输出，改用日志组件。"),
]


def check_flaws(text):
    out = []
    for pat, level, title, detail in FLAW_RULES:
        m = re.search(pat, text, re.I)
        if m:
            out.append({"level": level, "title": title, "detail": detail + f"（命中片段：{m.group(0)[:40]}）"})
    if "测试" not in text and "test" not in text.lower():
        out.append({"level": "mid", "title": "缺少测试环节", "detail": "成果中未发现测试用例或测试结论，无法验证功能可靠性。"})
    if "结论" not in text and "总结" not in text:
        out.append({"level": "low", "title": "缺少结论/总结", "detail": "报告未给出结论或总结，评价闭环不完整。"})
    return out


def clamp(v, lo=0, hi=100):
    return max(lo, min(hi, round(float(v), 1)))


def _scorer(name):
    if any(k in name for k in ("代码", "编码", "程序")):
        return "code"
    if any(k in name for k in ("文档", "报告", "规范", "书写")):
        return "doc"
    if any(k in name for k in ("步骤", "过程", "完整")):
        return "step"
    if any(k in name for k in ("功能", "实现", "效果", "完成")):
        return "func"
    if any(k in name for k in ("创新", "拓展")):
        return "innov"
    return "doc"


def rule_score(kind, feats, coverage, steps, flaws):
    if kind == "code":
        cf = feats.get("code") or {}
        if not cf:
            return 55, "未检测到源代码文件，无法量化代码质量。"
        s = 58 + min(16, cf.get("注释率", 0) * 100 * 1.1) + min(10, cf.get("函数类数量", 0) * 1.2)
        s += min(8, cf.get("分支语句数", 0) * 0.4) - min(15, cf.get("TODO数", 0) * 5) - min(8, cf.get("调试输出数", 0) * 1)
        return clamp(s), (f"共 {cf.get('总行数')} 行有效代码，注释率 {round(cf.get('注释率', 0) * 100)}%，"
                          f"函数/类 {cf.get('函数类数量')} 个，分支 {cf.get('分支语句数')} 处，"
                          f"TODO {cf.get('TODO数')} 个，调试输出 {cf.get('调试输出数')} 处。")
    if kind == "doc":
        df = feats.get("doc") or {}
        if not df:
            return 50, "未检测到有效文档内容。"
        s = 50 + min(12, df.get("标题数", 0) * 2) + min(14, df.get("字符数", 0) / 500)
        s += len(df.get("章节关键词覆盖", [])) * 2.2 + (3 if df.get("含表格") else 0)
        return clamp(s), (f"正文 {df.get('字符数')} 字，章节标题 {df.get('标题数')} 个，"
                          f"覆盖章节要素 {len(df.get('章节关键词覆盖', []))}/10：{'、'.join(df.get('章节关键词覆盖', [])) or '无'}。")
    if kind == "func":
        if not coverage:
            return 62, "实训任务未定义要求条目，按完成度中性给分。"
        ok = sum(1 for c in coverage if c["ok"])
        ratio = ok / len(coverage)
        miss = [c["requirement"] for c in coverage if not c["ok"]][:3]
        return clamp(35 + ratio * 60), (f"要求条目 {len(coverage)} 项，已覆盖 {ok} 项（{round(ratio * 100)}%）。"
                                        + (f"未覆盖：{'；'.join(miss)}" if miss else "全部要求均已体现。"))
    if kind == "step":
        s = steps["score"]
        high = sum(1 for f in flaws if f["level"] == "high")
        return clamp(s - high * 6), (f"检出编号步骤 {steps['numbered']} 条、章节标题 {steps['headings']} 个、过程标记 {steps['markers']} 处，"
                                     f"步骤记录{'完整' if steps['level'] == 'pass' else '基本完整' if steps['level'] == 'warn' else '明显不足'}。")
    if kind == "innov":
        bonus = 60 + min(30, len(re.findall(r"(创新|优化|亮点|额外|扩展|自研)", feats.get("text", ""))) * 5)
        return clamp(bonus), "按成果中的创新/扩展描述密度估计。"
    return 60, "按通用质量标准给分。"


PROMPT = """你是职业院校软件实训的资深评审专家，需要对一份学生实训成果进行客观评价。

【实训任务】{task}
【实训要求】
{reqs}
【评价指标（名称/权重）】
{indicators}
【学生成果内容节选】
{content}
{static}

【评分标尺】请对齐下面这把尺子。职业院校实训的评价核心是"学生是否掌握"，不要用企业级严苛标准压分：
- 90-100：完整实现全部要求，含边界与异常测试，代码规范有注释，文档详实
- 80-89：实现全部要求，测试记录齐全，文档结构完整，个别细节可改进
- 70-79：实现主要要求，有测试记录，文档章节结构完整但内容较简略，存在少量缺陷
- 60-69：功能基本可用但有明显缺陷（如少输出一项、缺异常处理），测试或文档偏少
- 40-59：功能不完整或存在明显错误，测试缺失
- 20-39：核心要求大面积未实现
- 0-19：答非所问或完全未按任务要求实现（例如实现的是另一个题目）

判定要点：
1. 先判断"是否在做这个任务"——若成果实现的是与本任务无关的功能（跑题），功能实现度应给 0-10 分，其余指标也须显著压低，严禁因代码工整而给中等分。
2. 文档章节结构齐全（含目标/思路、代码、测试、小结四部分）：即使内容简略、测试结果有误，也给 68-78 分；含规范测试表格且结果全部正确的给 84-90 分。
3. 功能方向正确、循环与递推逻辑成立的，即使存在边界瑕疵（少输出一项、缺范围校验、缺异常提示中的一项或多项），功能实现度一律给 68-78 分，属"基本掌握"。这些瑕疵写入评语作为改进建议，但不降低分数档位。
4. 代码结构清晰、命名合理、递推逻辑成立的，即使无注释、无异常处理、存在边界错误，代码质量给 68-78 分；异常与边界处理完备的给 85-92 分（注释是改进建议，不是否决项）。
5. 有代码与运行结果记录的，即使测试用例较少或结果有误，步骤完整性不应低于 65 分。
6. 严禁因"缺注释""没有图表""内容简略"这类形式问题把总分压到 75 分以下——这些是改进建议，不是不及格理由。

请严格输出 JSON（不要任何多余文字），结构：
{{
  "checks": [
    {{"kind":"要求覆盖|步骤完整性|逻辑漏洞","title":"简要标题","level":"pass|warn|fail","detail":"具体依据"}}
  ],
  "scores": [
    {{"indicator":"指标名称（必须与给定名称完全一致）","score":0-100的整数,"reason":"40字内给分依据"}}
  ],
  "comment":"150字以内的总体评语，指出优点与改进点"
}}
要求：所有指标都要给分；评价必须引用成果中的具体证据，不得空泛。"""


def build_static(feats):
    parts = []
    if feats.get("code"):
        parts.append("代码静态特征：" + json.dumps(feats["code"], ensure_ascii=False))
    if feats.get("doc"):
        parts.append("文档静态特征：" + json.dumps(feats["doc"], ensure_ascii=False))
    if feats.get("images"):
        parts.append(f"上传界面截图 {feats['images']} 张，可作为功能实现的佐证。")
    if feats.get("vision"):
        parts.append("界面截图识别结果：" + " / ".join(feats["vision"])[:600])
    return ("【系统提取的结构化特征】\n" + "\n".join(parts)) if parts else ""


def collect_features(files):
    """files: submission_files 行；返回聚合文本与特征"""
    text = "\n".join(f.get("preview") or "" for f in files)
    code_text = "\n".join(f.get("preview") or "" for f in files if f.get("ext") in parsers.CODE_EXT)
    doc_text = "\n".join(f.get("preview") or "" for f in files if f.get("ext") not in parsers.CODE_EXT)
    feats = {
        "text": text,
        "code": parsers.summarize_code(code_text) if code_text.strip() else {},
        "doc": parsers.summarize_doc(doc_text) if doc_text.strip() else {},
        "images": sum(1 for f in files if f.get("ext") in parsers.IMG_EXT),
        "file_count": len(files),
    }
    return text, feats


def evaluate(sub):
    """sub: submissions 行（含 content_text）；返回评价结果 dict"""
    task = db.one("SELECT * FROM tasks WHERE id=?", (sub["task_id"],)) or {}
    rubric_id = task.get("rubric_id")
    indicators = db.rows("SELECT * FROM indicators WHERE rubric_id=? ORDER BY sort,id", (rubric_id,)) if rubric_id else []
    if not indicators:
        indicators = [{"id": None, "name": n, "weight": w, "descr": d} for n, w, d in db.DEFAULT_RUBRIC]

    files = db.rows("SELECT * FROM submission_files WHERE submission_id=?", (sub["id"],))
    text, feats = collect_features(files)
    cfg = db.load_config()

    # 空内容兜底：文件为空、全为二进制或格式不支持时，明确告知原因，
    # 避免被误判成"答非所问"（跑题）而给出误导性的评语
    if not (text or "").strip():
        names = "、".join(f.get("filename", "") for f in files) or "（无文件）"
        return {
            "engine": "rule", "model": "",
            "scores": [{"indicator_id": ind.get("id"), "indicator_name": ind["name"],
                        "weight": ind["weight"], "ai_score": 0.0,
                        "reason": "未解析到可评价内容，该项计 0 分"} for ind in indicators],
            "checks": [{
                "kind": "要求覆盖", "title": "未解析到有效内容",
                "level": "fail",
                "detail": f"提交的文件（{names}）中未能提取到文本内容。"
                          f"可能原因：文件为空、为二进制文件（如可执行程序/压缩包）、"
                          f"或格式暂不支持。请提交代码源文件或文档后重新评分。",
            }],
            "comment": "本次提交未能解析到有效内容，无法进行评价。"
                       "请确认提交的是代码源文件（.java/.py/.c/.cpp/.sql 等）"
                       "或文档（.docx/.pdf/.txt/.md），且文件非空后重新提交。",
            "ai_total": 0.0,
            "step_json": {"coverage": [], "steps": {"level": "fail", "score": 0,
                                                     "numbered": 0, "headings": 0, "markers": 0},
                          "flaws": [], "features": feats, "text_len": 0},
        }

    # 界面截图：开启视觉识别时用多模态模型补充文本证据（失败不影响主流程）
    if cfg.get("enabled") and cfg.get("api_key") and cfg.get("vision_enabled") and files:
        descs = []
        for f in files:
            if f.get("ext") in parsers.IMG_EXT and f.get("stored"):
                d = llm.describe_image(f["stored"], cfg, cfg.get("vision_model") or cfg.get("model"))
                if d:
                    descs.append(f"{f['filename']}：{d}")
            if len(descs) >= 3:
                break
        if descs:
            vision_text = "\n【界面截图识别结果】\n" + "\n".join(descs)
            text += vision_text
            feats["vision"] = descs

    requirements = split_requirements(task.get("requirements", ""))
    # 覆盖度核查时补充"提交物证据"：上传了源码/截图本身即证明该环节存在
    cover_text = text + "\n" + "；".join(f"提交文件：{f['filename']}" for f in files)
    if feats.get("code"):
        cover_text += "\n已提交源代码文件"
        if feats["code"].get("注释率", 0) > 0:
            cover_text += "，关键代码含注释"
    if feats.get("images"):
        cover_text += "\n已提交软件界面操作截图"
    coverage = check_coverage(requirements, cover_text)
    steps = check_steps(text)
    flaws = check_flaws(text)

    engine, used_model = "rule", ""
    scores, checks, comment = None, None, ""

    if cfg.get("enabled") and cfg.get("api_key"):
        try:
            ind_desc = "；".join(f"{i['name']}(权重{i['weight']})：{i.get('descr') or ''}" for i in indicators)
            prompt = PROMPT.format(
                task=f"{task.get('name', '')}（{task.get('course', '')}）{task.get('description', '')}",
                reqs="\n".join(f"- {r}" for r in requirements) or "（未提供）",
                indicators=ind_desc,
                content=text[:6000] or "（未解析到文本）",
                static=build_static(feats),
            )
            raw = llm.chat([{"role": "user", "content": prompt}], cfg)
            data = llm.extract_json(raw)
            if data and isinstance(data.get("scores"), list) and data["scores"]:
                scores, checks = data["scores"], data.get("checks") or []
                comment = data.get("comment", "")
                engine, used_model = "llm", cfg.get("model", "")
        except Exception as e:
            comment = ""
            checks = checks or []
            feats["llm_error"] = llm.explain_error(e)[:200]

    if engine == "llm":
        by_name = {str(s.get("indicator", "")).strip(): s for s in scores}

        def pick(name):
            """指标名容错匹配：精确 → 互相包含 → 关键词"""
            n = name.strip()
            if n in by_name:
                return by_name[n], 1.0
            for k, v in by_name.items():
                if k and (k in n or n in k):
                    return v, 0.8
            for k, v in by_name.items():
                if k and len(set(n) & set(k)) / max(1, len(set(n))) >= 0.6:
                    return v, 0.6
            return {}, 0.0

        rows_out = []
        for ind in indicators:
            s, conf = pick(ind["name"])
            try:
                val = clamp(float(s.get("score", 60)))
            except Exception:
                val = 60.0
            reason = s.get("reason") or ("大模型未返回该指标，按基准分处理" if conf == 0 else "大模型给出该指标得分")
            rows_out.append({
                "indicator_id": ind.get("id"), "indicator_name": ind["name"], "weight": ind["weight"],
                "ai_score": val, "reason": str(reason)[:300],
            })
        chk_out = []
        for c in checks[:20]:
            chk_out.append({
                "kind": c.get("kind", "逻辑漏洞"), "title": c.get("title", ""),
                "level": c.get("level", "warn"), "detail": c.get("detail", ""),
            })
        # 结构化核查项补充：大模型已给出核查结论时，"要求覆盖"以模型判断为准，
        # 只补本地规则在步骤完整性与逻辑漏洞上的检出，避免本地关键词匹配
        # （代码已实现但无对应文字）与模型结论在同一清单里自相矛盾
        struct_all = _struct_checks(coverage, steps, flaws)
        if chk_out:
            struct_keep = [c for c in struct_all if c["kind"] != "要求覆盖"]
        else:
            struct_keep = struct_all
        chk_out = struct_keep + chk_out

        # 跑题一票否决：功能实现度极低说明答非所问，直接判 0 分
        func_row = next((r for r in rows_out if "功能" in r["indicator_name"]), None)
        if func_row and func_row["ai_score"] < 20:
            raw_func = func_row["ai_score"]
            for r in rows_out:
                r["ai_score"] = 0.0
            chk_out.insert(0, {
                "kind": "要求覆盖",
                "title": "判定为跑题：成果与实训任务不对应",
                "level": "fail",
                "detail": f"功能实现度仅 {raw_func} 分，成果实现内容与实训要求不符，"
                          f"按实训评分规则计 0 分。",
            })
            comment = (f"经核查，该成果实现的功能与本次实训任务无关（功能实现度 {raw_func} 分），"
                       f"属于答非所问，全部指标按 0 分计。建议对照实训要求重新完成。")
    else:
        rows_out, chk_out = [], _struct_checks(coverage, steps, flaws)
        for ind in indicators:
            kind = _scorer(ind["name"])
            sc, reason = rule_score(kind, feats, coverage, steps, flaws)
            rows_out.append({
                "indicator_id": ind.get("id"), "indicator_name": ind["name"], "weight": ind["weight"],
                "ai_score": sc, "reason": reason,
            })
        if not comment:
            tw = sum(r["weight"] for r in rows_out) or 1
            avg = sum(r["ai_score"] * r["weight"] for r in rows_out) / tw
            high = [f["title"] for f in flaws if f["level"] == "high"]
            comment = (f"综合得分 {round(avg, 1)} 分。共解析 {feats['file_count']} 个成果文件，"
                       f"实训要求覆盖 {sum(1 for c in coverage if c['ok'])}/{len(coverage)} 项。"
                       + (f"需重点关注：{'、'.join(high)}。" if high else "未发现高危逻辑问题。")
                       + "（当前为本地规则引擎评分，配置大模型后可获得语义级评价。）")

    total_w = sum(r["weight"] for r in rows_out) or 1
    # 大模型对同一输入存在小幅非确定性（实测 temperature=0 时仍有 ±3 分浮动），
    # 因此总成绩取整到整数分，避免小数位放大波动观感；指标分同样取整。
    for r in rows_out:
        r["ai_score"] = float(round(r["ai_score"]))
    ai_total = float(round(sum(r["ai_score"] * r["weight"] for r in rows_out) / total_w))

    # 任务未填写「实训要求」时，评分缺少验收基准：无法逐条核查覆盖度，
    # 也无法判定是否跑题（实测同一份跑题作业，写了要求判 0 分，未写要求给到 76 分）
    if not requirements:
        warn = ("⚠️ 本任务未填写「实训要求」，系统无法逐条核查覆盖度与判定跑题，"
                "本次评分仅依据成果自身质量，参考价值有限。请在「实训任务」中补全要求后重新评价。")
        comment = (warn + " " + (comment or "")).strip()
        chk_out.insert(0, {
            "kind": "要求覆盖", "title": "任务缺少实训要求，无法核查",
            "level": "warn",
            "detail": "该实训任务的「实训要求」为空，系统无法逐条比对成果与要求，"
                      "也无法判定成果是否答非所问。建议教师补全要求条目后重新评价。",
        })

    step_json = {
        "coverage": coverage, "steps": steps, "flaws": flaws,
        "features": feats, "text_len": len(text),
    }
    return {
        "engine": engine, "model": used_model, "scores": rows_out, "checks": chk_out,
        "comment": comment, "ai_total": ai_total, "step_json": step_json,
    }


def _struct_checks(coverage, steps, flaws):
    out = []
    for c in coverage:
        out.append({
            "kind": "要求覆盖",
            "title": ("已覆盖：" if c["ok"] else "未覆盖：") + c["requirement"][:40],
            "level": "pass" if c["ok"] else "fail",
            "detail": f"关键词命中率 {int(c['ratio'] * 100)}%，命中：{'、'.join(c['matched']) or '无'}；"
                      f"缺失要素：{'、'.join(c['missing']) or '无'}",
        })
    out.append({
        "kind": "步骤完整性",
        "title": {"pass": "实训步骤记录完整", "warn": "实训步骤记录基本完整", "fail": "实训步骤记录不足"}[steps["level"]],
        "level": steps["level"],
        "detail": f"编号步骤 {steps['numbered']} 条、章节标题 {steps['headings']} 个、过程标记 {steps['markers']} 处。",
    })
    for f in flaws:
        out.append({"kind": "逻辑漏洞", "title": f["title"],
                    "level": "warn" if f["level"] in ("low", "mid") else "fail",
                    "detail": f["detail"]})
    return out
