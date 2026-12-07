document.addEventListener('DOMContentLoaded', () => {
  const data = window.FITCORE_ANALYTICS;
  if (!data || typeof Chart === 'undefined') return;

  const baseOpts = {
    plugins: { legend: { labels: { color: '#FFFFFF' } } },
    scales: {
      x: { ticks: { color: '#B8B8B8' }, grid: { color: '#222222' } },
      y: { ticks: { color: '#B8B8B8' }, grid: { color: '#222222' } },
    },
  };

  new Chart(document.getElementById('revenue-chart'), {
    type: 'bar',
    data: {
      labels: data.revenueLabels,
      datasets: [{ label: 'Revenue (INR)', data: data.revenueValues, backgroundColor: '#C6FF00' }],
    },
    options: baseOpts,
  });

  new Chart(document.getElementById('plan-chart'), {
    type: 'doughnut',
    data: {
      labels: data.planLabels,
      datasets: [{
        data: data.planValues,
        backgroundColor: ['#C6FF00', '#FFFFFF', '#6E8F00', '#4A4A4A'],
        borderColor: '#0A0A0A',
      }],
    },
    options: { plugins: { legend: { labels: { color: '#FFFFFF' } } } },
  });

  new Chart(document.getElementById('class-chart'), {
    type: 'bar',
    data: {
      labels: data.classLabels,
      datasets: [{ label: 'Confirmed Bookings', data: data.classValues, backgroundColor: '#C6FF00' }],
    },
    options: baseOpts,
  });

  new Chart(document.getElementById('peak-chart'), {
    type: 'line',
    data: {
      labels: data.peakLabels,
      datasets: [{
        label: 'Check-ins',
        data: data.peakValues,
        borderColor: '#C6FF00',
        backgroundColor: 'rgba(198, 255, 0, 0.16)',
        fill: true,
        tension: 0.3,
      }],
    },
    options: baseOpts,
  });
});
