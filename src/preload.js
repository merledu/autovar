// const { contextBridge } = require('electron');

// // Expose protected methods to the renderer process
// contextBridge.exposeInMainWorld('api', {
//   // You can expose functions or variables here
//   platform: process.platform
// });

const validChannels = ['navigate', 'signup', 'login', 'run-python', 'python-result', 'python-error', 'select-file','excelAPI '];

const { contextBridge, ipcRenderer } = require('electron');
const fs = require("fs");
const path = require("path");
contextBridge.exposeInMainWorld('electronAPI', {
   readFile: (filePath) => ipcRenderer.invoke('read-file', filePath),
  selectFile: () => ipcRenderer.invoke('select-file'),
  navigate: (page) => ipcRenderer.send('navigate', page),
  signup: (credentials) => ipcRenderer.invoke('signup', credentials),
  login: (credentials) => ipcRenderer.invoke('login', credentials),
  send: (channel, data) => {
    if (['select-file' , 'run-python'].includes(channel)) {
      ipcRenderer.send(channel, data);
    }
  },
  on: (channel, callback) => {
    if (['selected-file-path'].includes(channel)) {
      ipcRenderer.on(channel, (event, ...args) => callback(...args));
    }
  }
});
const XLSX = require('xlsx'); // make sure you installed `xlsx`

contextBridge.exposeInMainWorld('excelAPI', {
  readFile: (filePath ) => {
   return fs.readFileSync(filePath, "binary"); // returns workbook
  },
  utils: XLSX.utils // expose utils like sheet_to_html
});
contextBridge.exposeInMainWorld('pythonAPI', {
  onResult: (callback) => {
    if (typeof callback === 'function') {
      ipcRenderer.on('python-result', (event, result) => callback(result));
    }
  },
  onError: (callback) => {
    if (typeof callback === 'function') {
      ipcRenderer.on('python-error', (event, error) => callback(error));
    }
  }
});