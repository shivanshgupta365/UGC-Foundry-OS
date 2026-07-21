import React from 'react';
import {AbsoluteFill, Easing, Img, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig} from 'remotion';
import type {VideoProps} from './schema';

const typeStyles: Record<string, {mode: string; label: string}> = {
  'ugc-testimonial': {mode: 'creator', label: 'CREATOR POV'},
  'ugc-problem-solution': {mode: 'problem', label: 'PROBLEM → SYSTEM'},
  'ugc-product-demo': {mode: 'demo', label: 'LIVE WORKFLOW'},
  'ai-presenter': {mode: 'presenter', label: 'AI PRESENTER + B-ROLL'},
  'faceless-reel': {mode: 'faceless', label: 'VOICE-LED STORY'},
  'cinematic-story': {mode: 'cinematic', label: 'ODD HOURS / FIELD NOTE'},
  'screen-demo': {mode: 'screen', label: 'SCREEN DEMO'},
  'slideshow-listicle': {mode: 'list', label: 'FIELD GUIDE'},
};

const Grain: React.FC = () => (
  <AbsoluteFill style={{opacity: 0.075, backgroundImage: 'url("data:image/svg+xml,%3Csvg viewBox=%270 0 180 180%27 xmlns=%27http://www.w3.org/2000/svg%27%3E%3Cfilter id=%27n%27%3E%3CfeTurbulence type=%27fractalNoise%27 baseFrequency=%27.9%27 numOctaves=%272%27 stitchTiles=%27stitch%27/%3E%3C/filter%3E%3Crect width=%27100%25%27 height=%27100%25%27 filter=%27url(%23n)%27 opacity=%27.65%27/%3E%3C/svg%3E")'}} />
);

const MediaLayer: React.FC<{scene: VideoProps['scenes'][number]}> = ({scene}) => {
  const frame = useCurrentFrame();
  const {durationInFrames} = useVideoConfig();
  if (!scene.asset) return null;
  const progress = interpolate(frame, [0, durationInFrames], [0, 1], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'});
  const zoom = scene.cameraMotion.includes('pull') ? 1.12 - progress * 0.08 : scene.cameraMotion.includes('push') || scene.cameraMotion.includes('zoom') ? 1.04 + progress * 0.05 : 1.04;
  const translateX = scene.cameraMotion.includes('pan') ? interpolate(progress, [0, 1], [-2.5, 2.5]) : 0;
  const common: React.CSSProperties = {
    width: '100%',
    height: '100%',
    objectFit: scene.asset.fit,
    objectPosition: `${scene.asset.focalPoint.x * 100}% ${scene.asset.focalPoint.y * 100}%`,
    transform: `scale(${zoom}) translateX(${translateX}%)`,
  };
  const src = staticFile(scene.asset.src);
  return scene.asset.kind === 'VIDEO' ? (
    <OffthreadVideo
      src={src}
      startFrom={Math.round(scene.asset.trimStartSeconds * 30)}
      endAt={scene.asset.trimEndSeconds ? Math.round(scene.asset.trimEndSeconds * 30) : undefined}
      playbackRate={scene.asset.playbackRate}
      muted
      style={common}
    />
  ) : <Img src={src} style={common}/>;
};

const CaptionOverlay: React.FC<{props: VideoProps}> = ({props}) => {
  const frame = useCurrentFrame();
  const {fps} = useVideoConfig();
  const now = frame / fps;
  const cue = props.captions.find((item) => now >= item.start && now < item.end);
  if (!cue) return null;
  const vertical = props.captionStyle.position === 'top'
    ? {top: props.safeZones.top}
    : props.captionStyle.position === 'middle'
      ? {top: '50%', transform: 'translateY(-50%)'}
      : {bottom: props.safeZones.bottom};
  return (
    <div style={{position: 'absolute', left: props.safeZones.left, right: props.safeZones.right, ...vertical, display: 'flex', justifyContent: 'center', zIndex: 20}}>
      <div style={{maxWidth: 920, borderRadius: 18, padding: '14px 20px', background: props.captionStyle.backgroundColor, fontFamily: 'Arial Black, Arial, sans-serif', fontSize: 48, lineHeight: 1.08, textAlign: 'center', textTransform: 'uppercase', boxShadow: '0 10px 30px #0008'}}>
        {cue.words.length > 0 ? cue.words.map((word, index) => {
          const active = now >= word.start && now < word.end;
          return <span key={`${word.start}-${index}`} style={{color: active ? props.captionStyle.activeColor : props.captionStyle.textColor, marginRight: 12}}>{word.text}</span>;
        }) : <span style={{color: props.captionStyle.textColor}}>{cue.text}</span>}
      </div>
    </div>
  );
};

const SceneCard: React.FC<{scene: VideoProps['scenes'][number]; index: number; props: VideoProps}> = ({scene, index, props}) => {
  const frame = useCurrentFrame();
  const {fps, durationInFrames} = useVideoConfig();
  const enter = spring({fps, frame, config: {damping: 18, mass: 0.7}});
  const exit = interpolate(frame, [durationInFrames - 8, durationInFrames], [1, 0], {extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.in(Easing.cubic)});
  const transitionOffset = scene.transition.includes('slide') || scene.transition.includes('whip')
    ? `${(1 - enter) * 100}px`
    : '0px';
  const scale = interpolate(frame, [0, durationInFrames], [1.06, 1], {extrapolateRight: 'clamp'});
  const style = typeStyles[props.templateId] ?? typeStyles['ugc-problem-solution'];
  const isScreen = style.mode === 'screen' || style.mode === 'demo';
  return (
    <AbsoluteFill style={{backgroundColor: props.brand.background, color: props.brand.surface, overflow: 'hidden', opacity: scene.transition.includes('fade') || scene.transition.includes('cross') ? exit * enter : exit, transform: `translateX(${transitionOffset})`}}>
      <AbsoluteFill style={{transform: `scale(${scale})`, background: index % 2 === 0 ? `radial-gradient(circle at 78% 18%, ${props.brand.accent}55, transparent 42%), ${props.brand.background}` : `radial-gradient(circle at 18% 72%, ${props.brand.primary}30, transparent 44%), ${props.brand.background}`}}>
        <MediaLayer scene={scene}/>
      </AbsoluteFill>
      {scene.asset ? <AbsoluteFill style={{background: 'linear-gradient(180deg, #00000020 0%, #00000005 35%, #000000C7 100%)'}}/> : null}
      <div style={{position: 'absolute', top: 68, left: 64, right: 64, display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontFamily: 'Arial, sans-serif', fontSize: 22, letterSpacing: 3.5, fontWeight: 800}}>
        <span>{style.label}</span><span style={{color: props.brand.primary}}>0{index + 1}</span>
      </div>
      {isScreen && !scene.asset && (
        <div style={{position: 'absolute', top: 210, left: 72, right: 72, height: 720, borderRadius: 30, background: '#F6F3EA', border: `5px solid ${props.brand.surface}`, boxShadow: '0 42px 90px #0009', transform: `translateY(${(1 - enter) * 90}px)`}}>
          <div style={{height: 58, display: 'flex', gap: 13, alignItems: 'center', paddingLeft: 24, borderBottom: '2px solid #D5D1C8'}}>{['#FF6B4A', '#F6C95F', '#63D39D'].map((c) => <i key={c} style={{width: 15, height: 15, borderRadius: 99, background: c}} />)}</div>
          <div style={{display: 'grid', gridTemplateColumns: '160px 1fr', height: 660}}><div style={{background: '#E7E3D9', margin: 20, borderRadius: 16}}/><div style={{padding: '70px 48px'}}><div style={{height: 20, width: '42%', background: '#CBC6BA', borderRadius: 99}}/><div style={{height: 128, marginTop: 26, background: props.brand.primary, borderRadius: 22}}/><div style={{height: 18, width: '82%', marginTop: 32, background: '#D5D1C8', borderRadius: 99}}/><div style={{height: 18, width: '63%', marginTop: 18, background: '#D5D1C8', borderRadius: 99}}/></div></div>
        </div>
      )}
      {!isScreen && !scene.asset && <div style={{position: 'absolute', width: 560, height: 690, borderRadius: style.mode === 'cinematic' ? 24 : 300, top: 190, right: -40, background: `linear-gradient(145deg, ${props.brand.accent}, #20231E 68%)`, border: `2px solid ${props.brand.surface}44`, transform: `translateX(${(1 - enter) * 180}px) rotate(${style.mode === 'creator' ? -3 : 2}deg)`}}><div style={{fontFamily: 'Arial, sans-serif', fontWeight: 900, fontSize: 110, opacity: .22, padding: 68}}>{style.mode.toUpperCase()}</div></div>}
      <div style={{position: 'absolute', left: 64, right: 64, bottom: 238, opacity: exit, transform: `translateY(${(1 - enter) * 80}px)`}}>
        <div style={{display: 'inline-block', background: props.brand.primary, color: props.brand.background, fontFamily: 'Arial, sans-serif', fontSize: 20, letterSpacing: 3, fontWeight: 900, padding: '12px 18px', marginBottom: 24}}>SCENE {index + 1} / {props.scenes.length}</div>
        <div style={{fontFamily: 'Arial Black, Arial, sans-serif', fontSize: scene.onScreenText.length > 30 ? 66 : 82, lineHeight: .98, letterSpacing: -3.8, textTransform: 'uppercase', maxWidth: 900, textShadow: '0 10px 38px #000'}}>{scene.onScreenText}</div>
        <div style={{fontFamily: 'Arial, sans-serif', fontSize: 26, color: '#D7D2C8', marginTop: 24, maxWidth: 800, lineHeight: 1.35}}>{scene.visualDescription}</div>
      </div>
      <div style={{position: 'absolute', left: 64, right: 64, bottom: 100, height: 8, background: '#FFFFFF22'}}><div style={{height: '100%', width: `${((index + frame / durationInFrames) / props.scenes.length) * 100}%`, background: props.brand.primary}} /></div>
      <div style={{position: 'absolute', bottom: 48, left: 64, right: 64, fontFamily: 'Arial, sans-serif', fontSize: 18, display: 'flex', justifyContent: 'space-between', color: '#CBC7BD'}}><span>UGC FOUNDRY OS</span><span>{props.disclosure}</span></div>
      <Grain />
    </AbsoluteFill>
  );
};

export const VideoComposition: React.FC<VideoProps> = (props) => {
  const fps = 30;
  let from = 0;
  return <AbsoluteFill>{props.scenes.map((scene, index) => {const duration = Math.max(1, Math.round(scene.durationSeconds * fps)); const start = from; from += duration; return <Sequence key={`${index}-${scene.onScreenText}`} from={start} durationInFrames={duration} premountFor={fps}><SceneCard scene={scene} index={index} props={props}/></Sequence>;})}<CaptionOverlay props={props}/></AbsoluteFill>;
};
