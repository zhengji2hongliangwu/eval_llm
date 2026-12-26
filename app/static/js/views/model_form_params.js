/* 模型配置弹窗：更多请求参数字段定义与渲染 */
import { escapeHtml, prettyJson } from "../ui.js";

export const PARAM_FIELDS = [
  ["top_p", "top_p", "number", "0.05", "核采样阈值，如 0.9"],
  ["top_k", "top_k", "number", "1", "Top-K 采样，如 40"],
  ["presence_penalty", "presence_penalty", "number", "0.1", "话题新鲜度惩罚"],
  ["frequency_penalty", "frequency_penalty", "number", "0.1", "重复词频率惩罚"],
  ["repetition_penalty", "repetition_penalty", "number", "0.05", "重复惩罚系数"],
  ["seed", "seed", "number", "1", "随机种子"],
  ["n", "n", "number", "1", "生成候选条数"],
  ["stop", "stop", "auto", "", "停止词：文本或 JSON 数组，如 [\"\\n\\n\"]"],
  ["tool_choice", "tool_choice", "text", "", "如 auto / none / required"],
  ["response_format", "response_format", "json", "", "JSON，如 {\"type\": \"json_object\"}"],
  ["user", "user", "text", "", "终端用户标识"],
  ["logprobs", "logprobs", "bool", "", ""],
  ["top_logprobs", "top_logprobs", "number", "1", ""],
  ["parallel_tool_calls", "parallel_tool_calls", "bool", "", ""],
];

export function paramFieldHtml([key, label, type, step, hint], params) {
  const raw = params[key];
  let control;
  if (type === "bool") {
    const val = raw === true ? "true" : raw === false ? "false" : "";
    control = `<select class="select" data-param="${key}">
      <option value="" ${val === "" ? "selected" : ""}>默认（不发送）</option>
      <option value="true" ${val === "true" ? "selected" : ""}>true</option>
      <option value="false" ${val === "false" ? "selected" : ""}>false</option>
    </select>`;
  } else if (type === "json") {
    const text = raw === undefined || raw === null || raw === "" ? "" : (typeof raw === "string" ? raw : prettyJson(raw));
    control = `<textarea class="textarea" style="min-height:56px" data-param="${key}" placeholder="${escapeHtml(hint || "")}">${escapeHtml(text)}</textarea>`;
  } else if (type === "auto") {
    const text = raw === undefined || raw === null ? "" : (typeof raw === "string" ? raw : JSON.stringify(raw));
    control = `<input class="input mono" data-param="${key}" value="${escapeHtml(text)}" placeholder="${escapeHtml(hint || "")}" />`;
  } else {
    const val = raw === undefined || raw === null ? "" : String(raw);
    control = `<input class="input mono" data-param="${key}" type="${type === "number" ? "number" : "text"}" ${type === "number" ? `step="${step}"` : ""} value="${escapeHtml(val)}" placeholder="${escapeHtml(hint || "可留空")}" />`;
  }
  return `<div class="field"><label>${escapeHtml(label)}</label>${control}${hint && type !== "json" && type !== "auto" ? `<div class="hint">${escapeHtml(hint)}</div>` : ""}</div>`;
}
