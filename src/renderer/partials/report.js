// report.js

document.addEventListener('DOMContentLoaded', () => {
  const ctx = document.getElementById('testChart')?.getContext('2d');
  if (!ctx) return;

  new Chart(ctx, {
    type: 'doughnut',
    data: {
      labels: ['Passed', 'Failed', 'Running', 'Not Run'],
      datasets: [{
        data: [142, 8, 3, 12],
        backgroundColor: ['#2ecc71', '#e74c3c', '#3498db', '#95a5a6'],
        borderWidth: 0
      }]
    },
    options: {
      plugins: {
        legend: {
          display: false
        }
      },
      cutout: '60%'
    }
  });
});
