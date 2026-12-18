from typing import List, Optional

from pydantic import BaseModel, Field


class TextRequest(BaseModel):
    text: str = Field(..., min_length=1)


class UrlRequest(BaseModel):
    url: str = Field(..., min_length=1)


class NewsArticle(BaseModel):
    """A single normalized article.

    `image_url` is optional by design: most coverage has no usable photograph, and
    a missing image must never disqualify an article. When it is None the client
    renders the neutral TruthScan placeholder instead of an unrelated picture.
    """

    id: str
    title: str
    description: Optional[str] = None
    url: str
    source: Optional[str] = None
    source_domain: Optional[str] = None
    published_at: float
    image_url: Optional[str] = None
    category: Optional[str] = None
    region: Optional[str] = None
    language: Optional[str] = None
    provider: Optional[str] = None
    retrieved_at: Optional[float] = None

class ExplanationItem(BaseModel):
    factor: str
    detail: str


class ArticleMetadata(BaseModel):
    source: Optional[str] = None
    title: Optional[str] = None
    word_count: Optional[int] = None
    language: Optional[str] = None


class AnalysisResponse(BaseModel):
    id: str
    prediction: str
    confidence: float
    fake_probability: float
    real_probability: float
    model: str
    explanation: list[ExplanationItem]
    article_metadata: ArticleMetadata
    created_at: str


class HistoryItem(BaseModel):
    id: str
    title: Optional[str] = None
    source: Optional[str] = None
    prediction: str
    confidence: float
    model: str
    created_at: str

