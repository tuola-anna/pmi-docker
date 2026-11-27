"""Генерация синтетического макроэкономического датасета для прогнозирования PMI."""

import os

import numpy as np
import pandas as pd

# ---------------------------------------------------------------------------
# Конфигурация
# ---------------------------------------------------------------------------
N_PERIODS = 120  # количество месяцев (рекомендуется 60-120)
OUTPUT_DIR = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
OUTPUT_FILE = os.path.join(OUTPUT_DIR, "macro.csv")

# Диапазоны (uniform distribution)
INFLATION_LO, INFLATION_HI = 2.0, 15.0
KEY_RATE_LO, KEY_RATE_HI = 7.0, 21.0
OIL_PRICE_LO, OIL_PRICE_HI = 40.0, 100.0
CONSUMER_CONF_LO, CONSUMER_CONF_HI = 80.0, 120.0

# Шум
NOISE_STD = 1.5

# Пороговые эффекты
COEF_RATE_LOW = -0.5   # inflation <= 10
COEF_RATE_HIGH = -1.0  # inflation > 10
OIL_SHOCK_THRESHOLD = 50.0
OIL_SHOCK_PENALTY = 3.0

# Формула PMI
BASE_PMI = 55.0
TERM_INF_COEF = -0.8
TERM_INF_OFFSET = 5.0
TERM_OIL_COEF = 0.04
TERM_OIL_OFFSET = 70.0
TERM_CONF_COEF = 0.2
TERM_CONF_OFFSET = 100.0

# PMI bounds
PMI_MIN, PMI_MAX = 0.0, 100.0

# Порядок колонок
COLUMN_ORDER = [
    "date",
    "inflation",
    "key_rate",
    "oil_price",
    "consumer_confidence",
    "inflation_lag1",
    "oil_price_lag1",
    "pmi",
]


def generate_dates() -> pd.DatetimeIndex:
    """Возвращает DatetimeIndex из N_PERIODS месяцев, начиная с текущего."""
    now = pd.Timestamp.today().normalize()
    return pd.date_range(end=now, periods=N_PERIODS, freq="MS")


def generate_dataset() -> pd.DataFrame:
    """Векторизованная генерация датасета без циклов."""
    rng = np.random.default_rng(seed=42)

    # 1. Сырые признаки (uniform distribution)
    data = pd.DataFrame(
        {
            "inflation": rng.uniform(INFLATION_LO, INFLATION_HI, N_PERIODS),
            "key_rate": rng.uniform(KEY_RATE_LO, KEY_RATE_HI, N_PERIODS),
            "oil_price": rng.uniform(OIL_PRICE_LO, OIL_PRICE_HI, N_PERIODS),
            "consumer_confidence": rng.uniform(
                CONSUMER_CONF_LO, CONSUMER_CONF_HI, N_PERIODS
            ),
        },
        dtype=np.float32,
    )

    # 2. Лаги (vectorized: shift + fillna)
    data["inflation_lag1"] = data["inflation"].shift(1).fillna(data["inflation"])
    data["oil_price_lag1"] = data["oil_price"].shift(1).fillna(data["oil_price"])

    # 3. Пороговый коэффициент key_rate (vectorized)
    coef_rate = np.where(data["inflation"] > 10.0, COEF_RATE_HIGH, COEF_RATE_LOW)

    # 4. Компоненты формулы PMI (vectorized)
    term_inf = TERM_INF_COEF * np.maximum(0.0, data["inflation"] - TERM_INF_OFFSET)
    term_rate = coef_rate * (data["key_rate"] - 10.0)
    term_oil = TERM_OIL_COEF * (data["oil_price"] - TERM_OIL_OFFSET)
    term_conf = TERM_CONF_COEF * (data["consumer_confidence"] - TERM_CONF_OFFSET)
    noise = rng.normal(0.0, NOISE_STD, N_PERIODS)

    # 5. Базовый PMI + пороги
    pmi_raw = (
        BASE_PMI
        + term_inf
        + term_rate
        + term_oil
        + term_conf
        + noise
    )

    # Шок нефти: если oil_price < 50, вычитаем дополнительно 3.0
    pmi_raw = np.where(
        data["oil_price"] < OIL_SHOCK_THRESHOLD,
        pmi_raw - OIL_SHOCK_PENALTY,
        pmi_raw,
    )

    # 6. Clip PMI в диапазон [0, 100]
    data["pmi"] = np.clip(pmi_raw, PMI_MIN, PMI_MAX).astype(np.float32)

    # 7. Дата
    data["date"] = generate_dates()

    # 8. Переупорядочивание колонок
    data = data[COLUMN_ORDER]

    return data


def main() -> None:
    """Точка входа: генерация и сохранение датасета."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    df = generate_dataset()
    df.to_csv(OUTPUT_FILE, index=False, float_format="%.3f")

    print(f"Dataset saved to {OUTPUT_FILE}")
    print(f"Shape: {df.shape}")
    print(f"Columns: {list(df.columns)}")
    print(f"Dtypes:\n{df.dtypes}")


if __name__ == "__main__":
    main()
