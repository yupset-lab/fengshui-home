"""OpenAI-compatible chat client (DeepSeek, OpenAI, OpenCode Go, vLLM, ...).

Configuration comes from environment variables or the optional repo-root .env
(see .env.example). No credentials are stored in the repository.
"""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any

import config  # noqa: F401  (loads .env)

MODEL = os.environ.get("FENGSHUI_MODEL", "deepseek-chat")
BASE_URL = (os.environ.get("FENGSHUI_LLM_BASE_URL") or "https://api.deepseek.com/v1").rstrip("/")


def _api_key() -> str:
    key = (os.environ.get("FENGSHUI_LLM_API_KEY") or os.environ.get("OPENAI_API_KEY") or "").strip()
    if not key:
        raise RuntimeError(
            "未配置模型 API Key：请在仓库根目录创建 .env，设置 FENGSHUI_LLM_API_KEY（参考 .env.example）"
        )
    return key


def _extra_headers() -> dict[str, str]:
    raw = (os.environ.get("FENGSHUI_LLM_HEADERS") or "").strip()
    if not raw:
        return {}
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return {str(k): str(v) for k, v in parsed.items()}
    except Exception:
        pass
    return {}


def effort(which: str = "final", default: str | None = None) -> str | None:
    """Read per-stage reasoning effort from FENGSHUI_CHUNK_EFFORT / FENGSHUI_FINAL_EFFORT."""
    key = "FENGSHUI_CHUNK_EFFORT" if which == "chunk" else "FENGSHUI_FINAL_EFFORT"
    value = (os.environ.get(key) or "").strip()
    return value or default


def chat(
    messages: list[dict[str, Any]],
    *,
    model: str | None = None,
    max_tokens: int = 3000,
    temperature: float = 0.3,
    reasoning_effort: str | None = None,
    timeout: int = 240,
    retries: int = 2,
) -> dict[str, Any]:
    """Call {BASE_URL}/chat/completions and return {'content', 'reasoning', 'finish_reason', 'usage'}."""
    payload: dict[str, Any] = {
        "model": model or MODEL,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    if reasoning_effort:
        payload["reasoning_effort"] = reasoning_effort

    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    headers = {
        "Authorization": "Bearer " + _api_key(),
        "Content-Type": "application/json",
    }
    headers.update(_extra_headers())

    last_err: Exception | None = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(BASE_URL + "/chat/completions", data=body, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            choice = (data.get("choices") or [{}])[0]
            msg = choice.get("message") or {}
            return {
                "content": msg.get("content") or "",
                "reasoning": msg.get("reasoning_content") or msg.get("reasoning") or "",
                "finish_reason": choice.get("finish_reason"),
                "usage": data.get("usage") or {},
            }
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = e.read().decode("utf-8", "replace")[:500]
            except Exception:
                pass
            last_err = RuntimeError(f"LLM HTTP {e.code}: {detail}")
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(2 + attempt * 3)
                continue
            break
        except Exception as e:  # network / timeout
            last_err = e
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"LLM request failed: {last_err}")


def extract_json(text: str) -> Any:
    """Best-effort extraction of a JSON object from model output."""
    if not text:
        raise ValueError("empty model output")
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else t
        if t.rstrip().endswith("```"):
            t = t.rstrip()[:-3]
        t = t.strip()
    try:
        return json.loads(t)
    except Exception:
        pass
    start = t.find("{")
    end = t.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(t[start : end + 1])
        except Exception:
            pass
    raise ValueError("could not parse JSON from model output: " + t[:200])


def chat_json(
    messages: list[dict[str, Any]],
    *,
    max_tokens: int = 3000,
    temperature: float = 0.3,
    reasoning_effort: str | None = None,
    timeout: int = 240,
) -> tuple[Any, dict[str, Any]]:
    """Call the model and parse JSON; retries once on invalid JSON."""
    res = chat(
        messages,
        max_tokens=max_tokens,
        temperature=temperature,
        reasoning_effort=reasoning_effort,
        timeout=timeout,
    )
    try:
        return extract_json(res["content"]), res
    except Exception:
        retry_messages = messages + [
            {"role": "assistant", "content": res["content"] or "{}"},
            {
                "role": "user",
                "content": "上一次输出不是合法 JSON。请只输出一个合法的 JSON 对象，不要使用 Markdown 代码块、不要添加任何解释。",
            },
        ]
        res2 = chat(
            retry_messages,
            max_tokens=max_tokens,
            temperature=0.1,
            reasoning_effort=reasoning_effort,
            timeout=timeout,
        )
        return extract_json(res2["content"]), res2
