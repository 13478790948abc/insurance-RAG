from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
import uvicorn
from app.core.logging import get_logger, configure_logging
from app.core.middleware import RequestContextMiddleware
from app.core.config import settings
from app.core.exceptions import ApplicationError
import sys


# 日志配置  只需要执行一次
configure_logging(settings.logging.level)
# 获取日志记录器
logger = get_logger(__name__)

# 初始化生命周期钩子
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("【安心保】项目启动中...")
    from app.infra.database import check_database, close_database
    from app.infra.checkpointer import init_checkpointer, close_checkpointer
    from app.agents.orchestrator import init_insurance_agent
    from app.rag import close_rag

    try:
        # 1. 初始化数据库连接池
        await check_database()
        # 2. 初始化checkpointer
        checkpointer = await init_checkpointer()
        # 3. 初始化Agent, 并将其保存在FastAPI的全局State中
        app.state.agent = await init_insurance_agent(checkpointer)
        yield
    finally:
        logger.info("项目关闭中...")
        # 4.关闭 rag
        close_rag()
        # 5.关闭数据库连接池
        await close_database()
        # 6.关闭 checkpointer 连接池
        await close_checkpointer()

# 初始化FastAPI
app = FastAPI(
    title=settings.app.name,
    debug=settings.app.debug,
    lifespan=lifespan,
)

# 请求上下文中间件：生成 request_id 并写入日志上下文，回写 X-Request-Id 响应头
app.add_middleware(RequestContextMiddleware)

from app.modules.product.router import router as product_router
app.include_router(product_router)

from app.modules.chat_threads.router import router as chat_thread_router
app.include_router(chat_thread_router)

from app.modules.chat.router import router as chat_router
app.include_router(chat_router)

# 统一处理异常信息，发现是ChatThreadNotFoundError，返回对应的错误状态码和错误信息
@app.exception_handler(ApplicationError)
def handle_exception(request: Request, exc: ApplicationError):
    logger.error(f"处理异常, 请求路径: {request.url}, 异常信息: {exc}")
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "code": exc.code,           # 错误码, error_code
            "message": exc.message      # 错误信息，error_message
        }
    )

# 测试接口
@app.get("/healthy", summary="健康检测接口")
async def healthy() -> dict[str, str]:
    logger.info("健康检测接口正常使用")
    return {"status": "ok"}

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        loop= "asyncio:SelectorEventLoop" if sys.platform == "win32" else "auto",
    )