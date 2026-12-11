const { app, BrowserWindow, dialog, ipcMain, screen, session } = require('electron');
const crypto = require('crypto');
const fs = require('fs');
const http = require('http');
const path = require('path');
const { execFileSync, spawn } = require('child_process');

function resolveKrishnaRoot() {
  if (process.env.KRISHNA_ROOT && fs.existsSync(process.env.KRISHNA_ROOT)) {
    return process.env.KRISHNA_ROOT;
  }
  // Portable packaged mode: Krishna.exe sits directly at <Krishna-Portable>\Krishna.exe
  const exeDir = path.dirname(process.execPath);
  if (fs.existsSync(path.join(exeDir, 'backend', 'run_server.py'))) {
    return exeDir;
  }
  // Dev mode: <root>\desktop\electron\main.cjs -> <root>
  return path.resolve(__dirname, '..', '..');
}

const KRISHNA_ROOT = resolveKrishnaRoot();
const BACKEND_PORT = Number(process.env.KRISHNA_PORT || 8765);
const AUTH_TOKEN = process.env.KRISHNA_AUTH_TOKEN || crypto.randomBytes(32).toString('base64url');
const IS_DEV = process.env.KRISHNA_DEV === '1';

let mainWindow = null;
let backendProc = null;
let llmProc = null;
let alwaysOnTop = false;
let mascotMode = false;
let savedNormalBounds = null;

function checkLocalPort(port, pathUrl = '/') {
  return new Promise((resolve) => {
    const req = http.get({ host: '127.0.0.1', port, path: pathUrl, timeout: 1200 }, (res) => {
      res.resume();
      resolve(res.statusCode >= 200 && res.statusCode < 500);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
  });
}

function detectBestVulkanDevice(llamaExe) {
  try {
    const out = execFileSync(llamaExe, ['--list-devices'], {
      cwd: path.dirname(llamaExe),
      timeout: 5000,
      encoding: 'utf8',
      windowsHide: true,
    });
    const devices = [];
    for (const line of out.split(/\r?\n/)) {
      // Example: "  Vulkan1: NVIDIA GeForce RTX 3050 Laptop GPU (3962 MiB, 3367 MiB free)"
      const m = line.match(/(Vulkan\d+):\s*(.+?)\s*\((\d+)\s*MiB(?:,\s*(\d+)\s*MiB\s*free)?\)/i);
      if (m) {
        const id = m[1];
        const name = m[2];
        const totalMib = Number(m[3] || 0);
        const freeMib = Number(m[4] || totalMib);
        let priority = 1;
        if (/nvidia|rtx|gtx/i.test(name)) priority = 3;
        else if (/radeon\s*rx|amd.*xt/i.test(name)) priority = 3;
        else if (/amd|radeon|arc/i.test(name)) priority = 2;
        devices.push({ id, name, totalMib, freeMib, priority });
      }
    }
    if (!devices.length) return null;
    devices.sort((a, b) => b.priority - a.priority || b.freeMib - a.freeMib);
    return devices[0];
  } catch {
    return null;
  }
}

async function ensureLocalLlmRunning() {
  const llamaUp = await checkLocalPort(11435, '/health');
  if (llamaUp) return true;

  const llamaExe = path.join(KRISHNA_ROOT, 'tools', 'llama', 'llama-server.exe');
  const ggufDir = path.join(KRISHNA_ROOT, 'models', 'gguf');
  if (fs.existsSync(llamaExe) && fs.existsSync(ggufDir)) {
    const ggufs = fs.readdirSync(ggufDir).filter((f) => f.toLowerCase().endsWith('.gguf')).sort();
    if (ggufs.length > 0) {
      let preferred = null;
      const activeHintPath = path.join(ggufDir, '.active_model');
      if (fs.existsSync(activeHintPath)) {
        const hinted = fs.readFileSync(activeHintPath, 'utf8').trim();
        if (hinted && ggufs.includes(hinted)) preferred = hinted;
      }
      if (!preferred) {
        preferred =
          ggufs.find((f) => /32b/i.test(f)) ||
          ggufs.find((f) => /14b/i.test(f)) ||
          ggufs.find((f) => /9b/i.test(f)) ||
          ggufs.find((f) => /7b/i.test(f)) ||
          ggufs[0];
      }
      const modelPath = path.join(ggufDir, preferred);
      const sizeGb = fs.statSync(modelPath).size / (1024 * 1024 * 1024);

      const bestGpu = detectBestVulkanDevice(llamaExe);
      const args = [
        '-m', modelPath,
        '--host', '127.0.0.1',
        '--port', '11435',
        '-c', '4096',
        '--alias', preferred,
      ];

      if (bestGpu) {
        const freeGb = bestGpu.freeMib / 1024;
        let ngl = '0';
        if (freeGb >= sizeGb + 1.0) {
          ngl = '99';
        } else if (freeGb >= 2.6) {
          // Safe proportional GPU offload for larger models (7B/9B/14B/32B)
          const ratio = Math.min(0.85, Math.max(0.25, (freeGb - 0.9) / Math.max(sizeGb, 1)));
          const estLayers = sizeGb > 15 ? 64 : sizeGb > 7 ? 48 : 32;
          ngl = String(Math.max(8, Math.round(estLayers * ratio)));
        }
        if (ngl !== '0') {
          args.push('--device', bestGpu.id, '-ngl', ngl);
        } else {
          args.push('-ngl', '0');
        }
      } else {
        args.push('-ngl', '0');
      }

      llmProc = spawn(llamaExe, args, {
        cwd: path.dirname(llamaExe),
        windowsHide: true,
        stdio: 'ignore',
      });
      for (let i = 0; i < 40; i++) {
        if (await checkLocalPort(11435, '/health')) return true;
        await new Promise((r) => setTimeout(r, 400));
      }
      return false;
    }
  }

  const running = await checkLocalPort(11434, '/api/tags');
  if (running) return true;

  const ollamaExe = path.join(KRISHNA_ROOT, 'tools', 'ollama', 'ollama.exe');
  if (!fs.existsSync(ollamaExe)) {
    return false;
  }

  llmProc = spawn(ollamaExe, ['serve'], {
    cwd: path.dirname(ollamaExe),
    env: {
      ...process.env,
      OLLAMA_HOST: '127.0.0.1:11434',
      OLLAMA_MODELS: path.join(KRISHNA_ROOT, 'models', 'ollama'),
    },
    windowsHide: true,
    stdio: 'ignore',
  });
  return true;
}

function findPythonExe() {
  const embedded = path.join(KRISHNA_ROOT, 'runtime', 'python', 'python.exe');
  if (fs.existsSync(embedded)) return embedded;
  const venv = path.join(KRISHNA_ROOT, 'backend', '.venv', 'Scripts', 'python.exe');
  if (fs.existsSync(venv)) return venv;
  return null;
}

async function ensureBackendRunning() {
  if (process.env.KRISHNA_SKIP_BACKEND === '1') return;

  const pyExe = findPythonExe();
  const script = path.join(KRISHNA_ROOT, 'backend', 'run_server.py');
  if (!pyExe || !fs.existsSync(script)) {
    console.error('[Krishna] Backend python environment not found in', KRISHNA_ROOT);
    return;
  }

  backendProc = spawn(pyExe, [script], {
    cwd: path.join(KRISHNA_ROOT, 'backend'),
    env: {
      ...process.env,
      KRISHNA_ROOT,
      KRISHNA_PORT: String(BACKEND_PORT),
      KRISHNA_AUTH_TOKEN: AUTH_TOKEN,
      OLLAMA_MODELS: path.join(KRISHNA_ROOT, 'models', 'ollama'),
      HF_HOME: path.join(KRISHNA_ROOT, 'models', 'hf'),
      HUGGINGFACE_HUB_CACHE: path.join(KRISHNA_ROOT, 'models', 'hf', 'hub'),
      HF_HUB_DISABLE_XET: '1',
      HF_HUB_DISABLE_SYMLINKS_WARNING: '1',
      PYTHONUTF8: '1',
    },
    windowsHide: true,
    stdio: ['ignore', 'pipe', 'pipe'],
  });

  backendProc.stdout.on('data', (d) => process.stdout.write(`[Backend] ${d}`));
  backendProc.stderr.on('data', (d) => process.stderr.write(`[Backend] ${d}`));

  for (let i = 0; i < 40; i++) {
    const up = await checkLocalPort(BACKEND_PORT, '/api/health');
    if (up) break;
    await new Promise((r) => setTimeout(r, 500));
  }
}

function setupSecurityHeaders() {
  const csp = IS_DEV
    ? `default-src 'self' http://127.0.0.1:5173; script-src 'self' 'unsafe-inline' http://127.0.0.1:5173; style-src 'self' 'unsafe-inline'; connect-src 'self' blob: data: http://127.0.0.1:${BACKEND_PORT} ws://127.0.0.1:${BACKEND_PORT} http://127.0.0.1:5173 ws://127.0.0.1:5173; media-src 'self' blob: data:; img-src 'self' data: blob:; worker-src 'self' blob:;`
    : `default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' blob: data: http://127.0.0.1:${BACKEND_PORT} ws://127.0.0.1:${BACKEND_PORT}; media-src 'self' blob: data:; img-src 'self' data: blob:; worker-src 'self' blob:;`;

  session.defaultSession.webRequest.onHeadersReceived((details, callback) => {
    callback({
      responseHeaders: {
        ...details.responseHeaders,
        'Content-Security-Policy': [csp],
        'X-Content-Type-Options': ['nosniff'],
      },
    });
  });

  session.defaultSession.setPermissionRequestHandler((webContents, permission, callback) => {
    const url = webContents.getURL() || '';
    const isLocalOrigin = url.startsWith('file://') || url.startsWith('http://127.0.0.1:5173');
    if (isLocalOrigin && permission === 'media') {
      callback(true);
    } else {
      callback(false);
    }
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1220,
    height: 780,
    minWidth: 300,
    minHeight: 380,
    frame: false,
    transparent: true,
    backgroundColor: '#00000000',
    hasShadow: false,
    title: 'Krishna — Bạn Đồng Hành AI Offline',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.cjs'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
      allowRunningInsecureContent: false,
      spellcheck: false,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  mainWindow.webContents.on('will-navigate', (e, targetUrl) => {
    if (!targetUrl.startsWith('http://127.0.0.1:5173') && !targetUrl.startsWith('file://')) {
      e.preventDefault();
    }
  });

  if (IS_DEV) {
    mainWindow.loadURL('http://127.0.0.1:5173');
  } else {
    mainWindow.loadFile(path.join(__dirname, '..', 'dist', 'index.html'));
  }
}

ipcMain.handle('krishna:get-config', () => ({
  apiBase: `http://127.0.0.1:${BACKEND_PORT}`,
  wsBase: `ws://127.0.0.1:${BACKEND_PORT}`,
  token: AUTH_TOKEN,
}));

ipcMain.handle('krishna:start-llm', async () => {
  return ensureLocalLlmRunning();
});

ipcMain.handle('krishna:toggle-pin', () => {
  alwaysOnTop = !alwaysOnTop;
  if (mainWindow) {
    mainWindow.setAlwaysOnTop(alwaysOnTop, 'floating');
  }
  return alwaysOnTop;
});

ipcMain.handle('krishna:set-mascot-mode', (_ev, enable) => {
  if (!mainWindow) return false;
  const target = Boolean(enable);
  if (target === mascotMode) return mascotMode;

  mascotMode = target;
  if (mascotMode) {
    if (mainWindow.isMaximized()) mainWindow.unmaximize();
    savedNormalBounds = mainWindow.getBounds();
    const { workArea } = screen.getPrimaryDisplay();
    const w = 360;
    const h = 520;
    const x = workArea.x + workArea.width - w - 18;
    const y = workArea.y + workArea.height - h - 18;
    mainWindow.setMinimumSize(280, 380);
    mainWindow.setBounds({ x, y, width: w, height: h }, true);
    mainWindow.setAlwaysOnTop(true, 'floating');
    alwaysOnTop = true;
  } else {
    mainWindow.setAlwaysOnTop(false);
    alwaysOnTop = false;
    const restore = savedNormalBounds || { x: 120, y: 80, width: 1220, height: 780 };
    mainWindow.setBounds(restore, true);
  }
  return mascotMode;
});

ipcMain.handle('krishna:window-control', (_ev, action) => {
  if (!mainWindow) return;
  if (action === 'minimize') mainWindow.minimize();
  else if (action === 'maximize') {
    if (mainWindow.isMaximized()) mainWindow.unmaximize();
    else mainWindow.maximize();
  } else if (action === 'close') {
    mainWindow.close();
  }
});

ipcMain.handle('krishna:pick-vrm', async () => {
  if (!mainWindow) return null;
  const res = await dialog.showOpenDialog(mainWindow, {
    title: 'Chọn file nhân vật 3D (.vrm hoặc .glb)',
    properties: ['openFile'],
    filters: [{ name: '3D Avatar (VRM / GLB)', extensions: ['vrm', 'glb'] }],
  });
  if (res.canceled || !res.filePaths.length) return null;

  const filePath = res.filePaths[0];
  const stat = fs.statSync(filePath);
  if (stat.size > 100 * 1024 * 1024) {
    throw new Error('File VRM vượt quá 100 MB.');
  }
  const buf = fs.readFileSync(filePath);
  if (buf.length < 12 || buf.subarray(0, 4).toString('ascii') !== 'glTF') {
    throw new Error('File không đúng định dạng nhị phân VRM/glTF hợp lệ.');
  }
  return {
    name: path.basename(filePath),
    bytes: new Uint8Array(buf),
  };
});

ipcMain.handle('krishna:pick-knowledge', async () => {
  if (!mainWindow) return null;
  const res = await dialog.showOpenDialog(mainWindow, {
    title: 'Nhập tài liệu tri thức cho Krishna (.txt, .md, .json, .csv)',
    properties: ['openFile'],
    filters: [{ name: 'Tài liệu văn bản', extensions: ['txt', 'md', 'json', 'csv'] }],
  });
  if (res.canceled || !res.filePaths.length) return null;

  const filePath = res.filePaths[0];
  const stat = fs.statSync(filePath);
  if (stat.size > 10 * 1024 * 1024) {
    throw new Error('File tài liệu vượt quá giới hạn 10 MB.');
  }
  const buf = fs.readFileSync(filePath);
  return {
    name: path.basename(filePath),
    bytes: new Uint8Array(buf),
  };
});

function stopChildProcesses() {
  if (backendProc && !backendProc.killed) {
    try {
      backendProc.kill();
    } catch {}
  }
  if (llmProc && !llmProc.killed) {
    try {
      llmProc.kill();
    } catch {}
  }
}

app.whenReady().then(async () => {
  setupSecurityHeaders();
  await ensureLocalLlmRunning();
  await ensureBackendRunning();
  createWindow();
});

app.on('window-all-closed', () => {
  stopChildProcesses();
  app.quit();
});

app.on('before-quit', () => {
  stopChildProcesses();
});
