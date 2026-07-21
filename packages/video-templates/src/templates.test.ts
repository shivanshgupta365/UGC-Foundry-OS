import {describe, expect, it} from 'vitest';
import {postTemplateIds, videoTemplateIds} from './Root';
import {defaultPostProps, defaultVideoProps, PostPropsSchema, VideoPropsSchema} from './schema';

describe('template inventory', () => {
  it('ships the required eight video and five post templates', () => {
    expect(videoTemplateIds).toHaveLength(8);
    expect(postTemplateIds).toHaveLength(5);
    expect(new Set([...videoTemplateIds, ...postTemplateIds]).size).toBe(13);
  });

  it('keeps default render props inside the typed contracts', () => {
    expect(VideoPropsSchema.parse(defaultVideoProps).durationSeconds).toBe(30);
    expect(PostPropsSchema.parse(defaultPostProps).totalSlides).toBeGreaterThanOrEqual(6);
  });
});
