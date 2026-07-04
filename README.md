# DeepSeek Q&A Proxy Service

基于 FastAPI 的异步高性能 DeepSeek API 代理服务，支持 API Key 认证、流式响应、文件上传对话，面向多机器并发访问场景。

## 架构

```
Client (requests / OpenAI SDK / Postman)
    │
    ▼
┌───────────────────────────────────────────┐
│            Uvicorn ASGI Server             │
│               (async event loop)            │
├───────────────────────────────────────────┤
│  CORS Middleware  │  Request Logging       │
├───────────────────────────────────────────┤
│  Auth: Bearer Token / X-API-Key           │
├──────────┬──────────┬──────────┬──────────┤
│ /health  │  /chat   │ /chat/   │ /chat/   │
│          │          │ comple-  │ file     │
│          │          │ tions    │          │
├──────────┴──────────┴──────────┴──────────┤
│         deepseek_client.py                │
│    httpx.AsyncClient (connection pool)     │
│    • max_connections: 100                 │
│    • max_keepalive: 20                    │
│    • retry: 429/5xx × 2                    │
├───────────────────────────────────────────┤
│              DeepSeek API                  │
│          api.deepseek.com                  │
└───────────────────────────────────────────┘
```

## 快速开始

### 1. 环境要求

- Python 3.10+
- Windows / Linux / macOS

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 配置

```bash
cp .env.example .env
# 编辑 .env，填入你的 DeepSeek API Key 和代理密码
```

`.env` 配置项：

| 变量 | 必填 | 默认值 | 说明 |
|------|:--:|------|------|
| `DEEPSEEK_API_KEY` | ✅ | - | DeepSeek API Key |
| `DEEPSEEK_BASE_URL` | ❌ | `https://api.deepseek.com` | DeepSeek API 地址 |
| `PROXY_API_KEY` | ✅ | - | 代理服务自身的认证密码 |
| `SERVER_HOST` | ❌ | `0.0.0.0` | 监听地址 |
| `SERVER_PORT` | ❌ | `8000` | 监听端口 |
| `LOG_LEVEL` | ❌ | `INFO` | 日志级别：DEBUG/INFO/WARNING/ERROR |

### 4. 启动

```bash
python main.py
```

输出：
```
INFO | ds_proxy | DeepSeek Q&A Proxy starting on 0.0.0.0:8000
INFO | ds_proxy | DeepSeek base URL: https://api.deepseek.com
INFO | Uvicorn running on http://0.0.0.0:8000
```

---

## API 端点

### 认证方式

所有 `/chat*` 端点需要认证，支持两种方式：

| 方式 | Header | 示例 |
|------|--------|------|
| Bearer Token | `Authorization` | `Authorization: Bearer <PROXY_API_KEY>` |
| API Key | `X-API-Key` | `X-API-Key: <PROXY_API_KEY>` |

### `GET /health`

健康检查，无需认证。

**响应：**
```json
{
    "status": "ok",
    "deepseek_base": "https://api.deepseek.com"
}
```

---

### `POST /chat`

简化聊天端点，适合脚本和简单调用。

**请求：**
```json
{
    "prompt": "用中文介绍什么是深度学习",
    "model": "deepseek-chat",
    "system": "你是一个技术专家",
    "stream": false
}
```

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|:--:|------|------|
| `prompt` | string | ✅ | - | 用户提问 |
| `model` | string | ❌ | `deepseek-chat` | 模型名称 |
| `system` | string | ❌ | - | 系统提示词 |
| `stream` | bool | ❌ | `false` | 是否流式 |

**响应：**
```json
{
    "response": "深度学习是一种通过多层神经网络...",
    "model": "deepseek-v4-flash"
}
```

---

### `POST /chat/completions`

OpenAI 兼容端点，可直接用 OpenAI SDK 调用。

**请求：**
```json
{
    "model": "deepseek-chat",
    "messages": [
        {"role": "system", "content": "你是一个有用的助手"},
        {"role": "user", "content": "Python是什么？"}
    ],
    "temperature": 0.7,
    "max_tokens": 200,
    "stream": false
}
```

**非流式响应：**
```json
{
    "id": "chatcmpl-xxx",
    "object": "chat.completion",
    "created": 1783027555,
    "model": "deepseek-v4-flash",
    "choices": [{
        "index": 0,
        "message": {"role": "assistant", "content": "Python是一种..."},
        "finish_reason": "stop"
    }],
    "usage": {
        "prompt_tokens": 15,
        "completion_tokens": 42,
        "total_tokens": 57
    }
}
```

**流式模式** (`"stream": true`)：返回 SSE 事件流，`data: [DONE]` 结束。

> 同时提供 `POST /v1/chat/completions`，兼容自动追加 `/v1` 前缀的 SDK。

---

### `POST /chat/file`

上传文本文件进行对话分析。

**请求：** `multipart/form-data`

| 字段 | 类型 | 必填 | 默认值 | 说明 |
|------|------|:--:|------|------|
| `file` | file | ✅ | - | 上传的文件 |
| `prompt` | string | ❌ | `请总结以下文件内容` | 用户问题 |
| `model` | string | ❌ | `deepseek-chat` | 模型 |
| `system` | string | ❌ | - | 系统提示词 |

**支持的文件格式（40+ 种）：**
`.txt` `.md` `.py` `.json` `.yaml` `.csv` `.xml` `.log` `.html` `.css` `.js` `.ts` `.java` `.go` `.rs` `.c` `.cpp` `.h` `.sql` `.sh` 等

**限制：** 单文件最大 10 MB，自动检测编码（UTF-8 / GBK / GB2312）。

**响应：**
```json
{
    "response": "根据文件内容，这份报告主要讨论了三个关键问题...",
    "model": "deepseek-v4-flash",
    "filename": "Q2_项目总结.txt"
}
```

---

## 可用模型

| model 参数 | 实际模型 | 说明 |
|------|------|------|
| `deepseek-chat` | DeepSeek V4 Flash | 通用对话（推荐） |
| `deepseek-reasoner` | DeepSeek V4 Flash (thinking) | 推理 / 思考模式 |
| `deepseek-v4-pro` | V4 Pro | 旗舰版 |
| `deepseek-v4-flash` | V4 Flash | 快速版 |

---

## 客户端调用

### Python — requests 库

```python
import requests

API = "http://<服务器IP>:8000"
KEY = "你的PROXY_API_KEY"

# 简化端点
resp = requests.post(f"{API}/chat",
    headers={"X-API-Key": KEY},
    json={"prompt": "你好，Python是什么？"})
print(resp.json()["response"])

# 标准 OpenAI 格式
resp = requests.post(f"{API}/chat/completions",
    headers={"Authorization": f"Bearer {KEY}"},
    json={
        "model": "deepseek-chat",
        "messages": [{"role": "user", "content": "你好"}]
    })
print(resp.json()["choices"][0]["message"]["content"])

# 文件上传
resp = requests.post(f"{API}/chat/file",
    headers={"X-API-Key": KEY},
    files={"file": open("报告.txt", "rb")},
    data={"prompt": "请总结这份报告"})
print(resp.json()["response"])

# 流式
resp = requests.post(f"{API}/chat/completions",
    headers={"Authorization": f"Bearer {KEY}"},
    json={"model": "deepseek-chat", "messages": [{"role":"user","content":"数1到10"}], "stream": True},
    stream=True)
for line in resp.iter_lines():
    if line:
        print(line.decode("utf-8"))
```

### Python — OpenAI SDK 兼容

```python
import openai

openai.api_key = "你的PROXY_API_KEY"
openai.api_base = "http://<服务器IP>:8000/v1"

resp = openai.ChatCompletion.create(
    model="deepseek-chat",
    messages=[{"role": "user", "content": "你好"}],
)
print(resp.choices[0].message.content)
```

### curl

```bash
# 健康检查
curl http://localhost:8000/health

# 简化聊天
curl -X POST http://localhost:8000/chat \
  -H "Content-Type: application/json" \
  -H "X-API-Key: <KEY>" \
  -d '{"prompt":"你好"}'

# 流式
curl -X POST http://localhost:8000/chat/completions \
  -H "Authorization: Bearer <KEY>" \
  -d '{"model":"deepseek-chat","messages":[{"role":"user","content":"数1到5"}],"stream":true}' \
  --max-time 30

# 文件上传
curl -X POST http://localhost:8000/chat/file \
  -H "X-API-Key: <KEY>" \
  -F "file=@报告.txt" \
  -F "prompt=请总结"
```

---

## Postman 配置

**简化聊天：**
```
POST http://localhost:8000/chat
Headers:  X-API-Key: <KEY>
          Content-Type: application/json
Body → raw → JSON:
{
    "prompt": "你好，Python是什么？",
    "model": "deepseek-chat"
}
```

**标准格式：**
```
POST http://localhost:8000/chat/completions
Headers:  Authorization: Bearer <KEY>
          Content-Type: application/json
Body → raw → JSON:
{
    "model": "deepseek-chat",
    "messages": [
        {"role": "user", "content": "你好"}
    ]
}
```

**文件上传：**
```
POST http://localhost:8000/chat/file
Headers:  X-API-Key: <KEY>
Body → form-data:
    file   → File → 选择文件
    prompt → Text → 你的问题
```

---

## 部署

### 直接运行

```bash
python main.py
```

### 后台运行（Windows）

使用 `nssm`（Non-Sucking Service Manager）注册为 Windows 服务：

```bash
nssm install DeepSeekProxy python main.py
nssm set DeepSeekProxy AppDirectory D:\ds_service
nssm start DeepSeekProxy
```

### Docker

```dockerfile
FROM python:3.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["python", "main.py"]
```

```bash
docker build -t ds-proxy .
docker run -d -p 8000:8000 --env-file .env --name ds-proxy ds-proxy
```

---

## 项目结构

```
ds_service/
├── main.py                 # FastAPI 应用入口 + uvicorn
├── routes.py               # 路由定义（4 个端点）
├── deepseek_client.py      # httpx 异步 HTTP 客户端（核心）
├── auth.py                 # API Key 认证中间件
├── models.py               # Pydantic 请求/响应模型
├── config.py               # 配置管理（dotenv + 校验）
├── logger.py               # 日志配置
├── errors.py               # 自定义异常类
├── client_example.py       # 客户端调用示例
├── requirements.txt        # Python 依赖
├── .env.example            # 配置模板
├── .env                    # 实际配置（gitignore）
├── .gitignore
└── README.md               # 本文件
```

## 错误码

| 状态码 | 说明 |
|:--:|------|
| 200 | 成功 |
| 400 | 请求参数错误 / 文件格式不支持 |
| 401 | 缺少 API Key |
| 403 | API Key 无效 |
| 413 | 文件过大 (>10 MB) |
| 502 | DeepSeek API 错误 |
| 504 | DeepSeek 请求超时 |

## 安全

- `.env` 已列入 `.gitignore`，API Key 不会提交
- 认证使用 `secrets.compare_digest` 常量时间比较，防时序攻击
- 生产环境建议使用 HTTPS 反向代理（nginx / Caddy）
- 建议定期更换 `PROXY_API_KEY`
