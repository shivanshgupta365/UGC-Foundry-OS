import {execFileSync} from 'node:child_process';
import {mkdirSync, writeFileSync} from 'node:fs';
import {resolve} from 'node:path';
import {defaultPostProps, defaultVideoProps} from './schema';

const out = resolve(process.cwd(), '../../output/render-smoke');
mkdirSync(out, {recursive: true});
const audioFixture = resolve(out, 'audible-fixture.wav');
execFileSync('ffmpeg', ['-y', '-f', 'lavfi', '-i', 'sine=frequency=440:sample_rate=48000:duration=2', '-ac', '2', audioFixture], {stdio: 'ignore'});
const videos = ['ugc-testimonial', 'ugc-problem-solution', 'ugc-product-demo', 'ai-presenter', 'faceless-reel', 'cinematic-story', 'screen-demo', 'slideshow-listicle'];
const posts = ['educational-carousel', 'product-carousel', 'framework-infographic', 'quote-post', 'story-sequence'];
for (const id of videos) {const input = resolve(out, `${id}.json`); writeFileSync(input, JSON.stringify({...defaultVideoProps, templateId: id, durationSeconds: 2, scenes: [{...defaultVideoProps.scenes[0], durationSeconds: 2}]})); execFileSync('pnpm', ['render', '--', '--input', input, '--output', resolve(out, `${id}.mp4`), '--width', '270', '--height', '480', '--audio', audioFixture], {stdio: 'inherit'});}
for (const id of posts) {const input = resolve(out, `${id}.json`); writeFileSync(input, JSON.stringify({...defaultPostProps, templateId: id})); execFileSync('pnpm', ['tsx', 'src/still.ts', '--input', input, '--output', resolve(out, `${id}.png`)], {stdio: 'inherit'});}
