import React from 'react';
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from 'remotion';

export const SaasBackdrop: React.FC<{ darkBlend: number }> = ({ darkBlend }) => {
  const frame = useCurrentFrame();
  const scale = 1.04 + Math.sin(frame * 0.008) * 0.02;
  const tx = Math.sin(frame * 0.0055) * 14;
  const ty = Math.cos(frame * 0.0045) * 10;

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#0f1b2b' }}>
      <AbsoluteFill style={{ transform: `scale(${scale}) translate(${tx}px, ${ty}px)` }}>
        <Img src={staticFile('assets/bg_day.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
      </AbsoluteFill>
      <AbsoluteFill style={{ opacity: darkBlend, transform: `scale(${scale + 0.01}) translate(${-tx * 0.8}px, ${ty * 0.7}px)` }}>
        <Img src={staticFile('assets/bg_night.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover' }} />
      </AbsoluteFill>
      <AbsoluteFill
        style={{
          opacity: darkBlend,
          background: 'linear-gradient(180deg, rgba(10,20,38,0.48) 0%, rgba(14,28,46,0.28) 55%, rgba(8,22,18,0.42) 100%)',
        }}
      />
      <AbsoluteFill
        style={{
          opacity: interpolate(darkBlend, [0, 1], [1, 0]),
          background: 'linear-gradient(180deg, rgba(240,247,252,0.22) 0%, rgba(255,255,255,0.06) 58%, rgba(24,42,24,0.12) 100%)',
        }}
      />
      <AbsoluteFill
        style={{
          backgroundImage: `radial-gradient(${darkBlend > 0.5 ? 'rgba(255,255,255,0.06)' : 'rgba(15,23,42,0.055)'} 1.35px, transparent 1.35px)`,
          backgroundSize: '8px 8px',
          transform: 'rotate(-14deg) scale(1.25)',
          mixBlendMode: darkBlend > 0.5 ? 'screen' : 'multiply',
          opacity: 0.85,
        }}
      />
    </AbsoluteFill>
  );
};
