"""Provider profiles and roundtable selection shared by the GUI and CLI."""

from ipaddress import ip_address
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from urllib.parse import urlsplit


CONFIG_PATH = Path.home() / ".llm-council" / "providers.json"
PROTOCOLS = {
    "openai": "OpenAI Chat Completions",
    "anthropic": "Anthropic Messages",
    "gemini": "Gemini GenerateContent",
}
BUILTINS = {
    "deepseek": ("DeepSeek", "https://api.deepseek.com", "openai", "DEEPSEEK_API_KEY"),
    "ark": ("火山方舟", "https://ark.cn-beijing.volces.com/api/v3", "openai", "ARK_API_KEY"),
    "claude": ("Claude", "https://api.anthropic.com/v1", "anthropic", "ANTHROPIC_API_KEY"),
}
DEFAULT_MODELS = {"deepseek": "deepseek-flash", "ark": "doubao-seed-2-1-pro-260915", "claude": ""}
PROVIDER_ID = re.compile(r"[a-z][a-z0-9-]{0,39}")


def loopback(host):
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def base_url(value):
    if not isinstance(value, str):
        raise ValueError("请填写有效的 API Base URL。")
    value = value.strip().rstrip("/")
    try:
        parts = urlsplit(value)
        parts.port
    except ValueError:
        raise ValueError("请检查 API 地址和端口。") from None
    host = parts.hostname
    if (not host or parts.username is not None or parts.query or parts.fragment
            or any(char.isspace() or ord(char) < 32 for char in value) or "\\" in value
            or parts.path.endswith(("/chat/completions", "/messages", "/model", "/models"))
            or (parts.scheme != "https" and not (parts.scheme == "http" and loopback(host)))):
        raise ValueError("请填写 HTTPS Base URL，例如 https://gateway.example/v1。本机服务可用 HTTP。")
    return parts._replace(netloc=parts.netloc.lower()).geturl()


def model_id(value):
    if not isinstance(value, str) or not value.strip() or any(char.isspace() for char in value.strip()):
        raise ValueError("请输入不含空格的模型 ID。")
    return value.strip()


def validate_profile(provider, raw):
    if provider == "codex" or not PROVIDER_ID.fullmatch(provider):
        raise ValueError("供应商 ID 需以小写字母开头，可使用小写字母、数字和连字符。")
    name = raw["name"].strip()
    if not name:
        raise ValueError("请输入供应商显示名称。")
    protocol = raw["protocol"]
    if protocol not in PROTOCOLS:
        raise ValueError("请选择 API 协议。")
    address = base_url(raw["base_url"])
    direct = raw.get("direct", False)
    if not isinstance(direct, bool):
        raise ValueError("直连设置无效。")
    models = {}
    for entry in raw["models"]:
        mid = model_id(entry["id"])
        if not isinstance(entry["enabled"], bool) or mid in models:
            raise ValueError("模型 ID 重复或参与状态无效。")
        models[mid] = {"id": mid, "enabled": entry["enabled"]}
    return {"name": name, "base_url": address, "protocol": protocol, "direct": direct,
            "models": list(models.values())}


def member_id(provider, model):
    return f"{provider}:{model}"


def active_members(config):
    return {
        member_id(provider, model["id"]): (provider, profile, model["id"])
        for provider, profile in config["providers"].items()
        for model in profile["models"] if model["enabled"]
    }


def validate_config(profiles, chairman):
    providers = {provider: validate_profile(provider, raw) for provider, raw in profiles.items()}
    config = {"version": 2, "providers": providers, "chairman": chairman}
    if chairman != "codex" and chairman not in active_members(config):
        raise ValueError("主席必须是当前参与圆桌的模型。")
    return config


def from_legacy(data):
    gateway = data.get("ark_gateway") or {}
    profiles = {}
    for provider, (name, address, protocol, _) in BUILTINS.items():
        old_model = data["models"].get(provider, "")
        direct = False
        if provider == "ark" and gateway.get("base_url"):
            address = gateway["base_url"]
            direct = gateway.get("direct", False)
        profiles[provider] = {
            "name": name, "base_url": address, "protocol": protocol, "direct": direct,
            "models": [{"id": old_model, "enabled": True}] if old_model else [],
        }
    chair = data["chairman"]
    if chair != "codex":
        chair = member_id(chair, data["models"][chair])
    return validate_config(profiles, chair)


def read_config(path=CONFIG_PATH):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        data = {"models": DEFAULT_MODELS, "chairman": "codex"}
    except (OSError, ValueError):
        raise ValueError("无法读取配置文件。") from None
    try:
        if "version" not in data:
            return from_legacy(data)
        if data["version"] != 2:
            raise ValueError("配置文件版本不受支持。")
        return validate_config(data["providers"], data["chairman"])
    except (AttributeError, TypeError, KeyError):
        raise ValueError("配置文件格式无效。") from None


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, suffix=".tmp", delete=False) as file:
            pending = Path(file.name)
            json.dump(data, file, ensure_ascii=False, indent=2)
            file.write("\n")
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
