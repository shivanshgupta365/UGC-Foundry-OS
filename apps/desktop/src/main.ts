import {app, BrowserWindow, dialog, Menu, nativeImage, shell, Tray} from 'electron';
import {execFile, spawn, type ChildProcess} from 'node:child_process';
import {randomBytes} from 'node:crypto';
import {createWriteStream, existsSync, mkdirSync} from 'node:fs';
import {createServer} from 'node:net';
import {delimiter, dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const sourceDirectory = dirname(fileURLToPath(import.meta.url));
const repoRoot = resolve(sourceDirectory, '../../..');
const smokeTest = process.argv.includes('--smoke-test');
const launchNonce = randomBytes(32).toString('base64url');
if (smokeTest && process.env.UGC_FOUNDRY_SMOKE_USER_DATA) {
  app.setPath('userData', resolve(process.env.UGC_FOUNDRY_SMOKE_USER_DATA));
}

type ServiceSpec = {
  name: string;
  command: string;
  args: string[];
  cwd: string;
  env: NodeJS.ProcessEnv;
  required?: boolean;
  restart?: boolean;
};

type ManagedService = ServiceSpec & {
  child: ChildProcess | null;
  restarts: number;
  stopping: boolean;
};

const services = new Map<string, ManagedService>();
let apiPort = 0;
let webPort = 0;
let comfyPort = 0;
let llamaPort = 0;
let mainWindow: BrowserWindow | null = null;
let automationWindow: BrowserWindow | null = null;
let tray: Tray | null = null;
let shuttingDown = false;
let automationPaused = false;
let forcedShutdownTimer: NodeJS.Timeout | null = null;
let telemetryTimer: NodeJS.Timeout | null = null;
let tunnelTimer: NodeJS.Timeout | null = null;
let telemetryLabel = 'GPU telemetry unavailable';
let queuedJobs = 0;

app.setName('UGC Foundry OS');

function logPath(name: string): string {
  const directory = join(app.getPath('userData'), 'logs');
  mkdirSync(directory, {recursive: true});
  return join(directory, `${name}.log`);
}

async function freePort(): Promise<number> {
  return new Promise((resolvePort, reject) => {
    const server = createServer();
    server.unref();
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const address = server.address();
      if (!address || typeof address === 'string') {
        server.close();
        reject(new Error('Could not reserve a loopback port'));
        return;
      }
      const port = address.port;
      server.close((error) => error ? reject(error) : resolvePort(port));
    });
  });
}

function spawnService(service: ManagedService): ChildProcess {
  const log = createWriteStream(logPath(service.name), {flags: 'a'});
  const child = spawn(service.command, service.args, {
    cwd: service.cwd,
    env: service.env,
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
    detached: process.platform !== 'win32',
  });
  service.child = child;
  service.stopping = false;
  child.stdout?.pipe(log);
  child.stderr?.pipe(log);
  child.on('error', (error) => {
    log.write(`\n[desktop] ${service.name} spawn error=${error.message}\n`);
  });
  child.on('exit', (code, signal) => {
    log.write(`\n[desktop] ${service.name} exited code=${String(code)} signal=${String(signal)}\n`);
    service.child = null;
    if (shuttingDown || service.stopping || automationPaused && ['worker', 'scheduler'].includes(service.name)) return;
    if (service.restart && service.restarts < 3) {
      service.restarts += 1;
      setTimeout(() => {
        if (!shuttingDown) spawnService(service);
      }, Math.min(10_000, service.restarts * 2_000)).unref();
      return;
    }
    if (service.required && mainWindow) {
      void dialog.showMessageBox(mainWindow, {
        type: 'error',
        title: `${service.name} stopped`,
        message: `UGC Foundry's ${service.name} service stopped unexpectedly.`,
        detail: `Open ${logPath(service.name)} for recovery details.`,
      });
    }
  });
  return child;
}

function supervise(spec: ServiceSpec): ChildProcess {
  const existing = services.get(spec.name);
  if (existing?.child && existing.child.exitCode === null) return existing.child;
  const service: ManagedService = existing
    ? Object.assign(existing, spec, {stopping: false})
    : {...spec, child: null, restarts: 0, stopping: false};
  services.set(spec.name, service);
  return spawnService(service);
}

function stopProcessTree(service: ManagedService, force = false): void {
  const child = service.child;
  if (!child?.pid || child.exitCode !== null) return;
  service.stopping = true;
  if (process.platform === 'win32') {
    const args = ['/PID', String(child.pid), '/T'];
    if (force) args.push('/F');
    const killer = spawn('taskkill', args, {windowsHide: true, stdio: 'ignore'});
    killer.unref();
    return;
  }
  try {
    process.kill(-child.pid, force ? 'SIGKILL' : 'SIGTERM');
  } catch {
    child.kill(force ? 'SIGKILL' : 'SIGTERM');
  }
}

async function waitFor(url: string, timeoutMs = 120_000): Promise<void> {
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
    API_BEARER_NONCE: launchNonce,
    DATABASE_URL: `sqlite:///${databasePath}`,
    DATA_ROOT: join(userData, 'data'),
    INLINE_JOBS: 'false',
    PROVIDER_MODE: 'LOCAL_ONLY',
    RESOURCE_ROOT: resourceRoot,
    OAUTH_REDIRECT_BASE: `http://127.0.0.1:${apiPort}`,
    LOCAL_OPENAI_BASE_URL: `http://127.0.0.1:${llamaPort}/v1`,
    COMFYUI_BASE_URL: `http://127.0.0.1:${comfyPort}`,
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

function apiExecutable(): {command: string; cwd: string} {
  if (app.isPackaged) {
    const executable = process.platform === 'win32'
      ? join(process.resourcesPath, 'api', 'ugc-foundry-api', 'ugc-foundry-api.exe')
      : join(process.resourcesPath, 'api', 'ugc-foundry-api', 'ugc-foundry-api');
    if (!existsSync(executable)) throw new Error(`API sidecar is missing: ${executable}`);
    return {command: executable, cwd: dirname(executable)};
  }
  const command = process.platform === 'win32'
    ? join(repoRoot, 'apps', 'api', '.venv', 'Scripts', 'python.exe')
    : join(repoRoot, 'apps', 'api', '.venv', 'bin', 'python');
  return {command, cwd: join(repoRoot, 'apps', 'api')};
}

function startPythonRole(name: 'api' | 'worker' | 'scheduler', env: NodeJS.ProcessEnv): void {
  const runtime = apiExecutable();
  const packaged = app.isPackaged;
  const args = packaged
    ? []
    : name === 'api'
      ? ['-m', 'uvicorn', 'ugc_foundry.main:app', '--host', '127.0.0.1', '--port', String(apiPort)]
      : ['-m', name === 'worker' ? 'ugc_foundry.durable_jobs' : 'ugc_foundry.scheduler'];
  supervise({
    name,
    command: runtime.command,
    args,
    cwd: runtime.cwd,
    env: {...env, UGC_FOUNDRY_ROLE: name},
    required: true,
    restart: true,
  });
}

function startWeb(env: NodeJS.ProcessEnv): void {
  const webEnvironment = {
    ...env,
    API_ORIGIN: `http://127.0.0.1:${apiPort}`,
    HOSTNAME: '127.0.0.1',
    PORT: String(webPort),
  };
  if (app.isPackaged) {
    const server = join(process.resourcesPath, 'web', 'apps', 'web', 'server.js');
    if (!existsSync(server)) throw new Error(`Web runtime is missing: ${server}`);
    supervise({name: 'web', command: process.execPath, args: [server], cwd: dirname(server), env: {...webEnvironment, ELECTRON_RUN_AS_NODE: '1'}, required: true, restart: true});
    return;
  }
  const pnpm = process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm';
  supervise({name: 'web', command: pnpm, args: ['exec', 'next', 'dev', '--hostname', '127.0.0.1', '--port', String(webPort)], cwd: join(repoRoot, 'apps', 'web'), env: webEnvironment, required: true, restart: true});
}

function optionalBinary(name: string): string | null {
  const filename = process.platform === 'win32' ? `${name}.exe` : name;
  const candidates = [
    process.env[`${name.toUpperCase().replaceAll('-', '_')}_PATH`],
    app.isPackaged ? join(process.resourcesPath, 'bin', filename) : null,
    join(repoRoot, 'bin', filename),
  ].filter((value): value is string => Boolean(value));
  return candidates.find(existsSync) ?? null;
}

function startLlama(env: NodeJS.ProcessEnv): void {
  const executable = process.env.LLAMA_SERVER_PATH ?? optionalBinary('llama-server');
  const model = String(env.LOCAL_TEXT_MODEL_PATH);
  if (!executable || !existsSync(model)) return;
  supervise({
    name: 'llama',
    command: executable,
    args: ['--host', '127.0.0.1', '--port', String(llamaPort), '--model', model, '--ctx-size', '8192', '--parallel', '1'],
    cwd: dirname(executable),
    env,
    restart: true,
  });
}

async function startComfyIfAvailable(env: NodeJS.ProcessEnv): Promise<void> {
  if (process.env.UGC_FOUNDRY_COMFYUI_AUTOSTART === 'false') return;
  const modelDirectory = dirname(String(env.LOCAL_VIDEO_MODEL_PATH));
  const workspaceRoot = dirname(dirname(modelDirectory));
  const comfyRoot = process.env.COMFYUI_ROOT ?? join(workspaceRoot, 'tools', 'ComfyUI');
  const python = process.platform === 'win32'
    ? join(comfyRoot, '.venv', 'Scripts', 'python.exe')
    : join(comfyRoot, '.venv', 'bin', 'python');
  const main = join(comfyRoot, 'main.py');
  if (!existsSync(python) || !existsSync(main)) return;
  supervise({name: 'comfyui', command: python, args: [main, '--listen', '127.0.0.1', '--port', String(comfyPort)], cwd: comfyRoot, env: {...env, PYTORCH_ENABLE_MPS_FALLBACK: '1'}, restart: true});
}

function startTunnelIfConfigured(env: NodeJS.ProcessEnv): boolean {
  const token = process.env.CLOUDFLARE_TUNNEL_TOKEN;
  const executable = process.env.CLOUDFLARED_PATH ?? optionalBinary('cloudflared');
  if (!token || !process.env.PUBLIC_MEDIA_BASE_URL || !executable) return false;
  supervise({
    name: 'cloudflare-tunnel',
    command: executable,
    args: ['tunnel', '--no-autoupdate', '--url', `http://127.0.0.1:${apiPort}`, 'run', '--token', token],
    cwd: dirname(executable),
    env,
    restart: true,
  });
  return true;
}

async function reconcileTunnel(env: NodeJS.ProcessEnv): Promise<void> {
  try {
    const response = await fetch(`http://127.0.0.1:${apiPort}/api/public-media-grants/summary`, {
      headers: {'X-UGC-Foundry-Nonce': launchNonce},
      cache: 'no-store',
    });
    if (!response.ok) return;
    const payload = await response.json() as {active?: number};
    const tunnel = services.get('cloudflare-tunnel');
    const running = Boolean(tunnel?.child && tunnel.child.exitCode === null);
    if ((payload.active ?? 0) > 0 && !running) {
      startTunnelIfConfigured(env);
    } else if ((payload.active ?? 0) === 0 && tunnel && running) {
      stopProcessTree(tunnel);
    }
  } catch {
    // API startup/shutdown races are expected; the next tick reconciles state.
  }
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

function showMainWindow(): void {
  if (!mainWindow) return;
  if (mainWindow.isMinimized()) mainWindow.restore();
  mainWindow.show();
  mainWindow.focus();
}

function updateTrayMenu(): void {
  if (!tray) return;
  tray.setContextMenu(Menu.buildFromTemplate([
    {label: 'Open UGC Foundry OS', click: showMainWindow},
    {type: 'separator'},
    {label: `${queuedJobs} queued/running jobs`, enabled: false},
    {label: telemetryLabel, enabled: false},
    {type: 'separator'},
    {
      label: automationPaused ? 'Resume automation' : 'Pause automation',
      click: () => {
        automationPaused = !automationPaused;
        if (automationPaused) {
          for (const name of ['worker', 'scheduler']) {
            const service = services.get(name);
            if (service) stopProcessTree(service);
          }
        } else {
          const env = runtimeEnvironment();
          startPythonRole('worker', env);
          startPythonRole('scheduler', env);
        }
        updateTrayMenu();
      },
    },
    {
      label: 'Launch at login',
      type: 'checkbox',
      checked: app.getLoginItemSettings().openAtLogin,
      click: (item) => app.setLoginItemSettings({openAtLogin: item.checked}),
    },
    {label: 'Open logs', click: () => void shell.openPath(join(app.getPath('userData'), 'logs'))},
    {type: 'separator'},
    {label: 'Shut down UGC Foundry OS', click: () => app.quit()},
  ]));
}

function queryTelemetry(): void {
  execFile(
    'nvidia-smi',
    ['--query-gpu=memory.used,memory.total,utilization.gpu,temperature.gpu', '--format=csv,noheader,nounits'],
    {windowsHide: true, timeout: 3000},
    (error, stdout) => {
      telemetryLabel = error
        ? `RAM ${(process.memoryUsage().rss / 1024 / 1024).toFixed(0)} MB · GPU telemetry unavailable`
        : `GPU ${stdout.trim().split(',').map((value) => value.trim()).join(' / ')} · MB used/total, %, °C`;
      void fetch(`http://127.0.0.1:${apiPort}/api/jobs/summary`, {
        headers: {'X-UGC-Foundry-Nonce': launchNonce},
        cache: 'no-store',
      }).then((response) => response.ok ? response.json() : null)
        .then((payload: {counts?: Record<string, number>} | null) => {
          queuedJobs = (payload?.counts?.QUEUED ?? 0) + (payload?.counts?.RUNNING ?? 0);
          updateTrayMenu();
        })
        .catch(() => updateTrayMenu());
    },
  );
}

function createTray(): void {
  const iconPath = app.isPackaged
    ? join(process.resourcesPath, 'app.asar', 'build', 'icon.png')
    : join(repoRoot, 'apps', 'desktop', 'build', 'icon.png');
  const icon = existsSync(iconPath) ? nativeImage.createFromPath(iconPath).resize({width: 18, height: 18}) : nativeImage.createEmpty();
  tray = new Tray(icon);
  tray.setToolTip('UGC Foundry OS');
  tray.on('double-click', showMainWindow);
  updateTrayMenu();
  queryTelemetry();
  telemetryTimer = setInterval(queryTelemetry, 10_000);
  telemetryTimer.unref();
}

async function launch(): Promise<void> {
  [apiPort, webPort, comfyPort, llamaPort] = await Promise.all([freePort(), freePort(), freePort(), freePort()]);
  const env = runtimeEnvironment();
  startLlama(env);
  await startComfyIfAvailable(env);
  startPythonRole('api', env);
  startWeb(env);
  await waitFor(`http://127.0.0.1:${apiPort}/api/health`);
  startPythonRole('worker', env);
  startPythonRole('scheduler', env);
  await waitFor(`http://127.0.0.1:${webPort}`);
  await reconcileTunnel(env);
  tunnelTimer = setInterval(() => void reconcileTunnel(env), 1_000);
  tunnelTimer.unref();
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
  mainWindow.on('close', (event) => {
    if (!shuttingDown && !smokeTest) {
      event.preventDefault();
      mainWindow?.hide();
    }
  });
  await mainWindow.loadURL(`http://127.0.0.1:${webPort}`);
  createTray();
  if (smokeTest) {
    const apiHeaders = {'X-UGC-Foundry-Nonce': launchNonce};
    const checks = await Promise.all([
      fetch(`http://127.0.0.1:${apiPort}/api/health`, {cache: 'no-store'}),
      fetch(`http://127.0.0.1:${apiPort}/api/dashboard`, {headers: apiHeaders, cache: 'no-store'}),
      fetch(`http://127.0.0.1:${apiPort}/api/automation-recipes`, {headers: apiHeaders, cache: 'no-store'}),
      fetch(`http://127.0.0.1:${webPort}`, {cache: 'no-store'}),
      fetch(`http://127.0.0.1:${webPort}/automations`, {cache: 'no-store'}),
    ]);
    if (checks.some((response) => !response.ok)) throw new Error('Packaged desktop smoke check returned a non-success response.');
    stopManagedServices();
    setTimeout(() => app.exit(0), 500);
  }
}

const lock = app.requestSingleInstanceLock();
if (!lock) app.quit();
else {
  app.on('second-instance', showMainWindow);
  app.on('activate', showMainWindow);
  app.whenReady().then(launch).catch((error: unknown) => {
    const message = error instanceof Error ? error.message : String(error);
    if (smokeTest) {
      console.error(message);
      stopManagedServices();
      app.exit(1);
    } else {
      dialog.showErrorBox('UGC Foundry OS could not start', message);
      app.quit();
    }
  });
}

app.on('window-all-closed', () => {
  // Tray runtime intentionally keeps schedules and jobs alive.
});

function stopManagedServices(): void {
  if (shuttingDown) return;
  shuttingDown = true;
  if (telemetryTimer) clearInterval(telemetryTimer);
  if (tunnelTimer) clearInterval(tunnelTimer);
  for (const service of services.values()) stopProcessTree(service);
  forcedShutdownTimer = setTimeout(() => {
    for (const service of services.values()) stopProcessTree(service, true);
  }, 5_000);
  forcedShutdownTimer.unref();
}

function quitFromSignal(): void {
  stopManagedServices();
  app.quit();
  setTimeout(() => process.exit(0), 6_000).unref();
}

app.on('before-quit', stopManagedServices);
process.once('SIGINT', quitFromSignal);
process.once('SIGTERM', quitFromSignal);
process.once('exit', () => {
  if (forcedShutdownTimer) clearTimeout(forcedShutdownTimer);
});
