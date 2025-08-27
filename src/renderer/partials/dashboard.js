// dashboard.js
export default function() {
  console.log('Dashboard script loaded');
  // SPA-safe click handler for Dashboard action
  document.getElementById('startVerificationBtn')?.addEventListener('click', () => {
    const uploadBtn = document.querySelector('.nav-btn[data-page="upload"]');
    if (uploadBtn) uploadBtn.click();
  });
};