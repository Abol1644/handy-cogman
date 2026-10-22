const { app, BrowserWindow, ipcMain, dialog, Tray, Menu, screen, globalShortcut } = require('electron');
const path = require('path');
const fs = require('fs');

const LOG_PATH = path.join(__dirname, '..', 'electron-debug.log');
function dlog(...args) {
  try {
    fs.appendFileSync(LOG_PATH, `[${new Date().toISOString()}] ${args.join(' ')}\n`);
  } catch (e) {}
}

// Transparent frameless windows on Windows are far more stable without GPU
// compositing (prevents intermittent renderer crashes / disappearing UI).
app.disableHardwareAcceleration();
app.commandLine.appendSwitch('disable-gpu-compositing');

// Disable Chromium background networking / update probes that cause noisy
// SSL handshake failures on machines without direct internet access.
app.commandLine.appendSwitch('disable-background-networking');
app.commandLine.appendSwitch('disable-component-update');
app.commandLine.appendSwitch('disable-domain-reliability');
app.commandLine.appendSwitch('disable-client-side-phishing-detection');
app.commandLine.appendSwitch('disable-sync');
app.commandLine.appendSwitch('no-first-run');
app.commandLine.appendSwitch('disable-features', 'Translate,OptimizationHints,MediaRouter,AutofillServerCommunication');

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
      spellcheck: false,
      backgroundThrottling: false,
    },
  });
  win.setAlwaysOnTop(true, 'screen-saver');
  win.setIgnoreMouseEvents(true, { forward: true });

  dlog('window created', JSON.stringify({ x, y, width, height }));
  win.webContents.on('console-message', (_e, level, message, line, source) => {
    dlog('CONSOLE', String(level), message, `${source}:${line}`);
  });
  win.webContents.on('render-process-gone', (_e, details) => {
    dlog('RENDER_GONE', JSON.stringify(details));
    // Auto-recover the overlay if the renderer crashes.
    try {
      setTimeout(() => {
        if (!win.isDestroyed()) win.reload();
      }, 500);
    } catch (e) {}
  });
  win.webContents.on('did-fail-load', (_e, code, desc, url) => {
    dlog('DID_FAIL_LOAD', String(code), desc, String(url));
  });
  win.webContents.on('did-finish-load', () => {
    dlog('DID_FINISH_LOAD');
  });
  // Only use a local Vite dev server; never load remote URLs.
  const devUrl = process.env.VITE_DEV_SERVER_URL;
  const localDev = devUrl && /^http:\/\/(127\.0\.0\.1|localhost):\d+/.test(devUrl);
  if (localDev) {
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
      {
        label: 'Sleep / Wake Tracking',
        click: () => win && win.webContents.send('cmd', { action: 'toggle_vision' }),
      },
      {
        label: 'Window Manager',
        click: () => win && win.webContents.send('cmd', { action: 'toggle_window_mode' }),
      },
      {
        label: 'Air Clipboard',
        click: () => win && win.webContents.send('cmd', { action: 'toggle_air_clipboard' }),
      },
      {
        label: 'Calibration Wizard',
        click: () => win && win.webContents.send('cmd', { action: 'start_calibration' }),
      },
      {
        label: 'Debug Dashboard',
        click: () => win && win.webContents.send('cmd', { action: 'toggle_debug' }),
      },
      {
        label: 'Push-to-Talk Voice',
        click: () => win && win.webContents.send('cmd', { action: 'toggle_voice' }),
      },
      {
        label: 'Interactive Tutorial / راهنمای تعاملی',
        click: () => win && win.webContents.send('cmd', { action: 'start_tutorial' }),
      },
      {
        label: 'Language',
        submenu: [
          { label: 'English (EN)', click: () => win && win.webContents.send('cmd', { action: 'set_language', lang: 'en' }) },
          { label: 'فارسی (FA)', click: () => win && win.webContents.send('cmd', { action: 'set_language', lang: 'fa' }) },
        ],
      },
      { type: 'separator' },
      { label: 'Quit', click: () => app.quit() },
    ]);
    tray.setContextMenu(ctx);
  } catch (e) {}

  // Global shortcuts: these keep working even when the overlay window does
  // NOT have keyboard focus (e.g. after an external app was launched or
  // setIgnoreMouseEvents(true) is active).
  const shortcuts = {
    'Alt+M': { action: 'set_mode', mode: 'DOCK' },
    'Alt+V': { action: 'toggle_control' },
    'Alt+S': { action: 'start_shutter' },
    // v2.0: master tracking toggle (same as a double clap).
    'Alt+C': { action: 'toggle_vision' },
    // v2.0 Sprint 2+3: spatial / clipboard / calibration / debug / voice.
    'Alt+W': { action: 'toggle_window_mode' },
    'Alt+B': { action: 'toggle_air_clipboard' },
    'Alt+K': { action: 'start_calibration' },
    'Alt+D': { action: 'toggle_debug' },
    'Alt+Space': { action: 'toggle_voice' },
    'Alt+T': { action: 'start_tutorial' },
  };
  for (const [accel, cmd] of Object.entries(shortcuts)) {
    try {
      globalShortcut.register(accel, () => {
        if (win && !win.isDestroyed()) {
          win.webContents.send('cmd', cmd);
        }
      });
    } catch (e) {}
  }
});

app.on('will-quit', () => {
  try { globalShortcut.unregisterAll(); } catch (e) {}
});

ipcMain.on('set-ignore-mouse-events', (event, ignore, options) => {
  const w = BrowserWindow.fromWebContents(event.sender);
  if (w) w.setIgnoreMouseEvents(ignore, options || {});
});

ipcMain.handle('dialog:pickApp', async (event) => {
  const parent = BrowserWindow.fromWebContents(event.sender);
  // The overlay is transparent + always-on-top, which would hide the native
  // dialog behind it and make the app look frozen. Temporarily drop the
  // top-most flag while the dialog is open, then restore it.
  let wasTop = false;
  try {
    if (parent && !parent.isDestroyed()) {
      wasTop = parent.isAlwaysOnTop();
      parent.setAlwaysOnTop(false);
      parent.setIgnoreMouseEvents(false);
    }
  } catch (e) {}

  let result = { canceled: true, filePaths: [] };
  try {
    const opts = {
      filters: [{ name: 'Apps', extensions: ['exe', 'lnk', 'bat'] }],
      properties: ['openFile'],
    };
    result = parent && !parent.isDestroyed()
      ? await dialog.showOpenDialog(parent, opts)
      : await dialog.showOpenDialog(opts);
  } catch (e) {
    result = { canceled: true, filePaths: [] };
  } finally {
    try {
      if (parent && !parent.isDestroyed()) {
        parent.setAlwaysOnTop(true, 'screen-saver');
        parent.setIgnoreMouseEvents(true, { forward: true });
      }
    } catch (e) {}
  }

  if (result.canceled || !result.filePaths || !result.filePaths.length) return null;
  const p = result.filePaths[0];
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
