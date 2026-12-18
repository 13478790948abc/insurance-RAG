from typing import Annotated
from fastapi import APIRouter, Depends, Request, Header
from sqlalchemy.ext.asyncio import AsyncSession
from app.infra.database import get_session
from .schemas import ChatRequest
from .service import ChatService
from fastapi.sse import EventSourceResponse, ServerSentEvent

router = APIRouter(prefix="/api/v1/chat", tags=[ "与AI对话接口"])

def get_chat_service(
        http_request: Request,
        session: AsyncSession = Depends(get_session)
):
    # 1.创建 ChatService
    agent = http_request.app.state.agent
    service = ChatService(session, agent)
    return service

@router.post("", response_class=EventSourceResponse)
async def chat(
        user_id: Annotated[int, Header(alias="X-User-id")],
        request: ChatRequest,
        service: ChatService = Depends(get_chat_service),
):
    # Generator, 用 yield不断生成内容，形成动态列表
    async for sse in service.stream_chat(user_id, request):
        yield sse



