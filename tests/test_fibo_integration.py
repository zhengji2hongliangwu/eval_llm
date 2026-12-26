"""fibo_llm_eval 生成数据 → eval_llm 平台评测的契约测试。

覆盖：gold 透传、fibo openai_eval 样本识别、无参考答案样本按 gold 评测、
工具 Schema 感知的格式/参数指标。
"""
from __future__ import annotations

import unittest

from app.services.dataset_parser import normalize_record, prepare_eval_samples
from app.services.metrics import compute_sample_metrics, compute_tool_metrics

SET_VOLUME_TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "system_app_set_volume",
            "description": "设置音量",
            "parameters": {
                "type": "object",
                "properties": {
                    "stream": {"type": "string", "enum": ["auto", "music"]},
                    "percent": {"type": "integer", "minimum": 0, "maximum": 100},
                },
                "required": ["percent"],
            },
        },
    }
]


def _call(name: str, args: dict) -> dict:
    import json

    return {
        "id": "call_1",
        "type": "function",
        "function": {"name": name, "arguments": json.dumps(args)},
    }


class RouterJsonMetricTest(unittest.TestCase):
    def test_router_exact_partial_and_invalid(self):
        ref = {"content": '{"category":["volume"],"app_mention":[]}'}
        selection = {"bleu": False, "rouge": False, "tool": False, "json": True}
        exact = compute_sample_metrics(ref, ref, channel="router", selection=selection)
        for key in ("JSONFormatAccuracy", "JSONFieldAccuracy", "JSONValueAccuracy",
                    "JSONExactMatch", "RouterCategoryAccuracy", "RouterCategoryF1",
                    "RouterAppMentionAccuracy"):
            self.assertEqual(exact[key], 1.0)

        partial = compute_sample_metrics(
            {"content": '{"category":["app"],"app_mention":["youtube","spotify"]}'},
            {"content": '{"category":["app"],"app_mention":["youtube"]}'},
            channel="router", selection=selection,
        )
        self.assertEqual(partial["JSONFormatAccuracy"], 1.0)
        self.assertEqual(partial["JSONFieldAccuracy"], 1.0)
        self.assertEqual(partial["JSONExactMatch"], 0.0)
        self.assertEqual(partial["RouterCategoryAccuracy"], 1.0)
        self.assertEqual(partial["RouterAppMentionAccuracy"], 0.0)
        self.assertLess(partial["JSONValueAccuracy"], 1.0)
        self.assertGreater(partial["JSONValueAccuracy"], 0.0)

        invalid = compute_sample_metrics(
            ref, {"content": "这不是 JSON"}, channel="router", selection=selection,
        )
        self.assertEqual(invalid["JSONFormatAccuracy"], 0.0)
        self.assertEqual(invalid["JSONValueAccuracy"], 0.0)
        self.assertEqual(invalid["RouterCategoryAccuracy"], 0.0)
        self.assertEqual(invalid["RouterCategoryF1"], 0.0)
        self.assertEqual(invalid["RouterAppMentionAccuracy"], 0.0)

        fenced = compute_sample_metrics(
            ref, {"content": '```json\n{"category":["volume"],"app_mention":[]}\n```'},
            channel="router", selection=selection,
        )
        self.assertEqual(fenced["JSONFormatAccuracy"], 1.0)
        self.assertEqual(fenced["JSONExactMatch"], 1.0)


class JudgeDisplayExtractionTest(unittest.TestCase):
    def test_action_json_display_unwrapped_for_judge(self):
        from app.services.judge import _display_text_for_judge
        raw = '{"done": true, "content": {"display": "Volume updated.", "tts": "Volume updated."}}'
        self.assertEqual(_display_text_for_judge({"content": raw}), "Volume updated.")
        self.assertEqual(_display_text_for_judge({"content": raw, "display": "Volume set."}), "Volume set.")
        self.assertEqual(_display_text_for_judge({"content": "Plain answer"}), "Plain answer")
        self.assertEqual(_display_text_for_judge({"content": "{not-json"}), "{not-json")


class PredictionFormatTest(unittest.TestCase):
    def test_prediction_format_detects_dsml_and_empty(self):
        from app.services.sample_eval import prediction_format
        self.assertEqual(prediction_format({"content": '{"done":true}'}), "text")
        self.assertEqual(prediction_format({"content": "\n\n<｜｜DSML｜｜ calls>..."}), "dsml_tool_markup")
        self.assertEqual(prediction_format({"content": "", "tool_calls": [_call("x", {})]}), "tool_calls_only")
        self.assertEqual(prediction_format({"content": ""}), "empty")


class DeepSeekThinkingRetryTest(unittest.TestCase):
    def test_retry_with_thinking_disabled_on_reasoning_content_error(self):
        from unittest.mock import patch
        from app.services.llm_client import call_model

        calls = []

        class FakeResp:
            def __init__(self, status, data, text=""):
                self.status_code = status
                self._data = data
                self.text = text

            def json(self):
                return self._data

        class FakeClient:
            def __init__(self, *args, **kwargs):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def post(self, url, headers=None, json=None):
                calls.append(dict(json or {}))
                if len(calls) == 1:
                    return FakeResp(400, {"error": {
                        "message": "The `reasoning_content` in the thinking mode must be passed back to the API."
                    }})
                return FakeResp(200, {
                    "choices": [{"message": {"role": "assistant", "content": "ok"}}],
                    "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2},
                })

        cfg = {"provider": "openai_compatible", "base_url": "http://fake/v1", "model": "deepseek-flash",
               "api_key": "k", "temperature": 0.5, "max_tokens": 1024}
        with patch("app.services.llm_client.httpx.Client", FakeClient):
            result = call_model(cfg, [{"role": "user", "content": "hi"}], [], timeout=5)
        self.assertEqual(result["message"]["content"], "ok")
        self.assertEqual(len(calls), 2)
        self.assertNotIn("thinking", calls[0])
        self.assertEqual(calls[1]["thinking"], {"type": "disabled"})


class FiboExportContractTest(unittest.TestCase):
    def test_gold_preserved_from_openai_eval_record(self):
        record = {
            "id": "F00001",
            "channel": "tool",
            "messages": [
                {"role": "user", "content": "把音量调到50%"},
                {"role": "assistant", "content": "", "tool_calls": [_call("system_app_set_volume", {"percent": 50})]},
            ],
            "tools": SET_VOLUME_TOOLS,
            "gold": {
                "category": ["volume"],
                "app_mention": [],
                "decision": "execute",
                "expected_tools": ["system_app_set_volume"],
                "slots": {"stream": "music", "target_percent": 50},
            },
            "meta": {"source_intent": "volume.set"},
        }
        sample = normalize_record(record, 0)
        self.assertEqual(sample["gold"]["expected_tools"], ["system_app_set_volume"])
        self.assertEqual(sample["gold"]["slots"]["target_percent"], 50)
        prepared = prepare_eval_samples([sample], keepmode="all")
        self.assertEqual(len(prepared), 1)
        self.assertEqual(prepared[0]["gold"]["decision"], "execute")
        self.assertEqual(prepared[0]["reference"]["tool_calls"][0]["function"]["name"], "system_app_set_volume")

    def test_meta_expected_tools_maps_to_gold_for_fibo_export(self):
        record = {
            "id": "F00003",
            "channel": "chat",
            "messages": [
                {"role": "system", "content": "你是家庭助手"},
                {"role": "user", "content": "打开那个视频软件"},
            ],
            "meta": {"expected_tools": []},
        }
        sample = normalize_record(record, 0)
        self.assertEqual(sample["gold"].get("expected_tools"), [])
        prepared = prepare_eval_samples([sample], keepmode="last")[0]
        metrics = compute_sample_metrics(
            None, {"role": "assistant", "content": "请告诉我要打开哪个 App"},
            "chat", prepared["tools"], gold=prepared["gold"], selection={"tool": True},
        )
        self.assertEqual(metrics["ToolCallUseAccuracy"], 1.0)

    def test_no_reference_sample_uses_gold_expected_tools(self):
        record = {
            "id": "F00002",
            "channel": "tool",
            "messages": [
                {"role": "system", "content": "你是家庭助手"},
                {"role": "user", "content": "帮我静音"},
            ],
            "tools": SET_VOLUME_TOOLS,
            "gold": {"decision": "route_only", "expected_tools": [], "slots": {}},
            "meta": {"source_intent": "volume.mute"},
        }
        sample = normalize_record(record, 0)
        prepared = prepare_eval_samples([sample], keepmode="last")[0]
        self.assertIsNone(prepared["reference"])
        no_tool_pred = {"role": "assistant", "content": "当前设备没有静音能力"}
        metrics = compute_sample_metrics(
            None, no_tool_pred, "tool", prepared["tools"], gold=prepared["gold"],
        )
        self.assertEqual(metrics["ToolCallUseAccuracy"], 1.0)
        self.assertIsNone(metrics["BLEU-1"])
        self.assertIsNone(metrics["ToolCategoryNameAccuracy"])
        wrong_pred = {"role": "assistant", "content": "", "tool_calls": [_call("system_app_set_volume", {"percent": 0})]}
        metrics_bad = compute_sample_metrics(
            None, wrong_pred, "tool", prepared["tools"], gold=prepared["gold"],
        )
        self.assertEqual(metrics_bad["ToolCallUseAccuracy"], 0.0)

    def test_schema_aware_format_and_incomplete_reference_params(self):
        tools = SET_VOLUME_TOOLS
        # 参考参数缺 required(percent)：格式按 Schema 校验，参数值指标应跳过而不是误罚
        ref_incomplete = {"role": "assistant", "content": "", "tool_calls": [_call("system_app_set_volume", {"stream": "music"})]}
        pred_ok = {"role": "assistant", "content": "", "tool_calls": [_call("system_app_set_volume", {"stream": "music", "percent": 50})]}
        metrics = compute_tool_metrics(ref_incomplete, pred_ok, tools=tools)
        self.assertEqual(metrics["ToolFormatAccuracy"], 1.0)
        self.assertEqual(metrics["ToolCategoryNameAccuracy"], 1.0)
        self.assertIsNone(metrics["ToolParamValueAccuracy"])

        # 参考参数完整时按值比较；预测缺少 required 时格式错误
        ref_ok = {"role": "assistant", "content": "", "tool_calls": [_call("system_app_set_volume", {"stream": "music", "percent": 50})]}
        self.assertEqual(compute_tool_metrics(ref_ok, pred_ok, tools=tools)["ToolParamValueAccuracy"], 1.0)
        pred_bad = {"role": "assistant", "content": "", "tool_calls": [_call("system_app_set_volume", {"stream": "music"})]}
        metrics_bad = compute_tool_metrics(ref_ok, pred_bad, tools=tools)
        self.assertEqual(metrics_bad["ToolFormatAccuracy"], 0.0)

    def test_optional_default_args_and_format_decoupled_from_call_count(self):
        tools = [{
            "type": "function",
            "function": {"name": "volume_get_volume", "parameters": {
                "type": "object",
                "properties": {
                    "stream": {"type": "string", "enum": ["auto", "music"], "default": "auto"},
                },
                "additionalProperties": False,
            }},
        }]
        ref = {"role": "assistant", "content": "", "tool_calls": [_call("volume_get_volume", {"stream": "auto"})]}
        pred = {"role": "assistant", "content": "", "tool_calls": [_call("volume_get_volume", {})]}
        metrics = compute_tool_metrics(ref, pred, tools=tools)
        self.assertEqual(metrics["ToolFormatAccuracy"], 1.0)
        self.assertEqual(metrics["ToolParamValueAccuracy"], 1.0)

        # 额外发起一个 Schema 合法的工具调用属于名称/参数差异，不应判为格式错误
        extra = {"role": "assistant", "content": "", "tool_calls": [
            _call("volume_get_volume", {"stream": "auto"}),
            _call("system_app_get_settings", {"items": ["volume"]}),
        ]}
        multi_tools = tools + [{
            "type": "function",
            "function": {"name": "system_app_get_settings", "parameters": {
                "type": "object", "properties": {"items": {"type": "array"}},
            }},
        }]
        metrics_extra = compute_tool_metrics(ref, extra, tools=multi_tools)
        self.assertEqual(metrics_extra["ToolFormatAccuracy"], 1.0)

    def test_vague_numeric_params_and_optional_args_equivalence(self):
        tools = [{
            "type": "function",
            "function": {"name": "system_app_adjust_volume", "parameters": {
                "type": "object",
                "properties": {
                    "stream": {"type": "string", "enum": ["auto", "music"], "default": "auto"},
                    "delta": {"type": "integer"},
                },
                "required": ["delta"],
                "additionalProperties": False,
            }},
        }]
        ref = {"role": "assistant", "content": "", "tool_calls": [_call("system_app_adjust_volume", {"delta": -10})]}
        pred = {"role": "assistant", "content": "", "tool_calls": [
            _call("system_app_adjust_volume", {"delta": -20, "stream": "music"}),
        ]}
        # 用户只说“小一点/太亮”等未给具体数字：同方向数值与可选 stream 差异可接受
        vague = compute_tool_metrics(ref, pred, tools=tools, user_text="turn it down a little")
        self.assertEqual(vague["ToolParamValueAccuracy"], 1.0)
        # 用户明确给出数字时仍严格比较
        strict = compute_tool_metrics(ref, pred, tools=tools, user_text="turn it down by 10 percent")
        self.assertEqual(strict["ToolParamValueAccuracy"], 0.0)
        # 方向相反不能放过
        wrong_dir = {"role": "assistant", "content": "", "tool_calls": [
            _call("system_app_adjust_volume", {"delta": 20}),
        ]}
        self.assertEqual(
            compute_tool_metrics(ref, wrong_dir, tools=tools, user_text="turn it down a little")["ToolParamValueAccuracy"],
            0.0,
        )

    def test_gold_only_expected_tool_without_reference(self):
        pred = {"role": "assistant", "content": "", "tool_calls": [_call("system_app_set_volume", {"percent": 50})]}
        metrics = compute_tool_metrics(
            None, pred, tools=SET_VOLUME_TOOLS, expected_tools=["system_app_set_volume"],
        )
        self.assertEqual(metrics["ToolCallUseAccuracy"], 1.0)
        self.assertEqual(metrics["ToolFormatAccuracy"], 1.0)
        self.assertEqual(metrics["ToolCategoryNameAccuracy"], 1.0)
        self.assertIsNone(metrics["ToolParamValueAccuracy"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
