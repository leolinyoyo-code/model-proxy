# Model Proxy

把 **Anthropic 协议**的模型服务（如 Nuwax 模型代理、Claude 兼容网关）包装成
**OpenAI 兼容 API**，供 LangChain、Dify、FastGPT、Open WebUI、Cherry Studio、
Cursor 等任何支持 OpenAI 协议的客户端直接调用。

零第三方依赖，仅使用 Python 标准库，单文件即可运行。

---

## 特性

- **OpenAI 兼容接口**：`/v1/chat/completions`、`/v1/models`
- **Anthropic 原生直通**：`/v1/messages`
- **流式输出**：完整的 SSE 流式转发，含增量 `content` 与 `reasoning_content`
- **协议自动转换**：OpenAI 请求体 ↔ Anthropic 请求体，思考内容单独映射
- **思考模式开关**：默认关闭模型 `thinking`，避免只读 `content` 的客户端出现空回复
- **令牌鉴权**：对外暴露时用独立访问令牌保护，与上游密钥解耦
- **多实例守护**：提供 supervisord 配置，进程崩溃自动拉起
- **公网暴露方案**：Cloudflare 命名隧道（固定域名）/ 快速隧道 / localhost.run

---

## 架构

```
┌─────────────┐      OpenAI 协议       ┌──────────────┐    Anthropic 协议    ┌─────────────────┐
│  Client     │ ─────────────────────▶ │  model-proxy │ ──────────────────▶ │  Upstream       │
│ (SDK/Agent) │ ◀───────────────────── │    :8080     │ ◀────────────────── │  /v1/messages   │
└─────────────┘      JSON / SSE        └──────────────┘     JSON / SSE      └─────────────────┘
                                              │
                                      协议转换 / 鉴权 / 流式透传
```

公网链路（可选）：

```
Internet ──▶ Cloudflare Tunnel ──▶ model-proxy :8080 ──▶ Upstream
```

---

## 快速开始

### 1. 环境要求

- Python 3.9+（无第三方依赖）
- 可选：`supervisord` 用于进程守护
- 可选：`cloudflared` 用于公网隧道

### 2. 配置

通过环境变量配置（或写入 `.env` 由启动脚本加载）：

| 变量 | 必填 | 默认值 | 说明 |
|---|:---:|---|---|
| `ANTHROPIC_BASE_URL` | ✅ | — | 上游地址，如 `https://your-upstream.example.com/api/proxy/model` |
| `ANTHROPIC_API_KEY` | ✅ | — | 上游密钥 |
| `ANTHROPIC_MODEL` |  | `deepseek-v4.1-flash-1017` | 实际调用的模型名 |
| `PROXY_TOKEN` |  | 自动生成 | 本服务对外访问令牌，生成后写入 `token.txt` |
| `PORT` |  | `8080` | 监听端口 |
| `HOST` |  | `0.0.0.0` | 监听地址 |
| `DISABLE_THINKING` |  | `1` | 是否关闭上游思考输出，`0` 为开启 |
| `UPSTREAM_TIMEOUT` |  | `300` | 上游请求超时（秒） |

复制模板并按需修改：

```bash
cp config/.env.example .env
```

示例 `.env`：

```dotenv
ANTHROPIC_BASE_URL=https://your-upstream.example.com/api/proxy/model
ANTHROPIC_API_KEY=your-upstream-key
ANTHROPIC_MODEL=deepseek-v4.1-flash-1017
PROXY_TOKEN=sk-proxy-your-own-random-token
PORT=8080
```

### 3. 启动

```bash
python3 server.py
```

启动日志会打印访问令牌与上游地址。首次运行若未设置 `PROXY_TOKEN`，
会自动生成并保存到 `token.txt`（重启后保持不变）。

### 4. 验证

```bash
# 健康检查（免鉴权）
curl http://127.0.0.1:8080/health

# 模型列表
curl -H "Authorization: Bearer $PROXY_TOKEN" http://127.0.0.1:8080/v1/models

# 对话
curl -X POST http://127.0.0.1:8080/v1/chat/completions \
  -H "Authorization: Bearer $PROXY_TOKEN" \
  -H "content-type: application/json" \
  -d '{"model":"deepseek-v4.1-flash-1017","max_tokens":256,
       "messages":[{"role":"user","content":"你好"}]}'
```

---

## API 文档

### `GET /health`

健康检查，免鉴权。

```json
{"status": "ok", "upstream": "https://...", "model": "deepseek-v4.1-flash-1017"}
```

### `GET /v1/models`

返回模型列表（OpenAI 格式），需鉴权。

```json
{
  "object": "list",
  "data": [
    {"id": "deepseek-v4.1-flash-1017", "object": "model", "created": 1700000000, "owned_by": "nuwax"}
  ]
}
```

> 上游通常不实现 `/v1/models`，本服务内置静态列表，解决客户端启动时报
> `no model list` 的问题。

### `POST /v1/chat/completions`

OpenAI 兼容对话接口，支持 `stream: true`。

请求：

```json
{
  "model": "deepseek-v4.1-flash-1017",
  "messages": [
    {"role": "system", "content": "你是一个助手"},
    {"role": "user", "content": "你好"}
  ],
  "max_tokens": 256,
  "temperature": 0.7,
  "stream": false
}
```

响应（标准 OpenAI 结构）：

```json
{
  "id": "chatcmpl-...",
  "object": "chat.completion",
  "created": 1700000000,
  "model": "deepseek-v4.1-flash-1017",
  "choices": [{
    "index": 0,
    "message": {"role": "assistant", "content": "你好！"},
    "finish_reason": "stop"
  }],
  "usage": {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
}
```

流式响应为标准 SSE：

```
data: {"id":"chatcmpl-...","choices":[{"index":0,"delta":{"role":"assistant"},"finish_reason":null}]}

data: {"id":"chatcmpl-...","choices":[{"index":0,"delta":{"content":"你"},"finish_reason":null}]}

data: {"id":"chatcmpl-...","choices":[{"index":0,"delta":{},"finish_reason":"stop"}]}

data: [DONE]
```

### `POST /v1/messages`

Anthropic 原生格式直通，请求体原样转发至上游 `/v1/messages`，
支持非流式与流式。适合已经在用 Anthropic SDK 的客户端。

---

## 客户端接入

任何 OpenAI 兼容客户端只需三项：

```
Base URL : https://your-domain.example.com/v1
API Key  : <PROXY_TOKEN>
Model    : deepseek-v4.1-flash-1017
```

### Python

```python
from openai import OpenAI

client = OpenAI(
    base_url="https://your-domain.example.com/v1",
    api_key="your-proxy-token",
)

resp = client.chat.completions.create(
    model="deepseek-v4.1-flash-1017",
    messages=[{"role": "user", "content": "你好"}],
    max_tokens=256,
)
print(resp.choices[0].message.content)
```

### Node.js

```js
import OpenAI from "openai";

const client = new OpenAI({
  baseURL: "https://your-domain.example.com/v1",
  apiKey: process.env.PROXY_TOKEN,
});

const r = await client.chat.completions.create({
  model: "deepseek-v4.1-flash-1017",
  messages: [{ role: "user", content: "你好" }],
});
console.log(r.choices[0].message.content);
```

---

## 部署到公网

### 方案一：Cloudflare 命名隧道（推荐，固定域名）

1. 下载 `cloudflared`：

   ```bash
   curl -L -o cloudflared \
     https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-amd64
   chmod +x cloudflared
   ```

2. 在 Cloudflare 后台或用 API 创建命名隧道，并配置 ingress：

   ```json
   {
     "config": {
       "ingress": [
         {"hostname": "model.example.com", "service": "http://localhost:8080"},
         {"service": "http_status:404"}
       ]
     }
   }
   ```

3. 添加 DNS 记录：

   | 类型 | 名称 | 内容 | 代理 |
   |---|---|---|---|
   | CNAME | `model` | `<tunnel-id>.cfargotunnel.com` | Proxied（开启） |

4. 运行隧道：

   ```bash
   cloudflared tunnel --no-autoupdate run --token "$TUNNEL_TOKEN"
   ```

域名固定，隧道重连后地址不变。

### 方案二：Cloudflare 快速隧道（临时域名）

```bash
cloudflared tunnel --url http://localhost:8080
```

分配形如 `https://xxx.trycloudflare.com` 的临时域名。
无需账号，但无可用性保证，且可能被限流（`429`）。

### 方案三：localhost.run（SSH 反向隧道）

```bash
ssh -R 80:localhost:8080 nokey@localhost.run
```

分配形如 `https://xxx.lhr.life` 的临时域名，域名会定期轮换。

---

## 进程守护

一条命令注册（自动展开项目路径、创建日志目录）：

```bash
./scripts/setup.sh
```

等价的手动方式：

```bash
sed "s|__ROOT__|$(pwd)|g" deploy/model-proxy.supervisor.conf \
  > /etc/supervisor/conf.d/model-proxy.conf
supervisorctl reread && supervisorctl update
```

管理的进程：

| 程序 | 作用 |
|---|---|
| `model-proxy` | 转发服务，崩溃自动拉起 |
| `model-tunnel-named` | Cloudflare 命名隧道（固定域名） |
| `model-tunnel` | 备用隧道 |
| `model-url-watcher` | 把临时隧道地址写入 `current_url.txt` |
| `model-heartbeat` | 每 10 分钟探活本地与公网 |

> 配置中不含任何密钥，凭据由 `run_server.sh` 从 `.env` 读取。

### 容器重建后的自动恢复

容器重建时 `/etc` 会回滚到镜像状态（supervisor 注册丢失、进程全部消失），
但 `/home` 下的项目目录是持久的。因此提供幂等恢复脚本：

```bash
./scripts/restore.sh
```

行为：

1. 若本地 `/health` 已通 → 立即退出（0.4 秒，可安全频繁调用）；
2. 否则确保 supervisord 在运行；
3. 后台执行 `setup.sh`，重新注册配置并逐个拉起进程，未 RUNNING 的会重试。

可以挂到会话启动钩子上（`~/.claude/settings.json`，位于持久目录）：

```json
{
  "hooks": {
    "SessionStart": [
      {
        "matcher": "startup|resume|clear|compact",
        "hooks": [
          {
            "type": "command",
            "command": "/path/to/model-proxy/scripts/restore.sh",
            "timeout": 30
          }
        ]
      }
    ]
  }
}
```

这样每次会话启动都会自动检查并恢复服务。

> 注意：容器重建后如果没有新会话触发，服务不会自动恢复。
> 需要无人值守时，可配合定时任务周期性触发 `restore.sh`。

---

## 目录结构

```
model-proxy/
├── src/                         # 服务源码
│   └── server.py                # 转发服务主程序（零依赖，协议转换 + 流式）
├── scripts/                     # 运维脚本
│   ├── run_server.sh            # 加载 .env 并启动服务
│   ├── start.sh                 # 手动启动（服务 + 隧道）
│   ├── stop.sh                  # 停止全部
│   ├── status.sh                # 状态与健康检查
│   ├── setup.sh                 # 注册 supervisor 配置
│   ├── heartbeat.sh             # 心跳探活
│   ├── tunnel_named.sh          # Cloudflare 命名隧道
│   ├── tunnel_lhr.sh            # localhost.run 备用隧道
│   └── url_watcher.sh           # 临时地址监视
├── deploy/
│   └── model-proxy.supervisor.conf   # supervisor 进程守护配置
├── config/
│   └── .env.example             # 环境变量模板（复制为 .env 使用）
├── .gitignore
├── LICENSE
└── README.md
```

运行时生成（均已加入 `.gitignore`，不会提交）：

```
.env          # 你的真实凭据
token.txt     # 对外访问令牌
.tunnel_token # 隧道凭据
current_url.txt / fixed_domain.txt / heartbeat.log / logs/
```

---

## 关键设计说明

### 为什么自定义 `/v1/models`？

上游模型代理通常只实现 `/v1/messages`，访问 `/v1/models` 返回 404/500。
多数 OpenAI 客户端启动时会先拉模型列表，失败就直接不可用。
本服务内置静态列表绕开这个限制。

### 为什么默认关闭 thinking？

部分模型会先输出思考块（`thinking`），内容放在独立字段。
只读 `content` 的客户端会显示空回复。
本服务默认传 `thinking: {"type": "disabled"}`；开启后思考内容会映射到
`reasoning_content` 字段。

### 401 / 403 / 500 的含义

| 状态码 | 含义 |
|---|---|
| `401` | 本服务访问令牌（`PROXY_TOKEN`）错误 |
| `403` | 上游拒绝了 `ANTHROPIC_API_KEY` |
| `500` | 上游内部异常，通常是上游密钥状态异常（存在但未授权/未绑定模型） |

---

## 安全建议

- `.env`、`token.txt`、隧道 token **不要提交到仓库**（已在 `.gitignore` 中排除）；
- 本服务的 `PROXY_TOKEN` 与上游密钥分离，泄露只影响本代理，不影响上游账号；
- 公网部署时建议：
  - 使用固定域名 + HTTPS（Cloudflare 隧道自带）；
  - 限制访问来源 IP，或加一层网关鉴权；
  - 定期轮换 `PROXY_TOKEN`；
- 第三方隧道服务的数据会经过其服务器，**不要传输敏感内容**。

---

## License

MIT