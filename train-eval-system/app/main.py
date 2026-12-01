"""智能实训评价系统 —— 后端入口（FastAPI）
启动：python run.py  或  uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
import json
import os
import shutil
import urllib.parse
from typing import List, Optional

from fastapi import Body, FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from . import db, evaluator, llm, parsers, reports

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATIC_DIR = os.path.join(BASE_DIR, "app", "static")

app = FastAPI(title="智能实训评价系统", version="1.0.0")
db.init_db()

# Windows 文件名非法字符与保留设备名（Linux 上同样清洗，保证跨平台一致）
_BAD_CHARS = set('<>:"/\\|?*')
_RESERVED = {"CON", "PRN", "AUX", "NUL"} | {f"COM{i}" for i in range(1, 10)} | {f"LPT{i}" for i in range(1, 10)}


def safe_filename(raw, max_len=120):
    """把用户上传的原始文件名清洗成跨平台合法的文件名。

    解决 Windows 上的三类真实故障：
      1. 文件名含 \\ / : * ? " < > | 等非法字符 → open() 抛 OSError；
      2. 文件名是 CON/PRN/NUL 等保留设备名 → 写入被系统拒绝；
      3. 文件名过长 → Windows MAX_PATH(260) 溢出。
    """
    name = os.path.basename(str(raw or "").replace("\\", "/")).strip()
    if not name:
        return "unnamed"
    stem, ext = os.path.splitext(name)

    def clean(s):
        return "".join("_" if (c in _BAD_CHARS or ord(c) < 32) else c for c in s)

    stem, ext = clean(stem).strip(" .") or "unnamed", clean(ext)
    if stem.upper() in _RESERVED:
        stem = "_" + stem
    while len(stem) + len(ext) > max_len and len(stem) > 1:
        stem = stem[:-1]
    return stem + ext


def _finalize(sub_id):
    """合成最终成绩（v1.1：教师「单指标评分」正式参与计算）。

    四种情形：
      ① 教师只填单指标          → 用教师分替换该项 AI 分后重新加权，结果即最终成绩
      ② 教师填总分 + 单指标      → 先按单指标纠偏出「调整后 AI 分」，再与教师总分融合
      ③ 教师只填总分            → 与改造前一致：AI×(1−w) + 教师×w
      ④ 教师什么都没填          → 最终成绩 = AI 总分

    调整后 AI 分写入 submissions.ai_adjusted，与原始 ai_total 并列留档，报表可对照。
    """
    sub = db.one("SELECT * FROM submissions WHERE id=?", (sub_id,))
    cfg = db.load_config()
    w = float(cfg.get("teacher_weight", 0.3))
    ai_total = sub["ai_total"]
    ts = sub["teacher_score"]

    if ai_total is None:  # 尚未智能评价，无 AI 基准
        db.run("UPDATE submissions SET final_score=?, ai_adjusted=? WHERE id=?", (None, None, sub_id))
        return None

    # ── 单指标纠偏：教师打过分的指标用教师分，未打的仍用 AI 分，重新加权 ──
    scores = db.rows("SELECT ai_score, teacher_score, weight FROM scores WHERE submission_id=?", (sub_id,))
    total_w = sum(float(s["weight"] or 0) for s in scores)
    adjusted = None
    if total_w > 0 and any(s["teacher_score"] is not None for s in scores):
        acc = 0.0
        for s in scores:
            val = s["teacher_score"] if s["teacher_score"] is not None else s["ai_score"]
            acc += float(val or 0) * float(s["weight"] or 0)
        adjusted = round(acc / total_w, 1)

    base = adjusted if adjusted is not None else ai_total
    final = base if ts is None else round(base * (1 - w) + ts * w, 1)

    db.run("UPDATE submissions SET final_score=?, ai_adjusted=? WHERE id=?", (final, adjusted, sub_id))
    return final


@app.get("/")
def index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"),
                        headers={"Cache-Control": "no-store, must-revalidate"})


# ------------------------- 总览 -------------------------
@app.get("/api/dashboard")
def dashboard(task_id: Optional[int] = None):
    subs = db.rows("SELECT * FROM submissions" + (" WHERE task_id=?" if task_id else "") + " ORDER BY id DESC",
                   (task_id,) if task_id else ())
    finals = [s["final_score"] for s in subs if s["final_score"] is not None]
    dist = {"优秀": 0, "良好": 0, "中等": 0, "及格": 0, "不及格": 0}
    for f in finals:
        dist[reports.grade(f)] += 1
    indicators = db.rows("SELECT name FROM indicators ORDER BY sort,id")
    ind_avg = []
    for ind in indicators[:8]:
        vals = [r["ai_score"] for r in db.rows(
            "SELECT ai_score FROM scores WHERE indicator_name=?", (ind["name"],))]
        if vals:
            ind_avg.append({"name": ind["name"], "avg": round(sum(vals) / len(vals), 1), "n": len(vals)})
    lvl = {"pass": 0, "warn": 0, "fail": 0}
    for r in db.rows("SELECT level, COUNT(*) n FROM checks GROUP BY level"):
        lvl[r["level"]] = r["n"]
    return {
        "tasks": db.rows("SELECT * FROM tasks ORDER BY id DESC"),
        "total_submissions": len(subs),
        "evaluated": len(finals),
        "avg_score": round(sum(finals) / len(finals), 1) if finals else 0,
        "pass_rate": round(sum(1 for f in finals if f >= 60) / len(finals) * 100, 1) if finals else 0,
        "files": db.one("SELECT COUNT(*) n FROM submission_files")["n"],
        "distribution": [{"name": k, "value": v} for k, v in dist.items()],
        "indicator_avg": ind_avg,
        "check_level": lvl,
        "recent": [{
            "id": s["id"], "student_name": s["student_name"], "student_no": s["student_no"],
            "task": (db.one("SELECT name FROM tasks WHERE id=?", (s["task_id"],)) or {}).get("name", ""),
            "status": s["status"], "ai_total": s["ai_total"], "final_score": s["final_score"],
            "created_at": s["created_at"],
        } for s in subs[:8]],
    }


# ------------------------- 实训任务 -------------------------
@app.get("/api/tasks")
def list_tasks():
    items = db.rows("SELECT * FROM tasks ORDER BY id DESC")
    for t in items:
        t["count"] = db.one("SELECT COUNT(*) n FROM submissions WHERE task_id=?", (t["id"],))["n"]
    return items


@app.post("/api/tasks")
def create_task(payload: dict = Body(...)):
    if not (payload.get("name") or "").strip():
        raise HTTPException(400, "任务名称不能为空")
    tid = db.run(
        "INSERT INTO tasks(name,course,description,requirements,rubric_id,created_at) VALUES(?,?,?,?,?,?)",
        (payload["name"].strip(), payload.get("course", ""), payload.get("description", ""),
         payload.get("requirements", ""), payload.get("rubric_id"), db.now()),
    )
    return {"id": tid}


@app.put("/api/tasks/{tid}")
def update_task(tid: int, payload: dict = Body(...)):
    db.run("UPDATE tasks SET name=?,course=?,description=?,requirements=?,rubric_id=? WHERE id=?",
           (payload.get("name", ""), payload.get("course", ""), payload.get("description", ""),
            payload.get("requirements", ""), payload.get("rubric_id"), tid))
    return {"ok": True}


@app.delete("/api/tasks/{tid}")
def delete_task(tid: int):
    for s in db.rows("SELECT id FROM submissions WHERE task_id=?", (tid,)):
        _purge_submission(s["id"])
    db.run("DELETE FROM tasks WHERE id=?", (tid,))
    return {"ok": True}


def _purge_submission(sid):
    """删除成果及其评价与原始文件；文件删除失败不影响数据一致性"""
    for t in ("scores", "checks", "submission_files"):
        db.run(f"DELETE FROM {t} WHERE submission_id=?", (sid,))
    db.run("DELETE FROM submissions WHERE id=?", (sid,))
    folder = os.path.join(db.UPLOAD_DIR, str(sid))
    if os.path.isdir(folder):
        # 逐文件清理；任何异常（含被安全软件/策略拦截）都不影响接口返回
        try:
            for name in os.listdir(folder):
                try:
                    os.remove(os.path.join(folder, name))
                except BaseException:
                    pass
            os.rmdir(folder)
        except BaseException:
            pass


# ------------------------- 评价指标（自定义 + 权重） -------------------------
@app.get("/api/rubrics")
def list_rubrics():
    out = []
    for r in db.rows("SELECT * FROM rubrics ORDER BY id"):
        r["indicators"] = db.rows("SELECT * FROM indicators WHERE rubric_id=? ORDER BY sort,id", (r["id"],))
        r["sum_weight"] = round(sum(i["weight"] for i in r["indicators"]), 2)
        out.append(r)
    return out


@app.post("/api/rubrics")
def create_rubric(payload: dict = Body(...)):
    inds = payload.get("indicators") or []
    if not inds:
        raise HTTPException(400, "至少需要一个评价指标")
    rid = db.run("INSERT INTO rubrics(name,created_at) VALUES(?,?)",
                 (payload.get("name", "自定义指标").strip() or "自定义指标", db.now()))
    for i, ind in enumerate(inds):
        db.run("INSERT INTO indicators(rubric_id,name,weight,descr,sort) VALUES(?,?,?,?,?)",
               (rid, ind["name"], float(ind.get("weight") or 0), ind.get("descr", ""), i))
    return {"id": rid}


@app.put("/api/rubrics/{rid}")
def update_rubric(rid: int, payload: dict = Body(...)):
    inds = payload.get("indicators") or []
    if not inds:
        raise HTTPException(400, "至少需要一个评价指标")
    db.run("UPDATE rubrics SET name=? WHERE id=?", (payload.get("name", "评价指标"), rid))
    db.run("DELETE FROM indicators WHERE rubric_id=?", (rid,))
    for i, ind in enumerate(inds):
        db.run("INSERT INTO indicators(rubric_id,name,weight,descr,sort) VALUES(?,?,?,?,?)",
               (rid, ind["name"], float(ind.get("weight") or 0), ind.get("descr", ""), i))
    return {"ok": True}


@app.delete("/api/rubrics/{rid}")
def delete_rubric(rid: int):
    n = db.one("SELECT COUNT(*) n FROM tasks WHERE rubric_id=?", (rid,))["n"]
    if n:
        raise HTTPException(400, "该指标体系已被实训任务引用，无法删除")
    db.run("DELETE FROM indicators WHERE rubric_id=?", (rid,))
    db.run("DELETE FROM rubrics WHERE id=?", (rid,))
    return {"ok": True}


# ------------------------- 成果上传与解析 -------------------------
@app.post("/api/submissions")
async def create_submission(
    task_id: int = Form(...),
    student_name: str = Form(""),
    student_no: str = Form(""),
    files: List[UploadFile] = File(default=[]),
):
    task = db.one("SELECT * FROM tasks WHERE id=?", (task_id,))
    if not task:
        raise HTTPException(400, "实训任务不存在")
    if not files:
        raise HTTPException(400, "请至少上传一个成果文件")
    sid = db.run(
        "INSERT INTO submissions(task_id,student_name,student_no,status,created_at) VALUES(?,?,?,?,?)",
        (task_id, student_name.strip(), student_no.strip(), "uploaded", db.now()),
    )
    folder = os.path.join(db.UPLOAD_DIR, str(sid))
    os.makedirs(folder, exist_ok=True)
    texts = []
    for uf in files:
        name = safe_filename(uf.filename)
        stored = os.path.join(folder, name)
        n = 1
        while os.path.exists(stored):
            base, ext = os.path.splitext(name)
            stored = os.path.join(folder, f"{base}_{n}{ext}")
            n += 1
        with open(stored, "wb") as f:
            shutil.copyfileobj(uf.file, f)
        text, meta = parsers.parse_file(stored, os.path.basename(stored))
        db.run("INSERT INTO submission_files(submission_id,filename,ext,size,chars,stored,preview) "
               "VALUES(?,?,?,?,?,?,?)",
               (sid, os.path.basename(stored), meta.get("ext", ""), meta.get("size", 0),
                meta.get("chars", 0), stored, text[:60000]))
        texts.append(f"\n===== 文件：{os.path.basename(stored)} =====\n{text}")
    db.run("UPDATE submissions SET content_text=?, status='parsed' WHERE id=?",
           ("".join(texts)[:200000], sid))
    return {"id": sid, "files": len(files)}


@app.get("/api/submissions")
def list_submissions(task_id: Optional[int] = None, status: Optional[str] = None, q: Optional[str] = None):
    where, args = [], []
    if task_id:
        where.append("s.task_id=?")
        args.append(task_id)
    if status == "pending":
        where.append("s.status<>'evaluated'")
    elif status == "done":
        where.append("s.status='evaluated'")
    if q:
        where.append("(s.student_name LIKE ? OR s.student_no LIKE ?)")
        args += [f"%{q}%", f"%{q}%"]
    sql = ("SELECT s.*, t.name task_name FROM submissions s LEFT JOIN tasks t ON t.id=s.task_id"
           + (" WHERE " + " AND ".join(where) if where else "") + " ORDER BY s.id DESC")
    items = db.rows(sql, tuple(args))
    for s in items:
        s["file_count"] = db.one("SELECT COUNT(*) n FROM submission_files WHERE submission_id=?", (s["id"],))["n"]
        s["grade"] = reports.grade(s["final_score"])
    return items


@app.get("/api/submissions/{sid}")
def get_submission(sid: int):
    sub = db.one("SELECT * FROM submissions WHERE id=?", (sid,))
    if not sub:
        raise HTTPException(404, "成果不存在")
    sub["files"] = db.rows("SELECT id,filename,ext,size,chars FROM submission_files WHERE submission_id=?", (sid,))
    sub["scores"] = db.rows("SELECT * FROM scores WHERE submission_id=? ORDER BY id", (sid,))
    sub["checks"] = db.rows("SELECT * FROM checks WHERE submission_id=? ORDER BY id", (sid,))
    sub["task"] = db.one("SELECT * FROM tasks WHERE id=?", (sub["task_id"],))
    # 前端「教师评分」页签需要实时试算「调整后 AI 分」，因此一并返回当前教师权重
    sub["teacher_weight"] = float(db.load_config().get("teacher_weight", 0.3))
    try:
        sub["analysis"] = json.loads(sub["step_check"]) if sub["step_check"] else None
    except Exception:
        sub["analysis"] = None
    sub.pop("content_text", None)
    return sub


@app.get("/api/submissions/{sid}/text")
def get_submission_text(sid: int):
    sub = db.one("SELECT content_text FROM submissions WHERE id=?", (sid,))
    if not sub:
        raise HTTPException(404, "成果不存在")
    return {"text": (sub["content_text"] or "")[:20000]}


@app.post("/api/submissions/{sid}/evaluate")
def evaluate_submission(sid: int):
    sub = db.one("SELECT * FROM submissions WHERE id=?", (sid,))
    if not sub:
        raise HTTPException(404, "成果不存在")
    result = evaluator.evaluate(sub)
    # 重新评价时保留教师已打的单指标分（教师判断不应因重跑 AI 而丢失）
    prev_teacher = {r["indicator_name"]: r["teacher_score"] for r in db.rows(
        "SELECT indicator_name, teacher_score FROM scores WHERE submission_id=?", (sid,))}
    db.run("DELETE FROM scores WHERE submission_id=?", (sid,))
    db.run("DELETE FROM checks WHERE submission_id=?", (sid,))
    for s in result["scores"]:
        db.run("INSERT INTO scores(submission_id,indicator_id,indicator_name,weight,ai_score,"
               "teacher_score,reason) VALUES(?,?,?,?,?,?,?)",
               (sid, s["indicator_id"], s["indicator_name"], s["weight"], s["ai_score"],
                prev_teacher.get(s["indicator_name"]), s["reason"]))
    for c in result["checks"]:
        db.run("INSERT INTO checks(submission_id,kind,title,level,detail) VALUES(?,?,?,?,?)",
               (sid, c["kind"], c["title"], c["level"], c["detail"]))
    db.run("UPDATE submissions SET status='evaluated', ai_total=?, ai_comment=?, step_check=?, "
           "engine=?, model=?, evaluated_at=? WHERE id=?",
           (result["ai_total"], result["comment"], json.dumps(result["step_json"], ensure_ascii=False),
            result["engine"], result["model"], db.now(), sid))
    final = _finalize(sid)
    after = db.one("SELECT ai_total, ai_adjusted, teacher_score, final_score FROM submissions WHERE id=?", (sid,)) or {}
    return {"engine": result["engine"], "model": result["model"], "ai_total": result["ai_total"],
            "ai_adjusted": after.get("ai_adjusted"),
            "final_score": final, "comments": result["comment"],
            "llm_error": result["step_json"].get("features", {}).get("llm_error", "")}


@app.post("/api/submissions/batch-evaluate")
def batch_evaluate(payload: dict = Body(...)):
    """批量智能评价：传 ids，或传 task_id 表示评价该任务下所有待评成果"""
    ids = [int(i) for i in (payload.get("ids") or [])]
    if not ids and payload.get("task_id"):
        rows = db.rows("SELECT id FROM submissions WHERE task_id=? AND status<>'evaluated'",
                       (payload["task_id"],))
        ids = [r["id"] for r in rows]
    ids = ids[:50]
    results = []
    for sid in ids:
        try:
            r = evaluate_submission(sid)
            results.append({"id": sid, "ok": True, "ai_total": r["ai_total"],
                            "engine": r["engine"], "final_score": r["final_score"]})
        except Exception as e:
            results.append({"id": sid, "ok": False, "error": f"{type(e).__name__}: {e}"[:200]})
    return {"count": len(results), "ok_count": sum(1 for x in results if x["ok"]), "results": results}


@app.post("/api/submissions/{sid}/teacher")
def teacher_score(sid: int, payload: dict = Body(...)):
    """教师主观评分：总评分 + 单指标评分。

    单指标评分会参与最终成绩计算（替换该项 AI 分后重新加权），只填总分则沿用原融合规则。
    """
    if not db.one("SELECT id FROM submissions WHERE id=?", (sid,)):
        raise HTTPException(404, "成果不存在")

    def _clamp(v):
        if v is None or v == "":
            return None
        return max(0.0, min(100.0, float(v)))

    ts = _clamp(payload.get("teacher_score"))
    db.run("UPDATE submissions SET teacher_score=?, teacher_comment=? WHERE id=?",
           (ts, payload.get("teacher_comment", ""), sid))
    for item in payload.get("indicators") or []:
        db.run("UPDATE scores SET teacher_score=? WHERE submission_id=? AND indicator_name=?",
               (_clamp(item.get("score")), sid, item.get("name")))

    final = _finalize(sid)
    after = db.one("SELECT ai_total, ai_adjusted, teacher_score FROM submissions WHERE id=?", (sid,)) or {}
    return {
        "ok": True,
        "final_score": final,
        "ai_total": after.get("ai_total"),
        "ai_adjusted": after.get("ai_adjusted"),   # 单指标纠偏后的 AI 分（未纠偏则为 null）
        "teacher_score": after.get("teacher_score"),
        "adjusted": after.get("ai_adjusted") is not None,
    }


@app.delete("/api/submissions/{sid}")
def delete_submission(sid: int):
    _purge_submission(sid)
    return {"ok": True}


# ------------------------- 报表导出 -------------------------
def _download(buf, filename, mime):
    quoted = urllib.parse.quote(filename)
    return StreamingResponse(buf, media_type=mime, headers={
        "Content-Disposition": f"attachment; filename=\"{quoted}\"; filename*=UTF-8''{quoted}"
    })


@app.get("/api/report/excel")
def export_excel(task_id: Optional[int] = None):
    buf = reports.build_excel(task_id)
    name = f"实训评价汇总表_{db.now()[:10]}.xlsx"
    return _download(buf, name, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.get("/api/report/pdf/{sid}")
def export_pdf(sid: int):
    buf = reports.build_pdf(sid)
    if not buf:
        raise HTTPException(404, "成果不存在")
    sub = db.one("SELECT student_name,student_no FROM submissions WHERE id=?", (sid,))
    name = f"实训评价报告_{sub['student_name'] or sub['student_no'] or sid}.pdf"
    return _download(buf, name, "application/pdf")


@app.get("/api/report/task-pdf")
def export_task_pdf(task_id: int = Query(...)):
    buf = reports.build_task_pdf(task_id)
    return _download(buf, f"科目实训统计报表_{db.now()[:10]}.pdf", "application/pdf")


# ------------------------- 系统设置 -------------------------
@app.get("/api/llm/providers")
def llm_providers():
    """常见大模型服务商预设，前端「系统设置」可一键填充"""
    return {
        "providers": llm.PROVIDERS,
        "env_overrides": sorted(k for k in db.ENV_OVERRIDES if os.environ.get(k)),
        "env_names": sorted(db.ENV_OVERRIDES.keys()),
    }


@app.get("/api/settings")
def get_settings():
    cfg = db.load_config()
    cfg["api_key_set"] = bool(cfg.get("api_key"))
    cfg["api_key"] = ("*" * 8 + cfg["api_key"][-4:]) if cfg.get("api_key") else ""
    # 标出哪些字段来自环境变量（服务器部署时更直观）
    cfg["from_env"] = sorted(k for k in db.ENV_OVERRIDES if os.environ.get(k))
    return cfg


@app.post("/api/settings")
def save_settings(payload: dict = Body(...)):
    old = db.load_config()
    if not payload.get("api_key") or set(payload["api_key"]) <= {"*"}:
        payload["api_key"] = old.get("api_key", "")
    if payload.get("api_key", "").startswith("*") and len(payload["api_key"]) > 8:
        payload["api_key"] = old.get("api_key", "")
    db.save_config(payload)
    return {"ok": True}


@app.post("/api/settings/test")
def test_settings(payload: dict = Body(default={})):
    cfg = db.load_config()
    if payload.get("base_url"):
        cfg.update({k: payload[k] for k in ("base_url", "model", "temperature", "timeout") if k in payload})
        if payload.get("api_key") and not payload["api_key"].startswith("*"):
            cfg["api_key"] = payload["api_key"]
    ok, msg = llm.test_connection(cfg)
    return {"ok": ok, "message": msg}


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.exception_handler(HTTPException)
def http_err(request, exc):
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
