"""多格式实训成果解析：Word / PDF / 代码 / 文本 / 截图"""
import os
import re
import struct

CODE_EXT = {".py", ".java", ".js", ".ts", ".c", ".cpp", ".h", ".cs", ".go", ".php", ".sql", ".html", ".css", ".vue", ".json", ".xml", ".yml", ".yaml", ".sh", ".bat"}
TEXT_EXT = {".txt", ".md", ".markdown", ".csv", ".log"}
DOC_EXT = {".docx"}
PDF_EXT = {".pdf"}
IMG_EXT = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp"}


def image_size(path):
    """不依赖 PIL 读取 PNG/JPEG/GIF 宽高"""
    try:
        with open(path, "rb") as f:
            head = f.read(26)
            if head[:8] == b"\x89PNG\r\n\x1a\n":
                w, h = struct.unpack(">II", head[16:24])
                return int(w), int(h)
            f.seek(0)
            data = f.read()
            if data[:2] == b"\xff\xd8":
                i = 2
                while i < len(data) - 9:
                    if data[i] != 0xFF:
                        i += 1
                        continue
                    m = data[i + 1]
                    if m in (0xC0, 0xC1, 0xC2, 0xC3):
                        h, w = struct.unpack(">HH", data[i + 5:i + 9])
                        return int(w), int(h)
                    seg = struct.unpack(">H", data[i + 2:i + 4])[0]
                    i += 2 + seg
            if data[:6] in (b"GIF87a", b"GIF89a"):
                w, h = struct.unpack("<HH", data[6:10])
                return int(w), int(h)
            if data[:2] == b"BM":
                w, h = struct.unpack("<ii", data[18:26])
                return abs(int(w)), abs(int(h))
    except Exception:
        pass
    return None


def read_docx(path):
    from docx import Document

    doc = Document(path)
    lines = []
    for p in doc.paragraphs:
        t = (p.text or "").strip()
        if not t:
            continue
        style = (p.style.name or "").lower()
        if style.startswith("heading") or style.startswith("标题"):
            lines.append(f"[{'#' * min(3, _heading_level(style))}] {t}")
        else:
            lines.append(t)
    for ti, table in enumerate(doc.tables):
        lines.append(f"【表格{ti + 1}】")
        for row in table.rows[:20]:
            cells = [c.text.strip().replace("\n", " ") for c in row.cells]
            lines.append(" | ".join(cells))
    return "\n".join(lines), {"tables": len(doc.tables), "paragraphs": len(doc.paragraphs)}


def _heading_level(style):
    m = re.search(r"(\d)", style)
    return int(m.group(1)) if m else 1


def read_pdf(path):
    from pypdf import PdfReader

    reader = PdfReader(path)
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    return "\n".join(pages), {"pages": len(reader.pages)}


def read_text(path):
    for enc in ("utf-8", "utf-8-sig", "gbk", "gb18030", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as f:
                return f.read(), {}
        except UnicodeDecodeError:
            continue
    return "", {}


def parse_file(path, filename):
    """返回 (文本, 元信息)"""
    ext = os.path.splitext(filename)[1].lower()
    size = os.path.getsize(path)
    meta = {"ext": ext, "size": size, "kind": "other"}
    try:
        if ext in DOC_EXT:
            text, extra = read_docx(path)
            meta.update(extra)
            meta["kind"] = "doc"
        elif ext in PDF_EXT:
            text, extra = read_pdf(path)
            meta.update(extra)
            meta["kind"] = "pdf"
        elif ext in IMG_EXT:
            wh = image_size(path)
            meta["kind"] = "image"
            if wh:
                meta["width"], meta["height"] = wh
            text = f"【界面操作截图】{filename}，分辨率 {wh[0]}x{wh[1]}px" if wh else f"【界面操作截图】{filename}"
        elif ext in CODE_EXT:
            text, _ = read_text(path)
            meta["kind"] = "code"
            meta["code_lines"] = sum(1 for ln in text.splitlines() if ln.strip())
        else:
            text, _ = read_text(path)
            meta["kind"] = "text"
    except Exception as e:  # 解析失败不影响上传
        text = ""
        meta["error"] = f"{type(e).__name__}: {e}"
    meta["chars"] = len(text)
    return text, meta


def summarize_code(text):
    """代码质量静态特征（用于无大模型时的兜底评分，也作为大模型输入的结构化线索）"""
    lines = [ln for ln in text.splitlines() if ln.strip()]
    n = len(lines)
    if n == 0:
        return {}
    # 注释行：覆盖 Python(#) / Java·JS·C·C++(//  /*) / SQL(--) 等常见风格
    comment = sum(1 for ln in lines if ln.strip().startswith(
        ("#", "//", "/*", "*", "--", "-- ", '"""', "\'\'\'")))

    # 函数/类定义：按语言风格多模式匹配后按行首位置去重，覆盖 Python/Java/JS/Go/C/C++
    pat_def = r"^\s*(?:def|class|function|fn|func)\s+\w+"                                   # Python / JS / Go
    pat_mod = r"^\s*(?:public|private|protected|static|final|abstract|synchronized|override)\s+[^;=){}\n]*\w+\s*\("   # Java / C# 修饰符
    pat_c = r"^\s*(?![/*#\s])(?:[A-Za-z_][\w:<>,]*[\s\*&]+)+[*&]*\w+\s*\([^;{}]*\)\s*(?:const\s*)?(?:\{|:|$)"     # C / C++ 返回类型 函数名(
    func_pos = set()
    for pat in (pat_def, pat_mod, pat_c):
        for m in re.finditer(pat, text, re.M):
            func_pos.add(m.start())
    funcs = len(func_pos)

    branches = len(re.findall(r"\b(if|elif|else if|for|while|switch|case|try|except|catch)\b", text))
    todos = len(re.findall(r"\b(TODO|FIXME|XXX|待实现|未实现)\b", text, re.I))
    debug = len(re.findall(
        r"\b(?:print|println|printf|sprintf|fprintf|snprintf|cout|cerr|clog|echo|var_dump"
        r"|console\.log|System\.out\.println)\b\s*(?:<<|\()",
        text))
    return {
        "总行数": n,
        "注释行数": comment,
        "注释率": round(comment / n, 3),
        "函数类数量": funcs,
        "分支语句数": branches,
        "TODO数": todos,
        "调试输出数": debug,
    }


def summarize_doc(text):
    """文档规范性静态特征"""
    if not text.strip():
        return {}
    heads = re.findall(r"^\[(#+)\]\s*(.+)$", text, re.M)
    numbered = re.findall(r"^\s*(?:\d+[\.、)]|[一二三四五六七八九十]+[、.])", text, re.M)
    keywords = ["需求", "设计", "测试", "结论", "总结", "架构", "数据库", "接口", "部署", "追溯"]
    hit = [k for k in keywords if k in text]
    return {
        "字符数": len(text),
        "标题数": len(heads),
        "编号条目数": len(numbered),
        "章节关键词覆盖": hit,
        "含表格": "【表格" in text,
    }
