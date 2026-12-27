import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill,
  continueRender,
  delayRender,
  Img,
  staticFile,
} from 'remotion';
import './styles/base.css';
import jobRaw from './data/render_job.json';
import type { RenderJob, StyleId, ThemeTokens } from './types';
import { saasEditorialTheme } from './themes/saas_editorial/theme';
import { SaasBackdrop } from './themes/saas_editorial/SaasBackdrop';
import { neoBrutalistTheme } from './themes/neo_brutalist/theme';
import { BrutalistBackdrop } from './themes/neo_brutalist/BrutalistBackdrop';
import { darkTerminalTheme } from './themes/dark_terminal/theme';
import { TerminalBackdrop } from './themes/dark_terminal/TerminalBackdrop';

const defaultJob = jobRaw as RenderJob;

const THEMES: Record<StyleId, ThemeTokens> = {
  saas_editorial: saasEditorialTheme,
  neo_brutalist: neoBrutalistTheme,
  dark_terminal: darkTerminalTheme,
};

export const ReelCover: React.FC<{ styleOverride?: StyleId }> = ({ styleOverride }) => {
  const job = defaultJob;
  const activeStyle: StyleId = styleOverride || job.style || 'saas_editorial';
  const theme = THEMES[activeStyle] || saasEditorialTheme;

  const [fontHandle] = useState(() => delayRender('Loading cover WOFF2 fonts'));
  useEffect(() => {
    const loadFonts = async () => {
      try {
        const faces = [
          new FontFace('Instrument Serif', `url(${staticFile('fonts/InstrumentSerif-Italic.woff2')}) format('woff2')`, { style: 'italic', weight: '400' }),
          new FontFace('Plus Jakarta Sans', `url(${staticFile('fonts/PlusJakartaSans-Variable.woff2')}) format('woff2')`, { style: 'normal', weight: '200 800' }),
          new FontFace('JetBrains Mono', `url(${staticFile('fonts/JetBrainsMono-Variable.woff2')}) format('woff2')`, { style: 'normal', weight: '100 800' }),
        ];
        const loaded = await Promise.all(faces.map((f) => f.load()));
        loaded.forEach((f) => document.fonts.add(f));
        await document.fonts.ready;
      } catch (e) {
        console.error('Cover font load error:', e);
      } finally {
        continueRender(fontHandle);
      }
    };
    loadFonts();
  }, [fontHandle]);

  const firstScene = job.scenes?.[0];
  const cover = job.cover || {};
  const categoryLabel = (cover.categoryLabel || 'VIRAL AI & TECH').toUpperCase();
  const badge = (cover.badge || '').trim();
  const kicker = (cover.kicker || firstScene?.serifLead || 'Wajib tahu hari ini').trim();
  const headline = (cover.headline || firstScene?.headline || 'REPO VIRAL').toUpperCase().trim();
  const handle = job.brandHandle || '@dev.nan_';

  const isBrutalist = activeStyle === 'neo_brutalist';
  const isTerminal = activeStyle === 'dark_terminal';

  // Adjust headline font size smoothly based on length so it stays <= 2 lines inside 1:1 safe zone
  const hLen = headline.length;
  const headlineSize = hLen <= 14 ? 98 : hLen <= 22 ? 84 : 72;

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#050912' }}>
      {activeStyle === 'saas_editorial' && <SaasBackdrop darkBlend={1} />}
      {activeStyle === 'neo_brutalist' && <BrutalistBackdrop darkBlend={1} />}
      {activeStyle === 'dark_terminal' && <TerminalBackdrop darkBlend={1} />}

      {/* Extra dramatic contrast vignette so grid thumbnails pop immediately */}
      <AbsoluteFill
        style={{
          background: isBrutalist
            ? 'radial-gradient(circle at 50% 48%, rgba(15,23,42,0.18) 0%, rgba(15,23,42,0.72) 100%)'
            : isTerminal
              ? 'radial-gradient(circle at 50% 45%, rgba(16,185,129,0.14) 0%, rgba(2,6,23,0.82) 100%)'
              : 'linear-gradient(180deg, rgba(5,9,18,0.68) 0%, rgba(5,9,18,0.42) 48%, rgba(5,9,18,0.82) 100%)',
        }}
      />

      {/* Center 1:1 Profile Grid Safe Zone: y = 430 .. 1490 (1060px tall inside 1080x1920) */}
      <div
        style={{
          position: 'absolute',
          top: 430,
          bottom: 430,
          left: 64,
          right: 64,
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'space-between',
          paddingTop: 28,
          paddingBottom: 24,
          zIndex: 20,
        }}
      >
        {/* Top Row: Category + Metric Badge */}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            gap: 16,
            flexWrap: 'wrap',
          }}
        >
          <div
            style={{
              padding: '12px 26px',
              borderRadius: isBrutalist ? 12 : 999,
              backgroundColor: isBrutalist ? '#FACC15' : isTerminal ? 'rgba(16,185,129,0.18)' : 'rgba(255,255,255,0.12)',
              border: isBrutalist ? '4px solid #0F172A' : `2px solid ${isTerminal ? '#34D399' : 'rgba(255,255,255,0.28)'}`,
              boxShadow: isBrutalist ? '6px 6px 0 #0F172A' : '0 10px 28px rgba(0,0,0,0.35)',
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: 22,
              fontWeight: 800,
              letterSpacing: '0.06em',
              color: isBrutalist ? '#0F172A' : isTerminal ? '#6EE7B7' : '#F8FAFC',
            }}
          >
            {categoryLabel}
          </div>

          {badge && (
            <div
              style={{
                padding: '12px 26px',
                borderRadius: isBrutalist ? 12 : 999,
                background: isBrutalist ? '#FF5A36' : theme.accentGradient,
                border: isBrutalist ? '4px solid #0F172A' : '2px solid rgba(255,255,255,0.32)',
                boxShadow: isBrutalist ? '6px 6px 0 #0F172A' : '0 10px 28px rgba(0,0,0,0.35)',
                fontFamily: "'JetBrains Mono', monospace",
                fontSize: 23,
                fontWeight: 800,
                letterSpacing: '0.04em',
                color: isTerminal ? '#050912' : '#FFFFFF',
              }}
            >
              {badge}
            </div>
          )}
        </div>

        {/* Middle-Upper: Italic Serif Kicker + Oversized Headline */}
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            textAlign: 'center',
            width: '100%',
            padding: isBrutalist ? '26px 28px' : '8px 10px',
            borderRadius: isBrutalist ? 24 : 0,
            backgroundColor: isBrutalist ? '#0F172A' : 'transparent',
            border: isBrutalist ? '5px solid #FACC15' : 'none',
            boxShadow: isBrutalist ? '12px 12px 0 #FF5A36' : 'none',
          }}
        >
          <div
            style={{
              fontFamily: "'Instrument Serif', Georgia, serif",
              fontStyle: 'italic',
              fontSize: 52,
              lineHeight: 1.08,
              color: isTerminal ? '#A7F3D0' : '#F8FAFC',
              marginBottom: 14,
              textShadow: '0 6px 24px rgba(0,0,0,0.55)',
            }}
          >
            {kicker}
          </div>

          <div
            style={{
              fontFamily: theme.headlineFont,
              fontWeight: 800,
              fontSize: headlineSize,
              lineHeight: 1.0,
              letterSpacing: '-0.03em',
              maxWidth: 900,
              background: isBrutalist
                ? 'linear-gradient(180deg, #FDE047 0%, #FACC15 100%)'
                : isTerminal
                  ? 'linear-gradient(180deg, #6EE7B7 0%, #22D3EE 100%)'
                  : theme.accentGradient,
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
              filter: isBrutalist
                ? 'drop-shadow(0 6px 0 rgba(0,0,0,0.65))'
                : 'drop-shadow(0 12px 30px rgba(0,0,0,0.65))',
              wordBreak: 'break-word',
            }}
          >
            {headline}
          </div>
        </div>

        {/* Middle-Lower: Crisp Presenter Avatar + Brand Handle (ZERO text overlap) */}
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: 18,
          }}
        >
          <div
            style={{
              width: 266,
              height: 266,
              padding: 8,
              borderRadius: isBrutalist ? 34 : '50%',
              background: isBrutalist ? '#FACC15' : theme.accentGradient,
              border: isBrutalist ? '6px solid #0F172A' : 'none',
              boxShadow: isBrutalist
                ? '10px 10px 0 #FF5A36'
                : `0 0 0 10px ${theme.accentPrimary}28, 0 22px 54px rgba(0,0,0,0.62)`,
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <div
              style={{
                width: '100%',
                height: '100%',
                borderRadius: isBrutalist ? 24 : '50%',
                overflow: 'hidden',
                border: '4px solid #0B1120',
              }}
            >
              <Img
                src={staticFile('assets/host_avatar.jpg')}
                style={{
                  width: '100%',
                  height: '100%',
                  objectFit: 'cover',
                  objectPosition: '50% 22%',
                }}
              />
            </div>
          </div>

          <div
            style={{
              padding: '10px 28px',
              borderRadius: isBrutalist ? 10 : 999,
              backgroundColor: isBrutalist ? '#F8FAFC' : 'rgba(15,23,42,0.86)',
              border: isBrutalist ? '4px solid #0F172A' : `2px solid ${theme.accentPrimary}99`,
              boxShadow: isBrutalist ? '5px 5px 0 #0F172A' : '0 10px 24px rgba(0,0,0,0.45)',
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: 24,
              fontWeight: 800,
              color: isBrutalist ? '#0F172A' : '#F8FAFC',
              letterSpacing: '0.02em',
            }}
          >
            {handle}
          </div>
        </div>
      </div>

      {/* Subtle corner branding bar outside safe zone for full 9:16 Reels tab polish */}
      <div
        style={{
          position: 'absolute',
          bottom: 120,
          left: '50%',
          transform: 'translateX(-50%)',
          fontFamily: "'JetBrains Mono', monospace",
          fontSize: 20,
          fontWeight: 700,
          letterSpacing: '0.16em',
          color: 'rgba(226,232,240,0.58)',
        }}
      >
        TONTON SAMPAI HABIS ▸
      </div>
    </AbsoluteFill>
  );
};
