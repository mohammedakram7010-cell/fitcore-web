document.addEventListener('DOMContentLoaded', () => {
  // BMI Calculator
  const bmiBtn = document.getElementById('calc-bmi-btn');
  const bmiOut = document.getElementById('bmi-result');
  if (bmiBtn && bmiOut) {
    const calcBmi = () => {
      const w = parseFloat(document.getElementById('bmi-weight').value);
      const hCm = parseFloat(document.getElementById('bmi-height').value);
      if (!w || !hCm || hCm <= 0) {
        bmiOut.textContent = 'Enter valid weight and height.';
        return;
      }
      const hM = hCm / 100;
      const bmi = w / (hM * hM);
      let cat = 'Normal';
      if (bmi < 18.5) cat = 'Underweight';
      else if (bmi >= 25 && bmi < 30) cat = 'Overweight';
      else if (bmi >= 30) cat = 'Obese';
      bmiOut.innerHTML = `BMI: <span class="lime">${bmi.toFixed(1)}</span> (${cat})`;
    };
    bmiBtn.addEventListener('click', calcBmi);
    calcBmi();
  }

  // TDEE Calculator (Mifflin-St Jeor)
  const tdeeBtn = document.getElementById('calc-tdee-btn');
  const tdeeOut = document.getElementById('tdee-result');
  if (tdeeBtn && tdeeOut) {
    const calcTdee = () => {
      const sex = document.getElementById('tdee-sex').value;
      const age = parseFloat(document.getElementById('tdee-age').value);
      const w = parseFloat(document.getElementById('tdee-weight').value);
      const h = parseFloat(document.getElementById('tdee-height').value);
      const act = parseFloat(document.getElementById('tdee-activity').value);
      if (!age || !w || !h) {
        tdeeOut.textContent = 'Enter valid age, weight, and height.';
        return;
      }
      const bmr = sex === 'male' ? 10 * w + 6.25 * h - 5 * age + 5 : 10 * w + 6.25 * h - 5 * age - 161;
      const tdee = Math.round(bmr * act);
      tdeeOut.innerHTML = `
        <div>Maintenance TDEE: <strong class="lime">${tdee} kcal/day</strong></div>
        <div style="color:var(--text-muted);margin-top:0.25rem;">
          Cut (-500): <strong>${tdee - 500} kcal</strong> &middot; Lean Bulk (+300): <strong>${tdee + 300} kcal</strong>
        </div>
      `;
    };
    tdeeBtn.addEventListener('click', calcTdee);
    calcTdee();
  }

  // Chart.js Workout Progression
  const canvas = document.getElementById('workout-progress-chart');
  const select = document.getElementById('exercise-chart-select');
  const seriesMap = window.FITCORE_CHART_SERIES || {};
  let chart = null;

  const renderChart = (exercise) => {
    if (!canvas || typeof Chart === 'undefined') return;
    const points = seriesMap[exercise] || [];
    if (chart) chart.destroy();
    chart = new Chart(canvas, {
      type: 'line',
      data: {
        labels: points.map((p) => p.date),
        datasets: [
          {
            label: `${exercise} (kg)`,
            data: points.map((p) => p.weight),
            borderColor: '#C6FF00',
            backgroundColor: 'rgba(198, 255, 0, 0.16)',
            borderWidth: 2.5,
            tension: 0.25,
            fill: true,
          },
        ],
      },
      options: {
        plugins: { legend: { labels: { color: '#FFFFFF' } } },
        scales: {
          x: { ticks: { color: '#B8B8B8' }, grid: { color: '#242424' } },
          y: { ticks: { color: '#B8B8B8' }, grid: { color: '#242424' } },
        },
      },
    });
  };

  if (select && select.options.length > 0) {
    renderChart(select.value);
    select.addEventListener('change', () => renderChart(select.value));
  }
});
