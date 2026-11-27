"""Кастомные трансформеры sklearn для ML-пайплайна."""

import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.preprocessing import RobustScaler


class PandasRobustScaler(BaseEstimator, TransformerMixin):
    """RobustScaler, который сохраняет DataFrame (имена колонок)."""

    def __init__(self):
        self._scaler = RobustScaler()

    def fit(self, X, y=None):
        if isinstance(X, pd.DataFrame):
            self._columns = X.columns.tolist()
            X_array = X.values
        else:
            self._columns = None
            X_array = X
        self._scaler.fit(X_array)
        return self

    def transform(self, X):
        if isinstance(X, pd.DataFrame):
            X_array = X.values
        else:
            X_array = X
        result = self._scaler.transform(X_array)
        if self._columns is not None:
            return pd.DataFrame(result, columns=self._columns, index=X.index)
        return result


class FeatureInteraction(BaseEstimator, TransformerMixin):
    """Создаёт признак-взаимодействие: col1 * col2."""

    def __init__(self, col1: str, col2: str):
        self.col1 = col1
        self.col2 = col2

    def fit(self, X: pd.DataFrame, y=None):
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        interaction = X[self.col1] * X[self.col2]
        return pd.concat([X, interaction.rename(f"{self.col1}_x_{self.col2}")], axis=1)
