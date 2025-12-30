"""
Category Routes

GET /api/categories/{name}/children - Get subcategories
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services.wikipedia import get_subcategories

router = APIRouter()


class CategoryChild(BaseModel):
    name: str
    hasChildren: bool


class CategoryChildrenResponse(BaseModel):
    category: str
    children: list[CategoryChild]
    total: int


@router.get("/{category_name}/children", response_model=CategoryChildrenResponse)
async def get_category_children(category_name: str, limit: int = 100):
    """
    Get subcategories of a category.
    Used for lazy-loading tree expansion in the sunburst.
    """
    try:
        children = await get_subcategories(category_name, limit=limit)
        return {
            "category": category_name,
            "children": children,
            "total": len(children)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
