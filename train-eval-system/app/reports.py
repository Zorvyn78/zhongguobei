"""报表生成：Excel（含原生图表）与 PDF（含柱状图），支持单份报告与科目统计报表"""
import io
import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle)
from reportlab.graphics.shapes import Drawing, Rect, String, Line

from . import db

FONT_CANDIDATES = [
    ("MSYH", r"C:\Windows\Fonts\msyh.ttc", 0),
    ("SIMHEI", r"C:\Windows\Fonts\simhei.ttf", None),
    ("SIMHEI", r"C:\Windows\Fonts\simsun.ttc", 0),
    ("NOTOSANS", "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
    ("WQY", "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
]

# 中文 PDF 字体的多平台兜底：先按已知路径，再按文件名在系统字体目录里搜索，
# 最后逐个探测字体是否真的含“中”字，避免麒麟/LoongArch 上字体装在非常规路径
# 导致 PDF 中文变方块（赛题要求部署在麒麟服务器，字体路径与 x86 发行版并不一致）。
FONT_DIRS = [
    r"C:\Windows\Fonts",
    "/usr/share/fonts",
    "/usr/local/share/fonts",
    "/usr/share/fonts/truetype",
    os.path.expanduser("~/.fonts"),
    os.path.expanduser("~/.local/share/fonts"),
    os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "fonts"),
]
FONT_FILENAMES = [
    "msyh.ttc", "msyhbd.ttc", "msyhl.ttc", "simhei.ttf", "simsun.ttc", "simkai.ttf",
    "NotoSansCJK-Regular.ttc", "NotoSansCJKsc-Regular.otf", "NotoSansSC-Regular.otf",
    "SourceHanSansSC-Regular.otf", "SourceHanSansCN-Regular.otf",
    "wqy-zenhei.ttc", "wqy-microhei.ttc", "wqy-zenhei.ttf",
    "ukai.ttc", "uming.ttc", "DroidSansFallbackFull.ttf", "DroidSansFallback.ttf",
]
_FONT = None


def _walk_fonts():
    """遍历候选目录，返回 [(文件名小写, 绝对路径)]"""
    seen = set()
    for d in FONT_DIRS:
        if not os.path.isdir(d):
            continue
        for base, _dirs, files in os.walk(d):
            for f in files:
                low = f.lower()
                if not low.endswith((".ttf", ".ttc", ".otf")):
                    continue
                p = os.path.join(base, f)
                if p in seen:
                    continue
                seen.add(p)
                yield low, p


def _register(name, path):
    """注册字体；返回注册后的字体名，失败返回 None"""
    is_ttc = path.lower().endswith(".ttc")
    idxs = range(0, 6) if is_ttc else [None]
    for idx in idxs:
        try:
            if idx is None:
                pdfmetrics.registerFont(TTFont(name, path))
            else:
                pdfmetrics.registerFont(TTFont(name, path, subfontIndex=idx))
            face = pdfmetrics.getFont(name).face
            glyphs = getattr(face, "charToGlyph", None)
            if glyphs and ord("中") not in glyphs:
                continue
            return name
        except Exception:
            continue
    return None


def cn_font():
    global _FONT
    if _FONT:
        return _FONT

    # 1) 环境变量显式指定，便于麒麟现场手工兜底
    env_path = os.environ.get("TRAIN_EVAL_FONT")
    if env_path and os.path.exists(env_path):
        got = _register("CNFONT", env_path)
        if got:
            _FONT = got
            return got

    # 2) 已知路径与已知文件名
    for name, path, idx in FONT_CANDIDATES:
        if not os.path.exists(path):
            continue
        got = _register(name, path)
        if got:
            _FONT = got
            return got

    fonts = list(_walk_fonts())
    for want in FONT_FILENAMES:
        for low, path in fonts:
            if low == want.lower():
                got = _register("CNFONT", path)
                if got:
                    _FONT = got
                    return got

    # 3) 兜底：任意含中文的字体
    for _low, path in fonts:
        got = _register("CNFONT", path)
        if got:
            _FONT = got
            return got

    _FONT = "Helvetica"
    return _FONT


def grade(score):
    if score is None:
        return "未评"
    if score >= 90:
        return "优秀"
    if score >= 80:
        return "良好"
    if score >= 70:
        return "中等"
    if score >= 60:
        return "及格"
    return "不及格"


def task_rows(task_id=None):
    if task_id:
        subs = db.rows("SELECT * FROM submissions WHERE task_id=? ORDER BY id", (task_id,))
    else:
        subs = db.rows("SELECT * FROM submissions ORDER BY id")
    out = []
    for s in subs:
        task = db.one("SELECT name,course FROM tasks WHERE id=?", (s["task_id"],)) or {}
        scores = db.rows("SELECT * FROM scores WHERE submission_id=? ORDER BY id", (s["id"],))
        out.append({"sub": s, "task": task, "scores": scores})
    return out


# ------------------------------ Excel ------------------------------
def build_excel(task_id=None):
    from openpyxl import Workbook
    from openpyxl.chart import BarChart, Reference
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    data = task_rows(task_id)
    ind_names = []
    for d in data:
        for s in d["scores"]:
            if s["indicator_name"] not in ind_names:
                ind_names.append(s["indicator_name"])
    if not ind_names:
        ind_names = [r["name"] for r in db.rows("SELECT name FROM indicators ORDER BY sort,id")][:6]

    wb = Workbook()
    ws = wb.active
    ws.title = "评价汇总"

    head_fill = PatternFill("solid", fgColor="1A56DB")
    head_font = Font(color="FFFFFF", bold=True, size=11)
    thin = Side(style="thin", color="C9D4E3")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    title = f"实训成果评价汇总表（{datetime.now().strftime('%Y-%m-%d')}）"
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=7 + len(ind_names))
    ws.cell(row=1, column=1, value=title).font = Font(bold=True, size=14)
    ws.cell(row=1, column=1).alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    headers = ["序号", "学号", "姓名", "实训任务"] + ind_names + ["AI总分", "纠偏后AI", "教师评分", "最终成绩", "等级"]
    for i, h in enumerate(headers, 1):
        c = ws.cell(row=2, column=i, value=h)
        c.fill, c.font, c.border = head_fill, head_font, border
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 22

    for r, d in enumerate(data, 3):
        s = d["sub"]
        sc = {x["indicator_name"]: x for x in d["scores"]}
        vals = [r - 2, s["student_no"], s["student_name"], d["task"].get("name", "")]
        for name in ind_names:
            item = sc.get(name)
            vals.append(round(item["ai_score"], 1) if item else "")
        # 「纠偏后AI」= 教师单指标评分参与计算后重新加权的 AI 分（未纠偏则留空）
        adjusted = s.get("ai_adjusted")
        vals += [s["ai_total"], adjusted if adjusted is not None else "",
                 s["teacher_score"] if s["teacher_score"] is not None else "",
                 s["final_score"], grade(s["final_score"])]
        for i, v in enumerate(vals, 1):
            c = ws.cell(row=r, column=i, value=v)
            c.border = border
            c.alignment = Alignment(horizontal="center" if i > 4 else "left", vertical="center")

    # 原生柱状图：各指标平均分
    if data:
        chart_row = len(data) + 5
        ws.cell(row=chart_row, column=1, value="指标平均分").font = Font(bold=True, size=12)
        ws.cell(row=chart_row + 1, column=1, value="指标").font = Font(bold=True)
        ws.cell(row=chart_row + 1, column=2, value="平均分").font = Font(bold=True)
        for i, name in enumerate(ind_names):
            vals = [x["ai_score"] for d in data for x in d["scores"] if x["indicator_name"] == name]
            avg = round(sum(vals) / len(vals), 1) if vals else 0
            ws.cell(row=chart_row + 2 + i, column=1, value=name)
            ws.cell(row=chart_row + 2 + i, column=2, value=avg)
        ch = BarChart()
        ch.type, ch.style, ch.title = "col", 10, "各评价指标平均分"
        ch.y_axis.title, ch.x_axis.title = "分数", "指标"
        dref = Reference(ws, min_col=2, min_row=chart_row + 1, max_row=chart_row + 1 + len(ind_names))
        cats = Reference(ws, min_col=1, min_row=chart_row + 2, max_row=chart_row + 1 + len(ind_names))
        ch.add_data(dref, titles_from_data=True)
        ch.set_categories(cats)
        ch.height, ch.width = 8, 16
        ws.add_chart(ch, f"D{chart_row}")

    widths = [6, 14, 12, 26] + [13] * len(ind_names) + [10, 10, 10, 10, 9]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A3"

    # 明细表
    ws2 = wb.create_sheet("指标明细")
    h2 = ["学号", "姓名", "指标", "权重", "AI评分", "教师评分", "评分依据"]
    for i, h in enumerate(h2, 1):
        c = ws2.cell(row=1, column=i, value=h)
        c.fill, c.font, c.border = head_fill, head_font, border
    r = 2
    for d in data:
        for s in d["scores"]:
            for i, v in enumerate([d["sub"]["student_no"], d["sub"]["student_name"], s["indicator_name"],
                                   s["weight"], s["ai_score"], s["teacher_score"] if s["teacher_score"] is not None else "",
                                   s["reason"]], 1):
                c = ws2.cell(row=r, column=i, value=v)
                c.border = border
                c.alignment = Alignment(wrap_text=i == 7, vertical="top")
            r += 1
    for i, w in enumerate([14, 12, 16, 8, 9, 9, 60], 1):
        ws2.column_dimensions[get_column_letter(i)].width = w
    ws2.freeze_panes = "A2"

    # 核查明细
    ws3 = wb.create_sheet("智能核查")
    h3 = ["学号", "姓名", "核查类别", "核查项", "结论", "依据"]
    for i, h in enumerate(h3, 1):
        c = ws3.cell(row=1, column=i, value=h)
        c.fill, c.font, c.border = head_fill, head_font, border
    r = 2
    lvl = {"pass": "通过", "warn": "关注", "fail": "不通过"}
    for d in data:
        for ck in db.rows("SELECT * FROM checks WHERE submission_id=? ORDER BY id", (d["sub"]["id"],)):
            for i, v in enumerate([d["sub"]["student_no"], d["sub"]["student_name"], ck["kind"], ck["title"],
                                   lvl.get(ck["level"], ck["level"]), ck["detail"]], 1):
                c = ws3.cell(row=r, column=i, value=v)
                c.border = border
                c.alignment = Alignment(wrap_text=i >= 4, vertical="top")
            r += 1
    for i, w in enumerate([14, 12, 12, 34, 9, 60], 1):
        ws3.column_dimensions[get_column_letter(i)].width = w
    ws3.freeze_panes = "A2"

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    return bio


# ------------------------------ PDF ------------------------------
def _bar_chart(ind_names, values, width=460, height=170):
    """reportlab 坐标系为 y 轴向上：基线在底部，柱体向上生长"""
    d = Drawing(width, height)
    pad_l, pad_b, pad_t = 46, 34, 26
    base = pad_b
    plot_h = height - pad_b - pad_t
    n = max(1, len(ind_names))
    cw = (width - pad_l - 24) / n
    grid = colors.HexColor("#9aa7b8")
    d.add(Line(pad_l, base, width - 10, base, strokeColor=grid))
    d.add(Line(pad_l, base, pad_l, base + plot_h, strokeColor=grid))
    for tick in (0, 25, 50, 75, 100):
        y = base + plot_h * tick / 100
        d.add(Line(pad_l - 4, y, pad_l, y, strokeColor=grid))
        d.add(String(pad_l - 24, y - 3, str(tick), fontName=cn_font(), fontSize=7,
                     fillColor=colors.HexColor("#64748b")))
    for i, (name, v) in enumerate(zip(ind_names, values)):
        v = max(0, min(100, v))
        h = plot_h * v / 100
        x = pad_l + i * cw + cw * 0.18
        w = cw * 0.64
        d.add(Rect(x, base, w, h, fillColor=colors.HexColor("#1a56db"), strokeColor=None))
        vtxt = ("%.1f" % v).rstrip("0").rstrip(".")
        d.add(String(x + w / 2 - len(vtxt) * 2.6, base + h + 4, vtxt, fontName=cn_font(), fontSize=8,
                     fillColor=colors.HexColor("#1e293b")))
        label = name if len(name) <= 9 else name[:9]
        d.add(String(x + w / 2 - len(label) * 4, base - 13, label, fontName=cn_font(), fontSize=8,
                     fillColor=colors.HexColor("#334155")))
    return d


def fmt_w(w):
    try:
        f = float(w)
        return str(int(f)) if f.is_integer() else str(f)
    except Exception:
        return str(w)


def build_pdf(submission_id):
    sub = db.one("SELECT * FROM submissions WHERE id=?", (submission_id,))
    if not sub:
        return None
    task = db.one("SELECT * FROM tasks WHERE id=?", (sub["task_id"],)) or {}
    scores = db.rows("SELECT * FROM scores WHERE submission_id=? ORDER BY id", (sub["id"],))
    checks = db.rows("SELECT * FROM checks WHERE submission_id=? ORDER BY id", (sub["id"],))
    files = db.rows("SELECT * FROM submission_files WHERE submission_id=?", (sub["id"],))

    font = cn_font()
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName=font, fontSize=19, leading=26,
                        textColor=colors.HexColor("#0f172a"), spaceAfter=4)
    sub_s = ParagraphStyle("sub", parent=ss["Normal"], fontName=font, fontSize=9, leading=14,
                           textColor=colors.HexColor("#64748b"), alignment=1)
    h2 = ParagraphStyle("h2", parent=ss["Normal"], fontName=font, fontSize=12, leading=20,
                        textColor=colors.HexColor("#1a56db"), spaceBefore=12, spaceAfter=6)
    body = ParagraphStyle("body", parent=ss["Normal"], fontName=font, fontSize=9.5, leading=16,
                          textColor=colors.HexColor("#1e293b"))
    small = ParagraphStyle("small", parent=body, fontSize=8.5, leading=13)

    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm,
                            title="实训成果评价报告", author="智能实训评价系统")
    flow = [Paragraph("软件实训成果检查评价报告", h1),
            Paragraph(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}　|　系统：智能实训评价系统 V1.0", sub_s),
            Spacer(1, 10)]

    engine_txt = "大模型：" + (sub.get("model") or "LLM") if sub.get("engine") == "llm" else "本地规则引擎（可离线）"
    info = [["学生姓名", sub["student_name"] or "—", "学　　号", sub["student_no"] or "—"],
            ["实训任务", task.get("name", "—"), "所属科目", task.get("course", "—")],
            ["成果文件", f"{len(files)} 个", "评价引擎", engine_txt]]
    t = Table(info, colWidths=[24 * mm, 60 * mm, 24 * mm, 60 * mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dbe3ee")),
        ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5fb")),
        ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#f1f5fb")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    flow += [t, Paragraph("一、多维度评价结果", h2)]

    rows = [["评价指标", "权重", "AI 评分", "教师评分", "评分依据"]]
    for s in scores:
        rows.append([s["indicator_name"], f"{fmt_w(s['weight'])}%", f"{s['ai_score']}",
                     "—" if s["teacher_score"] is None else f"{s['teacher_score']}",
                     Paragraph(s["reason"] or "", small)])
    adj = sub.get("ai_adjusted")
    rows.append(["加权总分", "100%",
                 f"{sub['ai_total']}" if adj is None else f"{adj}（原 {sub['ai_total']}）",
                 "—" if sub["teacher_score"] is None else f"{sub['teacher_score']}", Paragraph(
        f"最终成绩 <b>{sub['final_score'] if sub['final_score'] is not None else '—'}</b> 分，"
        f"等级 <b>{grade(sub['final_score'])}</b>"
        + ("；已采用教师单指标评分纠偏" if adj is not None else ""), small)])
    t2 = Table(rows, colWidths=[32 * mm, 16 * mm, 20 * mm, 20 * mm, 80 * mm], repeatRows=1)
    t2.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, 0), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a56db")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dbe3ee")),
        ("ALIGN", (1, 0), (3, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#f8fafc")),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    flow += [t2, Spacer(1, 8)]

    if scores:
        flow.append(_bar_chart([s["indicator_name"] for s in scores], [s["ai_score"] for s in scores]))
        flow.append(Paragraph("图 1　各评价指标得分", sub_s))

    flow.append(Paragraph("二、智能核查结论", h2))
    lvl = {"pass": ("通过", "#16a34a"), "warn": ("关注", "#d97706"), "fail": ("不通过", "#dc2626")}
    crows = [["类别", "核查项", "结论", "依据"]]
    for c in checks[:26]:
        txt, _ = lvl.get(c["level"], (c["level"], ""))
        crows.append([c["kind"], Paragraph(c["title"], small), txt, Paragraph(c["detail"], small)])
    if len(crows) == 1:
        crows.append(["—", "暂无核查记录", "—", "—"])
    t3 = Table(crows, colWidths=[22 * mm, 46 * mm, 16 * mm, 84 * mm], repeatRows=1)
    t3.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a56db")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dbe3ee")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ALIGN", (2, 0), (2, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    flow += [t3, Paragraph("三、综合评语", h2),
             Paragraph(sub.get("ai_comment") or "（无）", body), Spacer(1, 6)]
    if sub.get("teacher_comment"):
        flow.append(Paragraph("教师补充意见：" + sub["teacher_comment"], body))
    flow += [Spacer(1, 16),
             Paragraph("本报告由系统自动生成，AI 评分用于教学参考，最终成绩以教师确认为准。", sub_s)]

    doc.build(flow)
    bio.seek(0)
    return bio


def build_task_pdf(task_id):
    """科目实训数据统计报表（PDF）"""
    data = task_rows(task_id)
    task = db.one("SELECT * FROM tasks WHERE id=?", (task_id,)) or {}
    font = cn_font()
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName=font, fontSize=19, leading=26, spaceAfter=4)
    body = ParagraphStyle("b", parent=ss["Normal"], fontName=font, fontSize=10, leading=16)
    sub_s = ParagraphStyle("s", parent=body, fontSize=9, alignment=1, textColor=colors.HexColor("#64748b"))

    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title="科目实训数据统计报表")
    flow = [Paragraph("科目实训数据统计报表", h1),
            Paragraph(f"实训任务：{task.get('name', '全部')}　|　"
                      f"统计时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}" , sub_s), Spacer(1, 10)]

    finals = [d["sub"]["final_score"] for d in data if d["sub"]["final_score"] is not None]
    avg = round(sum(finals) / len(finals), 1) if finals else 0
    dist = {"优秀": 0, "良好": 0, "中等": 0, "及格": 0, "不及格": 0}
    for f in finals:
        if f >= 90:
            dist["优秀"] += 1
        elif f >= 80:
            dist["良好"] += 1
        elif f >= 70:
            dist["中等"] += 1
        elif f >= 60:
            dist["及格"] += 1
        else:
            dist["不及格"] += 1
    pass_rate = round(sum(1 for f in finals if f >= 60) / len(finals) * 100, 1) if finals else 0

    flow.append(Paragraph(
        f"参评人数 <b>{len(data)}</b> 人，已出成绩 <b>{len(finals)}</b> 人，平均分 <b>{avg}</b>，"
        f"及格率 <b>{pass_rate}%</b>，最高分 <b>{max(finals) if finals else 0}</b>，"
        f"最低分 <b>{min(finals) if finals else 0}</b>。", body))
    total_n = max(1, sum(dist.values()))
    flow += [Spacer(1, 8), _bar_chart(list(dist.keys()),
                                     [round(v / total_n * 100, 1) for v in dist.values()], height=160)]
    flow += [Paragraph("图 1　成绩等级分布（占比 %）：优秀 ≥90，良好 80-89，中等 70-79，及格 60-69，不及格 &lt;60", sub_s),
             Spacer(1, 10)]

    rows = [["序号", "学号", "姓名", "AI总分", "教师评分", "最终成绩", "等级"]]
    for i, d in enumerate(data, 1):
        s = d["sub"]
        rows.append([i, s["student_no"], s["student_name"], s["ai_total"],
                     "—" if s["teacher_score"] is None else s["teacher_score"],
                     "—" if s["final_score"] is None else s["final_score"], grade(s["final_score"])])
    t = Table(rows, colWidths=[12 * mm, 30 * mm, 26 * mm, 22 * mm, 22 * mm, 24 * mm, 20 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), font), ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1a56db")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dbe3ee")),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
    ]))
    flow.append(t)
    doc.build(flow)
    bio.seek(0)
    return bio
