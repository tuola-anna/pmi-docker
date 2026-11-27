"""Pydantic модели для валидации входных и выходных данных API."""

from enum import Enum

from pydantic import BaseModel, Field


class EconomyStatus(str, Enum):
    """Статус экономики на основе PMI."""

    EXPANSION = "expansion"
    RECESSION = "recession"


class PredictRequest(BaseModel):
    """Запрос на прогноз PMI."""

    inflation: float = Field(
        ...,
        description="Инфляция в процентах",
        ge=0,
        le=100,
    )
    key_rate: float = Field(
        ...,
        description="Ключевая ставка в процентах",
        ge=0,
        le=100,
    )
    oil_price: float = Field(
        ...,
        description="Цена на нефть (USD/barrel)",
        ge=0,
        le=1000,
    )
    consumer_confidence: float = Field(
        ...,
        description="Индекс потребительской уверенности",
        ge=0,
        le=200,
    )


class PredictResponse(BaseModel):
    """Ответ с прогнозом PMI."""

    predicted_pmi: float
    status: EconomyStatus
    probability: float
