"""
Route definitions for the DeepSeek Q&A proxy service.

Endpoints:
- POST /chat/completions   — OpenAI-compatible (with /v1 variant)
- POST /chat               — Simplified endpoint
- POST /chat/file          — File upload + chat
- GET  /health             — Health check
"""
import logging

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import StreamingResponse

from auth import verify_api_key
from config import settings
from models import (
    ChatCompletionRequest,
    SimpleChatRequest,
    SimpleChatResponse,
    FileChatResponse,
    HealthResponse,
)
from deepseek_client import chat_completion_with_retry, chat_completion_stream

logger = logging.getLogger("ds_proxy")

router = APIRouter()

# File upload limits
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10 MB
ALLOWED_EXTENSIONS = {
    ".txt", ".md", ".py", ".json", ".yaml", ".yml", ".csv", ".xml",
    ".log", ".ini", ".cfg", ".conf", ".env", ".sh", ".bat", ".ps1",
    ".sql", ".html", ".css", ".js", ".ts", ".java", ".go", ".rs",
    ".c", ".cpp", ".h", ".hpp", ".toml", ".rst", ".tex", ".r", ".rb",
    ".php", ".swift", ".kt", ".lua", ".scala", ".pl", ".pm", ".dart",
}


def _read_text_file(filename: str, raw_bytes: bytes) -> str:
    """Auto-detect encoding and decode file content."""
    import chardet
    detected = chardet.detect(raw_bytes)
    encoding = detected.get("encoding") or "utf-8"
    try:
        return raw_bytes.decode(encoding)
    except (UnicodeDecodeError, LookupError):
        return raw_bytes.decode("utf-8", errors="replace")


@router.post("/chat/file", response_model=FileChatResponse)
async def chat_file(
    file: UploadFile = File(...),
    prompt: str = Form(default="请总结以下文件内容"),
    model: str = Form(default="deepseek-chat"),
    system: str = Form(default=""),
    _: None = Depends(verify_api_key),
):
    """Upload a text file and chat about its content.

    Accepts multipart/form-data with:
    - file: The text file to upload (required)
    - prompt: User question (default: "请总结以下文件内容")
    - model: DeepSeek model name (default: deepseek-chat)
    - system: System prompt (optional)
    """
    filename = file.filename or "unknown"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""

    # Validate extension
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: {ext}。支持的格式: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    # Read file content
    raw_bytes = await file.read()

    # Validate size
    if len(raw_bytes) > MAX_FILE_SIZE:
        raise HTTPException(
            status_code=413,
            detail=f"文件过大 ({len(raw_bytes)} bytes)。最大允许 {MAX_FILE_SIZE} bytes (10 MB)",
        )

    logger.info(f"File upload: name={filename}, size={len(raw_bytes)}, model={model}")

    # Decode text content
    try:
        content = _read_text_file(filename, raw_bytes)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"文件解码失败: {e}")

    # Truncate if extremely long (DeepSeek context is 1M, but be safe)
    max_content_len = 200_000  # ~50K tokens roughly
    if len(content) > max_content_len:
        logger.warning(f"File content truncated: {len(content)} -> {max_content_len} chars")
        content = content[:max_content_len] + "\n\n[... 文件过长，内容已截断 ...]"

    # Build messages
    messages = []
    if system:
        messages.append({"role": "system", "content": system})

    user_message = (
        f'文件 "{filename}" 的内容：\n\n'
        f"```\n{content}\n```\n\n"
        f"用户问题：{prompt}"
    )
    messages.append({"role": "user", "content": user_message})

    chat_payload = {
        "model": model,
        "messages": messages,
        "stream": False,
    }

    logger.info(f"File chat: model={model}, filename={filename}, content_len={len(content)}")

    result = await chat_completion_with_retry(chat_payload)
    response_text = result.get("choices", [{}])[0].get("message", {}).get("content", "")
    return FileChatResponse(
        response=response_text,
        model=result.get("model", model),
        filename=filename,
    )


@router.post("/chat/completions")
async def chat_completions(
    payload: ChatCompletionRequest,
    _: None = Depends(verify_api_key),
):
    """OpenAI-compatible chat completions endpoint.

    Supports both streaming (SSE) and non-streaming responses.
    Can be used directly with the OpenAI Python SDK by pointing
    api_base to this server.
    """
    # Convert to dict, excluding unset fields so DeepSeek uses its defaults
    payload_dict = payload.model_dump(exclude_none=True)

    logger.info(
        f"Chat completion: model={payload.model}, "
        f"stream={payload_dict.get('stream', False)}, "
        f"messages={len(payload.messages)}"
    )

    if payload_dict.get("stream"):
        return StreamingResponse(
            chat_completion_stream(payload_dict),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # Disable nginx buffering
            },
        )
    else:
        result = await chat_completion_with_retry(payload_dict)
        return result


@router.post("/v1/chat/completions")
async def chat_completions_v1(
    payload: ChatCompletionRequest,
    _: None = Depends(verify_api_key),
):
    """OpenAI-compatible endpoint with /v1 prefix.

    Some OpenAI SDK versions or configurations append /v1 automatically.
    This endpoint ensures compatibility with those clients.
    """
    return await chat_completions(payload, _)


@router.post("/chat", response_model=SimpleChatResponse)
async def simple_chat(
    payload: SimpleChatRequest,
    _: None = Depends(verify_api_key),
):
    """Simplified chat endpoint.

    Send a prompt string, get a text response back.
    Ideal for simple scripts and basic requests usage.

    Request:  {"prompt": "...", "model": "deepseek-chat", "stream": false}
    Response: {"response": "...", "model": "deepseek-chat"}
    """
    messages = []
    if payload.system:
        messages.append({"role": "system", "content": payload.system})
    messages.append({"role": "user", "content": payload.prompt})

    chat_payload = {
        "model": payload.model,
        "messages": messages,
        "stream": False,
    }

    logger.info(f"Simple chat: model={payload.model}, prompt_len={len(payload.prompt)}")

    if payload.stream:
        # For streaming simple chat, delegate to the main endpoint's streaming path
        full_payload = ChatCompletionRequest(
            model=payload.model,
            messages=[{"role": "user", "content": payload.prompt}],  # type: ignore
            stream=True,
        )
        return await chat_completions(full_payload, _)
    else:
        result = await chat_completion_with_retry(chat_payload)
        content = result.get("choices", [{}])[0].get("message", {}).get("content", "")
        return SimpleChatResponse(response=content, model=result.get("model", payload.model))


@router.get("/health", response_model=HealthResponse)
async def health():
    """Health check endpoint."""
    return HealthResponse(
        status="ok",
        deepseek_base=settings.deepseek_base_url,
    )
