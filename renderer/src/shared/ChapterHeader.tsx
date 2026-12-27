import React from 'react';
import { Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import type { ThemeTokens } from '../types';

interface ChapterHeaderProps {
  eyebrow: string | null;
  serifLead: string | null;
  headline: string | null;
  subPill: string | null;
  mode: 'light' | 'dark';
  theme: ThemeTokens;
  sceneStartFrame: number;
  topPercent?: number;
}

export const ChapterHeader: React.FC<ChapterHeaderProps> = ({
  eyebrow,
  serifLead,
  headline,
  subPill,
  mode,
  theme,
  sceneStartFrame,
  topPercent = 22.8,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - sceneStartFrame);
  const isDark = theme.id === 'dark_terminal' ? true : mode === 'dark';

  if (!eyebrow && !headline && !serifLead) return null;

  const pillIn = spring({ frame: local, fps, config: { damping: 16, stiffness: 180 } });
  const headIn = interpolate(local, [3, 15], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
  const subIn = spring({ frame: Math.max(0, local - 8), fps, config: { damping: 16, stiffness: 170 } });

  return (
    <div style={{ position: 'absolute', top: `${topPercent}%`, left: 48, right: 48, display: 'flex', flexDirection: 'column', alignItems: 'center', zIndex: 25, pointerEvents: 'none' }}>
      {eyebrow && (
        <div
          style={{
            padding: '10px 26px',
            borderRadius: theme.id === 'neo_brutalist' ? 10 : 999,
            backgroundColor: isDark ? theme.pillBgDark : theme.pillBgLight,
            border: theme.id === 'neo_brutalist'
              ? '3px solid #0F172A'
              : theme.id === 'dark_terminal'
              ? '1.5px solid rgba(16,185,129,0.48)'
              : isDark ? '1px solid rgba(255,255,255,0.18)' : '1px solid rgba(15,23,42,0.10)',
            boxShadow: theme.id === 'neo_brutalist' ? '4px 4px 0 #0F172A' : 'none',
            fontFamily: theme.id === 'dark_terminal' ? "'JetBrains Mono', monospace" : "'Plus Jakarta Sans', sans-serif",
            fontWeight: 800,
            fontSize: 21,
            letterSpacing: '0.10em',
            textTransform: 'uppercase',
            color: theme.id === 'neo_brutalist'
              ? (isDark ? '#FFFFFF' : '#0F172A')
              : theme.id === 'dark_terminal' ? '#6EE7B7' : isDark ? '#F8FAFC' : '#1E293B',
            marginBottom: serifLead ? 16 : 14,
            opacity: pillIn,
            transform: `translateY(${interpolate(pillIn, [0, 1], [10, 0])}px)`,
          }}
        >
          {theme.promptPrefix}{eyebrow}
        </div>
      )}

      {serifLead && (
        <div
          style={{
            fontFamily: theme.id === 'dark_terminal' ? "'JetBrains Mono', monospace" : "'Instrument Serif', serif",
            fontStyle: theme.id === 'dark_terminal' ? 'normal' : 'italic',
            fontWeight: theme.id === 'dark_terminal' ? 500 : 400,
            fontSize: theme.id === 'dark_terminal' ? 42 : 76,
            lineHeight: 1.0,
            color: isDark ? '#F8FAFC' : '#0F172A',
            marginBottom: 8,
            opacity: headIn,
            transform: `translateY(${interpolate(headIn, [0, 1], [14, 0])}px)`,
          }}
        >
          {serifLead}
        </div>
      )}

      {headline && (
        <div
          style={{
            fontFamily: theme.headlineFont,
            fontWeight: theme.headlineWeight,
            fontSize: theme.id === 'dark_terminal' ? 58 : serifLead ? 72 : 68,
            lineHeight: 1.04,
            letterSpacing: '-0.03em',
            textTransform: 'uppercase',
            textAlign: 'center',
            background: theme.accentGradient,
            WebkitBackgroundClip: 'text',
            WebkitTextFillColor: 'transparent',
            filter: theme.id === 'neo_brutalist' ? 'drop-shadow(4px 4px 0 #0F172A)' : 'drop-shadow(0 6px 20px rgba(0,0,0,0.18))',
            opacity: headIn,
            transform: `translateY(${interpolate(headIn, [0, 1], [16, 0])}px)`,
          }}
        >
          {headline}
        </div>
      )}

      {subPill && (
        <div
          style={{
            marginTop: 18,
            padding: '10px 24px',
            borderRadius: theme.id === 'neo_brutalist' ? 10 : 14,
            backgroundColor: isDark ? theme.subPillBgDark : theme.subPillBgLight,
            border: theme.id === 'neo_brutalist' ? '3px solid #0F172A' : `1px solid ${theme.accentPrimary}66`,
            boxShadow: theme.id === 'neo_brutalist' ? '5px 5px 0 #0F172A' : '0 8px 20px rgba(15,23,42,0.18)',
            fontFamily: "'JetBrains Mono', monospace",
            fontWeight: 700,
            fontSize: 23,
            color: isDark ? theme.subPillTextDark : theme.subPillTextLight,
            opacity: subIn,
            transform: `translateY(${interpolate(subIn, [0, 1], [12, 0])}px)`,
          }}
        >
          {subPill}
        </div>
      )}
    </div>
  );
};
