from langchain_core.documents import Document
from langchain_milvus import Milvus
from pymilvus import Function, FunctionType

from app.infra.database import AsyncSessionFactory
from app.rag.models import ParentChunk
from app.rag.repository import ParentChunkRepository
from app.core.logging import get_logger
logger = get_logger(__name__)

def create_reranker(query: str) -> Function:
    """milvus的reranker function，这里采用 ali的重排模型"""
    return Function(
        name="dashscope_semantic_ranker",
        input_field_names=["text"],
        function_type=FunctionType.RERANK,
        params={
            "reranker": "model",
            "provider": "ali",
            "model_name": "gte-rerank-v2",
            "queries": [query],
            "max_client_batch_size": 5,
        },
    )

class ParentChunkRetriever:

    def __init__(self, vector_store: Milvus):
        self.vector_store = vector_store
        logger.info("RAG Retriever 初始化完成✅️")

    async def search_children(
            self,
            query: str,
            k: int,
            product_id: int,
            fetch_k: int = 10,
    ) -> list[Document]:
        """第一阶段：在指定产品内混合检索并重排，召回子块。

        单独抽出来的原因：评测脚本需要拿到“检索阶段的原始结果”，
        才能在同一份子块上对比「直接拼接」与「父块回填」两种上下文组装方式，
        保证两种方案的唯一变量是上下文组装，而不是检索参数。
        """
        return await self.vector_store.asimilarity_search(
            query=query,
            k=k,
            fetch_k=fetch_k,
            expr=f"product_id == {product_id}",
            reranker=create_reranker(query),
        )

    async def expand_parents(self, child_chunks: list[Document]) -> list[ParentChunk]:
        """第二阶段：提取 parent_id 去重后回查数据库，按召回顺序回填父块。"""
        # 提取parent_id，并按照召回顺序去重
        parent_ids = list(
            dict.fromkeys(  # 用dict.fromkeys对parent_id滤重
                child.metadata["parent_id"] for child in child_chunks
            )
        )

        if not parent_ids:
            return []

        # 根据 parent_id批量查询父块
        async with AsyncSessionFactory() as session:
            repository = ParentChunkRepository(session)
            parent_chunks = await repository.query_by_ids(parent_ids)

        # 先组装 dict[parent_id, parent_chunk]，再按召回顺序取，保证父块顺序与子块一致
        parent_chunk_map = {
            str(parent.id): parent
            for parent in parent_chunks
        }

        return [
            parent_chunk_map[parent_id]  # 推导式的结果
            for parent_id in parent_ids  # 推导式数据来源
        ]

    async def retrieve(self, query: str, k: int, product_id: int) -> list[ParentChunk]:
        # 1.召回子块（混合检索 + 重排）
        child_chunks = await self.search_children(query, k, product_id)
        # 2.按 parent_id 回填父块
        return await self.expand_parents(child_chunks)
