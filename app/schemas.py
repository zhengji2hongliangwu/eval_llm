"""FastAPI 请求模型。"""
from __future__ import annotations

from typing import Any, Dict, Literal, Optional

from pydantic import BaseModel, Field


class DatasetLocalIn(BaseModel):
    path: str = Field(..., description="容器/本机可见的文件路径（需位于 LOCAL_FILE_ROOTS 允许目录内）")
    name: Optional[str] = None
    channel: Optional[str] = None


class DatasetCloudIn(BaseModel):
    provider: Literal["minio", "s3", "aliyun_oss", "url"] = "url"
    url: Optional[str] = Field(None, description="对象 URL，如 s3://bucket/key、oss://bucket/key 或 http(s)://...")
    endpoint: Optional[str] = None
    bucket: Optional[str] = None
    object_key: Optional[str] = None
    key: Optional[str] = None
    access_key: Optional[str] = None
    secret_key: Optional[str] = None
    region: Optional[str] = None
    force_path_style: Optional[bool] = None
    filename: Optional[str] = None
    name: Optional[str] = None
    channel: Optional[str] = None


class DatasetExampleIn(BaseModel):
    example: str = ""


class DatasetRawIn(BaseModel):
    content: str = ""


class DatasetSampleIn(BaseModel):
    sample: Dict[str, Any] = Field(default_factory=dict)


class ModelIn(BaseModel):
    name: str = ""
    provider: Literal["openai_compatible", "mock"] = "openai_compatible"
    base_url: str = ""
    api_key: str = ""
    model: str = ""
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    params: Dict[str, Any] = Field(default_factory=dict, description="采样/请求参数（top_p、presence_penalty 等，可空）")
    thinking_mode: Literal["", "on", "off"] = Field("", description="思考模式：''默认不传 / on开启 / off关闭")
    prompt_prefix: str = Field("", description="拼接在最后一条 user 消息内容之前的固定前缀（如路由模型指令）")
    prompt_suffix: str = Field("", description="拼接在最后一条 user 消息内容之后的固定后缀")
    headers: Dict[str, Any] = Field(default_factory=dict)
    extra_body: Dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


class ModelUpdate(BaseModel):
    name: Optional[str] = None
    provider: Optional[Literal["openai_compatible", "mock"]] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
    params: Optional[Dict[str, Any]] = None
    thinking_mode: Optional[Literal["", "on", "off"]] = None
    prompt_prefix: Optional[str] = None
    prompt_suffix: Optional[str] = None
    headers: Optional[Dict[str, Any]] = None
    extra_body: Optional[Dict[str, Any]] = None
    enabled: Optional[bool] = None


class EvaluationRenameIn(BaseModel):
    name: str = Field(..., description="新的评测任务名称")


class EvaluationPinIn(BaseModel):
    pinned: bool = Field(..., description="是否置顶")


class EvaluationReorderIn(BaseModel):
    ordered_ids: list[int] = Field(..., min_length=1, description="按列表展示顺序排列的评测任务 ID")


class EvaluationIn(BaseModel):
    name: str = "未命名评测"
    dataset_id: Optional[int] = None
    dataset_ids: list[int] = Field(default_factory=list, description="参与评测的数据集（支持多选）")
    model_ids: list[int] = Field(..., min_length=1)
    judge_model_id: Optional[int] = None
    max_samples: int = Field(0, ge=0, description="0 表示不限制；按数据集顺序截断")
    cutmode: Literal["assistant", "tool_call"] = "assistant"
    keepmode: Literal["first", "last", "all"] = "all"
    split_tools_policy: Literal["auto", "inherit", "empty"] = Field(
        "auto", description="多轮切分工具集策略：auto逐轮优先/ inherit沿用顶层/ empty非末轮无逐轮信息时不传工具"
    )
    concurrency: int = Field(4, ge=1, le=32)
    timeout: float = Field(60.0, ge=3.0, le=600.0)
    use_bleu: bool = False
    use_rouge: bool = False
    use_tool_metrics: bool = True
    use_json_metrics: bool = Field(True, description="JSON 结构化输出校验（JSON 格式/字段/值与 Router 路由指标）")
    use_agent_metrics: bool = Field(True, description="Agent 输出契约指标（格式字段 / done 判断 / display-tts 一致性）")
    use_agent_reply_judge: bool = Field(False, description="Agent 回复合理性（LLMJudge，需要 judge 模型）")
    use_llm_judge: bool = True
    use_llm_consistency: Optional[bool] = Field(None, description="LLM 语义评测：内容一致性（未传时按 use_llm_judge）")
    use_llm_reasonableness: Optional[bool] = Field(None, description="LLM 语义评测：回答合理性（未传时按 use_llm_judge）")
    enable_self_condition: bool = False
    enable_llm_judge: bool = False
    llm_judge_overall: bool = Field(True, description="LLM 综合评分是否输出综合总分 LLMJudge")
    llm_judge_dims: list[str] = Field(default_factory=list, description="LLM 综合评分输出的维度：accuracy/relevance/completeness/clarity/instruction")
    judge_max_tokens: int = Field(800, ge=0, le=32768, description="打分模型 max_tokens；0 表示使用打分模型配置")
    judge_context_chars: int = Field(8000, ge=0, le=200000, description="打分输入上下文截断字符数；0 表示不截断")
    judge_only_chat: bool = Field(False, description="仅对 chat 样本执行 LLM 打分；默认 False 表示工具样本有文本参考答案时也打分")
