"""ASGI 中间件：为每个请求建立 request_id 上下文。

为什么用纯 ASGI 中间件而不是 ``BaseHTTPMiddleware``：
后者会在响应外面再包一层迭代器，SSE（``EventSourceResponse``）场景下容易
引入缓冲与取消异常；纯 ASGI 实现只在该转发的消息上加一个响应头，对
流式响应零影响。
"""

from __future__ import annotations

import time

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core import context
from app.core.logging import get_logger

logger = get_logger(__name__)

# 健康检查探针不记 access 日志，避免刷屏
_QUIET_PATHS = frozenset({"/healthy"})


class RequestContextMiddleware:
    """生成/透传 request_id，写入日志上下文与 ``X-Request-Id`` 响应头。"""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            # websocket / lifespan 不做处理
            await self.app(scope, receive, send)
            return

        headers = Headers(scope=scope)
        request_id = headers.get(context.REQUEST_ID_HEADER) or context.new_request_id()
        method = scope["method"]
        path = scope["path"]

        context.bind_request(request_id, method, path)
        started_at = time.perf_counter()
        status_code = 500

        async def send_with_request_id(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                # 回写响应头，前端/网关报错时可直接拿它来查日志
                MutableHeaders(scope=message)[context.REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        finally:
            duration_ms = round((time.perf_counter() - started_at) * 1000, 1)
            log = logger.debug if path in _QUIET_PATHS else logger.info
            log("HTTP 请求完成", status=status_code, duration_ms=duration_ms)
            context.clear()
