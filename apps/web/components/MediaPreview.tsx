'use client';

import {useEffect, useState} from 'react';
import Image from 'next/image';

export type PreviewItem = {
  id: string;
  display_name?: string;
  artifact_type?: string;
  content_type: string;
  preview_url: string;
  download_url?: string;
  metadata_json?: Record<string, unknown>;
};

export function previewKind(contentType: string): 'image'|'video'|'audio'|'document'|'unsupported' {
  if (contentType.startsWith('image/')) return 'image';
  if (contentType.startsWith('video/')) return 'video';
  if (contentType.startsWith('audio/')) return 'audio';
  if (contentType === 'application/pdf') return 'document';
  return 'unsupported';
}

export function MediaPreview({item, poster, compact=false}: {item: PreviewItem; poster?: string; compact?: boolean}) {
  const className = compact ? 'media-preview compact' : 'media-preview';
  const kind = previewKind(item.content_type);
  if (kind === 'image') {
    return <div className={className}><Image unoptimized src={item.preview_url} width={1080} height={1350} alt={item.display_name ?? item.artifact_type ?? 'Generated preview'}/></div>;
  }
  if (kind === 'video') {
    return <div className={className}><video controls={!compact} muted={compact} playsInline preload="metadata" poster={poster} src={item.preview_url}/></div>;
  }
  if (kind === 'audio') {
    return <div className={className + ' audio-preview'}><span>WAVEFORM / AUDIO</span><audio controls preload="metadata" src={item.preview_url}/></div>;
  }
  if (kind === 'document') {
    return <div className={className}><iframe title={item.display_name ?? 'Document preview'} src={item.preview_url}/></div>;
  }
  return <div className={className + ' unsupported-preview'}><span>Preview unavailable for {item.content_type}</span></div>;
}

export function PostCarousel({items}: {items: PreviewItem[]}) {
  const slides = items.filter(item => item.content_type.startsWith('image/'));
  const [index,setIndex] = useState(0);
  useEffect(()=>setIndex(0),[slides.length]);
  if (!slides.length) return null;
  const active = slides[Math.min(index, slides.length - 1)];
  return <div className="post-carousel"><MediaPreview item={active}/><div className="carousel-controls"><button type="button" aria-label="Previous slide" onClick={()=>setIndex(value=>Math.max(0,value-1))} disabled={index===0}>←</button><span>SLIDE {index+1} / {slides.length}</span><button type="button" aria-label="Next slide" onClick={()=>setIndex(value=>Math.min(slides.length-1,value+1))} disabled={index===slides.length-1}>→</button></div><div className="carousel-strip">{slides.map((slide,slideIndex)=><button type="button" aria-label={'Show slide ' + (slideIndex+1)} className={slideIndex===index?'active':''} key={slide.id} onClick={()=>setIndex(slideIndex)}><Image unoptimized src={slide.preview_url} width={108} height={135} alt={'Slide ' + (slideIndex+1)}/></button>)}</div></div>;
}

export function PreviewDialog({item,onClose}: {item: PreviewItem;onClose:()=>void}) {
  return <div className="preview-dialog" role="dialog" aria-modal="true" aria-label="Media preview" onMouseDown={event=>{if(event.target===event.currentTarget)onClose();}}><div className="preview-dialog-card"><header><div><small>GENERATED OUTPUT / INLINE PREVIEW</small><h2>{item.display_name ?? item.artifact_type ?? 'Media output'}</h2></div><button className="icon-button" type="button" aria-label="Close preview" onClick={onClose}>×</button></header><MediaPreview item={item}/><footer><span>{item.content_type}</span>{item.download_url&&<a className="button" href={item.download_url}>Download original ↓</a>}</footer></div></div>;
}
