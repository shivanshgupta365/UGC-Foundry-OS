import {mkdirSync, readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import type {PostProps} from './schema';

const value = (flag: string) => {const index = process.argv.indexOf(flag); return index >= 0 ? process.argv[index + 1] : undefined;};
const input = value('--input');
const outputDir = value('--output-dir');
if (!input || !outputDir) throw new Error('Usage: post --input slides.json --output-dir directory');
const slides = JSON.parse(readFileSync(input, 'utf8')) as PostProps[];
if (!slides.length) throw new Error('At least one slide is required');
mkdirSync(outputDir, {recursive: true});
const serveUrl = await bundle({entryPoint: resolve(import.meta.dirname, 'index.ts'), webpackOverride: (config) => config});
for (const props of slides) {
  const composition = await selectComposition({serveUrl, id: props.templateId, inputProps: props});
  await renderStill({composition, serveUrl, output: resolve(outputDir, `slide-${String(props.slide).padStart(2, '0')}.png`), inputProps: props, imageFormat: 'png'});
}
