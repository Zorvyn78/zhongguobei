"""大模型接入层：兼容 OpenAI 协议（DeepSeek / 通义千问 / 豆包 / 智谱 / vLLM / Ollama 均可）
未配置密钥或调用失败时自动降级为本地规则引擎，保证系统可离线演示。"""
import json
import os
import re
import urllib.error
import urllib.request

from . import db


def chat(messages, cfg=None, temperature=None, timeout=None, model=None):
    cfg = cfg or db.load_config()
    url = cfg["base_url"].rstrip("/")
    if not url.endswith("/chat/completions"):
        url += "/chat/completions"
    body = {
        "model": model or cfg["model"],
        "messages": messages,
        "temperature": cfg.get("temperature", 0.2) if temperature is None else temperature,
        "stream": False,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {cfg.get('api_key', '')}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout or cfg.get("timeout", 60)) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return data["choices"][0]["message"]["content"]


def extract_json(text):
    """从大模型输出中稳健地抠出 JSON"""
    if not text:
        return None
    text = text.strip()
    text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
    try:
        return json.loads(text)
    except Exception:
        pass
    for pat in (r"\{[\s\S]*\}", r"\[[\s\S]*\]"):
        m = re.search(pat, text)
        if m:
            try:
                return json.loads(m.group(0))
            except Exception:
                continue
    return None


def describe_image(path, cfg, model=None):
    """视觉大模型识别界面截图（OpenAI 多模态消息格式），失败返回空串"""
    import base64

    try:
        if not os.path.exists(path) or os.path.getsize(path) > 6 * 1024 * 1024:
            return ""
        mime = "image/png" if path.lower().endswith(".png") else "image/jpeg"
        with open(path, "rb") as f:
            b64 = base64.b64encode(f.read()).decode()
        prompt = ("这是一张软件实训成果中的界面操作截图。请用不超过 120 字说明："
                  "①界面类型与主要功能区域；②截图中可见的功能点（如增删改查、检索、图表、登录等）；"
                  "③能否看出操作步骤。若画面无法识别请直接说明。")
        messages = [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
            ],
        }]
        return (chat(messages, cfg, temperature=0.1, model=model) or "").strip()[:400]
    except Exception:
        return ""


def test_connection(cfg):
    if not cfg.get("api_key"):
        return False, "未填写 API Key"
    try:
        out = chat([{"role": "user", "content": "只回复两个字：正常"}], cfg, timeout=20)
        return True, (out or "").strip()[:40]
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "ignore")[:200]
        return False, f"HTTP {e.code}: {detail}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
