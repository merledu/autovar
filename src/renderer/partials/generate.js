// generate.js

const copyBtn = document.getElementById('copyBtn');
const downloadBtn = document.getElementById('downloadBtn');
const nextBtn = document.getElementById('nextBtn');
const codeDisplay = document.getElementById('codeDisplay');
const spinner = document.querySelector('.loading-spinner');

// Start generation on page load
window.addEventListener('load', () => {
  // Simulate LLM generation (replace with actual LLM API call)
  setTimeout(() => {
    // Update preview with generated code (placeholder)
    codeDisplay.querySelector('pre').innerHTML = `// Auto-generated UVM Testbench\n` +
      `// UVM Version: 1.1d\n` +
      `class my_testbench extends uvm_test;\n` +
      `  \`uvm_component_utils(my_testbench)\n` +
      `  my_env env;\n\n` +
      `  function new(string name, uvm_component parent);\n` +
      `    super.new(name, parent);\n` +
      `  endfunction\n\n` +
      `  // Generated with assertions and coverage\n` +
      `  // Rest of the testbench code...\n` +
      `endclass`;

    // End loading state
    spinner.classList.remove('active');
    codeDisplay.classList.remove('loading');
    downloadBtn.disabled = false;
    nextBtn.disabled = false;
  }, 2000); // Simulate 2-second generation
});

copyBtn.addEventListener('click', () => {
  const code = codeDisplay.querySelector('pre').textContent;
  navigator.clipboard.writeText(code).then(() => {
    alert('Code copied to clipboard!');
  });
});

downloadBtn.addEventListener('click', () => {
  const code = codeDisplay.querySelector('pre').textContent;
  const blob = new Blob([code], { type: 'text/plain' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'testbench.sv';
  a.click();
  URL.revokeObjectURL(url);
});

nextBtn.addEventListener('click', () => {
  alert('Navigating to next step...'); // Placeholder for navigation
});
