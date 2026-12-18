"""请求级日志上下文。

structlog 的日志管道里已经挂了 ``merge_contextvars``，
因此绑定到 contextvars 的字段会自动出现在本次请求的每一条日志里：
- ``request_id``：串起一次 HTTP 请求的完整链路
- ``thread_id``：串起一次会话（跨请求）的全部日志

用法：
    from app.core import context
    context.bind_request(request_id, method, path)      # 中间件负责
    context.bind_conversation(thread_id, user_id)       # 业务层按需绑定
"""

from __future__ import annotations

from typing import Any

import structlog.contextvars as _cv

# 网关/前端透传的请求 id 头，缺失时由服务端生成
REQUEST_ID_HEADER = "X-Request-Id"

# 请求结束后需要清理的键；集中登记，避免漏清理污染后续请求
_CONTEXT_KEYS = ("request_id", "method", "path", "thread_id", "user_id")


def new_request_id() -> str:
    """生成短请求 id（16 位十六进制，足够单机排障且不占日志宽度）。"""
    from uuid import uuid4

    return uuid4().hex[:16]


def bind_request(request_id: str, method: str, path: str) -> None:
    """绑定请求级字段，由中间件在请求入口调用。"""
    _cv.bind_contextvars(request_id=request_id, method=method, path=path)


def bind_conversation(thread_id: Any, user_id: Any | None = None) -> None:
    """绑定会话级字段，用于把同一次会话的日志串起来。

    只在拿到已校验的 thread_id 之后调用，避免把他人会话 id 写进日志。
    """
    fields: dict[str, Any] = {"thread_id": str(thread_id)}
    if user_id is not None:
        fields["user_id"] = str(user_id)
    _cv.bind_contextvars(**fields)


def clear() -> None:
    """清理本请求绑定的全部字段，由中间件在请求结束时调用。"""
    _cv.unbind_contextvars(*_CONTEXT_KEYS)


def current_request_id() -> str | None:
    """读取当前请求 id，供异常响应、同步日志等场景使用。"""
    return _cv.get_contextvars().get("request_id")
