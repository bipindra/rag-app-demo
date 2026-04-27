"""Prompt builder: assemble system + context + user query."""
import tiktoken

from app.config import get_settings
from app.rag.retriever import RetrievedChunk

settings = get_settings()

_SYSTEM_TEMPLATE = """\
You are a knowledgeable assistant. Answer the user's question using ONLY the
information provided in the context below. If the answer cannot be found in the
context, say so clearly. Always cite the source document for each piece of
information you use.

Context:
{context_blocks}
"""


def _count_tokens(text: str) -> int:
    enc = tiktoken.get_encoding("cl100k_base")
    return len(enc.encode(text))


def build_messages(
    query: str,
    chunks: list[RetrievedChunk],
    max_context_tokens: int | None = None,
) -> list[dict]:
    """
    Build the messages list for an OpenAI chat completion call.

    Chunks are inserted in relevance order; if the total token budget is
    exceeded, the lowest-scoring chunks are dropped.
    """
    max_ctx = max_context_tokens or settings.OPENAI_MAX_CONTEXT_TOKENS
    budget = max_ctx

    context_blocks: list[str] = []
    for chunk in chunks:
        block = f"[Source: {chunk.filename}]\n{chunk.content}"
        tokens = _count_tokens(block)
        if tokens > budget:
            break
        context_blocks.append(block)
        budget -= tokens

    context_text = "\n\n---\n\n".join(context_blocks) if context_blocks else "(no context available)"
    system_content = _SYSTEM_TEMPLATE.format(context_blocks=context_text)

    return [
        {"role": "system", "content": system_content},
        {"role": "user", "content": query},
    ]
