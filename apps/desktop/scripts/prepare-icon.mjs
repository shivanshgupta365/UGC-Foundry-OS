import sharp from 'sharp';
import {dirname, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
await sharp(resolve(root, 'build/icon.svg')).resize(1024, 1024).png().toFile(resolve(root, 'build/icon.png'));
