import {describe,expect,it} from 'vitest';
import {previewKind} from './MediaPreview';

describe('media preview routing',()=>{
  it('routes generated visual and audio types to playable viewers',()=>{
    expect(previewKind('image/png')).toBe('image');
    expect(previewKind('video/mp4')).toBe('video');
    expect(previewKind('video/webm')).toBe('video');
    expect(previewKind('audio/wav')).toBe('audio');
  });

  it('keeps supported documents inline and rejects unknown binaries',()=>{
    expect(previewKind('application/pdf')).toBe('document');
    expect(previewKind('application/octet-stream')).toBe('unsupported');
  });
});
