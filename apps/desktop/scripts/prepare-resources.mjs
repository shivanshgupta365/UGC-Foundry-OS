import {copyFileSync, cpSync, mkdirSync, rmSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {dirname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const desktopRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repoRoot = resolve(desktopRoot, '../..');
const webBuild = join(repoRoot, 'apps', 'web', '.next');
const target = join(desktopRoot, 'resources', 'web');

const pnpm = process.platform === 'win32' ? 'pnpm.cmd' : 'pnpm';
execFileSync(pnpm, ['--filter', '@ugc-foundry/web', 'build'], {
  cwd: repoRoot,
  env: {...process.env, API_ORIGIN: 'http://127.0.0.1:32100'},
  stdio: 'inherit',
});

rmSync(target, {recursive: true, force: true});
mkdirSync(target, {recursive: true});
cpSync(join(webBuild, 'standalone'), target, {recursive: true, dereference: true});
const appTarget = join(target, 'apps', 'web');
mkdirSync(join(appTarget, '.next'), {recursive: true});
cpSync(join(webBuild, 'static'), join(appTarget, '.next', 'static'), {recursive: true, dereference: true});
const publicDirectory = join(repoRoot, 'apps', 'web', 'public');
try { cpSync(publicDirectory, join(appTarget, 'public'), {recursive: true, dereference: true}); } catch {}

const binTarget = join(desktopRoot, 'resources', 'bin');
rmSync(binTarget, {recursive: true, force: true});
mkdirSync(binTarget, {recursive: true});
const locate = (name) => execFileSync(process.platform === 'win32' ? 'where.exe' : 'which', [name], {encoding: 'utf8'}).trim().split(/\r?\n/)[0];
const ffmpeg = process.env.FFMPEG_PATH ?? locate('ffmpeg');
const ffprobe = process.env.FFPROBE_PATH ?? locate('ffprobe');
copyFileSync(ffmpeg, join(binTarget, process.platform === 'win32' ? 'ffmpeg.exe' : 'ffmpeg'));
copyFileSync(ffprobe, join(binTarget, process.platform === 'win32' ? 'ffprobe.exe' : 'ffprobe'));
console.log(`Prepared desktop web and media resources in ${desktopRoot}/resources`);
