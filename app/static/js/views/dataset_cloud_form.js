/* 数据集接入：云存储 / URL 表单 */
import { api } from "../api.js";
import { icon, escapeHtml, toast } from "../ui.js";

export function cloudPanelHtml(meta) {
  const cloud = meta.cloud_defaults || {};
  return `
      <div class="source-pane hide" data-pane="cloud">
        <div class="form-grid">
          <div class="field">
            <label>云存储类型 <span class="req">*</span></label>
            <select class="select" id="cloud-provider">
              <option value="minio">MinIO / S3 兼容</option>
              <option value="s3">AWS S3</option>
              <option value="aliyun_oss">阿里云 OSS</option>
              <option value="url">HTTP(S) URL</option>
            </select>
            <div class="hint">MinIO 服务端默认值：${escapeHtml(cloud.minio_endpoint || "未配置")} / bucket: ${escapeHtml(cloud.minio_bucket || "eval-datasets")}</div>
          </div>
          <div class="field">
            <label>数据集名称</label>
            <input class="input" id="cloud-name" placeholder="留空则使用对象名" />
          </div>
          <div class="field full cloud-group" data-group="url">
            <label>文件 URL <span class="req">*</span></label>
            <input class="input mono" id="cloud-url" placeholder="https://example.com/dataset.jsonl" />
            <div class="hint">支持公网或内网可直接访问的 HTTP(S) 文件地址</div>
          </div>
          <div class="field full cloud-group hide" data-group="object">
            <label>对象地址（可选，如 s3://bucket/key 或 oss://bucket/key）</label>
            <input class="input mono" id="cloud-uri" placeholder="s3://eval-datasets/mydata.jsonl" />
          </div>
          <div class="field cloud-group hide" data-group="object">
            <label>Endpoint</label>
            <input class="input mono" id="cloud-endpoint" value="${escapeHtml(cloud.minio_endpoint || cloud.oss_endpoint || "")}" placeholder="http://minio:9000" />
          </div>
          <div class="field cloud-group hide" data-group="object">
            <label>Bucket</label>
            <input class="input mono" id="cloud-bucket" value="${escapeHtml(cloud.minio_bucket || cloud.oss_bucket || "")}" placeholder="eval-datasets" />
          </div>
          <div class="field cloud-group hide" data-group="object">
            <label>Object Key <span class="req">*</span></label>
            <input class="input mono" id="cloud-key" placeholder="datasets/my_dataset.jsonl" />
          </div>
          <div class="field cloud-group hide" data-group="object">
            <label>Access Key</label>
            <input class="input mono" id="cloud-access" placeholder="留空使用服务端环境变量配置" autocomplete="off" />
          </div>
          <div class="field cloud-group hide" data-group="object">
            <label>Secret Key</label>
            <input class="input mono" type="password" id="cloud-secret" placeholder="留空使用服务端环境变量配置" autocomplete="off" />
          </div>
          <div class="field">
            <label>通道类型</label>
            <select class="select" id="cloud-channel">
              <option value="">自动识别</option>
              <option value="chat">chat</option>
              <option value="tool">tool</option>
              <option value="self_condition">self_condition</option>
            </select>
          </div>
        </div>
        <div class="alert info mt-16">${icon("info")}<div>凭证不会写入数据库；容器部署时可在 <code>.env</code> 中配置 MINIO_* / OSS_* 环境变量，请求中留空即可复用。</div></div>
        <div class="flex mt-16" style="justify-content:flex-end">
          <button class="btn primary" id="cloud-submit">${icon("cloud")}<span>拉取并解析</span></button>
        </div>
      </div>
  `;
}

export function bindCloudForm(root, meta, onImported, withLoading) {
  const cloud = meta.cloud_defaults || {};
  const providerSelect = root.querySelector("#cloud-provider");
  function syncCloudFields() {
    const provider = providerSelect.value;
    root.querySelectorAll(".cloud-group").forEach((group) => {
      const isUrl = provider === "url";
      const show = group.dataset.group === "url" ? isUrl : !isUrl;
      group.classList.toggle("hide", !show);
      if (!isUrl && group.dataset.group === "object") {
        const endpointInput = root.querySelector("#cloud-endpoint");
        const bucketInput = root.querySelector("#cloud-bucket");
        if (provider === "aliyun_oss") {
          endpointInput.placeholder = "https://oss-cn-hangzhou.aliyuncs.com";
          if (!endpointInput.value || endpointInput.value === cloud.minio_endpoint) endpointInput.value = cloud.oss_endpoint || "";
          if (!bucketInput.value || bucketInput.value === cloud.minio_bucket) bucketInput.value = cloud.oss_bucket || "";
        } else {
          endpointInput.placeholder = "http://minio:9000（S3 可留空）";
          if (!endpointInput.value || endpointInput.value === cloud.oss_endpoint) endpointInput.value = cloud.minio_endpoint || "";
          if (!bucketInput.value || bucketInput.value === cloud.oss_bucket) bucketInput.value = cloud.minio_bucket || "";
        }
      }
    });
  }
  providerSelect.addEventListener("change", syncCloudFields);
  syncCloudFields();

  root.querySelector("#cloud-submit").addEventListener("click", (e) => withLoading(e.currentTarget, async () => {
    const provider = providerSelect.value;
    const body = { provider, channel: root.querySelector("#cloud-channel").value || null, name: root.querySelector("#cloud-name").value.trim() || null };
    if (provider === "url") {
      body.url = root.querySelector("#cloud-url").value.trim();
      if (!body.url) throw new Error("请输入文件 URL");
    } else {
      body.url = root.querySelector("#cloud-uri").value.trim() || null;
      body.endpoint = root.querySelector("#cloud-endpoint").value.trim() || null;
      body.bucket = root.querySelector("#cloud-bucket").value.trim() || null;
      body.object_key = root.querySelector("#cloud-key").value.trim() || null;
      body.access_key = root.querySelector("#cloud-access").value.trim() || null;
      body.secret_key = root.querySelector("#cloud-secret").value.trim() || null;
    }
    const ds = await api.post("/datasets/cloud", body);
    toast(`数据集「${ds.name}」拉取成功，共 ${ds.sample_count} 条`, "success");
    root.querySelector("#cloud-key").value = "";
    root.querySelector("#cloud-uri").value = "";
    root.querySelector("#cloud-name").value = "";
    await onImported();
  }));
}
