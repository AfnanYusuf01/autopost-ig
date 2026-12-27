import React, { useMemo } from 'react';
import { Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from 'remotion';
import type { ThemeTokens } from '../types';

export type PresenterMode = 'hook-square' | 'pip-right' | 'pip-left' | 'none' | 'outro-full';

function buildRingPath(cx: number, cy: number, rx: number, ry: number, amp: number, phase: number, seed: number, squareness: number): string {
  const steps = 84;
  const pts: string[] = [];
  for (let i = 0; i <= steps; i++) {
    const theta = (i / steps) * Math.PI * 2;
    const c = Math.cos(theta);
    const s = Math.sin(theta);
    const n = 2 + squareness * 4.5;
    const sx = Math.sign(c) * Math.pow(Math.abs(c), 2 / n);
    const sy = Math.sign(s) * Math.pow(Math.abs(s), 2 / n);
    const wave =
      Math.sin(theta * 3 + phase + seed * 1.1) * 0.5 +
      Math.sin(theta * 5 - phase * 1.3 + seed * 2.3) * 0.32 +
      Math.cos(theta * 2 + phase * 0.7 - seed) * 0.18;
    const rBoost = 1 + (wave * amp) / Math.max(rx, ry);
    pts.push(`${i === 0 ? 'M' : 'L'} ${(cx + sx * rx * rBoost).toFixed(1)} ${(cy + sy * ry * rBoost).toFixed(1)}`);
  }
  return pts.join(' ') + ' Z';
}

export const WaveAuraPresenter: React.FC<{
  pip: PresenterMode;
  sceneStartFrame: number;
  audioLevel: number;
  theme: ThemeTokens;
}> = ({ pip, sceneStartFrame, audioLevel, theme }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - sceneStartFrame);
  const enter = spring({ frame: local, fps, config: { damping: 16, stiffness: 150 } });
  const phase = frame * 0.065;
  const amp = (pip === 'outro-full' ? 18 : pip === 'hook-square' ? 13 : 8) + audioLevel * (pip === 'outro-full' ? 24 : 14);
  const pulseScale = 1 + audioLevel * 0.022;

  const palette = useMemo(() => {
    if (theme.id === 'dark_terminal') return ['#10B981', '#34D399', '#38BDF8', '#22D3EE'];
    if (theme.id === 'neo_brutalist') return ['#0F172A', '#FF5A36', '#FACC15'];
    return ['#EA580C', '#F97316', '#FB923C', '#FACC15', '#FDE047'];
  }, [theme.id]);

  const rings = useMemo(() => {
    if (pip === 'none' || theme.id === 'neo_brutalist') return [];
    const cx = pip === 'hook-square' ? 260 : pip === 'outro-full' ? 540 : 135;
    const cy = pip === 'hook-square' ? 260 : pip === 'outro-full' ? 560 : 135;
    const rx = pip === 'hook-square' ? 216 : pip === 'outro-full' ? 315 : 104;
    const ry = pip === 'hook-square' ? 216 : pip === 'outro-full' ? 355 : 104;
    const sq = pip === 'hook-square' ? 0.55 : pip === 'outro-full' ? 0.08 : 0.0;
    return palette.map((color, i) => ({
      color,
      d: buildRingPath(cx, cy, rx + i * 6.5, ry + i * 6.5, amp + i * 2.2, phase + i * 0.55, i + 1, sq),
    }));
  }, [pip, theme.id, palette, amp, phase]);

  if (pip === 'none') return null;

  if (pip === 'outro-full') {
    return (
      <div style={{ position: 'absolute', inset: 0, zIndex: 10, overflow: 'hidden', backgroundColor: '#0e1118' }}>
        <Img
          src={staticFile('assets/host_avatar.jpg')}
          style={{ position: 'absolute', inset: 0, width: '100%', height: '100%', objectFit: 'cover', objectPosition: '50% 24%', filter: 'blur(26px) brightness(0.42)', transform: 'scale(1.15)' }}
        />
        <div
          style={{
            position: 'absolute',
            top: 80,
            left: '50%',
            width: 1080,
            height: 1120,
            transform: `translateX(-50%) scale(${interpolate(enter, [0, 1], [1.04, 1]) * pulseScale})`,
            maskImage: 'linear-gradient(180deg, transparent 0%, #000 14%, #000 66%, transparent 98%)',
            WebkitMaskImage: 'linear-gradient(180deg, transparent 0%, #000 14%, #000 66%, transparent 98%)',
          }}
        >
          <Img src={staticFile('assets/host_avatar.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover', objectPosition: '50% 24%' }} />
        </div>
        {rings.length > 0 && (
          <svg width="1080" height="1200" viewBox="0 0 1080 1200" style={{ position: 'absolute', top: 0, left: 0, pointerEvents: 'none', filter: `drop-shadow(0 0 18px ${theme.accentPrimary}88)` }}>
            {rings.map((r, i) => <path key={i} d={r.d} fill="none" stroke={r.color} strokeWidth={3.4} strokeOpacity={0.78 - i * 0.12} />)}
          </svg>
        )}
        <div style={{ position: 'absolute', inset: 0, background: 'linear-gradient(180deg, rgba(10,14,24,0.34) 0%, rgba(10,14,24,0.02) 32%, rgba(10,14,24,0.18) 54%, rgba(8,12,22,0.88) 78%, rgba(8,12,22,0.96) 100%)' }} />
      </div>
    );
  }

  if (pip === 'hook-square') {
    return (
      <div style={{ position: 'absolute', bottom: 108, left: '50%', width: 520, height: 520, transform: `translateX(-50%) translateY(${interpolate(enter, [0, 1], [48, 0])}px)`, zIndex: 28, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
        {rings.length > 0 && (
          <svg width="520" height="520" viewBox="0 0 520 520" style={{ position: 'absolute', inset: 0, pointerEvents: 'none', filter: `drop-shadow(0 0 12px ${theme.accentPrimary}77)` }}>
            {rings.map((r, i) => <path key={i} d={r.d} fill="none" stroke={r.color} strokeWidth={3} strokeOpacity={0.78 - i * 0.1} />)}
          </svg>
        )}
        <div
          style={{
            width: 404,
            height: 404,
            borderRadius: theme.id === 'neo_brutalist' ? 24 : 44,
            overflow: 'hidden',
            border: theme.id === 'neo_brutalist' ? '6px solid #0F172A' : `3px solid ${theme.accentPrimary}`,
            boxShadow: theme.id === 'neo_brutalist' ? '12px 12px 0 #FF5A36' : '0 24px 60px rgba(0,0,0,0.48)',
            transform: `scale(${pulseScale}) ${theme.id === 'neo_brutalist' ? 'rotate(-2deg)' : ''}`,
          }}
        >
          <Img src={staticFile('assets/host_avatar.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover', objectPosition: '50% 24%' }} />
        </div>
      </div>
    );
  }

  const isRight = pip === 'pip-right';
  return (
    <div style={{ position: 'absolute', bottom: 120, right: isRight ? 84 : undefined, left: isRight ? undefined : 74, width: 270, height: 270, zIndex: 28, transform: `translateY(${interpolate(enter, [0, 1], [30, 0])}px) scale(${interpolate(enter, [0, 1], [0.8, 1])})`, opacity: enter }}>
      {rings.length > 0 && (
        <svg width="270" height="270" viewBox="0 0 270 270" style={{ position: 'absolute', inset: 0, pointerEvents: 'none', filter: `drop-shadow(0 0 10px ${theme.accentPrimary}66)` }}>
          {rings.map((r, i) => <path key={i} d={r.d} fill="none" stroke={r.color} strokeWidth={2.5} strokeOpacity={0.78 - i * 0.12} />)}
        </svg>
      )}
      <div
        style={{
          position: 'absolute',
          top: 37,
          left: 37,
          width: 196,
          height: 196,
          borderRadius: theme.id === 'neo_brutalist' ? 22 : '50%',
          overflow: 'hidden',
          border: theme.id === 'neo_brutalist' ? '5px solid #0F172A' : `3px solid ${theme.accentPrimary}`,
          boxShadow: theme.id === 'neo_brutalist' ? '8px 8px 0 #FF5A36' : '0 14px 36px rgba(0,0,0,0.34)',
          transform: `scale(${pulseScale}) ${theme.id === 'neo_brutalist' ? `rotate(${isRight ? 3 : -3}deg)` : ''}`,
        }}
      >
        <Img src={staticFile('assets/host_avatar.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover', objectPosition: '50% 22%' }} />
      </div>
    </div>
  );
};
