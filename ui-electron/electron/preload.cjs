const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  setIgnoreMouseEvents: (ignore, options) => ipcRenderer.send('set-ignore-mouse-events', ignore, options),
  pickApp: () => ipcRenderer.invoke('dialog:pickApp'),
  onCommand: (cb) => ipcRenderer.on('cmd', (_e, data) => cb(data)),
});
