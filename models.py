"""
Pydantic request/response models for the proxy service.
OpenAI-compatible schemas with extra fields passthrough.
"""
from typing import Optional, List, Any, Literal
from pydantic import BaseModel, Field, ConfigDict


class Message(BaseModel):
    """OpenAI-compatible message object."""
    role: Literal["system", "user", "assistant", "function", "tool"]
    content: Optional[str] = None
    name: Optional[str] = None
    function_call: Optional[dict] = None
    tool_calls: Optional[List[dict]] = None
    tool_call_id: Optional[str] = None


class ChatCompletionRequest(BaseModel):
    """OpenAI-compatible chat completion request.

    Uses extra="allow" to pass through any additional fields
    that DeepSeek supports but are not explicitly defined here.
    """
    model_config = ConfigDict(extra="allow")

    model: str = "deepseek-chat"
    messages: List[Message]
    temperature: Optional[float] = None
    top_p: Optional[float] = None
    n: Optional[int] = None
    stream: bool = False
    stop: Optional[Any] = None
    max_tokens: Optional[int] = None
    presence_penalty: Optional[float] = None
    frequency_penalty: Optional[float] = None
    logit_bias: Optional[dict] = None
    user: Optional[str] = None
    # DeepSeek-specific / extended
    response_format: Optional[dict] = None
    functions: Optional[List[dict]] = None
    function_call: Optional[Any] = None
    tools: Optional[List[dict]] = None
    tool_choice: Optional[Any] = None


class SimpleChatRequest(BaseModel):
    """Simplified chat request — just a prompt string."""
    prompt: str
    model: str = "deepseek-chat"
    stream: bool = False
    system: Optional[str] = None


class SimpleChatResponse(BaseModel):
    """Simplified chat response."""
    response: str
    model: str


class FileChatResponse(BaseModel):
    """File chat response — extends SimpleChatResponse with filename."""
    response: str
    model: str
    filename: str


class HealthResponse(BaseModel):
    """Health check response."""
    status: str
    deepseek_base: str
