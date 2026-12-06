"""Full-fledged Shielded HR Agent integrated with the AgentShield policy kernel."""

from .agent import AgentRunResult, ShieldedHRAgent, ToolExecutionRecord
from .approval import (
    ApprovalHandler,
    AutoApproveApprovalHandler,
    AutoDenyApprovalHandler,
    CLIApprovalHandler,
)
from .config import AgentConfig
from .documents import DocumentReadError, extract_docx_text, extract_pdf_text, read_resume_document
from .llm import (
    AnthropicProvider,
    GeminiProvider,
    LLMProvider,
    LLMProviderError,
    LLMResponse,
    Message,
    OllamaProvider,
    OpenAIProvider,
    ToolCall,
    ToolSpec,
    create_provider,
)
from .tools import HRDatabase, RegisteredTool, build_default_tools

__all__ = [
    "AgentConfig",
    "AgentRunResult",
    "AnthropicProvider",
    "ApprovalHandler",
    "AutoApproveApprovalHandler",
    "AutoDenyApprovalHandler",
    "CLIApprovalHandler",
    "DocumentReadError",
    "GeminiProvider",
    "HRDatabase",
    "LLMProvider",
    "LLMProviderError",
    "LLMResponse",
    "Message",
    "OllamaProvider",
    "OpenAIProvider",
    "RegisteredTool",
    "ShieldedHRAgent",
    "ToolCall",
    "ToolExecutionRecord",
    "ToolSpec",
    "build_default_tools",
    "create_provider",
    "extract_docx_text",
    "extract_pdf_text",
    "read_resume_document",
]
