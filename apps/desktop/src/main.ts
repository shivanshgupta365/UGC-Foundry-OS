import {app, BrowserWindow, dialog, shell} from 'electron';
import {spawn, type ChildProcess} from 'node:child_process';
import {createWriteStream, existsSync, mkdirSync} from 'node:fs';
import {delimiter, dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const sourceDirectory = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(sourceDirectory, '../../..');
const apiPort = 32100;
const webPort = 32101;
const smokeTest = process.argv.includes('--smoke-test');
const children: ChildProcess[] = [];
let mainWindow: BrowserWindow | null = null;
let automationWindow: BrowserWindow | null = null;
let shuttingDown = false;
let forcedShutdownTimer: NodeJS.Timeout | null = null;

app.setName('UGC Foundry OS');

function logPath(name: string): string {
  const directory = join(app.getPath('userData'), 'logs');
  mkdirSync(directory, {recursive: true});
  return join(directory, `${name}.log`);
}

function supervise(name: string, command: string, args: string[], options: {cwd: string; env: NodeJS.ProcessEnv}): ChildProcess {
  const log = createWriteStream(logPath(name), {flags: 'a'});
  const child = spawn(command, args, {
    cwd: options.cwd,
    env: options.env,
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
  });
  child.stdout?.pipe(log);
  child.stderr?.pipe(log);
  child.on('exit', (code, signal) => {
    log.write(`\n[desktop] ${name} exited code=${String(code)} signal=${String(signal)}\n`);
    if (!shuttingDown && mainWindow) {
      void dialog.showMessageBox(mainWindow, {
        type: 'error',
        title: `${name} stopped`,
        message: `UGC Foundry's ${name} service stopped unexpectedly.`,
        detail: `Open ${logPath(name)} for recovery details.`,
      });
    }
  });
  children.push(child);
  return child;
}

async function waitFor(url: string, timeoutMs = 90_000): Promise<void> {
  const started = Date.now();
  while (Date.now() - started < timeoutMs) {
    try {
      const response = await fetch(url, {cache: 'no-store'});
      if (response.ok) return;
    } catch {
      // Service is still starting.
    }
    await new Promise((resolveDelay) => setTimeout(resolveDelay, 500));
  }
  throw new Error(`Timed out waiting for ${url}`);
}

function findModelRoot(): string {
  const candidates = [
    process.env.UGC_FOUNDRY_MODEL_ROOT,
    join(app.getPath('userData'), 'models'),
    join(app.getPath('desktop'), 'UGC Foundry OS', 'models'),
    join(dirname(app.getPath('exe')), 'models'),
  ].filter((candidate): candidate is string => Boolean(candidate));
  return candidates.find((candidate) => existsSync(join(candidate, 'qwen3.5-4b', 'Qwen3.5-4B-Q4_K_M.gguf')))
    ?? candidates[0];
}

function runtimeEnvironment(): NodeJS.ProcessEnv {
  const userData = app.getPath('userData');
  const modelRoot = app.isPackaged ? findModelRoot() : (process.env.UGC_FOUNDRY_MODEL_ROOT ?? join(repoRoot, 'models'));
  const resourceRoot = app.isPackaged ? process.resourcesPath : repoRoot;
  const binaryRoot = app.isPackaged ? join(process.resourcesPath, 'bin') : null;
  const databasePath = join(userData, 'ugc-foundry.db').replaceAll('\\', '/');
  return {
    ...process.env,
    APP_ENV: 'desktop',
    APP_HOST: '127.0.0.1',
    API_PORT: String(apiPort),
    DATABASE_URL: `sqlite:///${databasePath}`,
    DATA_ROOT: join(userData, 'data'),
    INLINE_JOBS: 'true',
    PROVIDER_MODE: process.env.PROVIDER_MODE ?? 'LOCAL_FIRST',
    RESOURCE_ROOT: resourceRoot,
    LOCAL_TEXT_MODEL_PATH: join(modelRoot, 'qwen3.5-4b', 'Qwen3.5-4B-Q4_K_M.gguf'),
    LOCAL_VISION_PROJECTOR_PATH: join(modelRoot, 'qwen3.5-4b', 'mmproj-F16.gguf'),
    LOCAL_EMBEDDING_MODEL_PATH: join(modelRoot, 'qwen3-embedding-0.6b', 'Qwen3-Embedding-0.6B-Q8_0.gguf'),
    LOCAL_IMAGE_MODEL_PATH: join(modelRoot, 'sdxl-turbo', 'sd_xl_turbo_1.0_fp16.safetensors'),
    LOCAL_VIDEO_MODEL_PATH: join(modelRoot, 'ltx-video-2b', 'ltxv-2b-0.9.8-distilled-fp8.safetensors'),
    LOCAL_VIDEO_TEXT_ENCODER_PATH: join(modelRoot, 'ltx-video-2b', 'text-encoder-download', 'split_files', 'text_encoders', 't5xxl_fp8_e4m3fn_scaled.safetensors'),
    LOCAL_STT_MODEL_PATH: join(modelRoot, 'faster-whisper-small-en'),
    LOCAL_TTS_MODEL_PATH: join(modelRoot, 'piper', 'en', 'en_US', 'lessac', 'medium', 'en_US-lessac-medium.onnx'),
    PATH: binaryRoot ? `${binaryRoot}${delimiter}${process.env.PATH ?? ''}` : process.env.PATH,
  };
}

async function startComfyIfAvailable(env: NodeJS.ProcessEnv): Promise<void> {
  if (process.env.UGC_FOUNDRY_COMFYUI_AUTOSTART === 'false') return;
  try {
    const response = await fetch('http://127.0.0.1:8188/system_stats', {signal: AbortSignal.timeout(750)});
    if (response.ok) return;
  } catch {
    // Start the app-owned workspace runtime below when no server is already listening.
  }
  const modelDirectory = dirname(String(env.LOCAL_VIDEO_MODEL_PATH));
  const workspaceRoot = dirname(dirname(modelDirectory));
  const comfyRoot = join(workspaceRoot, 'tools', 'ComfyUI');
  const python = process.platform === 'win32'
    ? join(comfyRoot, '.venv', 'Scripts', 'python.exe')
    : join(comfyRoot, '.venv', 'bin', 'python');
  const main = join(comfyRoot, 'main.py');
  if (!existsSync(python) || !existsSync(main)) return;
  supervise('comfyui', python, [main, '--listen', '127.0.0.1', '--port', '8188'], {
    cwd: comfyRoot,
    env: {...env, PYTORCH_ENABLE_MPS_FALLBACK: '1'},
  });
}

function startApi(env: NodeJS.ProcessEnv): void {
  if (app.isPackaged) {
    const executable = process.platform === 'win32'
      ? join(process.resourcesPath, 'api', 'ugc-foundry-api', 'ugc-foundry-api.exe')
      : join(process.resourcesPath, 'api', 'ugc-foundry-api', 'ugc-foundry-api');
    if (!existsSync(executable)) throw new Error(`API sidecar is missing: ${executable}`);
    supervise('api', executable, [], {cwd: dirname(executable), env});
    return;
  }
  const python = process.platform === 'win32'
    ? join(repoRoot, 'apps', 'api', '.venv', 'Scripts', 'python.exe')
    : join(repoRoot, 'apps', 'api', '.venv', 'bin', 'python');
  supervise('api', python, ['-m', 'uvicorn', 'ugc_foundry.main:app', '--host', '127.0.0.1', '--port', String(apiPort)], {
    cwd: join(repoRoot, 'apps', 'api'),
    env,
  });
}

function startWeb(env: NodeJS.ProcessEnv): void {
  const webEnvironment = {...env, API_ORIGIN: `http://127.0.0.1:${apiPort}`, HOSTNAME: '127.0.0.1', PORT: String(webPort)};
  if (app.isPackaged) {
    const server = join(process.resourcesPath, 'web', 'apps', 'web', 'server.js');
    if (!existsSync(server)) throw new Error(`Web runtime is missing: ${server}`);
    supervise('web', process.execPath, [server], {
      cwd: dirname(server),
      env: {...webEnvironment, ELECTRON_RUN_AS_NODE: '1'},
    });
    return;
  }
  const pnpm = process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm';
  supervise('web', pnpm, ['exec', 'next', 'dev', '--hostname', '127.0.0.1', '--port', String(webPort)], {
    cwd: join(repoRoot, 'apps', 'web'),
    env: webEnvironment,
  });
}

function configureNavigation(window: BrowserWindow, allowAutomationWindow: boolean): void {
  const localOrigin = `http://127.0.0.1:${webPort}`;
  window.webContents.setWindowOpenHandler(({url}) => {
    const target = new URL(url);
    if (allowAutomationWindow && target.origin === localOrigin && target.pathname === '/automations') {
      if (automationWindow && !automationWindow.isDestroyed()) {
        automationWindow.focus();
        void automationWindow.loadURL(url);
      } else {
        automationWindow = new BrowserWindow({
          width: 1500,
          height: 980,
          minWidth: 1050,
          minHeight: 700,
          backgroundColor: '#11120F',
          title: 'UGC Foundry Automation Studio',
          webPreferences: {contextIsolation: true, nodeIntegration: false, sandbox: true},
        });
        configureNavigation(automationWindow, false);
        automationWindow.on('closed', () => { automationWindow = null; });
        void automationWindow.loadURL(url);
      }
      return {action: 'deny'};
    }
    void shell.openExternal(url);
    return {action: 'deny'};
  });
  window.webContents.on('will-navigate', (event, url) => {
    if (new URL(url).origin !== localOrigin) {
      event.preventDefault();
      void shell.openExternal(url);
    }
  });
  window.webContents.session.setPermissionRequestHandler((_webContents, _permission, callback) => callback(false));
}

async function launch(): Promise<void> {
  const env = runtimeEnvironment();
  startApi(env);
  startWeb(env);
  await startComfyIfAvailable(env);
  await Promise.all([
    waitFor(`http://127.0.0.1:${apiPort}/api/health`),
    waitFor(`http://127.0.0.1:${webPort}`),
  ]);
  mainWindow = new BrowserWindow({
    show: !smokeTest,
    width: 1500,
    height: 980,
    minWidth: 1120,
    minHeight: 720,
    backgroundColor: '#11120F',
    title: 'UGC Foundry OS',
    webPreferences: {contextIsolation: true, nodeIntegration: false, sandbox: true},
  });
  configureNavigation(mainWindow, true);
  await mainWindow.loadURL(`http://127.0.0.1:${webPort}`);
  if (smokeTest) {
    const checks = await Promise.all([
      fetch(`http://127.0.0.1:${apiPort}/api/health`, {cache: 'no-store'}),
      fetch(`http://127.0.0.1:${apiPort}/api/dashboard`, {cache: 'no-store'}),
      fetch(`http://127.0.0.1:${apiPort}/api/automation-studio`, {cache: 'no-store'}),
      fetch(`http://127.0.0.1:${webPort}`, {cache: 'no-store'}),
      fetch(`http://127.0.0.1:${webPort}/automations`, {cache: 'no-store'}),
    ]);
    if (checks.some((response) => !response.ok)) throw new Error('Packaged desktop smoke check returned a non-success response.');
    app.quit();
  }
}

const lock = app.requestSingleInstanceLock();
if (!lock) app.quit();
else {
  app.on('second-instance', () => {
    if (mainWindow) {
      if (mainWindow.isMinimized()) mainWindow.restore();
      mainWindow.focus();
    }
  });
  app.whenReady().then(launch).catch((error: unknown) => {
    const message = error instanceof Error ? error.message : String(error);
    if (smokeTest) {
      console.error(message);
      stopManagedServices();
      app.exit(1);
    } else {
      void dialog.showErrorBox('UGC Foundry OS could not start', message);
      app.quit();
    }
  });
}

app.on('window-all-closed', () => app.quit());
function stopManagedServices(): void {
  if (shuttingDown) return;
  shuttingDown = true;
  for (const child of children) {
    if (child.exitCode === null && child.signalCode === null) child.kill();
  }
  forcedShutdownTimer = setTimeout(() => {
    for (const child of children) {
      if (child.exitCode === null && child.signalCode === null) child.kill('SIGKILL');
    }
  }, 4_000);
  forcedShutdownTimer.unref();
}

function quitFromSignal(): void {
  stopManagedServices();
  app.quit();
  setTimeout(() => process.exit(0), 5_000).unref();
}

app.on('before-quit', stopManagedServices);
process.once('SIGINT', quitFromSignal);
process.once('SIGTERM', quitFromSignal);
process.once('exit', () => {
  if (forcedShutdownTimer) clearTimeout(forcedShutdownTimer);
});
