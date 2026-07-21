import React from 'react';
import {Composition, Still} from 'remotion';
import {PostComposition} from './PostComposition';
import {VideoComposition} from './VideoComposition';
import {defaultPostProps, defaultVideoProps, PostPropsSchema, VideoPropsSchema} from './schema';

export const videoTemplateIds = ['ugc-testimonial', 'ugc-problem-solution', 'ugc-product-demo', 'ai-presenter', 'faceless-reel', 'cinematic-story', 'screen-demo', 'slideshow-listicle'];
export const postTemplateIds = ['educational-carousel', 'product-carousel', 'framework-infographic', 'quote-post', 'story-sequence'];

export const RemotionRoot: React.FC = () => <>
  {videoTemplateIds.map((id) => <Composition key={id} id={id} component={VideoComposition} schema={VideoPropsSchema} defaultProps={{...defaultVideoProps, templateId: id}} width={1080} height={1920} fps={30} durationInFrames={900} calculateMetadata={({props}) => ({durationInFrames: Math.max(60, Math.round(props.durationSeconds * 30))})}/>) }
  {postTemplateIds.map((id) => <Still key={id} id={id} component={PostComposition} schema={PostPropsSchema} defaultProps={{...defaultPostProps, templateId: id}} width={1080} height={1350}/>) }
</>;
