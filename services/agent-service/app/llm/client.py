"""LLM adapter boundary; provider details stay outside graph/domain modules."""

from langchain_openai import ChatOpenAI

from app.core.config import get_settings


async def answer(prompt: str, *, fallback: str) -> str:
    settings = get_settings()
    if not settings.openai_api_key:
        return fallback
    model = ChatOpenAI(
        model=settings.openai_model,
        api_key=settings.openai_api_key,
        temperature=0,
        timeout=20,
        max_retries=2,
    )
    response = await model.ainvoke(prompt)
    return str(response.content)
