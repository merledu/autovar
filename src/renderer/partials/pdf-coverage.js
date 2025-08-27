// pdf-coverage.js
export default function initPdfCoverage() {
  console.log("PDF Coverage page loaded");

  const featureButtons = document.querySelectorAll('.feature-btn');
  featureButtons.forEach(btn => {
    btn.addEventListener('click', () => {
      const feature = btn.textContent.trim();
      alert(`Feature Selected: ${feature}`);
      console.log("Selected Feature:", feature);
      
      // Later you can send this to backend:
      // window.electronAPI.send('coverage-check', feature);
    });
  });
}
