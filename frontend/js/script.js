/**
 * PMI Frontend — Vanilla JS (ES6+)
 *
 * Логика:
 *  1. Слушает изменения слайдеров → updateDashboard()
 *  2. Отправляет POST /predict → обновляет UI и график
 *  3. Chart.js — один раз инициализируется, далее chart.update()
 */

/* ==========================================================================
   Константы
   ========================================================================== */
const API_ENDPOINT = window.BACKEND_URL ? window.BACKEND_URL + '/predict' : '/predict';

const SLIDER_IDS = [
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
    inflation: { min: 2, max: 15, steps: 30 },
    key_rate: { min: 7, max: 21, steps: 30 },
    oil_price: { min: 40, max: 100, steps: 30 },
    consumer_confidence: { min: 80, max: 120, steps: 30 },
};

/* ==========================================================================
   DOM-элементы
   ========================================================================== */
const sliders = {};
const valueSpans = {};

SLIDER_IDS.forEach((id) => {
    sliders[id] = document.getElementById(id);
    valueSpans[id] = document.getElementById(`${id}-value`);
});

const pmiValueEl = document.getElementById('pmi-value');
const pmiStatusEl = document.getElementById('pmi-status');
const indicatorSelect = document.getElementById('indicator-select');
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

    // Обновляем диапазон слайдера-индикатора
    const indicatorSlider = sliders[indicator];
    indicatorSlider.min = min;
    indicatorSlider.max = max;
    indicatorSlider.step = (max - min) / steps;

    // Обновляем график
    if (pmiChart) {
        pmiChart.data.labels = labels;
        pmiChart.options.scales.x.title.text = INDICATOR_LABELS[indicator];
        pmiChart.options.scales.x.min = min;
        pmiChart.options.scales.x.max = max;
    }
}

function updateSliderDisplay() {
    SLIDER_IDS.forEach((id) => {
        valueSpans[id].textContent = parseFloat(sliders[id].value).toFixed(1);
    });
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
    updateSliderDisplay();

    const payload = {
        inflation: parseFloat(sliders.inflation.value),
        key_rate: parseFloat(sliders.key_rate.value),
        oil_price: parseFloat(sliders.oil_price.value),
        consumer_confidence: parseFloat(sliders.consumer_confidence.value),
    };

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
   Обновление графика
   ========================================================================== */
async function updateChart(currentPmi) {
    if (!pmiChart) return;

    const indicator = indicatorSelect.value;
    const { min, max, steps } = INDICATOR_RANGES[indicator];
    const stepSize = (max - min) / steps;

    const labels = [];
    for (let v = min; v <= max + 0.001; v += stepSize) {
        labels.push(parseFloat(v.toFixed(2)));
    }

    // Генерируем PMI для каждого значения индикатора
    const predictions = [];
    const otherValues = {
        inflation: parseFloat(sliders.inflation.value),
        key_rate: parseFloat(sliders.key_rate.value),
        oil_price: parseFloat(sliders.oil_price.value),
        consumer_confidence: parseFloat(sliders.consumer_confidence.value),
    };

    for (let i = 0; i < labels.length; i++) {
        const val = labels[i];
        otherValues[indicator] = val;

        try {
            const response = await fetch(API_ENDPOINT, {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(otherValues),
            });

            if (response.ok) {
                const data = await response.json();
                predictions.push(data.predicted_pmi);
            } else {
                predictions.push(null);
            }
        } catch {
            predictions.push(null);
        }
    }

    // Цвет линии зависит от текущего PMI
    const lineColor = currentPmi >= 50 ? '#28a745' : '#dc3545';

    pmiChart.data.labels = labels;
    pmiChart.data.datasets[0].data = predictions;
    pmiChart.data.datasets[0].borderColor = lineColor;
    pmiChart.data.datasets[0].backgroundColor =
        currentPmi >= 50
            ? 'rgba(40, 167, 69, 0.1)'
            : 'rgba(220, 53, 69, 0.1)';
    pmiChart.update();
}

/* ==========================================================================
   Инициализация
   ========================================================================== */
function init() {
    // Слушатели слайдеров
    SLIDER_IDS.forEach((id) => {
        sliders[id].addEventListener('input', updateDashboard);
    });

    // Переключение индикатора
    indicatorSelect.addEventListener('change', () => {
        showIndicator(indicatorSelect.value);
        updateDashboard();
    });

    // Первичная отрисовка
    initChart(indicatorSelect.value);
    showIndicator(indicatorSelect.value);
    updateDashboard();
}

// Запуск после загрузки DOM
if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
} else {
    init();
}
