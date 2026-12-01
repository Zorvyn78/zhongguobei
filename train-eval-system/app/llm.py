"""大模型接入层：兼容 OpenAI 协议（DeepSeek / 通义千问 / 豆包 / 智谱 / vLLM / Ollama 均可）
未配置密钥或调用失败时自动降级为本地规则引擎，保证系统可离线演示。

密钥来源优先级：环境变量 TRAINEVAL_API_KEY > data/config.json 中的 api_key
（推荐服务器部署用环境变量，避免密钥随数据库/配置一起被提交或备份泄露）
"""
import json
import os
import re
import urllib.error
import urllib.request

from . import db

# 常见服务商预设，供前端「系统设置」下拉选择（全部走标准 OpenAI 协议）
PROVIDERS = [
    {"id": "deepseek", "name": "DeepSeek 深度求索", "base_url": "https://api.deepseek.com/v1",
     "model": "deepseek-chat", "vision_model": "", "key_url": "https://platform.deepseek.com/api_keys",
     "note": "性价比高，中文能力强，推荐首选"},
    {"id": "dashscope", "name": "通义千问（阿里云百炼）", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
     "model": "qwen-plus", "vision_model": "qwen-vl-max", "key_url": "https://bailian.console.aliyun.com/",
     "note": "有免费额度，qwen-vl-max 支持界面截图识别"},
    {"id": "zhipu", "name": "智谱 GLM", "base_url": "https://open.bigmodel.cn/api/paas/v4",
     "model": "glm-4-flash", "vision_model": "glm-4v-flash", "key_url": "https://open.bigmodel.cn/usercenter/apikeys",
     "note": "glm-4-flash 免费额度大，适合演示"},
    {"id": "doubao", "name": "豆包（火山方舟）", "base_url": "https://ark.cn-beijing.volces.com/api/v3",
     "model": "doubao-pro-32k", "vision_model": "doubao-vision-lite", "key_url": "https://console.volcengine.com/ark",
     "note": "需先在方舟控制台创建推理接入点（endpoint id 填到模型名）"},
    {"id": "moonshot", "name": "Kimi（月之暗面）", "base_url": "https://api.moonshot.cn/v1",
     "model": "moonshot-v1-8k", "vision_model": "moonshot-v1-8k-vision-preview",
     "key_url": "https://platform.moonshot.cn/console/api-keys", "note": "长文档解析友好"},
    {"id": "ollama", "name": "Ollama（本机离线）", "base_url": "http://127.0.0.1:11434/v1",
     "model": "qwen2.5:7b", "vision_model": "llava:7b", "key_url": "https://ollama.com/",
     "note": "完全离线、零成本，符合赛题「本地大模型」要求；api_key 随便填如 ollama"},
    {"id": "vllm", "name": "vLLM / 内网自建", "base_url": "http://127.0.0.1:8000/v1",
     "model": "自定义", "vision_model": "", "key_url": "",
     "note": "龙芯内网部署时填实际 IP 与端口"},
]


def explain_error(e):
    """把底层异常翻译成人能看懂、能照着修的中文提示（Windows 部署排障高频场景）"""
    if isinstance(e, urllib.error.HTTPError):
        detail = ""
        try:
            detail = e.read().decode("utf-8", "ignore")[:200]
        except Exception:
            pass
        table = {
            400: "请求参数有误（模型名或消息格式不被接受）",
            401: "API Key 无效或已过期，请重新复制完整 Key",
            403: "该 Key 无权访问此模型，请确认已开通对应模型权限",
            404: "接口地址错误：Base URL 或模型名不存在，检查是否漏写 /v1",
            429: "触发限流或额度用尽，请稍后重试或更换 Key",
            500: "服务端内部错误，通常稍后重试即可",
            502: "网关错误，服务商侧不稳定，稍后重试",
            503: "服务暂不可用（常出现在高峰或维护期）",
        }
        msg = table.get(e.code, f"HTTP {e.code}")
        return f"{msg}（HTTP {e.code}）{('：' + detail) if detail else ''}"
    if isinstance(e, urllib.error.URLError):
        reason = getattr(e, "reason", e)
        text = str(reason)
        if "timed out" in text.lower() or "timeout" in text.lower():
            return "连接超时：网络不可达或被防火墙拦截，可调大超时时间（系统设置→超时）"
        if "certificate" in text.lower() or "ssl" in text.lower():
            return "SSL 证书校验失败：公司代理/抓包工具导致，或系统时间不正确"
        if "refused" in text.lower():
            return "连接被拒绝：本地 Ollama/vLLM 服务未启动，或 Base URL 端口写错"
        return f"网络错误：{text}"
    if isinstance(e, TimeoutError):
        return "连接超时：大模型响应过慢，可调大超时时间或换更小的模型"
    if isinstance(e, KeyError):
        return f"响应格式异常，缺少字段 {e}：可能是 Base URL 指向了非 OpenAI 协议的服务"
    return f"{type(e).__name__}: {e}"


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
    if not cfg.get("base_url"):
        return False, "未填写 Base URL（如 https://api.deepseek.com/v1）"
    if not cfg.get("api_key"):
        return False, "未填写 API Key"
    if not cfg.get("model"):
        return False, "未填写模型名（如 deepseek-chat、qwen-plus）"
    try:
        out = chat([{"role": "user", "content": "只回复两个字：正常"}], cfg,
                   timeout=max(10, min(int(cfg.get("timeout") or 20), 30)))
        return True, "连通正常：" + (out or "").strip()[:40]
    except Exception as e:
        return False, explain_error(e)
