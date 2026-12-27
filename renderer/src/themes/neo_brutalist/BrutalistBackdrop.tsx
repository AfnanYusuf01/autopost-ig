import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';

export const BrutalistBackdrop: React.FC<{ darkBlend: number }> = ({ darkBlend }) => {
  const frame = useCurrentFrame();
  const isDark = darkBlend > 0.5;
  const shift = (frame * 0.35) % 44;
  const wobble = Math.sin(frame * 0.05) * 6;

  return (
    <AbsoluteFill
      style={{
        overflow: 'hidden',
        backgroundColor: isDark ? '#14161D' : '#FDF6E7',
      }}
    >
      {/* Crisp architectural graph/dot grid */}
      <AbsoluteFill
        style={{
          backgroundImage: isDark
            ? 'linear-gradient(rgba(255,255,255,0.06) 1.5px, transparent 1.5px), linear-gradient(90deg, rgba(255,255,255,0.06) 1.5px, transparent 1.5px)'
            : 'linear-gradient(rgba(15,23,42,0.075) 1.5px, transparent 1.5px), linear-gradient(90deg, rgba(15,23,42,0.075) 1.5px, transparent 1.5px)',
          backgroundSize: '44px 44px',
          backgroundPosition: `${shift}px ${shift}px`,
        }}
      />

      {/* Top corner bold geometric sticker shapes */}
      <div
        style={{
          position: 'absolute',
          top: -70,
          right: -70,
          width: 240,
          height: 240,
          borderRadius: '50%',
          backgroundColor: isDark ? '#FF5A36' : '#FDE047',
          border: `5px solid ${isDark ? '#FEFCE8' : '#0F172A'}`,
          transform: `translateY(${wobble}px)`,
        }}
      />
      <div
        style={{
          position: 'absolute',
          bottom: 120,
          left: -58,
          width: 132,
          height: 132,
          borderRadius: 24,
          backgroundColor: '#34D399',
          border: `5px solid ${isDark ? '#FEFCE8' : '#0F172A'}`,
          transform: `rotate(${16 + wobble * 0.4}deg)`,
          boxShadow: isDark ? '6px 6px 0 #FEFCE8' : '6px 6px 0 #0F172A',
        }}
      />
      <div
        style={{
          position: 'absolute',
          top: 260,
          left: -34,
          width: 84,
          height: 84,
          backgroundColor: '#FF5A36',
          border: `4px solid ${isDark ? '#FEFCE8' : '#0F172A'}`,
          transform: `rotate(-18deg) translateY(${-wobble * 0.7}px)`,
          borderRadius: 16,
        }}
      />
      {/* Subtle diagonal accent tape on top-left */}
      <svg
        width="180"
        height="90"
        viewBox="0 0 180 90"
        style={{ position: 'absolute', bottom: 48, right: 30, opacity: 0.72 }}
      >
        <path
          d="M 10 70 Q 60 12, 110 56 T 170 22"
          fill="none"
          stroke={isDark ? '#FDE047' : '#FF5A36'}
          strokeWidth="6"
          strokeLinecap="round"
        />
        <circle cx="170" cy="22" r="8" fill={isDark ? '#34D399' : '#0F172A'} />
      </svg>
    </AbsoluteFill>
  );
};
