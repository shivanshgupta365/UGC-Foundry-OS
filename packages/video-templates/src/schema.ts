import {z} from 'zod';

export const SceneSchema = z.object({
  durationSeconds: z.number().min(0.25),
  narration: z.string(),
  onScreenText: z.string(),
  visualDescription: z.string(),
  cameraMotion: z.string().default('push-in'),
  transition: z.string().default('cut'),
  asset: z.object({
    src: z.string(),
    kind: z.enum(['IMAGE', 'VIDEO']),
    fit: z.enum(['cover', 'contain', 'fill']).default('cover'),
    focalPoint: z.object({x: z.number().min(0).max(1), y: z.number().min(0).max(1)}).default({x: 0.5, y: 0.5}),
    trimStartSeconds: z.number().min(0).default(0),
    trimEndSeconds: z.number().positive().optional(),
    playbackRate: z.number().positive().default(1),
  }).optional(),
});

export const CaptionWordSchema = z.object({
  text: z.string(),
  start: z.number().min(0),
  end: z.number().min(0),
  confidence: z.number().min(0).max(1).optional(),
});

export const CaptionCueSchema = z.object({
  text: z.string(),
  start: z.number().min(0),
  end: z.number().min(0),
  words: z.array(CaptionWordSchema).default([]),
});

export const VideoPropsSchema = z.object({
  templateId: z.string(),
  title: z.string(),
  hook: z.string(),
  cta: z.string(),
  disclosure: z.string(),
  durationSeconds: z.number().min(2).max(180),
  brand: z.object({
    primary: z.string(),
    background: z.string(),
    surface: z.string(),
    accent: z.string(),
  }),
  captions: z.array(CaptionCueSchema).default([]),
  captionStyle: z.object({
    position: z.enum(['top', 'middle', 'bottom']).default('bottom'),
    activeColor: z.string().default('#F2FF74'),
    textColor: z.string().default('#FFFFFF'),
    backgroundColor: z.string().default('#11120FCC'),
  }).default({position: 'bottom', activeColor: '#F2FF74', textColor: '#FFFFFF', backgroundColor: '#11120FCC'}),
  safeZones: z.object({top: z.number().default(140), right: z.number().default(80), bottom: z.number().default(250), left: z.number().default(80)}).default({top: 140, right: 80, bottom: 250, left: 80}),
  scenes: z.array(SceneSchema).min(1),
});

export const PostPropsSchema = z.object({
  templateId: z.string(),
  eyebrow: z.string(),
  headline: z.string(),
  body: z.string(),
  cta: z.string(),
  slide: z.number().int().min(1),
  totalSlides: z.number().int().min(1),
  brand: VideoPropsSchema.shape.brand,
});

export type VideoProps = z.infer<typeof VideoPropsSchema>;
export type PostProps = z.infer<typeof PostPropsSchema>;

export const defaultVideoProps: VideoProps = {
  templateId: 'ugc-problem-solution',
  title: 'Stop rebuilding the same work',
  hook: 'A prompt is not a system.',
  cta: 'Get the workflow',
  disclosure: 'Synthetic or dramatized demonstration',
  durationSeconds: 30,
  brand: {primary: '#F2FF74', background: '#11120F', surface: '#F4F1E8', accent: '#FF6B4A'},
  captions: [],
  captionStyle: {position: 'bottom', activeColor: '#F2FF74', textColor: '#FFFFFF', backgroundColor: '#11120FCC'},
  safeZones: {top: 140, right: 80, bottom: 250, left: 80},
  scenes: [
    {durationSeconds: 5, narration: '', onScreenText: 'STOP STARTING FROM ZERO', visualDescription: 'Creator hook', cameraMotion: 'push-in', transition: 'cut'},
    {durationSeconds: 5, narration: '', onScreenText: 'THE REPEAT-WORK TAX', visualDescription: 'Problem montage', cameraMotion: 'pan', transition: 'wipe'},
    {durationSeconds: 5, narration: '', onScreenText: 'A PROMPT IS NOT A SYSTEM', visualDescription: 'Failed alternative', cameraMotion: 'zoom', transition: 'cut'},
    {durationSeconds: 6, narration: '', onScreenText: 'INPUT → RUN → REVIEW', visualDescription: 'Product demonstration', cameraMotion: 'screen zoom', transition: 'match'},
    {durationSeconds: 5, narration: '', onScreenText: 'RUN IT AGAIN. BETTER.', visualDescription: 'Outcome', cameraMotion: 'split', transition: 'wipe'},
    {durationSeconds: 4, narration: '', onScreenText: 'GET THE WORKFLOW', visualDescription: 'CTA', cameraMotion: 'push-in', transition: 'fade'},
  ],
};

export const defaultPostProps: PostProps = {
  templateId: 'educational-carousel',
  eyebrow: 'OPERATOR AI / PLAYBOOK 01',
  headline: 'A prompt is not a system.',
  body: 'A system remembers the inputs, sequence, checks, and finished format—so the next run starts ahead.',
  cta: 'Swipe for the workflow →',
  slide: 1,
  totalSlides: 7,
  brand: defaultVideoProps.brand,
};
