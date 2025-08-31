// upload.js

// RTL Upload Handlers
const rtlDropArea = document.getElementById('rtlDropArea');
const rtlFileInput = document.getElementById('rtlFileInput');
const rtlBrowseBtn = document.getElementById('rtlBrowseFilesBtn');
const rtlFileList = document.getElementById('rtlFileList');
const processBtn = document.getElementById('processFilesBtn');

rtlDropArea.addEventListener('dragover', e => {
  e.preventDefault();
  rtlDropArea.classList.add('dragover');
});

rtlDropArea.addEventListener('dragleave', () => {
  rtlDropArea.classList.remove('dragover');
});

rtlDropArea.addEventListener('drop', e => {
  e.preventDefault();
  rtlDropArea.classList.remove('dragover');
  handleFile(e.dataTransfer.files[0], 'rtl');
});

rtlBrowseBtn.addEventListener('click', () => rtlFileInput.click());
rtlFileInput.addEventListener('change', () => handleFile(rtlFileInput.files[0], 'rtl'));
let selectedFileData = null;  
// Specification Upload Handlers
const specDropArea = document.getElementById('specDropArea');
const specFileInput = document.getElementById('specFileInput');
const specBrowseBtn = document.getElementById('specBrowseFilesBtn');
const specFileList = document.getElementById('specFileList');

specDropArea.addEventListener('dragover', e => {
  e.preventDefault();
  specDropArea.classList.add('dragover');
});

specDropArea.addEventListener('dragleave', () => {
  specDropArea.classList.remove('dragover');
});

specDropArea.addEventListener('drop', e => {
  e.preventDefault();
  specDropArea.classList.remove('dragover');
  handleFile(e.dataTransfer.files[0], 'spec');
});

let selectedFilePath = '';

specBrowseBtn.addEventListener('click', () => specFileInput.click());

specFileInput.addEventListener('change', async () => {
  handleFile(specFileInput.files[0], 'spec');
  const file = specFileInput.files[0];
  console.log('File input changed'); // Debug
  window.electronAPI.send('select-file', null); // Trigger dialog
});

window.electronAPI.on('selected-file-path', (filePath) => {
  console.log('Received selected-file-path:', filePath); // Debug
  selectedFilePath = filePath;
}); 

// Process Button Handler (Modified for single-page use)
processBtn.addEventListener('click', () => {
  alert('Processing file(s)...');
  console.log('Process button clicked'); // Debug
  if (selectedFilePath) {
    console.log('Selected file path:', selectedFilePath);
    window.electronAPI.send('run-python', selectedFilePath);
  } else {
    console.error('No file selected');
  }
});
window.pythonAPI.onResult((result) => {
  console.log('Python result:', result);
});

window.pythonAPI.onError((error) => {
  console.error('Python error:', error);
});

// Shared File Handling Logic
function handleFile(file, type) {
  if (!file) return;
  const fileList = type === 'rtl' ? rtlFileList : specFileList;
  const allowedExtensions = type === 'rtl' ? ['.sv', '.svh', '.v', '.vh'] : ['.pdf'];
  const ext = file.name.substring(file.name.lastIndexOf('.')).toLowerCase();

  // Validate file extension
  if (!allowedExtensions.includes(ext)) {
    alert(`Invalid file type for ${type.toUpperCase()}. Allowed: ${allowedExtensions.join(', ')}`);
    return;
  } 

  // Clear existing file
  fileList.innerHTML = '';

  // Add new file
  const fileItem = document.createElement('div');
  fileItem.className = 'file-item';
  fileItem.innerHTML = `
    <div class="file-info">
      <i class="fas fa-file-${type === 'rtl' ? 'code' : 'pdf'}"></i>
      <span>${file.name}</span>
      <span class="file-size">${(file.size / 1024).toFixed(1)} KB</span>
    </div>
    <button class="icon-btn remove-file"><i class="fas fa-times"></i></button>
  `;
  fileList.appendChild(fileItem);

  updateProcessButton();
  addRemoveListeners();
}

// Update Process Button State
function updateProcessButton() {
  const hasRtlFile = rtlFileList.children.length > 0 && !rtlFileList.querySelector('.empty-state');
  const hasSpecFile = specFileList.children.length > 0 && !specFileList.querySelector('.empty-state');
  processBtn.disabled = !(hasRtlFile || hasSpecFile);
}

// Add Remove Button Listeners
function addRemoveListeners() {
  document.querySelectorAll('.remove-file').forEach(btn => {
    btn.removeEventListener('click', handleRemove); // Prevent duplicate listeners
    btn.addEventListener('click', handleRemove);
  });
}

function handleRemove(e) {
  e.stopPropagation();
  const fileItem = e.target.closest('.file-item');
  const fileList = fileItem.closest('.file-list');
  fileItem.remove();
  fileList.innerHTML = `<div class="empty-state">No file selected</div>`;
  updateProcessButton();
}
