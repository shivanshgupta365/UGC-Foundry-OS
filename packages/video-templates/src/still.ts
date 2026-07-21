import {readFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import type {PostProps} from './schema';

const value = (flag: string) => {const index = process.argv.indexOf(flag); return index >= 0 ? process.argv[index + 1] : undefined;};
const input = value('--input');
const output = value('--output');
if (!input || !output) throw new Error('Usage: still --input props.json --output post.png');
const props = JSON.parse(readFileSync(input, 'utf8')) as PostProps;
const serveUrl = await bundle({entryPoint: resolve(import.meta.dirname, 'index.ts'), webpackOverride: (config) => config});
const composition = await selectComposition({serveUrl, id: props.templateId, inputProps: props});
await renderStill({composition, serveUrl, output: output, inputProps: props, imageFormat: 'png'});
