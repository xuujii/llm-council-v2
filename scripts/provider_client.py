"""Chat requests and model catalogue discovery for configured API endpoints."""

import json
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from model_config import BUILTINS


ANTHROPIC_VERSION = "2026-10-21"


class RefuseRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def request_json(profile, key, path, payload=None, *, timeout=90):
    protocol = profile["protocol"]
    headers = {"Accept": "application/json"}
    if protocol == "anthropic":
        headers["anthropic-version"] = ANTHROPIC_VERSION
    if key:
        if protocol == "anthropic":
            headers["x-api-key"] = key
        elif protocol == "gemini":
            headers["x-goog-api-key"] = key
        else:
            headers["Authorization"] = f"Bearer {key}"
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handlers = [RefuseRedirects()]
    if profile["direct"]:
        handlers.append(ProxyHandler({}))
    try:
        request = Request(profile["base_url"] + path, data=body, headers=headers)
        with build_opener(*handlers).open(request, timeout=timeout) as response:
            return json.load(response)
    except HTTPError as error:
        error.close()
        raise ValueError(f"API 返回 HTTP {error.code}") from None
    except (URLError, OSError):
        raise ValueError("无法连接 API，或请求已超时。") from None
    except (ValueError, UnicodeError):
        raise ValueError("API 未返回有效 JSON。") from None


def complete(provider, profile, model, key, instruction, content, max_tokens):
    protocol = profile["protocol"]
    message = {"role": "user", "content": content}
    try:
        if protocol == "anthropic":
            data = request_json(profile, key, "/messages", {
                "model": model, "max_tokens": max_tokens, "system": instruction, "messages": [message],
            })
            finish = data.get("stop_reason")
            answer = "\n".join(block["text"] for block in data["content"] if block["type"] == "text")
        elif protocol == "gemini":
            name = quote(model.removeprefix("models/"), safe="")
            data = request_json(profile, key, f"/models/{name}:generateContent", {
                "systemInstruction": {"parts": [{"text": instruction}]},
                "contents": [{"role": "user", "parts": [{"text": content}]}],
                "generationConfig": {"maxOutputTokens": max_tokens},
            })
            candidate = data["candidates"][0]
            finish = candidate.get("finishReason")
            answer = "\n".join(part["text"] for part in candidate["content"]["parts"]
                               if "text" in part and not part.get("thought"))
        else:
            payload = {"model": model, "max_tokens": max_tokens,
                       "messages": [{"role": "system", "content": instruction}, message]}
            if provider == "deepseek" and profile["base_url"] == BUILTINS["deepseek"][1]:
                payload["thinking"] = {"type": "disabled"}
            data = request_json(profile, key, "/chat/completions", payload)
            choice = data["choices"][0]
            finish = choice.get("finish_reason")
            answer = choice["message"]["content"]
    except (AttributeError, KeyError, IndexError, TypeError):
        raise ValueError("API 返回的格式与所选协议不匹配。") from None
    if finish in {"length", "max_tokens", "MAX_TOKENS"}:
        raise ValueError("模型回答达到输出长度上限。")
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("模型返回了空回答。")
    return answer.strip()


def list_models(profile, key):
    protocol = profile["protocol"]
    query = ""
    seen_pages = set()
    models = {}
    while True:
        data = request_json(profile, key, "/models" + query, timeout=15)
        if isinstance(data, list):
            items = data
            data = {}
        elif isinstance(data, dict):
            items = data.get("models" if protocol == "gemini" else "data", data.get("models", []))
        else:
            raise ValueError("模型目录响应格式无效。")
        if not isinstance(items, list):
            raise ValueError("模型目录响应格式无效。")
        for item in items:
            if isinstance(item, str):
                name = item
            elif isinstance(item, dict):
                if protocol == "gemini" and "generateContent" not in (item.get("supportedGenerationMethods") or []):
                    continue
                name = item.get("id") or item.get("name")
            else:
                continue
            if isinstance(name, str) and name.strip() and not any(char.isspace() for char in name):
                models[name] = None
        if protocol == "gemini" and data.get("nextPageToken"):
            query = "?" + urlencode({"pageToken": data["nextPageToken"]})
        elif protocol == "anthropic" and data.get("has_more") and data.get("last_id"):
            query = "?" + urlencode({"after_id": data["last_id"]})
        else:
            break
        if query in seen_pages:
            raise ValueError("模型目录返回了重复分页。")
        seen_pages.add(query)
    return list(models)
