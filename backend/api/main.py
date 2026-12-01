"""FastAPI приложение для прогнозирования PMI."""

import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from api.predictor import get_model, load_model, predict
from api.schemas import (
    EconomyStatus,
    PredictBatchRequest,
    PredictRequest,
    PredictResponse,
)

app = FastAPI(
    title="PMI Forecasting API",
    description="REST API для прогнозирования индекса PMI с учётом макроэкономических показателей.",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_cors_headers(request, call_next):
    """Добавляем CORS-заголовки на все ответы, включая ошибки."""
    response = await call_next(request)
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "*"
    return response


@app.on_event("startup")
async def startup_event() -> None:
    """Загрузка модели при старте сервера."""
    try:
        load_model()
    except FileNotFoundError as exc:
        msg = "Model file not found. Set MODEL_PATH env var or place model.pkl in data/models/"
        raise RuntimeError(msg) from exc


@app.get("/health", tags=["Health"])
async def health() -> dict[str, str]:
    """Проверка доступности сервиса. Используется для Docker/Kubernetes healthcheck."""
    return {"status": "ok"}


@app.post(
    "/predict",
    response_model=PredictResponse,
    tags=["Prediction"],
    summary="Прогноз PMI",
    description=(
        "Принимает макроэкономические показатели и возвращает прогноз PMI "
        "с указанием статуса экономики (expansion/recession)."
    ),
)
async def predict_pmi(request: PredictRequest) -> PredictResponse:
    """Прогноз PMI по макроэкономическим показателям.

    Args:
        request: Макроэкономические данные (inflation, key_rate, oil_price, consumer_confidence).

    Returns:
        Прогноз PMI, статус экономики и вероятность.

    Raises:
        HTTPException: Если модель не загружена или ошибка предсказания.
    """
    model = get_model()
    if model is None:
        raise HTTPException(status_code=503, detail="Model is not loaded yet")

    try:
        pmi, status, probability = predict(
            inflation=request.inflation,
            key_rate=request.key_rate,
            oil_price=request.oil_price,
            consumer_confidence=request.consumer_confidence,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return PredictResponse(
        predicted_pmi=pmi,
        status=EconomyStatus(status),
        probability=probability,
    )


@app.post(
    "/predict_batch",
    tags=["Prediction"],
    summary="Пакетный прогноз для графика",
    description=(
        "Принимает массив значений одного индикатора и возвращает "
        "прогноз PMI для каждого значения. Используется для построения графика."
    ),
)
async def predict_batch(request: PredictBatchRequest) -> list[dict]:
    """Пакетный прогноз PMI для построения графика зависимости."""
    model = get_model()
    if model is None:
        raise HTTPException(status_code=503, detail="Model is not loaded yet")

    results = []
    for value in request.values:
        try:
            # Устанавливаем варьируемое значение
            kwargs = {
                "inflation": request.inflation,
                "key_rate": request.key_rate,
                "oil_price": request.oil_price,
                "consumer_confidence": request.consumer_confidence,
            }
            kwargs[request.indicator] = value

            pmi, status, probability = predict(**kwargs)
            results.append({
                "value": value,
                "predicted_pmi": pmi,
                "status": status,
                "probability": probability,
            })
        except RuntimeError as exc:
            results.append({
                "value": value,
                "predicted_pmi": None,
                "status": None,
                "probability": None,
            })

    return results


if __name__ == "__main__":
    import uvicorn

    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("api.main:app", host="0.0.0.0", port=port, reload=False)
