import React from 'react';
import {AbsoluteFill, interpolate, useCurrentFrame} from 'remotion';
import type {PostProps} from './schema';

const modeLabels: Record<string, string> = {
  'educational-carousel': 'PLAYBOOK',
  'product-carousel': 'PRODUCT SYSTEM',
  'framework-infographic': 'FRAMEWORK',
  'quote-post': 'FIELD NOTE',
  'story-sequence': 'STORY / SEQUENCE',
};

export const PostComposition: React.FC<PostProps> = (props) => {
  const frame = useCurrentFrame();
  const lift = interpolate(frame, [0, 16], [28, 0], {extrapolateRight: 'clamp'});
  return <AbsoluteFill style={{background: props.brand.background, color: props.brand.surface, padding: 76, fontFamily: 'Arial, sans-serif', overflow: 'hidden'}}>
    <div style={{position: 'absolute', width: 560, height: 560, borderRadius: '50%', background: props.brand.accent, filter: 'blur(2px)', opacity: .38, top: -240, right: -180}}/>
    <div style={{fontSize: 20, letterSpacing: 4, fontWeight: 900, display: 'flex', justifyContent: 'space-between'}}><span>{props.eyebrow}</span><span style={{color: props.brand.primary}}>{String(props.slide).padStart(2, '0')} / {String(props.totalSlides).padStart(2, '0')}</span></div>
    <div style={{marginTop: 166, transform: `translateY(${lift}px)`}}>
      <div style={{display: 'inline-block', background: props.brand.primary, color: props.brand.background, fontSize: 18, letterSpacing: 3, fontWeight: 900, padding: '12px 16px'}}>{modeLabels[props.templateId] ?? 'FOUNDRY NOTE'}</div>
      <h1 style={{fontFamily: 'Arial Black, Arial, sans-serif', textTransform: 'uppercase', fontSize: props.headline.length > 34 ? 76 : 96, letterSpacing: -5, lineHeight: .94, margin: '36px 0 44px', maxWidth: 900}}>{props.headline}</h1>
      <p style={{fontSize: 33, lineHeight: 1.42, color: '#D7D2C8', maxWidth: 880, margin: 0}}>{props.body}</p>
    </div>
    <div style={{position: 'absolute', bottom: 82, left: 76, right: 76, display: 'flex', alignItems: 'center', gap: 28}}><div style={{height: 4, flex: 1, background: props.brand.primary}}/><strong style={{fontSize: 22, letterSpacing: 1.5}}>{props.cta}</strong></div>
    <div style={{position: 'absolute', fontFamily: 'Arial Black, Arial, sans-serif', fontSize: 320, color: '#FFFFFF08', right: -18, bottom: -100}}>{props.slide}</div>
  </AbsoluteFill>;
};
