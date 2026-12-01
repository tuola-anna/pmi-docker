/**
 * PMI Frontend — Vanilla JS (ES6+)
 *
 * Логика:
 *  1. Кнопка «Рассчитать» → updateDashboard()
 *  2. Отправляет POST /predict → обновляет UI и график
 *  3. Chart.js — один раз инициализируется, далее chart.update()
 */

/* ==========================================================================
   Константы
   ========================================================================== */
const API_ENDPOINT = (window.BACKEND_URL || 'http://localhost:8000') + '/predict';
const API_BATCH_ENDPOINT = (window.BACKEND_URL || 'http://localhost:8000') + '/predict_batch';

const INPUT_IDS = [
    'inflation',
    'key_rate',
    'oil_price',
    'consumer_confidence',
];

const INDICATOR_LABELS = {
    inflation: 'Инфляция (%)',
    key_rate: 'Ключевая ставка (%)',
    oil_price: 'Нефть (USD/barrel)',
    consumer_confidence: 'Потреб. уверенность',
};

const INDICATOR_RANGES = {
    inflation: { min: 2, max: 15, steps: 15 },
    key_rate: { min: 7, max: 21, steps: 15 },
    oil_price: { min: 40, max: 100, steps: 15 },
    consumer_confidence: { min: 80, max: 120, steps: 15 },
};

/* ==========================================================================
   DOM-элементы
   ========================================================================== */
const inputs = {};

INPUT_IDS.forEach((id) => {
    inputs[id] = document.getElementById(id);
});

const pmiValueEl = document.getElementById('pmi-value');
const pmiStatusEl = document.getElementById('pmi-status');
const indicatorSelect = document.getElementById('indicator-select');
const calculateBtn = document.getElementById('calculate-btn');
const errorBanner = document.getElementById('error-banner');
const errorText = document.getElementById('error-text');
const canvas = document.getElementById('pmi-chart');

/* ==========================================================================
   Chart.js — инициализация
   ========================================================================== */
let pmiChart = null;

function initChart(indicator) {
    const ctx = canvas.getContext('2d');
    const { min, max, steps } = INDICATOR_RANGES[indicator];
    const stepSize = (max - min) / steps;

    const labels = [];
    for (let v = min; v <= max + 0.001; v += stepSize) {
        labels.push(parseFloat(v.toFixed(2)));
    }

    pmiChart = new Chart(ctx, {
        type: 'line',
        data: {
            labels,
            datasets: [
                {
                    label: 'Прогноз PMI',
                    data: new Array(labels.length).fill(null),
                    borderColor: '#0d6efd',
                    backgroundColor: 'rgba(13, 110, 253, 0.1)',
                    borderWidth: 2.5,
                    pointRadius: 2,
                    pointHoverRadius: 5,
                    fill: true,
                    tension: 0.35,
                },
            ],
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                annotation: {},
            },
            scales: {
                x: {
                    title: {
                        display: true,
                        text: INDICATOR_LABELS[indicator],
                    },
                    min,
                    max,
                },
                y: {
                    min: 0,
                    max: 100,
                    title: { display: true, text: 'PMI' },
                    ticks: { stepSize: 10 },
                },
            },
        },
    });
}

/* ==========================================================================
   Вспомогательные функции
   ========================================================================== */
function showIndicator(indicator) {
    const { min, max, steps } = INDICATOR_RANGES[indicator];
    const stepSize = (max - min) / steps;

    const labels = [];
    for (let v = min; v <= max + 0.001; v += stepSize) {
        labels.push(parseFloat(v.toFixed(2)));
    }

    // Обновляем диапазон поля-индикатора
    const indicatorInput = inputs[indicator];
    indicatorInput.min = min;
    indicatorInput.max = max;
    indicatorInput.step = (max - min) / steps;

    // Обновляем график
    if (pmiChart) {
        pmiChart.data.labels = labels;
        pmiChart.options.scales.x.title.text = INDICATOR_LABELS[indicator];
        pmiChart.options.scales.x.min = min;
        pmiChart.options.scales.x.max = max;
    }
}

function getPayload() {
    const payload = {
        inflation: parseFloat(inputs.inflation.value),
        key_rate: parseFloat(inputs.key_rate.value),
        oil_price: parseFloat(inputs.oil_price.value),
        consumer_confidence: parseFloat(inputs.consumer_confidence.value),
    };

    // Валидация границ из dataset-generation-skill.md
    for (const [key, range] of Object.entries(INDICATOR_RANGES)) {
        if (payload[key] < range.min || payload[key] > range.max) {
            showError(`${INDICATOR_LABELS[key]} должно быть от ${range.min} до ${range.max}`);
            return null;
        }
    }

    return payload;
}

function showError(message) {
    errorText.textContent = message;
    errorBanner.hidden = false;
    setTimeout(() => {
        errorBanner.hidden = true;
    }, 5000);
}

/* ==========================================================================
   Основной запрос к API
   ========================================================================== */
async function updateDashboard() {
    const payload = getPayload();
    if (!payload) return;

    try {
        const response = await fetch(API_ENDPOINT, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(payload),
        });

        if (!response.ok) {
            const detail = await response.text();
            throw new Error(`API error ${response.status}: ${detail}`);
        }

        const data = await response.json();

        // Обновляем PMI
        pmiValueEl.textContent = data.predicted_pmi;
        pmiValueEl.className =
            'result-card__value result-card__value--' + data.status;

        // Обновляем статус
        pmiStatusEl.textContent =
            data.status === 'expansion' ? '↑ Экспансия' : '↓ Рецессия';
        pmiStatusEl.className =
            'result-card__status result-card__status--' + data.status;

        // Обновляем график
        updateChart(data.predicted_pmi);
    } catch (error) {
        showError(error.message);
    }
}

/* ==========================================================================
    Обновление графика — 1 batch-запрос
    ========================================================================== */
async function updateChart(currentPmi) {
    if (!pmiChart) return;

    const indicator = indicatorSelect.value;
    const { min, max, steps } = INDICATOR_RANGES[indicator];
    const stepSize = (max - min) / steps;

    // Генерируем массив значений для графика
    const values = [];
    for (let v = min; v <= max + 0.001; v += stepSize) {
        values.push(parseFloat(v.toFixed(2)));
    }

    try {
        // Один batch-запрос вместо N отдельных
        const response = await fetch(API_BATCH_ENDPOINT, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({
                indicator,
                values,
            }),
        });

        if (!response.ok) {
            throw new Error(`API error ${response.status}`);
        }

        const batchData = await response.json();

        // Извлекаем PMI для графика
        const predictions = batchData.map((item) =>
            item.predicted_pmi !== null ? item.predicted_pmi : null
        );

        // Цвет линии зависит от текущего PMI
        const lineColor = currentPmi >= 50 ? '#28a745' : '#dc3545';

        pmiChart.data.labels = values;
        pmiChart.data.datasets[0].data = predictions;
        pmiChart.data.datasets[0].borderColor = lineColor;
        pmiChart.data.datasets[0].backgroundColor =
            currentPmi >= 50
                ? 'rgba(40, 167, 69, 0.1)'
                : 'rgba(220, 53, 69, 0.1)';
        pmiChart.update();
    } catch {
        // Если batch не удался — показываем только текущую точку
        const predictions = new Array(values.length).fill(null);
        const idx = Math.round((currentPmi - min) / stepSize);
        if (idx >= 0 && idx < values.length) {
            predictions[idx] = currentPmi;
        }
        pmiChart.data.labels = values;
        pmiChart.data.datasets[0].data = predictions;
        pmiChart.update();
    }
}

/* ==========================================================================
   Инициализация
   ========================================================================== */
function init() {
    // Кнопка «Рассчитать»
    calculateBtn.addEventListener('click', updateDashboard);

    // Переключение индикатора
    indicatorSelect.addEventListener('change', () => {
        showIndicator(indicatorSelect.value);
    });

    // Первичная отрисовка графика без запроса
    initChart(indicatorSelect.value);
    showIndicator(indicatorSelect.value);
}

// Запуск после загрузки DOM
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
} else {
    init();
}
