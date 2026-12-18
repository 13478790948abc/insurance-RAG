from fastapi import APIRouter, Depends, Query
from decimal import Decimal
from typing import Annotated
from sqlalchemy.ext.asyncio import AsyncSession
from app.infra.database import get_session
from app.modules.product.service import ProductService
from app.modules.product.schemas import ProductResponse

router = APIRouter(prefix="/api/v1/products", tags=["产品管理的相关接口"])
"""
用户发起请求，例如查询类别为"life"的内容，router.py接收到这个请求，使用了APIRouter定义了router变量（指定了路径和解释），
因此会执行@router修饰的list_products函数，使用定义的get_product_service函数获取session和service，
这个session通过定义的get_session来获取，这个service通过使用定义的ProductService类来获取，此时在ProductService类里，
也会执行构造函数，得到session和repository变量，返回可以进行增删改查操作的service变量，
执行return await service.list_products(category)这句话，
使用get_product_service创建的service来执行list_products函数，将类别传入进去，此时调用service文件里的list_products函数，
执行self.repository.find_by_category(category)，去repository文件，调用find_by_category(category)函数查询结果，
按照定义的Product格式去数据库查询内容，并返回service文件格式为Product，在返回到router文件类型为Product，返回到用户，
虽然router里面写的返回值类型是ProductResponse，与传过来的Product不一样，但是会返回按 ProductResponse 的字段去取值。
"""

def get_product_service(session: AsyncSession = Depends(get_session)):
    service = ProductService(session)
    yield service

@router.get("", response_model=list[ProductResponse])
async def list_products(
        category: str | None = None,
        service: ProductService = Depends(get_product_service)
) -> list[ProductResponse]:

     return await service.list_products(category)

@router.get("/candidates", response_model=list[ProductResponse])
async def list_candidates(
    categories: list[str] = Query(min_length=1),
    premium_min: Decimal | None = None,
    limit_per_category: int = 5,
    service: ProductService = Depends(get_product_service),
) -> list[ProductResponse]:
    return await service.list_candidates(
        categories=categories,
        premium_min=premium_min,
        limit_per_category=limit_per_category,
    )