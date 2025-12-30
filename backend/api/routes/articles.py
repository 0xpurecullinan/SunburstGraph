"""
Article Routes

GET /api/categories/{name}/articles - Get articles in a category
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from ..services.wikipedia import get_articles

router = APIRouter()


class Article(BaseModel):
    name: str
    pageid: int


class ArticlesResponse(BaseModel):
    category: str
    articles: list[Article]
    total: int
    hasMore: bool


@router.get("/{category_name}/articles", response_model=ArticlesResponse)
async def get_category_articles(
    category_name: str, 
    limit: int = 50, 
    offset: int = 0
):
    """
    Get articles (pages) in a category with pagination.
    Used for the entity panel when clicking a leaf category.
    """
    try:
        result = await get_articles(category_name, limit=limit, offset=offset)
        return {
            "category": category_name,
            **result
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
