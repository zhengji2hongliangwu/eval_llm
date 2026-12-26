"""评测平台冒烟测试（标准库 unittest，不依赖 pytest）。

运行：
    cd /mnt/data2/jizheng/project/eval_llm
    python -m unittest discover -s tests -v
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TMP_DATA = Path(tempfile.mkdtemp(prefix="eval_platform_test_"))
EXAMPLES = ROOT / "examples"
os.environ["PLATFORM_DATA_DIR"] = str(TMP_DATA)
os.environ["LOCAL_FILE_ROOTS"] = f"{TMP_DATA / 'local'}:{EXAMPLES}"
os.environ["ENABLE_MOCK_MODEL"] = "1"
if str(ROOT) not in os.sys.path:
    os.sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import dataset_parser, metrics  # noqa: E402


class ParserAndMetricsTest(unittest.TestCase):
    def test_parse_prompt_reference_and_cutting(self):
        path = TMP_DATA / "mini_qa.jsonl"
        path.write_text(
            json.dumps({"prompt": "1+1=?", "reference": "2"}, ensure_ascii=False) + "\n"
            + json.dumps({"messages": [
                {"role": "user", "content": "hi"},
                {"role": "assistant", "content": "hello"},
                {"role": "user", "content": "how are you"},
                {"role": "assistant", "content": [{"type": "text", "text": "fine"}]},
            ]}, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        samples, meta = dataset_parser.parse_dataset_file(path)
        self.assertEqual(meta["format"], "jsonl")
        self.assertEqual(len(samples), 2)
        self.assertEqual(samples[0]["messages"][0]["role"], "user")
        self.assertEqual(samples[0]["messages"][-1]["content"], "2")
        self.assertEqual(samples[1]["messages"][-1]["content"], "fine")
        prepared = dataset_parser.prepare_eval_samples(samples, cutmode="assistant", keepmode="all")
        self.assertEqual(len(prepared), 3)  # row1 1 assistant + row2 2 assistants
        self.assertEqual(prepared[0]["reference"]["content"], "2")

    def test_parse_generic_sharegpt_and_alpaca_formats(self):
        path = TMP_DATA / "generic_formats.jsonl"
        records = [
            {
                "id": "alpaca-1",
                "instruction": "把下面句子翻译成英文",
                "input": "今天天气很好",
                "output": "The weather is nice today.",
            },
            {
                "id": "sharegpt-1",
                "conversations": [
                    {"from": "system", "value": "你是助手"},
                    {"from": "human", "value": "北京天气怎么样？"},
                    {"from": "gpt", "value": "北京今天晴。"},
                ],
            },
            {
                "id": "sharegpt-tool-1",
                "conversations": [
                    {"from": "human", "value": "把音量调到 50%"},
                    {"from": "function_call", "value": json.dumps(
                        {"name": "set_volume", "arguments": {"percent": 50}}, ensure_ascii=False
                    )},
                    {"from": "observation", "value": json.dumps(
                        {"name": "set_volume", "call_id": "call_1", "content": "ok"}, ensure_ascii=False
                    )},
                    {"from": "gpt", "value": "已调到 50%。"},
                ],
            },
            {"id": "completion-1", "prompt": "1+1=?", "completion": "2"},
        ]
        path.write_text(
            "\n".join(json.dumps(r, ensure_ascii=False) for r in records), encoding="utf-8"
        )
        samples, meta = dataset_parser.parse_dataset_file(path)
        self.assertEqual(meta["format"], "jsonl")
        self.assertEqual(len(samples), 4)

        alpaca = samples[0]
        self.assertEqual(alpaca["messages"][0]["role"], "user")
        self.assertIn("把下面句子翻译成英文", alpaca["messages"][0]["content"])
        self.assertIn("今天天气很好", alpaca["messages"][0]["content"])
        self.assertEqual(alpaca["messages"][-1]["role"], "assistant")
        self.assertEqual(alpaca["messages"][-1]["content"], "The weather is nice today.")

        chat = samples[1]
        self.assertEqual([m["role"] for m in chat["messages"]], ["system", "user", "assistant"])
        self.assertEqual(chat["channel"], "chat")

        tool_sample = samples[2]
        self.assertEqual(tool_sample["channel"], "tool")
        assistant_call = tool_sample["messages"][1]
        self.assertEqual(assistant_call["tool_calls"][0]["function"]["name"], "set_volume")
        tool_msg = tool_sample["messages"][2]
        self.assertEqual(tool_msg["role"], "tool")
        self.assertEqual(tool_msg["tool_call_id"], "call_1")
        self.assertEqual(tool_msg["name"], "set_volume")
        self.assertEqual(tool_sample["messages"][-1]["content"], "已调到 50%。")

        self.assertEqual(samples[3]["messages"][-1]["content"], "2")

    def test_parse_csv_and_text(self):
        csv_path = TMP_DATA / "mini.csv"
        csv_path.write_text("prompt,reference\n介绍一下北京,北京是中国的首都\n", encoding="utf-8")
        samples, meta = dataset_parser.parse_dataset_file(csv_path)
        self.assertEqual(meta["format"], "csv")
        self.assertEqual(samples[0]["reference"] if "reference" in samples[0] else samples[0]["messages"][-1]["content"], "北京是中国的首都")
        md_path = TMP_DATA / "mini.md"
        md_path.write_text("Q: 1+1=?\nA: 2\n\n问题：水的沸点？\n答案：100摄氏度\n\n单句只有问题\n", encoding="utf-8")
        samples, _ = dataset_parser.parse_dataset_file(md_path)
        self.assertEqual(len(samples), 3)
        self.assertEqual(samples[0]["messages"][-1]["content"], "2")
        self.assertEqual(samples[1]["messages"][0]["content"], "水的沸点？")

    def test_text_metrics(self):
        result = metrics.compute_text_metrics("Hello world", "hello world")
        self.assertEqual(result["ExactMatch"], 1.0)
        self.assertEqual(result["Rouge-L-F"], 1.0)
        self.assertGreater(result["BLEU-1"], 0.5)
        empty = metrics.compute_text_metrics("", "")
        self.assertIsNone(empty["BLEU-1"])

    def test_tool_metrics(self):
        def call(name, args):
            return {"id": "c1", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}

        ref = {"role": "assistant", "content": "", "tool_calls": [call("get_weather", {"city": "北京"})]}
        pred = {"role": "assistant", "content": "", "tool_calls": [call("get_weather", {"city": "北京"})]}
        m = metrics.compute_tool_metrics(ref, pred)
        self.assertEqual(set(m.values()), {1.0})
        no_call = {"role": "assistant", "content": "我不调用工具"}
        self.assertEqual(metrics.compute_tool_metrics(ref, no_call)["ToolCallUseAccuracy"], 0.0)
        self.assertEqual(metrics.compute_tool_metrics(no_call, no_call)["ToolCallUseAccuracy"], 1.0)
        wrong_args = {"role": "assistant", "content": "", "tool_calls": [call("get_weather", {"city": "上海"})]}
        self.assertEqual(metrics.compute_tool_metrics(ref, wrong_args)["ToolParamValueAccuracy"], 0.0)

    def test_plain_reference_enriched_from_gold_turns(self):
        tools = [{
            "type": "function",
            "function": {"name": "set_volume", "parameters": {
                "type": "object", "properties": {"percent": {"type": "integer"}},
            }},
        }]
        record = {
            "id": "enrich-1", "channel": "tool", "tools": tools,
            "messages": [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "把音量调到70%"},
                {"role": "assistant", "content": "Done! I've bumped the music volume up to 70 percent."},
            ],
            "gold": {
                "expected_tools": ["set_volume"],
                "turns": [{
                    "turn": 1, "user": "把音量调到70%", "expected_tools": ["set_volume"],
                    "tool_calls": [{"name": "set_volume", "arguments": {"percent": 70}}],
                }],
            },
        }
        sample = dataset_parser.normalize_record(record, 0)
        prepared = dataset_parser.prepare_eval_samples([sample], cutmode="assistant", keepmode="all")[0]
        ref = prepared["reference"]
        self.assertEqual(ref["content"], "Done! I've bumped the music volume up to 70 percent.")
        self.assertEqual(len(ref.get("tool_calls") or []), 1)
        call0 = ref["tool_calls"][0]
        self.assertEqual(call0["function"]["name"], "set_volume")
        self.assertEqual(json.loads(call0["function"]["arguments"]), {"percent": 70})
        m = metrics.compute_sample_metrics(
            ref, {"role": "assistant", "content": "我不会调用工具"}, "tool",
            prepared["tools"], gold=prepared["gold"],
        )
        self.assertEqual(m["ToolCallUseAccuracy"], 0.0)

    def test_multiturn_split_aligns_turn_tools_and_gold(self):
        final_tool = {
            "type": "function",
            "function": {"name": "new_tool", "parameters": {
                "type": "object", "properties": {"x": {"type": "string"}}, "required": ["x"],
            }},
        }
        old_tool = {
            "type": "function",
            "function": {"name": "old_tool", "parameters": {
                "type": "object", "properties": {"y": {"type": "string"}},
            }},
        }

        def call(name, args):
            return {"id": "c1", "type": "function",
                    "function": {"name": name, "arguments": json.dumps(args)}}

        record = {
            "id": "mt-1", "channel": "tool", "tools": [final_tool],
            "messages": [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "第一轮"},
                {"role": "assistant", "content": "", "tool_calls": [call("old_tool", {"y": "a"})]},
                {"role": "user", "content": "第二轮不需要工具"},
                {"role": "assistant", "content": "好的"},
                {"role": "user", "content": "第三轮"},
                {"role": "assistant", "content": "", "tool_calls": [call("new_tool", {"x": "b"})]},
            ],
            "gold": {
                "expected_tools": ["new_tool"],
                "turns": [
                    {"turn": 1, "user": "第一轮", "expected_tools": ["old_tool"]},
                    {"turn": 2, "user": "第二轮不需要工具", "expected_tools": []},
                    {"turn": 3, "user": "第三轮", "expected_tools": ["new_tool"]},
                ],
            },
        }
        sample = dataset_parser.normalize_record(record, 0)
        prepared = dataset_parser.prepare_eval_samples([sample], cutmode="assistant", keepmode="all")
        self.assertEqual(len(prepared), 3)
        self.assertEqual(prepared[0]["gold"]["expected_tools"], ["old_tool"])
        self.assertEqual(prepared[1]["gold"]["expected_tools"], [])
        self.assertEqual(prepared[1]["tools"], [])
        self.assertEqual(prepared[2]["gold"]["expected_tools"], ["new_tool"])
        self.assertEqual(len(prepared[2]["tools"]), 1)

        first = prepared[0]
        m1 = metrics.compute_sample_metrics(
            first["reference"], first["reference"], "tool", first["tools"], gold=first["gold"],
        )
        self.assertEqual(m1["ToolCallUseAccuracy"], 1.0)
        self.assertIsNone(m1["ToolFormatAccuracy"])
        self.assertIsNone(m1["ToolCategoryNameAccuracy"])
        self.assertIsNone(m1["ToolParamValueAccuracy"])

        second = prepared[1]
        plain_pred = {"role": "assistant", "content": "好的"}
        m2 = metrics.compute_sample_metrics(
            second["reference"], plain_pred, "tool", second["tools"], gold=second["gold"],
        )
        self.assertEqual(m2["ToolCallUseAccuracy"], 1.0)

        sample["tools_by_turn"] = [[old_tool], None, [final_tool]]
        prepared2 = dataset_parser.prepare_eval_samples([sample], cutmode="assistant", keepmode="all")
        self.assertEqual(prepared2[0]["tools"][0]["function"]["name"], "old_tool")
        self.assertEqual(prepared2[1]["tools"], [])
        self.assertEqual(prepared2[2]["tools"][0]["function"]["name"], "new_tool")

        # 无逐轮 tools 字段时三种策略：auto / inherit / empty
        record_no_turn = json.loads(json.dumps(record))
        sample_plain = dataset_parser.normalize_record(record_no_turn, 0)
        auto = dataset_parser.prepare_eval_samples([sample_plain], cutmode="assistant", keepmode="all", tools_policy="auto")
        self.assertEqual(len(auto[0]["tools"]), 1)   # 参考有工具调用，回退顶层 tools
        self.assertEqual(auto[1]["tools"], [])        # 该轮金标明确无需工具
        self.assertEqual(len(auto[2]["tools"]), 1)    # 最终轮沿用顶层 tools
        inherit = dataset_parser.prepare_eval_samples([sample_plain], cutmode="assistant", keepmode="all", tools_policy="inherit")
        self.assertTrue(all(len(item["tools"]) == 1 for item in inherit))
        empty = dataset_parser.prepare_eval_samples([sample_plain], cutmode="assistant", keepmode="all", tools_policy="empty")
        self.assertEqual(empty[0]["tools"], [])
        self.assertEqual(empty[1]["tools"], [])
        self.assertEqual(len(empty[2]["tools"]), 1)

    def test_final_assistant_response_omits_request_tools(self):
        tool = {
            "type": "function",
            "function": {"name": "set_volume", "parameters": {
                "type": "object", "properties": {"percent": {"type": "integer"}}, "required": ["percent"],
            }},
        }
        record = {
            "id": "final-1", "channel": "tool", "tools": [tool],
            "messages": [
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "把音量调到70%"},
                {"role": "assistant", "content": "", "tool_calls": [{
                    "id": "c1", "type": "function",
                    "function": {"name": "set_volume", "arguments": "{\"percent\": 70}"},
                }]},
                {"role": "tool", "tool_call_id": "c1", "name": "set_volume", "content": "ok"},
                {"role": "assistant", "content": "{\"done\":true,\"content\":{\"display\":\"已调到70%\",\"tts\":\"已调到70%\"}}"},
            ],
        }
        sample = dataset_parser.normalize_record(record, 0)
        prepared = dataset_parser.prepare_eval_samples([sample], cutmode="assistant", keepmode="last")[0]
        self.assertEqual(len(prepared["tools"]), 1)
        self.assertEqual(prepared["request_tools"], [])
        inherited = dataset_parser.prepare_eval_samples(
            [sample], cutmode="assistant", keepmode="last", tools_policy="inherit"
        )[0]
        self.assertEqual(len(inherited["request_tools"]), 1)
        tool_cut = dataset_parser.prepare_eval_samples([sample], cutmode="tool_call", keepmode="last")[0]
        self.assertEqual(len(tool_cut["request_tools"]), 1)


class PlatformApiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client_ctx = TestClient(app)
        cls.client = cls.client_ctx.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client_ctx.__exit__(None, None, None)

    def wait_eval(self, run_id: int, timeout: float = 10.0) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            data = self.client.get(f"/api/evaluations/{run_id}").json()
            if data["status"] in ("completed", "failed", "cancelled"):
                return data
            time.sleep(0.08)
        self.fail("评测任务超时未完成")

    def test_evaluation_pin_and_reorder(self):
        content = (json.dumps({
            "id": "order-1",
            "messages": [
                {"role": "user", "content": "你好"},
                {"role": "assistant", "content": "你好"},
            ],
        }, ensure_ascii=False) + "\n").encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("order.jsonl", content, "application/json")},
            data={"name": "排序测试集"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds_id = up.json()["id"]
        model_id = next(m["id"] for m in self.client.get("/api/models").json() if m["provider"] == "mock")
        ids = []
        for name in ("排序任务A", "排序任务B"):
            created = self.client.post("/api/evaluations", json={
                "name": name, "dataset_ids": [ds_id], "model_ids": [model_id],
            })
            self.assertEqual(created.status_code, 200, created.text)
            ids.append(created.json()["id"])
            self.assertEqual(self.wait_eval(ids[-1])["status"], "completed")
        a_id, b_id = ids

        def listed_ids():
            return [x["id"] for x in self.client.get("/api/evaluations?limit=100").json()["items"]]

        # 后创建的 B 默认在前；置顶 A 后 A 在最前
        self.assertEqual(listed_ids()[:2], [b_id, a_id])
        res = self.client.post(f"/api/evaluations/{a_id}/pin", json={"pinned": True})
        self.assertEqual(res.status_code, 200, res.text)
        items = self.client.get("/api/evaluations?limit=100").json()["items"]
        self.assertEqual(items[0]["id"], a_id)
        self.assertTrue(items[0]["pinned"])
        # 再置顶 B，最后置顶的排在最前
        self.assertEqual(self.client.post(f"/api/evaluations/{b_id}/pin", json={"pinned": True}).status_code, 200)
        self.assertEqual(listed_ids()[:2], [b_id, a_id])
        # 取消置顶后可按拖拽顺序保存
        self.assertEqual(self.client.post(f"/api/evaluations/{a_id}/pin", json={"pinned": False}).status_code, 200)
        self.assertEqual(self.client.post(f"/api/evaluations/{b_id}/pin", json={"pinned": False}).status_code, 200)
        reordered = self.client.post("/api/evaluations/reorder", json={"ordered_ids": [a_id, b_id]})
        self.assertEqual(reordered.status_code, 200, reordered.text)
        self.assertEqual(listed_ids()[:2], [a_id, b_id])
        self.assertEqual(self.client.post("/api/evaluations/999999/pin", json={"pinned": True}).status_code, 404)

    def test_full_flow(self):
        health = self.client.get("/api/health").json()
        self.assertEqual(health["status"], "ok")

        # 安全校验：不允许读取允许目录以外的本地路径
        bad = self.client.post("/api/datasets/local", json={"path": "/etc/passwd"})
        self.assertEqual(bad.status_code, 400)

        # 上传数据集
        content = (
            json.dumps({"messages": [
                {"role": "user", "content": "北京天气怎么样？"},
                {"role": "assistant", "content": "抱歉，我无法实时查询天气。"},
            ]}, ensure_ascii=False) + "\n"
            + json.dumps({"prompt": "1+1=?", "reference": "2"}, ensure_ascii=False) + "\n"
        ).encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("mini.jsonl", content, "application/json")},
            data={"name": "上传测试集"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        self.assertEqual(ds["sample_count"], 2)
        self.assertEqual(ds["channels"].get("chat"), 2)
        preview = self.client.get(f"/api/datasets/{ds['id']}/preview?limit=1").json()
        self.assertEqual(len(preview["samples"]), 1)

        # 本地路径（示例目录在允许根目录内）
        local = self.client.post("/api/datasets/local", json={
            "path": str(EXAMPLES / "sample_tool.jsonl"), "name": "工具调用示例",
        })
        self.assertEqual(local.status_code, 200, local.text)
        tool_ds = local.json()
        self.assertEqual(tool_ds["channels"].get("tool"), 4)

        # 云存储 URL（用本地 HTTP 服务模拟）
        handler = lambda *args, **kwargs: SimpleHTTPRequestHandler(*args, directory=str(EXAMPLES), **kwargs)
        server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/sample_chat.jsonl"
            cloud = self.client.post("/api/datasets/cloud", json={
                "provider": "url", "url": url, "name": "URL 示例",
            })
            self.assertEqual(cloud.status_code, 200, cloud.text)
            self.assertEqual(cloud.json()["sample_count"], 3)
        finally:
            server.shutdown()
            server.server_close()

        # 模型配置与测试
        models = self.client.get("/api/models").json()
        self.assertGreaterEqual(len(models), 1)
        mock_model = next(m for m in models if m["provider"] == "mock")
        model_id = mock_model["id"]
        test_res = self.client.post(f"/api/models/{model_id}/test").json()
        self.assertTrue(test_res["ok"])

        # 创建多指标评测（Mock judge 也返回可解析 JSON）
        created = self.client.post("/api/evaluations", json={
            "name": "工具调用评测",
            "dataset_id": tool_ds["id"],
            "model_ids": [model_id],
            "judge_model_id": model_id,
            "max_samples": 2,
            "cutmode": "assistant",
            "keepmode": "first",
            "concurrency": 2,
            "timeout": 10,
            "enable_self_condition": True,
            "enable_llm_judge": True,
        })
        self.assertEqual(created.status_code, 200, created.text)
        run_id = created.json()["id"]
        detail = self.wait_eval(run_id)
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        self.assertEqual(detail["progress"]["total"], 2)
        model_summary = detail["summary"]["models"][0]
        self.assertEqual(model_summary["sample_count"], 2)
        self.assertIn("ToolCallUseAccuracy", model_summary["metrics"])
        # 文本类 LLM 打分只针对 chat 样本，工具通道不计算 SelfCondition / LLMJudge
        self.assertNotIn("SelfCondition", model_summary["metrics"])
        self.assertNotIn("LLMJudge", model_summary["metrics"])
        self.assertIsNotNone(model_summary["overall_score"])

        samples = self.client.get(f"/api/evaluations/{run_id}/samples?page_size=10").json()
        self.assertEqual(samples["total"], 2)
        self.assertIn("metrics", samples["items"][0])

        csv_resp = self.client.get(f"/api/evaluations/{run_id}/export?format=csv&kind=samples")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("ToolCallUseAccuracy", csv_resp.text.splitlines()[0])
        jsonl_resp = self.client.get(f"/api/evaluations/{run_id}/export?format=jsonl&kind=samples")
        self.assertEqual(jsonl_resp.status_code, 200)
        self.assertEqual(len(jsonl_resp.text.strip().splitlines()), 2)
        summary_resp = self.client.get(f"/api/evaluations/{run_id}/export?format=csv&kind=summary")
        self.assertIn("ToolCallUseAccuracy", summary_resp.text)

        # chat 样本的 LLM 打分（Mock judge 也返回可解析 JSON）
        chat_created = self.client.post("/api/evaluations", json={
            "name": "Chat LLM 评分", "dataset_id": ds["id"], "model_ids": [model_id],
            "judge_model_id": model_id, "max_samples": 2, "cutmode": "assistant",
            "keepmode": "first", "concurrency": 2, "timeout": 10,
            "enable_self_condition": True, "enable_llm_judge": True,
        })
        self.assertEqual(chat_created.status_code, 200, chat_created.text)
        chat_run_id = chat_created.json()["id"]
        chat_detail = self.wait_eval(chat_run_id)
        self.assertEqual(chat_detail["status"], "completed", chat_detail.get("error"))
        chat_metrics = chat_detail["summary"]["models"][0]["metrics"]
        self.assertEqual(chat_metrics.get("SelfCondition"), 1.0)
        self.assertEqual(chat_metrics.get("LLMJudge"), 0.8)
        self.assertEqual(self.client.delete(f"/api/evaluations/{chat_run_id}").status_code, 200)

        # 被评测引用的数据集不可删除
        delete_ds = self.client.delete(f"/api/datasets/{tool_ds['id']}")
        self.assertEqual(delete_ds.status_code, 409)

        # 删除评测后可删除数据集
        self.assertEqual(self.client.delete(f"/api/evaluations/{run_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{tool_ds['id']}").status_code, 200)

    def test_frontend_index(self):
        resp = self.client.get("/")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("Eval Studio", resp.text)

    def test_fibo_openai_eval_api_flow(self):
        tools = [{
            "type": "function",
            "function": {
                "name": "system_app_set_wifi_enabled",
                "description": "开关 Wi-Fi",
                "parameters": {
                    "type": "object",
                    "properties": {"enabled": {"type": "boolean"}},
                    "required": ["enabled"],
                },
            },
        }]
        records = [
            {
                "id": "F1", "channel": "tool", "tools": tools,
                "messages": [
                    {"role": "user", "content": "打开 Wi-Fi"},
                    {"role": "assistant", "content": "", "tool_calls": [{
                        "id": "call_1", "type": "function",
                        "function": {"name": "system_app_set_wifi_enabled", "arguments": "{\"enabled\": true}"},
                    }]},
                ],
                "gold": {
                    "category": ["system"], "decision": "execute",
                    "expected_tools": ["system_app_set_wifi_enabled"],
                    "slots": {"setting": "wifi", "enabled": True},
                },
            },
            {
                "id": "F2", "channel": "tool", "tools": tools,
                "messages": [{"role": "user", "content": "讲个笑话"}],
                "gold": {"decision": "route_only", "expected_tools": [], "slots": {}},
            },
        ]
        content = ("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n").encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("fibo_eval.jsonl", content, "application/json")},
            data={"name": "fibo 契约 API"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        model_id = self.client.get("/api/models").json()[0]["id"]
        created = self.client.post("/api/evaluations", json={
            "name": "fibo 契约评测", "dataset_id": ds["id"], "model_ids": [model_id],
            "cutmode": "tool_call", "keepmode": "all", "max_samples": 5,
            "use_bleu": True,
        })
        self.assertEqual(created.status_code, 200, created.text)
        detail = self.wait_eval(created.json()["id"])
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        samples = self.client.get(f"/api/evaluations/{detail['id']}/samples?page_size=10").json()
        self.assertEqual(samples["total"], 2)
        by_gold = {s["gold"].get("decision"): s for s in samples["items"]}
        self.assertIn("execute", by_gold)
        self.assertIn("route_only", by_gold)
        self.assertIn("ToolCallUseAccuracy", by_gold["route_only"]["metrics"])
        self.assertIsNone(by_gold["route_only"]["metrics"]["BLEU-1"])
        csv_resp = self.client.get(f"/api/evaluations/{detail['id']}/export?format=csv&kind=samples")
        self.assertIn("gold_json", csv_resp.text.splitlines()[0])
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds['id']}").status_code, 200)


    def test_model_params_and_connection_config(self):
        created = self.client.post("/api/models", json={
            "name": "参数模型", "provider": "mock", "model": "mock-demo",
            "temperature": None, "max_tokens": None,
            "params": {"top_p": 0.9, "presence_penalty": 0.2, "stop": ["\n\n"]},
            "thinking_mode": "on",
            "prompt_prefix": "PREFIX\n", "prompt_suffix": "\nSUFFIX",
        })
        self.assertEqual(created.status_code, 200, created.text)
        data = created.json()
        self.assertEqual(data["params"]["top_p"], 0.9)
        self.assertEqual(data["params"]["stop"], ["\n\n"])
        self.assertEqual(data["thinking_mode"], "on")
        self.assertEqual(data["prompt_prefix"], "PREFIX\n")
        self.assertEqual(data["prompt_suffix"], "\nSUFFIX")
        self.assertIsNone(data["temperature"])
        self.assertIsNone(data["max_tokens"])
        test_cfg = self.client.post("/api/models/test", json={
            "provider": "mock", "model": "mock-demo", "params": {"top_p": 0.8},
        }).json()
        self.assertTrue(test_cfg["ok"])
        updated = self.client.put(f"/api/models/{data['id']}", json={"thinking_mode": "off"})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["thinking_mode"], "off")
        self.assertEqual(self.client.delete(f"/api/models/{data['id']}").status_code, 200)

        from app.services.llm_client import _build_payload
        payload_on = _build_payload({"model": "m", "thinking_mode": "on"}, [], [], None)
        self.assertTrue(payload_on["chat_template_kwargs"]["enable_thinking"])
        payload_off = _build_payload({"model": "m", "thinking_mode": "off"}, [], [], None)
        self.assertFalse(payload_off["chat_template_kwargs"]["enable_thinking"])
        from app.services.prompt_affixes import apply_prompt_affixes
        msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "hi"}]
        cfg = {"prompt_prefix": "PREFIX\n", "prompt_suffix": "\nSUFFIX"}
        once = apply_prompt_affixes(msgs, cfg)
        self.assertEqual(once[-1]["content"], "PREFIX\nhi\nSUFFIX")
        twice = apply_prompt_affixes(once, cfg)
        self.assertEqual(twice[-1]["content"], "PREFIX\nhi\nSUFFIX")
        self.assertEqual(msgs[-1]["content"], "hi")
        payload_override = _build_payload({
            "model": "m", "thinking_mode": "off",
            "extra_body": {"chat_template_kwargs": {"enable_thinking": True}},
        }, [], [], None)
        self.assertTrue(payload_override["chat_template_kwargs"]["enable_thinking"])
        payload_default = _build_payload({"model": "m"}, [], [], None)
        self.assertNotIn("chat_template_kwargs", payload_default)

    def test_dataset_raw_edit_export_and_multi_dataset_eval(self):
        content_a = (json.dumps({
            "id": "a1",
            "messages": [
                {"role": "user", "content": "你是谁？"},
                {"role": "assistant", "content": "我是测试模型。"},
            ],
        }, ensure_ascii=False) + "\n").encode("utf-8")
        up_a = self.client.post(
            "/api/datasets/upload",
            files={"file": ("raw_a.jsonl", content_a, "application/json")},
            data={"name": "原始数据 A"},
        )
        self.assertEqual(up_a.status_code, 200, up_a.text)
        ds_a = up_a.json()
        content_b = (json.dumps({"prompt": "1+1=?", "reference": "2"}, ensure_ascii=False) + "\n").encode("utf-8")
        up_b = self.client.post(
            "/api/datasets/upload",
            files={"file": ("raw_b.jsonl", content_b, "application/json")},
            data={"name": "原始数据 B"},
        )
        self.assertEqual(up_b.status_code, 200, up_b.text)
        ds_b = up_b.json()

        raw = self.client.get(f"/api/datasets/{ds_a['id']}/raw").json()
        self.assertIn("测试模型", raw["content"])
        self.assertEqual(self.client.get(f"/api/datasets/{ds_a['id']}/download?kind=raw").status_code, 200)
        self.assertEqual(self.client.get(f"/api/datasets/{ds_a['id']}/download?kind=samples").status_code, 200)

        samples = self.client.get(f"/api/datasets/{ds_a['id']}/preview?limit=5").json()["samples"]
        sample = samples[0]
        sample["messages"][-1]["content"] = "修改后的回答"
        upd = self.client.put(f"/api/datasets/{ds_a['id']}/samples/0", json={"sample": sample})
        self.assertEqual(upd.status_code, 200, upd.text)
        self.assertEqual(upd.json()["sample"]["messages"][-1]["content"], "修改后的回答")

        new_raw = json.dumps({
            "id": "a2",
            "messages": [
                {"role": "user", "content": "这是哪里？"},
                {"role": "assistant", "content": "这里是北京。"},
            ],
        }, ensure_ascii=False) + "\n"
        saved = self.client.put(f"/api/datasets/{ds_a['id']}/raw", json={"content": new_raw})
        self.assertEqual(saved.status_code, 200, saved.text)
        self.assertEqual(saved.json()["sample_count"], 1)
        self.assertEqual(saved.json()["channels"].get("chat"), 1)
        bad = self.client.put(f"/api/datasets/{ds_a['id']}/raw", json={"content": "not a json line"})
        self.assertEqual(bad.status_code, 400)

        model_id = next(m["id"] for m in self.client.get("/api/models").json() if m["provider"] == "mock")
        created = self.client.post("/api/evaluations", json={
            "name": "多数据集评测", "dataset_ids": [ds_a["id"], ds_b["id"]],
            "model_ids": [model_id], "max_samples": 10, "cutmode": "assistant", "keepmode": "all",
        })
        self.assertEqual(created.status_code, 200, created.text)
        detail = self.wait_eval(created.json()["id"])
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        self.assertEqual(detail["progress"]["total"], 2)
        self.assertEqual(len(detail["datasets"]), 2)
        self.assertIn("原始数据 A", detail["dataset_name"])
        rows = self.client.get(f"/api/evaluations/{detail['id']}/samples?page_size=10").json()["items"]
        self.assertEqual({r["dataset_name"] for r in rows}, {"原始数据 A", "原始数据 B"})
        csv_resp = self.client.get(f"/api/evaluations/{detail['id']}/export?format=csv&kind=samples")
        self.assertIn("dataset_name", csv_resp.text.splitlines()[0])
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds_a['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds_b['id']}").status_code, 200)


    def test_label_meta_filtering_and_metrics(self):
        """fibo 导出 meta 标签进入平台后可筛选样本与按标签重算指标。"""
        records = [
            {
                "id": "L1", "channel": "chat",
                "messages": [
                    {"role": "user", "content": "屏幕调暗一点"},
                    {"role": "assistant", "content": "已调暗屏幕"},
                ],
                "meta": {
                    "locale": "zh-CN", "stage_type": "agent", "target_stages": ["agent"],
                    "route_category": ["screen"], "source_intent": "scene.screen.brightness",
                    "dimensions": {
                        "speaker": {"key": "adult", "label": "成人"},
                        "tone": {"key": "neutral", "label": "平静"},
                    },
                    "used_tools": ["screen_get_settings"], "multi_turn": False,
                },
            },
            {
                "id": "L2", "channel": "chat",
                "messages": [
                    {"role": "user", "content": "讲个笑话"},
                    {"role": "assistant", "content": "有一只螃蟹..."},
                ],
                "meta": {
                    "locale": "en-US", "stage_type": "router", "target_stages": ["router"],
                    "route_category": ["chat"], "source_intent": "scene.chat.joke",
                    "dimensions": {
                        "speaker": {"key": "child", "label": "儿童"},
                        "tone": {"key": "polite", "label": "礼貌"},
                    },
                    "used_tools": [], "multi_turn": False,
                },
            },
        ]
        content = "\n".join(json.dumps(r, ensure_ascii=False) for r in records).encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("fibo_labels.jsonl", content, "application/json")},
            data={"name": "标签筛选测试集"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        models = self.client.get("/api/models").json()
        mock = next(m for m in models if m["provider"] == "mock")
        created = self.client.post("/api/evaluations", json={
            "name": "标签指标评测", "dataset_id": ds["id"], "model_ids": [mock["id"]],
            "cutmode": "assistant", "keepmode": "last", "concurrency": 2, "timeout": 10,
            "use_bleu": True, "use_rouge": True, "use_tool_metrics": False,
            "use_llm_judge": False,
        })
        self.assertEqual(created.status_code, 200, created.text)
        run_id = created.json()["id"]
        detail = self.wait_eval(run_id)
        self.assertEqual(detail["status"], "completed", detail.get("error"))

        preview = self.client.get(f"/api/datasets/{ds['id']}/preview?limit=5").json()
        self.assertEqual(preview["samples"][0]["meta"]["route_category"], ["screen"])

        all_samples = self.client.get(f"/api/evaluations/{run_id}/samples?page_size=10").json()
        self.assertEqual(all_samples["total"], 2)
        self.assertEqual(all_samples["items"][0]["meta"]["route_category"], ["screen"])
        axes = {a["key"]: a for a in all_samples["label_options"]["axes"]}
        self.assertIn("route_category", axes)
        self.assertIn("dim:speaker", axes)
        self.assertEqual(axes["dim:speaker"]["label"], "泛化维度·说话人对象")

        filtered = self.client.get(
            f"/api/evaluations/{run_id}/metrics?route_category=screen&dim_speaker=adult"
        ).json()
        self.assertEqual(filtered["total_samples"], 1)
        self.assertEqual(filtered["all_samples"], 2)
        self.assertEqual(filtered["models"][0]["sample_count"], 1)
        self.assertIsNotNone(filtered["models"][0]["overall_score"])

        router_only = self.client.get(f"/api/evaluations/{run_id}/metrics?stage_type=router").json()
        self.assertEqual(router_only["total_samples"], 1)
        self.assertEqual(router_only["models"][0]["sample_count"], 1)

        # 别名（category/tool/stage）与同轴多值 OR 均可用
        alias_metrics = self.client.get(
            f"/api/evaluations/{run_id}/metrics?tool=screen_get_settings&stage=agent"
        ).json()
        self.assertEqual(alias_metrics["total_samples"], 1)
        self.assertEqual(alias_metrics["filters"]["used_tool"], ["screen_get_settings"])
        self.assertEqual(alias_metrics["filters"]["stage_type"], ["agent"])
        or_metrics = self.client.get(
            f"/api/evaluations/{run_id}/metrics?stage_type=router,agent"
        ).json()
        self.assertEqual(or_metrics["total_samples"], 2)
        self.assertEqual(or_metrics["all_samples"], 2)

        filtered_samples = self.client.get(
            f"/api/evaluations/{run_id}/samples?stage_type=router&page_size=10"
        ).json()
        self.assertEqual(filtered_samples["total"], 1)
        self.assertEqual(filtered_samples["items"][0]["meta"]["source_intent"], "scene.chat.joke")

        jsonl_resp = self.client.get(f"/api/evaluations/{run_id}/export?format=jsonl&kind=samples")
        self.assertEqual(jsonl_resp.status_code, 200)
        exported = [json.loads(line) for line in jsonl_resp.text.strip().splitlines()]
        self.assertTrue(all("meta" in item for item in exported))

        # 导出同样支持标签筛选：样本 JSONL / CSV 只包含命中标签的样本，汇总按筛选子集重算
        filtered_jsonl = self.client.get(
            f"/api/evaluations/{run_id}/export?format=jsonl&kind=samples&route_category=screen"
        )
        self.assertEqual(filtered_jsonl.status_code, 200)
        self.assertIn("_filtered", filtered_jsonl.headers.get("content-disposition", ""))
        filtered_exported = [json.loads(line) for line in filtered_jsonl.text.strip().splitlines()]
        self.assertEqual(len(filtered_exported), 1)
        self.assertEqual(filtered_exported[0]["meta"]["route_category"], ["screen"])
        filtered_csv = self.client.get(
            f"/api/evaluations/{run_id}/export?format=csv&kind=samples&stage_type=router"
        )
        self.assertEqual(filtered_csv.status_code, 200)
        self.assertEqual(len(filtered_csv.text.strip().splitlines()), 2)
        filtered_summary = self.client.get(
            f"/api/evaluations/{run_id}/export?format=jsonl&kind=summary&route_category=screen"
        )
        self.assertEqual(filtered_summary.status_code, 200)
        self.assertTrue(filtered_summary.text.strip())
        self.assertEqual(self.client.delete(f"/api/evaluations/{run_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds['id']}").status_code, 200)

    def test_metric_selection_and_chat_llm_judge(self):
        content = (json.dumps({
            "id": "chat-1",
            "messages": [
                {"role": "user", "content": "请介绍一下你自己"},
                {"role": "assistant", "content": "我是一个用于评测演示的测试模型。"},
            ],
        }, ensure_ascii=False) + "\n").encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("chat_metric.jsonl", content, "application/json")},
            data={"name": "Chat 指标测试"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        model_id = next(m["id"] for m in self.client.get("/api/models").json() if m["provider"] == "mock")

        # 默认：BLEU/ROUGE 不选，LLM 语义评测（内容一致性 + 回答合理性）默认选中
        created = self.client.post("/api/evaluations", json={
            "name": "默认指标", "dataset_ids": [ds["id"]], "model_ids": [model_id],
            "judge_model_id": model_id, "cutmode": "assistant", "keepmode": "all",
        })
        self.assertEqual(created.status_code, 200, created.text)
        detail = self.wait_eval(created.json()["id"])
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        self.assertEqual(detail["config"]["judge_max_tokens"], 800)
        self.assertEqual(detail["config"]["judge_context_chars"], 8000)
        self.assertFalse(detail["config"]["judge_only_chat"])
        metrics = detail["summary"]["models"][0]["metrics"]
        self.assertEqual(metrics.get("LLMConsistency"), 1.0)
        self.assertEqual(metrics.get("LLMReasonableness"), 0.75)
        self.assertNotIn("BLEU-1", metrics)
        self.assertNotIn("Rouge-L-F", metrics)
        self.assertNotIn("ToolCallUseAccuracy", metrics)
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail['id']}").status_code, 200)

        # 显式勾选 BLEU / ROUGE / 工具指标，关闭 LLM 语义评测
        created2 = self.client.post("/api/evaluations", json={
            "name": "文本指标", "dataset_ids": [ds["id"]], "model_ids": [model_id],
            "use_bleu": True, "use_rouge": True, "use_tool_metrics": True,
            "use_llm_judge": False,
        })
        self.assertEqual(created2.status_code, 200, created2.text)
        detail2 = self.wait_eval(created2.json()["id"])
        self.assertEqual(detail2["status"], "completed", detail2.get("error"))
        metrics2 = detail2["summary"]["models"][0]["metrics"]
        self.assertIn("BLEU-1", metrics2)
        self.assertIn("Rouge-L-F", metrics2)
        self.assertIn("ExactMatch", metrics2)
        self.assertNotIn("LLMConsistency", metrics2)
        self.assertNotIn("LLMReasonableness", metrics2)
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail2['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds['id']}").status_code, 200)

        # 工具样本：有文本参考答案时，默认（judge_only_chat=False）也会计算 LLMJudge
        tool_content = (json.dumps({
            "id": "tool-judge-1", "channel": "tool",
            "tools": [{"type": "function", "function": {"name": "set_volume", "parameters": {
                "type": "object", "properties": {"percent": {"type": "integer"}},
            }}}],
            "messages": [
                {"role": "user", "content": "把音量调高一点"},
                {"role": "assistant", "content": "好的，已为您调高音量。"},
            ],
            "gold": {
                "expected_tools": ["set_volume"],
                "turns": [{"turn": 1, "user": "把音量调高一点", "expected_tools": ["set_volume"],
                           "tool_calls": [{"name": "set_volume", "arguments": {"percent": 70}}]}],
            },
        }, ensure_ascii=False) + "\n").encode("utf-8")
        up_tool = self.client.post(
            "/api/datasets/upload",
            files={"file": ("tool_judge.jsonl", tool_content, "application/json")},
            data={"name": "工具文本打分"},
        )
        self.assertEqual(up_tool.status_code, 200, up_tool.text)
        ds_tool = up_tool.json()
        created3 = self.client.post("/api/evaluations", json={
            "name": "工具样本 LLMJudge", "dataset_ids": [ds_tool["id"]], "model_ids": [model_id],
            "judge_model_id": model_id, "enable_llm_judge": True,
        })
        self.assertEqual(created3.status_code, 200, created3.text)
        detail3 = self.wait_eval(created3.json()["id"])
        self.assertEqual(detail3["status"], "completed", detail3.get("error"))
        metrics3 = detail3["summary"]["models"][0]["metrics"]
        self.assertEqual(metrics3.get("LLMJudge"), 0.8)
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail3['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds_tool['id']}").status_code, 200)


    def test_router_json_output_eval(self):
        user_text = "声音调大一点"
        record = {
            "id": "F90001",
            "channel": "router",
            "messages": [
                {"role": "system", "content": 'You route the CURRENT user request. Return JSON only: {"category":[...],"app_mention":[...]}.'},
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": '{"category":["volume"],"app_mention":[]}'},
            ],
            "meta": {"stage_type": "router", "route_category": "volume", "source_intent": "volume.relative_up"},
        }
        content = (json.dumps(record, ensure_ascii=False) + "\n").encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("router.jsonl", content, "application/json")},
            data={"name": "路由JSON测试"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        preview = self.client.get(f"/api/datasets/{ds['id']}/preview?limit=5").json()
        self.assertEqual(preview["samples"][0]["channel"], "router")
        model_id = next(m["id"] for m in self.client.get("/api/models").json() if m["provider"] == "mock")
        created = self.client.post("/api/evaluations", json={
            "name": "路由JSON校验", "dataset_ids": [ds["id"]], "model_ids": [model_id],
            "use_bleu": False, "use_rouge": False, "use_tool_metrics": False,
            "use_json_metrics": True, "use_llm_judge": False,
            "use_llm_consistency": False, "use_llm_reasonableness": False,
            "enable_llm_judge": False, "enable_self_condition": False,
        })
        self.assertEqual(created.status_code, 200, created.text)
        detail = self.wait_eval(created.json()["id"])
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        self.assertTrue(detail["config"]["metric_selection"]["json"])
        metrics = detail["summary"]["models"][0]["metrics"]
        # mock 路由模型固定输出 {"category":["chat"],"app_mention":[]}
        self.assertEqual(metrics.get("JSONFormatAccuracy"), 1.0)
        self.assertEqual(metrics.get("JSONFieldAccuracy"), 1.0)
        self.assertEqual(metrics.get("JSONValueAccuracy"), 0.5)
        self.assertEqual(metrics.get("RouterCategoryAccuracy"), 0.0)
        self.assertEqual(metrics.get("RouterCategoryF1"), 0.0)
        self.assertEqual(metrics.get("RouterAppMentionAccuracy"), 1.0)
        self.assertIsNotNone(detail["summary"]["models"][0]["overall_score"])
        samples = self.client.get(f"/api/evaluations/{detail['id']}/samples?page_size=5").json()
        self.assertEqual(samples["items"][0]["channel"], "router")
        self.assertEqual(samples["items"][0]["metrics"].get("JSONFormatAccuracy"), 1.0)
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds['id']}").status_code, 200)

    def test_metric_score_filter_samples_and_export(self):
        sys_msg = 'You route the CURRENT user request. Return JSON only: {"category":[...],"app_mention":[...]}.'
        records = [
            {"id": "F91001", "channel": "router", "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "声音调大一点"},
                {"role": "assistant", "content": '{"category":["volume"],"app_mention":[]}'},
            ], "meta": {"stage_type": "router", "route_category": "volume"}},
            {"id": "F91002", "channel": "router", "messages": [
                {"role": "system", "content": sys_msg},
                {"role": "user", "content": "你好呀"},
                {"role": "assistant", "content": '{"category":["chat"],"app_mention":[]}'},
            ], "meta": {"stage_type": "router", "route_category": "chat"}},
        ]
        content = ("\n".join(json.dumps(r, ensure_ascii=False) for r in records) + "\n").encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("router_filter.jsonl", content, "application/json")},
            data={"name": "指标筛选测试"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        model_id = next(m["id"] for m in self.client.get("/api/models").json() if m["provider"] == "mock")
        created = self.client.post("/api/evaluations", json={
            "name": "指标筛选评测", "dataset_ids": [ds["id"]], "model_ids": [model_id],
            "use_bleu": False, "use_rouge": False, "use_tool_metrics": False,
            "use_json_metrics": True, "use_llm_judge": False,
            "use_llm_consistency": False, "use_llm_reasonableness": False,
            "enable_llm_judge": False, "enable_self_condition": False,
        })
        self.assertEqual(created.status_code, 200, created.text)
        detail = self.wait_eval(created.json()["id"])
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        run_id = detail["id"]

        all_samples = self.client.get(f"/api/evaluations/{run_id}/samples?page_size=10").json()
        self.assertEqual(all_samples["total"], 2)
        option_keys = {o["key"] for o in all_samples["metric_filter_options"]}
        self.assertIn("RouterCategoryAccuracy", option_keys)
        self.assertIn("JSONFormatAccuracy", option_keys)

        eq_one = self.client.get(
            f"/api/evaluations/{run_id}/samples?metric_filter=RouterCategoryAccuracy:eq:1"
        ).json()
        self.assertEqual(eq_one["total"], 1)
        self.assertEqual(eq_one["items"][0]["metrics"].get("RouterCategoryAccuracy"), 1.0)
        self.assertIn('"chat"', eq_one["items"][0]["prediction"]["content"])

        lt_one = self.client.get(
            f"/api/evaluations/{run_id}/samples?metric_filter=RouterCategoryAccuracy:lt:1"
        ).json()
        self.assertEqual(lt_one["total"], 1)
        self.assertEqual(lt_one["items"][0]["metrics"].get("RouterCategoryAccuracy"), 0.0)

        null_rows = self.client.get(
            f"/api/evaluations/{run_id}/samples?metric_filter=JSONExactMatch:isnull"
        ).json()
        self.assertEqual(null_rows["total"], 0)

        filtered_metrics = self.client.get(
            f"/api/evaluations/{run_id}/metrics?metric_filter=RouterCategoryAccuracy:eq:1"
        ).json()
        self.assertEqual(filtered_metrics["total_samples"], 1)
        self.assertEqual(filtered_metrics["models"][0]["metrics"].get("RouterCategoryAccuracy"), 1.0)

        exported = self.client.get(
            f"/api/evaluations/{run_id}/export?format=jsonl&kind=samples"
            "&metric_filter=RouterCategoryAccuracy:eq:1"
        )
        self.assertEqual(exported.status_code, 200, exported.text)
        self.assertEqual(len([ln for ln in exported.text.splitlines() if ln.strip()]), 1)

        self.assertEqual(self.client.delete(f"/api/evaluations/{run_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds['id']}").status_code, 200)

    def test_llm_judge_dimensions_and_reasons(self):
        content = (json.dumps({
            "id": "dim-1",
            "messages": [
                {"role": "user", "content": "2+2=?"},
                {"role": "assistant", "content": "4"},
            ],
        }, ensure_ascii=False) + "\n").encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("dim.jsonl", content, "application/json")},
            data={"name": "维度理由测试"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        model_id = next(m["id"] for m in self.client.get("/api/models").json() if m["provider"] == "mock")
        created = self.client.post("/api/evaluations", json={
            "name": "维度/理由测试", "dataset_ids": [ds["id"]], "model_ids": [model_id],
            "judge_model_id": model_id,
            "use_llm_consistency": True, "use_llm_reasonableness": False,
            "use_llm_judge": False,
            "enable_llm_judge": True,
            "llm_judge_overall": False,
            "llm_judge_dims": ["accuracy", "relevance"],
            "use_bleu": False, "use_rouge": False, "use_tool_metrics": False,
        })
        self.assertEqual(created.status_code, 200, created.text)
        detail = self.wait_eval(created.json()["id"])
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        cfg = detail["config"]
        self.assertEqual(cfg["llm_judge_dims"], ["accuracy", "relevance"])
        self.assertFalse(cfg["llm_judge_overall"])
        metrics = detail["summary"]["models"][0]["metrics"]
        self.assertEqual(metrics.get("LLMConsistency"), 1.0)
        self.assertNotIn("LLMReasonableness", metrics)
        self.assertEqual(metrics.get("LLMJudgeAccuracy"), 0.8)
        self.assertEqual(metrics.get("LLMJudgeRelevance"), 0.8)
        self.assertNotIn("LLMJudge", metrics)
        self.assertNotIn("LLMJudgeCompleteness", metrics)
        self.assertIsNotNone(detail["summary"]["models"][0]["overall_score"])
        samples = self.client.get(f"/api/evaluations/{detail['id']}/samples?page_size=5").json()
        extra = samples["items"][0]["extra"]
        self.assertIn("accuracy", extra["llm_judge"]["reasons"])
        self.assertTrue(extra["llm_judge"]["reasons"]["accuracy"])
        self.assertTrue(extra["llm_chat_judge"]["reasons"]["consistency"])

        # 开启 LLM 综合评分但未选总分且未选维度时，默认输出五个维度分数
        created2 = self.client.post("/api/evaluations", json={
            "name": "默认五维", "dataset_ids": [ds["id"]], "model_ids": [model_id],
            "judge_model_id": model_id, "use_llm_judge": False,
            "enable_llm_judge": True, "llm_judge_overall": False, "llm_judge_dims": [],
            "use_bleu": False, "use_rouge": False, "use_tool_metrics": False,
        })
        self.assertEqual(created2.status_code, 200, created2.text)
        detail2 = self.wait_eval(created2.json()["id"])
        self.assertEqual(detail2["status"], "completed", detail2.get("error"))
        m2 = detail2["summary"]["models"][0]["metrics"]
        for key in ("LLMJudgeAccuracy", "LLMJudgeRelevance", "LLMJudgeCompleteness",
                    "LLMJudgeClarity", "LLMJudgeInstruction"):
            self.assertEqual(m2.get(key), 0.8)
        self.assertNotIn("LLMJudge", m2)
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail2['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/evaluations/{detail['id']}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds['id']}").status_code, 200)

    def test_evaluation_rerun(self):
        self.assertEqual(self.client.post("/api/evaluations/999999/rerun").status_code, 404)
        content = (json.dumps({
            "id": "rerun-1",
            "messages": [
                {"role": "user", "content": "你好"},
                {"role": "assistant", "content": "你好，有什么可以帮您？"},
            ],
        }, ensure_ascii=False) + "\n").encode("utf-8")
        up = self.client.post(
            "/api/datasets/upload",
            files={"file": ("rerun.jsonl", content, "application/json")},
            data={"name": "重评测试集"},
        )
        self.assertEqual(up.status_code, 200, up.text)
        ds = up.json()
        model_id = next(m["id"] for m in self.client.get("/api/models").json() if m["provider"] == "mock")
        created = self.client.post("/api/evaluations", json={
            "name": "可重评任务", "dataset_ids": [ds["id"]], "model_ids": [model_id],
            "judge_model_id": model_id, "use_bleu": True, "enable_llm_judge": True,
            "judge_max_tokens": 512, "judge_context_chars": 4000, "judge_only_chat": True,
            "split_tools_policy": "empty",
        })
        self.assertEqual(created.status_code, 200, created.text)
        first_id = created.json()["id"]
        self.assertEqual(self.wait_eval(first_id)["status"], "completed")

        # 重命名
        renamed = self.client.put(f"/api/evaluations/{first_id}", json={"name": "已重命名的任务"})
        self.assertEqual(renamed.status_code, 200, renamed.text)
        self.assertEqual(renamed.json()["name"], "已重命名的任务")
        self.assertEqual(self.client.get(f"/api/evaluations/{first_id}").json()["name"], "已重命名的任务")
        self.assertEqual(self.client.put(f"/api/evaluations/{first_id}", json={"name": "  "}).status_code, 400)
        self.assertEqual(self.client.put("/api/evaluations/999999", json={"name": "x"}).status_code, 404)

        rerun = self.client.post(f"/api/evaluations/{first_id}/rerun")
        self.assertEqual(rerun.status_code, 200, rerun.text)
        new_id = rerun.json()["id"]
        self.assertNotEqual(new_id, first_id)
        detail = self.wait_eval(new_id)
        self.assertEqual(detail["status"], "completed", detail.get("error"))
        self.assertEqual(detail["dataset_ids"] if "dataset_ids" in detail else detail["config"]["dataset_ids"], [ds["id"]])
        self.assertEqual(detail["config"]["judge_max_tokens"], 512)
        self.assertEqual(detail["config"]["judge_context_chars"], 4000)
        self.assertEqual(detail["config"]["split_tools_policy"], "empty")
        self.assertTrue(detail["config"]["metric_selection"]["bleu"])
        samples = self.client.get(f"/api/evaluations/{new_id}/samples?page_size=10").json()
        self.assertEqual(samples["total"], 1)
        self.assertIn("BLEU-1", samples["items"][0]["metrics"])
        self.assertEqual(self.client.delete(f"/api/evaluations/{new_id}").status_code, 200)
        # SwanLab 上报接口：不存在返回 404；正常流程接入（mock SDK 调用）
        self.assertEqual(self.client.post("/api/evaluations/999999/swanlab", json={}).status_code, 404)
        from unittest import mock
        with mock.patch("app.api.swanlab.push_evaluation_to_swanlab",
                        return_value={"ok": True, "url": "https://swanlab.cn/test", "metrics_count": 2}) as m_push:
            resp = self.client.post(f"/api/evaluations/{first_id}/swanlab", json={
                "project": "demo", "experiment_name": "exp-1",
            })
            self.assertEqual(resp.status_code, 200, resp.text)
            self.assertEqual(resp.json()["url"], "https://swanlab.cn/test")
            self.assertEqual(m_push.call_args.kwargs["project"], "demo")
        # 远端不可用时自动回退到本地 offline SwanLab，且不影响任务本身
        import sys
        import types
        from app.services.swanlab_export import push_evaluation_to_swanlab
        calls = []

        class FakeRun:
            id = "localrun1"
            dir = "/tmp/swanlab_local_test"
            url = ""

        fake = types.SimpleNamespace()

        def fake_init(**kwargs):
            calls.append(kwargs)
            if kwargs.get("mode") == "online":
                raise RuntimeError("network down")
            return FakeRun()

        fake.init = fake_init
        fake.log = lambda data: None
        fake.finish = lambda: None
        with mock.patch.dict(sys.modules, {"swanlab": fake}):
            fallback = push_evaluation_to_swanlab(first_id, project="demo", experiment_name="fallback-test")
        self.assertTrue(fallback["ok"])
        self.assertEqual(fallback["mode"], "offline")
        self.assertTrue(fallback["fallback"])
        self.assertEqual(fallback["local_path"], "/tmp/swanlab_local_test")
        self.assertTrue(any(c.get("mode") == "offline" for c in calls))
        sync_info = self.client.get(f"/api/evaluations/{first_id}").json()["swanlab_sync"]
        self.assertEqual(sync_info["mode"], "offline")
        self.assertEqual(self.client.delete(f"/api/evaluations/{first_id}").status_code, 200)
        self.assertEqual(self.client.delete(f"/api/datasets/{ds['id']}").status_code, 200)


class OverallScoreStrictTest(unittest.TestCase):
    """综合分需与汇报口径一致：单样本全部适用核心指标同时通过的任务级严格口径。"""

    def test_strict_overall_score_by_direction(self):
        from app.services.run_summary import _overall_score

        tool_samples = [
            {"ToolCallUseAccuracy": 1.0, "ToolFormatAccuracy": 1.0, "ToolCategoryNameAccuracy": 1.0, "ToolParamValueAccuracy": 1.0},
            {"ToolCallUseAccuracy": 1.0, "ToolFormatAccuracy": 1.0, "ToolCategoryNameAccuracy": 0.0, "ToolParamValueAccuracy": 0.0},
            {"ToolCallUseAccuracy": 0.0, "ToolFormatAccuracy": None, "ToolCategoryNameAccuracy": None, "ToolParamValueAccuracy": None},
        ]
        self.assertEqual(_overall_score(tool_samples), round(1 / 3, 4))

        router_samples = [
            {"RouterCategoryAccuracy": 1.0, "RouterAppMentionAccuracy": 1.0, "JSONFormatAccuracy": 0.5, "JSONExactMatch": 0.0},
            {"RouterCategoryAccuracy": 1.0, "RouterAppMentionAccuracy": 0.0},
        ]
        self.assertEqual(_overall_score(router_samples), 0.5)

        agent_samples = [
            {"ToolCallUseAccuracy": 1.0, "AgentFormatAccuracy": 1.0, "AgentDoneAccuracy": 1.0, "AgentDisplayTtsConsistency": 1.0},
            {"ToolCallUseAccuracy": 1.0, "AgentFormatAccuracy": 1.0, "AgentDoneAccuracy": 1.0, "AgentDisplayTtsConsistency": None},
            {"ToolCallUseAccuracy": 1.0, "AgentFormatAccuracy": 0.0, "AgentDoneAccuracy": 0.0, "AgentDisplayTtsConsistency": 0.0},
        ]
        self.assertEqual(_overall_score(agent_samples), round(2 / 3, 4))

    def test_generic_metrics_keep_mean_fallback(self):
        from app.services.run_summary import _overall_score

        samples = [{"BLEU-1": 0.5, "Rouge-L-F": 0.7}, {"BLEU-1": 0.9, "Rouge-L-F": 0.5}]
        self.assertEqual(_overall_score(samples), 0.65)


class CodeSizeGuardTest(unittest.TestCase):
    """约定：app/ 下单个源码文件不超过 300 行、12KB，超出请按职责拆分模块。"""

    def test_app_source_files_not_too_large(self):
        max_lines = 300
        max_bytes = 12 * 1024
        suffixes = {".py", ".js", ".css", ".html"}
        offenders = []
        for path in (ROOT / "app").rglob("*"):
            if not path.is_file() or path.suffix not in suffixes or "__pycache__" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            lines = len(text.splitlines())
            size = path.stat().st_size
            if lines > max_lines or size > max_bytes:
                offenders.append(f"{path.relative_to(ROOT)} ({lines} 行 / {size} 字节)")
        self.assertEqual(offenders, [], "以下文件超过单文件大小约束，请拆分：" + "; ".join(offenders))


if __name__ == "__main__":
    unittest.main(verbosity=2)
