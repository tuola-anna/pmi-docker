"""Обучение модели CatBoostRegressor для прогнозирования PMI."""

import os
import sys

import joblib
import matplotlib
import numpy as np
import pandas as pd
from catboost import CatBoostRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

# Add parent directory to path for imports
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from api.model_components import FeatureInteraction, PandasRobustScaler

# ---------------------------------------------------------------------------
# Пути
# ---------------------------------------------------------------------------
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(SCRIPT_DIR)))
DATA_PATH = os.path.join(PROJECT_ROOT, "data", "raw", "macro.csv")
MODEL_PATH = os.path.join(PROJECT_ROOT, "data", "models", "model.pkl")
REPORTS_PATH = os.path.join(PROJECT_ROOT, "reports", "shap_plot.png")

# ---------------------------------------------------------------------------
# Параметры
# ---------------------------------------------------------------------------
RANDOM_STATE = 42
TEST_SIZE = 0.2
TARGET = "pmi"
FEATURES = [
    "inflation",
    "key_rate",
    "oil_price",
    "consumer_confidence",
    "inflation_lag1",
    "oil_price_lag1",
]


# ---------------------------------------------------------------------------
# Метрики
# ---------------------------------------------------------------------------
def compute_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    rmse = np.sqrt(mean_squared_error(y_true, y_pred))
    mae = mean_absolute_error(y_true, y_pred)
    mape = np.mean(np.abs((y_true - y_pred) / np.clip(y_true, 1e-8, None))) * 100
    return {"RMSE": rmse, "MAE": mae, "MAPE": mape}


# ---------------------------------------------------------------------------
# Обучение
# ---------------------------------------------------------------------------
def main() -> None:
    os.makedirs(os.path.dirname(MODEL_PATH), exist_ok=True)
    os.makedirs(os.path.dirname(REPORTS_PATH), exist_ok=True)

    # 1. Загрузка данных
    df = pd.read_csv(DATA_PATH)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)

    X = df[FEATURES]
    y = df[TARGET]

    # 2. Разделение train / test
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=TEST_SIZE, shuffle=False
    )

    # 3. Пайплайн
    pipeline = Pipeline(
        [
            ("scaler", PandasRobustScaler()),
            (
                "interaction",
                FeatureInteraction("inflation", "key_rate"),
            ),
            (
                "regressor",
                CatBoostRegressor(
                    verbose=0,
                    random_state=RANDOM_STATE,
                    allow_writing_files=False,
                ),
            ),
        ]
    )

    # 4. Обучение
    pipeline.fit(X_train, y_train)

    # 5. Оценка
    y_pred_train = pipeline.predict(X_train)
    y_pred_test = pipeline.predict(X_test)

    metrics_train = compute_metrics(y_train, y_pred_train)
    metrics_test = compute_metrics(y_test, y_pred_test)

    print("=== Training Metrics ===")
    for k, v in metrics_train.items():
        print(f"  {k}: {v:.4f}")
    print("=== Test Metrics ===")
    for k, v in metrics_test.items():
        print(f"  {k}: {v:.4f}")

    # 6. Сохранение модели
    joblib.dump(pipeline, MODEL_PATH)
    print(f"\nModel saved to {MODEL_PATH}")

    # 7. SHAP
    import matplotlib.pyplot as plt
    import shap

    regressor = pipeline.named_steps["regressor"]
    # SHAP работает с финальным представлением данных
    X_train_processed = pipeline.named_steps["scaler"].transform(X_train)
    X_train_processed = FeatureInteraction("inflation", "key_rate").transform(
        pd.DataFrame(X_train_processed, columns=FEATURES)
    )

    explainer = shap.Explainer(regressor)
    shap_values = explainer(X_train_processed)
    matplotlib.use("Agg")
    ax = shap.plots.beeswarm(shap_values, show=False)
    fig = ax.figure if hasattr(ax, "figure") else ax
    plt.savefig(REPORTS_PATH, bbox_inches="tight", dpi=150)
    plt.close(fig)
    print(f"SHAP plot saved to {REPORTS_PATH}")


if __name__ == "__main__":
    main()
