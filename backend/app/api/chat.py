from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse

from app.auth.dependencies import CurrentUser, get_current_user

router = APIRouter(prefix="/chat", tags=["chat"])


def _sse_chunk(payload: dict[str, object] | str) -> str:
    data = payload if isinstance(payload, str) else json.dumps(payload)
    return f"data: {data}\n\n"


async def _hardcoded_chat_stream(current_user: CurrentUser) -> AsyncIterator[str]:
    message_id = f"msg_{uuid4().hex}"
    text_id = f"text_{uuid4().hex}"
    tokens = [
        "Hello",
        f" {current_user.email}.",
        " Document Copilot",
        " auth",
        " and",
        " streaming",
        " are",
        " connected.",
    ]

    yield _sse_chunk({"type": "start", "messageId": message_id})
    yield _sse_chunk({"type": "start-step"})
    yield _sse_chunk({"type": "text-start", "id": text_id})

    for token in tokens:
        yield _sse_chunk({"type": "text-delta", "id": text_id, "delta": token})
        await asyncio.sleep(0)

    yield _sse_chunk({"type": "text-end", "id": text_id})
    yield _sse_chunk({"type": "finish-step"})
    yield _sse_chunk({"type": "finish", "finishReason": "stop"})
    yield _sse_chunk("[DONE]")


@router.post("/stream")
async def stream_chat(
    current_user: Annotated[CurrentUser, Depends(get_current_user)],
) -> StreamingResponse:
    return StreamingResponse(
        _hardcoded_chat_stream(current_user),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Vercel-AI-UI-Message-Stream": "v1",
        },
    )
