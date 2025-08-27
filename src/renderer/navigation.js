class UVMNavigator {
  constructor() {
    this.contentContainer = document.getElementById('content-container'); // The shell's content slot
    this.setupNavigation();
    this.setupTransitions();
    this.loadInitialPage(); 
  }

  setupNavigation() {
    if (this.navBound) return;
    this.navBound = true;

    document.querySelectorAll('[data-page]').forEach(btn => {
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        const page = btn.dataset.page;
        this.navigateTo(page);
      });
    });

    window.addEventListener('popstate', this.handlePopState.bind(this));
  }

  async navigateTo(page) {
    document.body.classList.add('page-transition');

    try {
      const response = await fetch(`partials/${page}.html`);
      if (!response.ok) throw new Error(`Page ${page} not found.`);
      const html = await response.text();

      if (this.contentContainer) {
        this.contentContainer.innerHTML = html;
        history.pushState({ page }, '', `#${page}`);

        this.setActiveNav(page);
        this.scrollToTop();

        this.runPageScript(page); // ✅ Call per-page scripts after content loads
      } else {
        console.error("Content container not found.");
      }
    } catch (error) {
      console.error('Navigation failed:', error);
      this.showError();
    } finally {
      setTimeout(() => {
        document.body.classList.remove('page-transition');
      }, 300);
    }
  }

  // runPageScript(page) {
  //   if (page === 'upload') this.initUploadPage();
  //   // Add other page-specific setups here (e.g. if needed for 'review', 'report', etc.)
  // }
  async runPageScript(page) {
    const scriptPath = `./partials/${page}.js`;
    console.log(`Loading script for page: ${page} from ${scriptPath}`);

    import(scriptPath)
      .then((module) => {
        if (typeof module.default === 'function') {
          module.default();
        }
      })
      .catch((err) => {
        console.warn(`No script found for ${page}:`, err);
      });
  }

    // initUploadPage() {
    //   const dropZone = document.getElementById('dropArea');
    //   const fileInput = document.getElementById('fileInput');
    //   const browseBtn = document.getElementById('browseFilesBtn');
    //   const fileList = document.getElementById('fileList');
    //   const processBtn = document.getElementById('processFilesBtn');

    //   if (!dropZone || !fileInput || !browseBtn || !fileList || !processBtn) return;

    //   dropZone.addEventListener('dragover', (e) => {
    //     e.preventDefault();
    //     dropZone.classList.add('dragover');
    //   });

    //   dropZone.addEventListener('dragleave', () => {
    //     dropZone.classList.remove('dragover');
    //   });

    //   dropZone.addEventListener('drop', (e) => {
    //     e.preventDefault();
    //     dropZone.classList.remove('dragover');
    //     this.handleFiles(e.dataTransfer.files, fileList, processBtn);
    //   });

    //   browseBtn.addEventListener('click', () => fileInput.click());
    //   fileInput.addEventListener('change', () => this.handleFiles(fileInput.files, fileList, processBtn));
    // }

  handleFiles(files, fileList, processBtn) {
    if (!files.length) return;

    fileList.innerHTML = '';
    processBtn.disabled = false;

    Array.from(files).forEach(file => {
      const fileItem = document.createElement('div');
      fileItem.className = 'file-item';
      fileItem.innerHTML = `
        <div class="file-info">
          <i class="fas fa-file-code"></i>
          <span>${file.name}</span>
          <span class="file-size">${this.formatFileSize(file.size)}</span>
        </div>
      `;
      fileList.appendChild(fileItem);
    });
  }

  formatFileSize(bytes) {
    if (bytes === 0) return '0 Bytes';
    const k = 1024;
    const sizes = ['Bytes', 'KB', 'MB', 'GB'];
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
  }

  handlePopState(event) {
    if (event.state?.page) {
      this.navigateTo(event.state.page);
    }
  }

  loadInitialPage() {
    const hash = window.location.hash.replace('#', '') || 'dashboard';
    this.navigateTo(hash);
  }

  scrollToTop() {
    if (this.contentContainer) this.contentContainer.scrollTo(0, 0);
  }

  setActiveNav(page) {
    document.querySelectorAll('.nav-btn').forEach(btn => {
      if (btn.dataset.page === page) {
        btn.classList.add('active');
      } else {
        btn.classList.remove('active');
      }
    });
  }

  showError() {
    this.contentContainer.innerHTML = `
      <div class="error-message">
        <h2>404 - Page Not Found</h2>
        <p>The page you requested doesn't exist.</p>
      </div>
    `;
  }

  setupTransitions() {
    // Optional: add loading spinner or fade effects
  }
}

document.addEventListener('DOMContentLoaded', () => {
  new UVMNavigator();
});
