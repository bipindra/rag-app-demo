"""OpenAI chat completion."""
import structlog
from openai import AsyncOpenAI

from app.config import get_settings

log = structlog.get_logger(__name__)
settings = get_settings()

_client: AsyncOpenAI | None = None


def _get_client() -> AsyncOpenAI:
    global _client
    if _client is None:
        _client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)
    return _client


async def complete(messages: list[dict]) -> str:
    """Send messages to OpenAI chat completion and return the text response."""
    client = _get_client()
    response = await client.chat.completions.create(
        model=settings.OPENAI_CHAT_MODEL,
        messages=messages,  # type: ignore[arg-type]
        temperature=0.2,
    )
    content = response.choices[0].message.content or ""
    log.debug(
        "chat_completion",
        model=settings.OPENAI_CHAT_MODEL,
        prompt_tokens=response.usage.prompt_tokens if response.usage else None,
        completion_tokens=response.usage.completion_tokens if response.usage else None,
    )
    return content
