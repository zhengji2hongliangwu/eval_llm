/* 前端 API 封装与全局状态 */
export const state = {
  meta: null,
  theme: localStorage.getItem("eval-studio-theme") || "light",
};

function errorDetail(data, fallback) {
  if (!data) return fallback;
  if (typeof data === "string") return data;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) {
    return data.detail.map((d) => d.msg || JSON.stringify(d)).join("；");
  }
  return data.message || JSON.stringify(data);
}

async function request(path, { method = "GET", body, isForm = false } = {}) {
  const options = { method, headers: {} };
  if (body !== undefined && body !== null) {
    if (isForm) {
      options.body = body;
    } else {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
  }
  let resp;
  try {
    resp = await fetch(`/api${path}`, options);
  } catch (err) {
    throw new Error(`网络请求失败：${err.message}`);
  }
  const contentType = resp.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await resp.json() : await resp.text();
  if (!resp.ok) {
    throw new Error(errorDetail(data, `请求失败 (${resp.status})`));
  }
  return data;
}

export const api = {
  get: (path) => request(path),
  post: (path, body = {}) => request(path, { method: "POST", body }),
  put: (path, body = {}) => request(path, { method: "PUT", body }),
  del: (path) => request(path, { method: "DELETE" }),
  upload: (path, formData) => request(path, { method: "POST", body: formData, isForm: true }),
};

export async function loadMeta(force = false) {
  if (!state.meta || force) {
    state.meta = await api.get("/meta");
  }
  return state.meta;
}
