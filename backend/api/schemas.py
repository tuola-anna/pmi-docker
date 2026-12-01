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


class PredictBatchRequest(BaseModel):
    """Запрос на пакетный прогноз PMI для графика."""

    indicator: str = Field(
        ...,
        description="Название индикатора для вариации",
        pattern="^(inflation|key_rate|oil_price|consumer_confidence)$",
    )
    values: list[float] = Field(
        ...,
        description="Массив значений индикатора для прогноза",
        min_length=1,
    )
    # Фиксированные значения для остальных параметров
    key_rate: float = Field(default=16.0)
    oil_price: float = Field(default=75.0)
    consumer_confidence: float = Field(default=105.0)
    inflation: float = Field(default=8.5)


class PredictResponse(BaseModel):
    """Ответ с прогнозом PMI."""

    predicted_pmi: float
    status: EconomyStatus
    probability: float
