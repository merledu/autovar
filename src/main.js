const { app, BrowserWindow, ipcMain,dialog } = require('electron');
const path = require('path');
const fs = require('fs');
const sqlite3 = require('sqlite3').verbose();
const { spawn } = require('child_process');
const bcrypt = require('bcryptjs'); // Changed to bcryptjs
const saltRounds = 10;

let mainWindow;
let db;

// Database initialization
function createDatabase() {
  const dbPath = path.join(__dirname, 'user.db');
  console.log('DB Path:', dbPath);

  db = new sqlite3.Database(dbPath, (err) => {
    if (err) {
      console.error('Database opening error:', err);
      return;
    }
    console.log('Database opened successfully');

    db.run(`
      CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL
      )
    `, (err) => {
      if (err) {
        console.error('Table creation error:', err);
      } else {
        console.log('Users table created or already exists'); // ✅ Add this line
      }
    });
  });
}


function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      enableRemoteModule: false,
      nodeIntegration: true,
      worldSafeExecuteJavascript: true
    },
    show: false
  });

  mainWindow.loadFile(path.join(__dirname, 'renderer/splash.html'));

  ipcMain.on('select-file', async (event) => {
    try {
      const result = await dialog.showOpenDialog({
        properties: ['openFile'],
        filters: [{ name: 'PDFs', extensions: ['pdf'] }]
      });
      if (!result.canceled && result.filePaths.length > 0) {
        const filePath = result.filePaths[0];
        console.log('File selected:', filePath); // Log file path
        event.sender.send('selected-file-path', filePath); // Send path to renderer
      }
    } catch (err) {
      console.error('Dialog error:', err);
      event.sender.send('python-error', err.message); 
    }
  });

  ipcMain.on('run-python', (event, filePath) => {
    const pythonScript = path.join(__dirname, 'Rag.py');
    console.log('Python script path:', pythonScript);
    const py = spawn('python3', [pythonScript, filePath]); // Pass file path as arg

    let result = '';
    let errorOutput = '';

    py.stdout.on('data', (data) => {
      result += data.toString();
    });

    py.stderr.on('data', (data) => {
      errorOutput += data.toString();
      event.sender.send('python-error', data.toString());
    });

    py.on('close', (code) => {
      if (code !== 0) {
        console.error(`Python script exited with code ${code}: ${errorOutput}`);
        event.sender.send('python-result', { error: errorOutput });
      } else {
        event.sender.send('python-result', { result });
      }
    });
  });

  mainWindow.webContents.openDevTools();

  mainWindow.once('ready-to-show', () => {
    mainWindow.show();
  });

  if (process.env.NODE_ENV === 'development') {
    mainWindow.webContents.openDevTools();
  }

  mainWindow.on('closed', () => {
    mainWindow = null;
  });

  ipcMain.on('navigate', (event, page) => {
    mainWindow.loadFile(path.join(__dirname, `renderer/${page}.html`));
  });
}

app.whenReady().then(() => {
  createDatabase();
  createWindow();
  
  // Signup handler
  ipcMain.handle('signup', async (_, { username, password }) => {
    try {
      const hashedPassword = bcrypt.hashSync(password, saltRounds);
      return new Promise((resolve) => {
        db.run(
          'INSERT INTO users (username, password) VALUES (?, ?)',
          [username, hashedPassword],
          function (err) {
            if (err) {
              if (err.message.includes('UNIQUE')) {
                resolve({ success: false, message: 'Username taken' });
              } else {
                resolve({ success: false, message: 'Database error' });
              }
            } else {
              resolve({ success: true });
            }
          }
        );
      });
    } catch (error) {
      return { success: false, message: 'Hashing failed' };
    }
  });

  // Login handler
  ipcMain.handle('login', async (_, { username, password }) => {
    return new Promise((resolve) => {
      db.get(
        'SELECT * FROM users WHERE username = ?',
        [username],
        (err, row) => {
          if (err || !row) {
            resolve({ success: false, message: 'Invalid credentials' });
            return;
          }

          try {
            const match = bcrypt.compareSync(password, row.password);
            resolve(match 
              ? { success: true, username: row.username } 
              : { success: false, message: 'Invalid credentials' }
            );
          } catch (error) {
            resolve({ success: false, message: 'Authentication error' });
          }
        }
      );
    });
  });
});
ipcMain.handle('read-file', (_, filePath) => {
  const resolved = path.resolve(__dirname, '..', filePath);
  return fs.readFileSync(resolved);   // returns Buffer
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    if (db) db.close();
    app.quit();
  }
});

app.on('activate', () => {
  if (mainWindow === null) {
    createWindow();
  }
});