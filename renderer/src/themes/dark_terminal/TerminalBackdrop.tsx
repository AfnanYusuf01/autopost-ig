import React from 'react';
import { AbsoluteFill, useCurrentFrame } from 'remotion';

export const TerminalBackdrop: React.FC<{ darkBlend: number }> = ({ darkBlend }) => {
  const frame = useCurrentFrame();
  const pulse = 0.85 + Math.sin(frame * 0.04) * 0.15;
  const gridY = (frame * 0.6) % 48;

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#050912' }}>
      {/* Glowing radial cyber orbs */}
      <AbsoluteFill
        style={{
          background:
            darkBlend > 0.5
              ? 'radial-gradient(circle at 22% 22%, rgba(56,189,248,0.19) 0%, transparent 48%), radial-gradient(circle at 82% 76%, rgba(16,185,129,0.20) 0%, transparent 50%)'
              : 'radial-gradient(circle at 78% 24%, rgba(16,185,129,0.22) 0%, transparent 50%), radial-gradient(circle at 20% 78%, rgba(56,189,248,0.16) 0%, transparent 46%)',
          opacity: pulse,
        }}
      />

      {/* Crisp moving dev grid */}
      <AbsoluteFill
        style={{
          backgroundImage:
            'linear-gradient(rgba(56,189,248,0.065) 1px, transparent 1px), linear-gradient(90deg, rgba(16,185,129,0.065) 1px, transparent 1px)',
          backgroundSize: '48px 48px',
          backgroundPosition: `0px ${gridY}px`,
        }}
      />

      {/* Subtle CRT scanlines */}
      <AbsoluteFill
        style={{
          backgroundImage: 'repeating-linear-gradient(0deg, rgba(255,255,255,0.022) 0px, rgba(255,255,255,0.022) 1px, transparent 1px, transparent 4px)',
          pointerEvents: 'none',
        }}
      />

      {/* Faint code watermark corners */}
      <div
        style={{
          position: 'absolute',
          top: 145,
          left: 44,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: 16,
          color: 'rgba(16,185,129,0.22)',
          lineHeight: 1.5,
        }}
      >
        {'// sys.mode = "production"'}
        <br />
        {'const status = "live";'}
      </div>
      <div
        style={{
          position: 'absolute',
          bottom: 110,
          right: 44,
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: 15,
          color: 'rgba(56,189,248,0.20)',
          textAlign: 'right',
        }}
      >
        {'0x7FF · 60fps'}
      </div>
    </AbsoluteFill>
  );
};
