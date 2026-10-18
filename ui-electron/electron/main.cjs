const { app, BrowserWindow, ipcMain, dialog, Tray, Menu, screen } = require('electron');
const path = require('path');

let win = null;
let tray = null;

function createWindow() {
  const display = screen.getPrimaryDisplay();
  const { x, y, width, height } = display.bounds;
  win = new BrowserWindow({
    x,
    y,
    width,
    height,
    transparent: true,
    frame: false,
    alwaysOnTop: true,
    skipTaskbar: false,
    resizable: false,
    hasShadow: false,
    backgroundColor: '#00000000',
    fullscreenable: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });
  win.setAlwaysOnTop(true, 'screen-saver');
  win.setIgnoreMouseEvents(true, { forward: true });
  const devUrl = process.env.VITE_DEV_SERVER_URL;
  if (devUrl) {
    win.loadURL(devUrl);
  } else {
    win.loadFile(path.join(__dirname, '../dist/index.html'));
  }
}

app.whenReady().then(() => {
  createWindow();
  try {
    tray = new Tray(path.join(__dirname, 'icon.png'));
    const ctx = Menu.buildFromTemplate([
      { label: 'Open Dock', click: () => win && win.webContents.send('cmd', { action: 'set_mode', mode: 'DOCK' }) },
      { label: 'Shutter Studio', click: () => win && win.webContents.send('cmd', { action: 'start_shutter' }) },
      { label: 'Unlock Vol/Bright', click: () => win && win.webContents.send('cmd', { action: 'toggle_control' }) },
      { type: 'separator' },
      { label: 'Quit', click: () => app.quit() },
    ]);
    tray.setContextMenu(ctx);
  } catch (e) {}
});

ipcMain.on('set-ignore-mouse-events', (event, ignore, options) => {
  const w = BrowserWindow.fromWebContents(event.sender);
  if (w) w.setIgnoreMouseEvents(ignore, options || {});
});

ipcMain.handle('dialog:pickApp', async () => {
  const { canceled, filePaths } = await dialog.showOpenDialog({
    filters: [{ name: 'Apps', extensions: ['exe', 'lnk', 'bat'] }],
  });
  if (canceled || !filePaths || !filePaths.length) return null;
  const p = filePaths[0];
  let icon = null;
  try {
    const img = await app.getFileIcon(p, { size: 'large' });
    icon = img.toDataURL();
  } catch (e) {}
  return { path: p, icon };
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
