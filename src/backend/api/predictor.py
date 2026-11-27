"""Сервис предсказания PMI на основе загруженной ML-модели."""

import logging
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

# Импортируем кастомные трансформеры — нужны для unpickling модели
from api.model_components import FeatureInteraction, PandasRobustScaler  # noqa: F401

logger = logging.getLogger(__name__)

MODEL_PATH = os.environ.get(
    "MODEL_PATH",
    str(Path(__file__).resolve().parents[3] / "data" / "models" / "model.pkl"),
)

_model = None


def load_model() -> None:
    """Загружает ML-модель из файла один раз при старте сервера."""
    global _model
    if not os.path.exists(MODEL_PATH):
        msg = f"Model file not found: {MODEL_PATH}"
        logger.error(msg)
        raise FileNotFoundError(msg)

    _model = joblib.load(MODEL_PATH)
    logger.info(f"Model loaded successfully from {MODEL_PATH}")


def get_model():
    """Возвращает загруженную модель или None."""
    return _model


def predict(
    inflation: float,
    key_rate: float,
    oil_price: float,
    consumer_confidence: float,
) -> tuple[float, str, float]:
    """Делает прогноз PMI через загруженный пайплайн.

    Args:
        inflation: Инфляция в процентах.
        key_rate: Ключевая ставка в процентах.
        oil_price: Цена на нефть (USD/barrel).
        consumer_confidence: Индекс потребительской уверенности.

    Returns:
        Кортеж (predicted_pmi, status, probability).

    Raises:
        RuntimeError: Если модель не загружена.
    """
    if _model is None:
        raise RuntimeError("Model is not loaded. Call load_model() first.")

    # Для первого предсказания лаги = текущим значениям
    row = pd.DataFrame(
        {
            "inflation": [inflation],
            "key_rate": [key_rate],
            "oil_price": [oil_price],
            "consumer_confidence": [consumer_confidence],
            "inflation_lag1": [inflation],
            "oil_price_lag1": [oil_price],
        }
    )

    pmi_raw = _model.predict(row)[0]
    predicted_pmi = round(float(np.clip(pmi_raw, 0, 100)), 1)

    status = "expansion" if predicted_pmi >= 50 else "recession"

    # Вероятность — расстояние от порога 50
    distance = abs(predicted_pmi - 50)
    probability = round(min(1.0, 0.5 + distance / 100), 2)

    return predicted_pmi, status, probability
