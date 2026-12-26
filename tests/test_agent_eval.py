"""Agent 输出契约指标与 Agent 回复合理性 Judge 测试。"""
from __future__ import annotations

import json
import unittest
from unittest.mock import patch

from app.services.metrics import compute_sample_metrics
from app.services.metrics_agent import evaluate_agent_contract, normalize_spoken_text

AGENT_META = {"dataset": "agent", "stage_type": "agent", "target_stages": ["agent"]}
ACTION_REF = {
    "role": "assistant",
    "content": json.dumps({
        "done": True,
        "content": {"display": "已打开首页。", "tts": "已打开首页。"},
    }, ensure_ascii=False),
}


def action_pred(done=True, display="已打开首页。", tts="已打开首页。"):
    return {
        "role": "assistant",
        "content": json.dumps({"done": done, "content": {"display": display, "tts": tts}}, ensure_ascii=False),
    }


class AgentContractMetricTest(unittest.TestCase):
    def test_action_contract_exact(self):
        metrics = compute_sample_metrics(
            ACTION_REF, action_pred(), "tool", tools=[], gold={"expected_tools": ["gui_home"]}, meta=AGENT_META,
        )
        self.assertEqual(metrics["AgentFormatAccuracy"], 1.0)
        self.assertEqual(metrics["AgentDoneAccuracy"], 1.0)
        self.assertEqual(metrics["AgentDisplayTtsConsistency"], 1.0)
        # Agent 动作类不套用严格 JSON 内容值指标；最终轮不应因未重复调用历史工具而被判错
        self.assertNotIn("JSONValueAccuracy", metrics)
        self.assertEqual(metrics["ToolCallUseAccuracy"], 1.0)

    def test_done_bool_and_consistency(self):
        ref_false = {
            "role": "assistant",
            "content": json.dumps({
                "done": False,
                "content": {"display": "需要更多信息。", "tts": "需要更多信息。"},
            }, ensure_ascii=False),
        }
        wrong_done = compute_sample_metrics(ref_false, action_pred(done=True), "chat", meta=AGENT_META)
        self.assertEqual(wrong_done["AgentDoneAccuracy"], 0.0)
        right_done = compute_sample_metrics(ref_false, action_pred(done=False), "chat", meta=AGENT_META)
        self.assertEqual(right_done["AgentDoneAccuracy"], 1.0)

        # 仅空白/标点差异视为一致；文案不同判不一致
        punct = compute_sample_metrics(ACTION_REF, action_pred(display="已打开首页", tts="已打开首页。"), "chat", meta=AGENT_META)
        self.assertEqual(punct["AgentDisplayTtsConsistency"], 1.0)
        diff = compute_sample_metrics(ACTION_REF, action_pred(display="已打开首页", tts="完成"), "chat", meta=AGENT_META)
        self.assertEqual(diff["AgentDisplayTtsConsistency"], 0.0)
        # 语义/数字写法轻微差异（如 20 vs twenty）视为一致
        fuzzy = compute_sample_metrics(
            ACTION_REF,
            action_pred(display="Done — brightness down by 20 percentage points.",
                        tts="Done. Brightness down by twenty percentage points."),
            "chat", meta=AGENT_META,
        )
        self.assertEqual(fuzzy["AgentDisplayTtsConsistency"], 1.0)
        unrelated = compute_sample_metrics(
            ACTION_REF, action_pred(display="Already opened the home screen.", tts="音量已经调大"),
            "chat", meta=AGENT_META,
        )
        self.assertEqual(unrelated["AgentDisplayTtsConsistency"], 0.0)

    def test_invalid_action_formats(self):
        cases = [
            {"content": "不是 JSON"},
            {"content": '{"done": "true", "content": {"display": "x", "tts": "x"}}'},
            {"content": '{"done": true, "content": {"display": "x"}}'},
            {"content": '{"done": true, "content": {"display": "x", "tts": ""}}'},
            {"content": '{"done": true, "content": {"display": "x", "tts": "x"}, "extra": 1}'},
        ]
        for pred in cases:
            metrics, detail = evaluate_agent_contract(ACTION_REF, pred, AGENT_META)
            self.assertEqual(metrics["AgentFormatAccuracy"], 0.0, pred)
            self.assertFalse(detail["format_ok"])
            self.assertTrue(detail.get("format_error"))

    def test_text_contract_and_generic_isolation(self):
        ref = {"role": "assistant", "content": "好的，已经为你讲了一个笑话。"}
        plain = {"role": "assistant", "content": "当然，这里有一个笑话。"}
        metrics = compute_sample_metrics(ref, plain, "chat", selection={"agent": True}, meta=AGENT_META)
        self.assertEqual(metrics["AgentFormatAccuracy"], 1.0)
        self.assertIsNone(metrics["AgentDoneAccuracy"])
        self.assertIsNone(metrics["AgentDisplayTtsConsistency"])

        wrapped = compute_sample_metrics(ref, action_pred(), "chat", selection={"agent": True}, meta=AGENT_META)
        self.assertEqual(wrapped["AgentFormatAccuracy"], 0.0)

        # 通用对话数据集（meta 非 agent）不产生 Agent 指标，避免破坏通用评测
        generic = compute_sample_metrics(ref, plain, "chat", selection={"agent": True}, meta={})
        self.assertNotIn("AgentFormatAccuracy", generic)
        self.assertNotIn("AgentDoneAccuracy", generic)

    def test_tool_call_reference_skips_agent_contract(self):
        ref = {
            "role": "assistant", "content": "",
            "tool_calls": [{"id": "c1", "type": "function",
                            "function": {"name": "gui_home", "arguments": "{}"}}],
        }
        pred = dict(ref)
        metrics = compute_sample_metrics(ref, pred, "tool", tools=[], meta=AGENT_META)
        self.assertNotIn("AgentFormatAccuracy", metrics)
        self.assertEqual(metrics["ToolCallUseAccuracy"], 1.0)

    def test_normalize_spoken_text(self):
        self.assertEqual(normalize_spoken_text(" 已打开首页。 "), normalize_spoken_text("已打开首页"))


class AgentReplyJudgeTest(unittest.TestCase):
    def test_agent_judge_normalizes_score(self):
        from app.services import judge_agent

        class FakeResult:
            def __init__(self, content):
                self._content = content

            def json(self):
                return {"choices": [{"message": {"content": self._content}}]}

        def fake_post(url, headers=None, json=None):
            return type("Resp", (), {
                "status_code": 200,
                "text": "",
                "json": lambda self: {"choices": [{"message": {"content": '{"score": 5, "reason": "合理"}'}}]},
            })()

        with patch("app.services.llm_client.httpx.Client") as MockClient:
            inst = MockClient.return_value.__enter__.return_value
            inst.post.return_value = type("Resp", (), {
                "status_code": 200, "text": "",
                "json": lambda self: {"choices": [{"message": {"content": '{"score": 5, "reason": "合理"}'}}]},
            })()
            score, info = judge_agent.run_agent_reply_judge(
                {"provider": "openai_compatible", "base_url": "http://fake/v1", "model": "j", "api_key": "k"},
                [{"role": "user", "content": "回首页"},
                 {"role": "tool", "content": "Tool completion: verified"}],
                ACTION_REF, action_pred(),
                timeout=5,
            )
        self.assertEqual(score, 1.0)
        self.assertEqual(info["score"], 5)
        self.assertIn("合理", info["reason"])


if __name__ == "__main__":
    unittest.main()
