"""sample_labels 标签轴提取、分面统计与筛选语义测试。"""
from __future__ import annotations

import json
import unittest
from types import SimpleNamespace

from app.services.sample_labels import (
    build_label_facets,
    filter_rows_by_labels,
    parse_label_filters,
    row_matches_filters,
    sample_label_values,
)


def _row(meta: dict) -> dict:
    return {"meta": json.dumps(meta, ensure_ascii=False)}


class SampleLabelsTest(unittest.TestCase):
    def test_sample_label_values_extracts_axes_and_fallbacks(self):
        meta = {
            "target_stages": ["router", "agent"],
            "route_categories": ["screen", "volume"],
            "intent_code": "scene.mixed.screen_volume",
            "locale": "zh-CN",
            "app_mentions": ["YouTube"],
            "used_tool": ["screen_get_settings"],
            "expected_tools": ["screen_get_settings", "system_app_adjust_volume"],
            "multi_turn": False,
            "generation_mode": "llm",
            "generation_model": "qwen",
            "multiturn_prompt_key": "multiturn_plan",
            "dimensions": {
                "speaker": {"key": "adult", "label": "成年住户"},
                "tone": {"key": "neutral", "label": "平静"},
            },
        }
        values = sample_label_values(meta)
        # 无 stage_type 时由 target_stages 推导
        self.assertEqual(values["stage_type"], ["both"])
        self.assertEqual(values["route_category"], ["screen", "volume"])
        self.assertEqual(values["source_intent"], ["scene.mixed.screen_volume"])
        self.assertEqual(values["app_mention"], ["YouTube"])
        self.assertEqual(values["used_tool"], ["screen_get_settings"])
        self.assertEqual(values["expected_tool"], ["screen_get_settings", "system_app_adjust_volume"])
        self.assertEqual(values["multi_turn"], ["false"])
        self.assertEqual(values["generation_mode"], ["llm"])
        self.assertEqual(values["generation_model"], ["qwen"])
        self.assertEqual(values["prompt_key"], ["multiturn_plan"])
        self.assertEqual(values["dim:speaker"], ["adult"])
        self.assertEqual(values["dim:tone"], ["neutral"])

        self.assertEqual(sample_label_values({}), {})
        self.assertEqual(sample_label_values({"target_stages": ["router"]})["stage_type"], ["router"])

    def test_parse_label_filters_supports_aliases_multi_values_and_dimensions(self):
        query = SimpleNamespace(multi_items=lambda: [
            ("category", "screen,volume"),
            ("tool", "screen_get_settings"),
            ("tool", "system_app_adjust_volume"),
            ("dim_speaker", "adult"),
            ("stage", "both"),
            ("multi_turn", "TRUE"),
            ("unknown_axis", "ignored"),
        ])
        filters = parse_label_filters(query)
        self.assertEqual(filters["route_category"], ["screen", "volume"])
        self.assertEqual(filters["used_tool"], ["screen_get_settings", "system_app_adjust_volume"])
        self.assertEqual(filters["dim:speaker"], ["adult"])
        self.assertEqual(filters["stage_type"], ["both"])
        self.assertEqual(filters["multi_turn"], ["true"])
        self.assertNotIn("unknown_axis", filters)

        plain = parse_label_filters({"intent_code": "scene.screen.brightness", "dim:tone": "neutral"})
        self.assertEqual(plain["source_intent"], ["scene.screen.brightness"])
        self.assertEqual(plain["dim:tone"], ["neutral"])
        self.assertEqual(parse_label_filters(None), {})

    def test_filters_use_or_within_axis_and_across_axes(self):
        rows = [
            _row({
                "stage_type": "both",
                "route_category": ["screen"],
                "dimensions": {"speaker": {"key": "adult", "label": "成年住户"}},
            }),
            _row({
                "stage_type": "agent",
                "route_category": ["volume"],
                "dimensions": {"speaker": {"key": "adult", "label": "成年住户"}},
            }),
            _row({
                "stage_type": "router",
                "route_category": ["chat"],
                "dimensions": {"speaker": {"key": "child", "label": "儿童"}},
            }),
        ]
        matched = filter_rows_by_labels(
            rows, {"route_category": ["screen", "chat"], "dim:speaker": ["adult"]}
        )
        self.assertEqual(len(matched), 1)
        self.assertIs(matched[0], rows[0])
        self.assertTrue(row_matches_filters(rows[0], {"route_category": ["screen"], "stage_type": ["both"]}))
        self.assertFalse(row_matches_filters(rows[1], {"route_category": ["screen"]}))
        # 空筛选条件原样返回全部样本
        self.assertEqual(len(filter_rows_by_labels(rows, {})), 3)

    def test_build_label_facets_counts_and_labels(self):
        rows = [
            _row({
                "stage_type": "both",
                "route_category": ["screen"],
                "dimensions": {"speaker": {"key": "adult", "label": "成年住户"}},
            }),
            _row({
                "stage_type": "agent",
                "route_category": ["volume"],
                "dimensions": {"speaker": {"key": "adult", "label": "成年住户"}},
            }),
            _row({"route_category": ["chat"], "target_stages": ["router"]}),
        ]
        facets = build_label_facets(rows)
        axes = {axis["key"]: axis for axis in facets["axes"]}
        # 简单轴按 SIMPLE_AXES 顺序排列，维度轴追加在后
        self.assertEqual([a["key"] for a in facets["axes"][:2]], ["stage_type", "route_category"])
        self.assertEqual(axes["stage_type"]["label"], "数据类型/阶段")
        route_values = {v["key"]: v for v in axes["route_category"]["values"]}
        self.assertEqual(route_values["screen"]["label"], "屏幕")
        self.assertEqual(route_values["screen"]["count"], 1)
        speaker_values = {v["key"]: v for v in axes["dim:speaker"]["values"]}
        self.assertEqual(speaker_values["adult"]["count"], 2)
        self.assertEqual(speaker_values["adult"]["label"], "成年住户")
        self.assertEqual(axes["dim:speaker"]["label"], "泛化维度·说话人对象")


if __name__ == "__main__":
    unittest.main()
