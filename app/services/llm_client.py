"""OpenAI 兼容模型客户端（同步），带重试、耗时与 token 统计。

额外支持 `provider == "mock"`：不请求网络，返回确定性演示回复，便于离线体验平台流程。
"""
from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from .dataset_parser import normalize_tool_calls
from .prompt_affixes import apply_prompt_affixes


class ModelCallError(Exception):
    """模型接口调用失败。"""


class _FatalModelCallError(ModelCallError):
    """不可重试的调用错误（如 4xx 参数/模型名错误）。"""


def _chat_url(base_url: str) -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise ModelCallError("模型 base_url 不能为空")
    if base.endswith("/chat/completions"):
        return base
    return f"{base}/chat/completions"


def _http_error_message(resp: httpx.Response) -> str:
    """解析 OpenAI 兼容接口的错误体，返回可读的错误信息。"""
    raw = (resp.text or "").strip()
    detail = ""
    try:
        data = resp.json()
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("msg") or "")
            elif isinstance(err, str):
                detail = err
            if not detail:
                detail = str(data.get("message") or data.get("detail") or "")
    except Exception:  # noqa: BLE001
        detail = ""
    if detail:
        return f"HTTP {resp.status_code}: {detail[:400]}"
    return f"HTTP {resp.status_code}: {raw[:300]}"


def _build_payload(
    model_cfg: Dict[str, Any],
    messages: List[Dict[str, Any]],
    tools: List[Dict[str, Any]],
    max_tokens_override: Optional[int],
) -> Dict[str, Any]:
    payload: Dict[str, Any] = {"messages": _clean_messages(messages)}
    model_name = str(model_cfg.get("model") or "").strip()
    if model_name:
        payload["model"] = model_name
    temperature = model_cfg.get("temperature")
    if temperature is not None and str(temperature).strip() != "":
        payload["temperature"] = float(temperature)
    max_tokens = max_tokens_override if max_tokens_override is not None else model_cfg.get("max_tokens")
    if max_tokens is not None and str(max_tokens).strip() != "" and int(max_tokens) > 0:
        payload["max_tokens"] = int(max_tokens)
    params = model_cfg.get("params") or {}
    if isinstance(params, dict):
        for key, value in params.items():
            if value is None or value == "" or key in ("model", "messages", "tools", "stream"):
                continue
            payload[str(key)] = value
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = model_cfg.get("tool_choice") or payload.get("tool_choice") or "auto"
    thinking_mode = str(model_cfg.get("thinking_mode") or "").strip().lower()
    if thinking_mode in ("on", "off"):
        kwargs = payload.get("chat_template_kwargs")
        kwargs = dict(kwargs) if isinstance(kwargs, dict) else {}
        kwargs["enable_thinking"] = thinking_mode == "on"
        payload["chat_template_kwargs"] = kwargs
    extra_body = model_cfg.get("extra_body") or {}
    if isinstance(extra_body, dict):
        payload.update(extra_body)
    return payload


def _clean_messages(messages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for msg in messages or []:
        if not isinstance(msg, dict):
            continue
        item: Dict[str, Any] = {
            "role": str(msg.get("role") or "user"),
            "content": msg.get("content") if msg.get("content") is not None else "",
        }
        if msg.get("tool_calls"):
            item["tool_calls"] = normalize_tool_calls(msg["tool_calls"])
        if msg.get("tool_call_id"):
            item["tool_call_id"] = msg["tool_call_id"]
        if msg.get("name"):
            item["name"] = msg["name"]
        out.append(item)
    return out


def _mock_response(model_cfg: Dict[str, Any], messages: List[Dict[str, Any]], tools: List[Dict[str, Any]]) -> Dict[str, Any]:
    started = time.time()
    last_user = ""
    for msg in reversed(messages):
        if msg.get("role") == "user":
            last_user = str(msg.get("content") or "")
            break
    tool_calls = None
    content = ""
    joined_prompt = " ".join(str(m.get("content") or "") for m in messages)
    # 让演示模型也能配合 LLM Judge 的 JSON 输出要求，便于离线体验完整指标
    if '"consistency"' in joined_prompt and '"reasonableness"' in joined_prompt:
        content = ('{"consistency": 5, "reasonableness": 4, '
                   '"reasons": {"consistency": "与参考答案一致", "reasonableness": "表达合理"}, '
                   '"reason": "演示模型自动评分：回答与参考答案一致、表达合理。"}')
    elif "自我认知" in joined_prompt and '"score"' in joined_prompt:
        content = '{"score": 1, "reason": "自我认知一致"}'
    elif "评分理由" in joined_prompt and '"score"' in joined_prompt:
        content = ('{"score": 4, "reason": "演示模型自动评分：回答整体相关且表达清晰。", '
                   '"dimensions": {"accuracy": 4, "relevance": 4, "completeness": 4, "clarity": 4, "instruction": 4}, '
                   '"reasons": {"accuracy": "准确", "relevance": "相关", "completeness": "完整", "clarity": "清晰", "instruction": "遵循指令"}}')
    if not content and "Return JSON only" in joined_prompt and '"category"' in joined_prompt:
        content = '{"category":["chat"],"app_mention":[]}'
    if not content and tools:
        first = tools[0] if isinstance(tools[0], dict) else {}
        fn = first.get("function") if isinstance(first.get("function"), dict) else {}
        name = str(fn.get("name") or first.get("name") or "").strip()
        if name:
            tool_calls = normalize_tool_calls([{"name": name, "arguments": {}}])
    if not tool_calls and not content:
        snippet = last_user.strip().replace("\n", " ")[:80]
        content = f"（演示模型回复）关于“{snippet}”，这里是模拟回答。"
    prompt_tokens = max(1, sum(len(str(m.get("content") or "")) for m in messages) // 4)
    completion_tokens = max(1, len(content) // 4 + len(str(tool_calls or "")) // 4)
    return {
        "message": {"role": "assistant", "content": content, "tool_calls": tool_calls},
        "latency_ms": round((time.time() - started) * 1000, 2) + 1.0,
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }


def call_model(
    model_cfg: Dict[str, Any],
    messages: List[Dict[str, Any]],
    tools: Optional[List[Dict[str, Any]]] = None,
    *,
    timeout: float = 60.0,
    max_tokens_override: Optional[int] = None,
    cancel_event: Any = None,
    apply_affixes: bool = True,
) -> Dict[str, Any]:
    """调用模型并返回统一结构：message / latency_ms / usage。"""
    provider = str(model_cfg.get("provider") or "openai_compatible").lower()
    tools = tools or []
    if provider == "mock":
        return _mock_response(model_cfg, messages, tools)

    url = _chat_url(str(model_cfg.get("base_url") or ""))
    headers: Dict[str, str] = {"Content-Type": "application/json"}
    custom_headers = model_cfg.get("headers") or {}
    if isinstance(custom_headers, dict):
        headers.update({str(k): str(v) for k, v in custom_headers.items()})
    api_key = str(model_cfg.get("api_key") or "").strip()
    if api_key and "Authorization" not in headers:
        headers["Authorization"] = f"Bearer {api_key}"

    if apply_affixes:
        messages = apply_prompt_affixes(messages, model_cfg)
    payload = _build_payload(model_cfg, messages, tools, max_tokens_override)

    last_error: Optional[Exception] = None
    for attempt in range(2):
        if cancel_event is not None and cancel_event.is_set():
            raise ModelCallError("评测任务已取消")
        started = time.time()
        try:
            with httpx.Client(timeout=float(timeout or 60.0)) as client:
                resp = client.post(url, headers=headers, json=payload)
            latency_ms = round((time.time() - started) * 1000, 2)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt == 0:
                last_error = ModelCallError(_http_error_message(resp))
                time.sleep(0.6)
                continue
            if resp.status_code >= 400:
                err_message = _http_error_message(resp)
                # DeepSeek 等 thinking 模型在携带历史 tool_calls 但缺少 reasoning_content 时返回 400，
                # 自动关闭 thinking 重试一次，避免评测任务因模型思考模式失败。
                if (
                    attempt == 0
                    and "reasoning_content" in err_message
                    and "thinking" in err_message
                    and "thinking" not in payload
                ):
                    payload["thinking"] = {"type": "disabled"}
                    last_error = ModelCallError(err_message)
                    continue
                err_cls = _FatalModelCallError if resp.status_code not in (429, 500, 502, 503, 504) else ModelCallError
                raise err_cls(err_message)
            data = resp.json()
            choices = data.get("choices") or []
            if not choices:
                raise ModelCallError("模型返回缺少 choices")
            raw_message = choices[0].get("message") or {}
            content = raw_message.get("content")
            if content is None:
                content = raw_message.get("reasoning_content") or raw_message.get("reasoning") or ""
            if isinstance(content, list):
                content = "\n".join(
                    str(x.get("text") or x.get("content") or "") if isinstance(x, dict) else str(x)
                    for x in content
                )
            tool_calls = normalize_tool_calls(raw_message.get("tool_calls"))
            usage_raw = data.get("usage") or {}
            usage = {
                "prompt_tokens": int(usage_raw.get("prompt_tokens") or 0),
                "completion_tokens": int(usage_raw.get("completion_tokens") or 0),
                "total_tokens": int(usage_raw.get("total_tokens") or 0),
            }
            return {
                "message": {
                    "role": "assistant",
                    "content": str(content or ""),
                    "tool_calls": tool_calls or None,
                },
                "latency_ms": latency_ms,
                "usage": usage,
            }
        except _FatalModelCallError as exc:
            last_error = exc
            break
        except ModelCallError as exc:
            last_error = exc
            if attempt == 0 and "已取消" not in str(exc):
                time.sleep(0.6)
                continue
            break
        except Exception as exc:  # noqa: BLE001
            last_error = exc
            if attempt == 0:
                time.sleep(0.6)
                continue
            break
    raise ModelCallError(f"模型调用失败: {last_error}")


def test_connection(model_cfg: Dict[str, Any], timeout: float = 20.0) -> Tuple[bool, str, float]:
    started = time.time()
    try:
        result = call_model(
            model_cfg,
            [{"role": "user", "content": "请只回复 ok"}],
            timeout=timeout,
            max_tokens_override=16,
        )
        latency = round((time.time() - started) * 1000, 2)
        reply = str((result.get("message") or {}).get("content") or "").strip()[:80]
        return True, f"连接成功：{reply or '（空内容）'}", latency
    except Exception as exc:  # noqa: BLE001
        latency = round((time.time() - started) * 1000, 2)
        message = str(exc)
        if "does not exist" in message or ("404" in message and "model" in message.lower()):
            message += "（请检查模型名是否与接口 /v1/models 返回的 id 一致）"
        return False, message[:400], latency
