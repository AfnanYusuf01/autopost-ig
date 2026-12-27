import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill,
  Audio,
  continueRender,
  delayRender,
  Easing,
  Img,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import './styles/base.css';
import jobRaw from './data/render_job.json';
import type { LayoutId, RenderJob, SceneSpec, StyleId, ThemeTokens, TransitionId } from './types';
import { saasEditorialTheme } from './themes/saas_editorial/theme';
import { SaasBackdrop } from './themes/saas_editorial/SaasBackdrop';
import { neoBrutalistTheme } from './themes/neo_brutalist/theme';
import { BrutalistBackdrop } from './themes/neo_brutalist/BrutalistBackdrop';
import { darkTerminalTheme } from './themes/dark_terminal/theme';
import { TerminalBackdrop } from './themes/dark_terminal/TerminalBackdrop';
import { KineticSubtitle } from './shared/KineticSubtitle';
import { ChapterHeader } from './shared/ChapterHeader';
import { WaveAuraPresenter } from './shared/WaveAuraPresenter';
import { UniversalCard } from './shared/UniversalCards';

const defaultJob = jobRaw as RenderJob;

const THEMES: Record<StyleId, ThemeTokens> = {
  saas_editorial: saasEditorialTheme,
  neo_brutalist: neoBrutalistTheme,
  dark_terminal: darkTerminalTheme,
};

function getSceneAtFrame(job: RenderJob, frame: number): SceneSpec {
  for (const s of job.scenes) {
    if (frame >= s.startFrame && frame < s.endFrame) return s;
  }
  return job.scenes[job.scenes.length - 1];
}

function getTransitionTransform(
  transition: TransitionId,
  local: number,
  dur: number,
): { transform: string; opacity: number; flashOpacity: number; glitchPx: number } {
  const safeDur = Math.max(12, dur);
  const kenBurns = interpolate(local, [0, safeDur], [1.0, 1.055], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });

  if (transition === 'slam_zoom') {
    const scaleIn = interpolate(local, [0, 7], [1.32, 1.0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    const shakeDecay = local < 9 ? Math.pow(1 - local / 9, 2) : 0;
    const sx = Math.sin(local * 3.7) * 18 * shakeDecay;
    const sy = Math.cos(local * 4.3) * 14 * shakeDecay;
    const flash = local < 4 ? interpolate(local, [0, 3], [0.55, 0], { extrapolateRight: 'clamp' }) : 0;
    return {
      transform: `translate(${sx.toFixed(1)}px, ${sy.toFixed(1)}px) scale(${(scaleIn * kenBurns).toFixed(4)})`,
      opacity: interpolate(local, [0, 2], [0.5, 1], { extrapolateRight: 'clamp' }),
      flashOpacity: flash,
      glitchPx: 0,
    };
  }

  if (transition === 'whip_left' || transition === 'whip_right') {
    const dir = transition === 'whip_left' ? 1 : -1;
    const tx = interpolate(local, [0, 9], [dir * 165, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.exp) });
    const skew = interpolate(local, [0, 8], [dir * -6, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    return {
      transform: `translateX(${tx.toFixed(1)}px) skewX(${skew.toFixed(2)}deg) scale(${kenBurns.toFixed(4)})`,
      opacity: interpolate(local, [0, 5], [0.25, 1], { extrapolateRight: 'clamp' }),
      flashOpacity: 0,
      glitchPx: 0,
    };
  }

  if (transition === 'glitch_cut') {
    const g = local < 7 ? (1 - local / 7) * 14 : 0;
    const jitterX = local < 7 ? Math.sin(local * 7.1) * 12 : 0;
    const flash = local < 2 ? 0.35 : 0;
    return {
      transform: `translateX(${jitterX.toFixed(1)}px) scale(${kenBurns.toFixed(4)})`,
      opacity: 1,
      flashOpacity: flash,
      glitchPx: g,
    };
  }

  if (transition === 'flip_up') {
    const rot = interpolate(local, [0, 10], [28, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    const ty = interpolate(local, [0, 10], [110, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
    return {
      transform: `perspective(1200px) translateY(${ty.toFixed(1)}px) rotateX(${rot.toFixed(1)}deg) scale(${kenBurns.toFixed(4)})`,
      opacity: interpolate(local, [0, 6], [0.15, 1], { extrapolateRight: 'clamp' }),
      flashOpacity: 0,
      glitchPx: 0,
    };
  }

  // zoom_through default
  const zIn = interpolate(local, [0, 10], [0.88, 1.0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
  return {
    transform: `scale(${(zIn * kenBurns).toFixed(4)})`,
    opacity: interpolate(local, [0, 6], [0, 1], { extrapolateRight: 'clamp' }),
    flashOpacity: 0,
    glitchPx: 0,
  };
}

function getHighlightPunch(job: RenderJob, frame: number): number {
  for (const w of job.words) {
    if (!w.highlight) continue;
    const d = frame - w.startFrame;
    if (d >= 0 && d <= 8) {
      return interpolate(d, [0, 2, 8], [1.0, 1.032, 1.0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
    }
  }
  return 1.0;
}

const SpotlightImpactScene: React.FC<{ scene: SceneSpec; theme: ThemeTokens; local: number }> = ({ scene, theme, local }) => {
  const data = scene.cardData || {};
  const isDanger = scene.emotion === 'shock' || scene.emotion === 'urgent';
  const pulse = 1 + Math.sin(local * 0.25) * 0.03;
  const ringOpacity = 0.4 + Math.abs(Math.sin(local * 0.16)) * 0.45;
  const accent = isDanger ? '#F97316' : theme.accentPrimary;
  const metricVal = data.value || (data.right?.badge ?? '');

  return (
    <AbsoluteFill style={{ justifyContent: 'center', alignItems: 'center', padding: '0 64px', zIndex: 22 }}>
      {/* Radial shock spotlight */}
      <div
        style={{
          position: 'absolute',
          inset: 0,
          background: `radial-gradient(circle at 50% 44%, ${accent}3A 0%, rgba(5,9,18,0.88) 62%, rgba(2,4,10,0.96) 100%)`,
          pointerEvents: 'none',
        }}
      />
      {/* Corner cinema viewfinder brackets */}
      {[
        { top: 230, left: 60, borderTop: `6px solid ${accent}`, borderLeft: `6px solid ${accent}` },
        { top: 230, right: 60, borderTop: `6px solid ${accent}`, borderRight: `6px solid ${accent}` },
        { bottom: 260, left: 60, borderBottom: `6px solid ${accent}`, borderLeft: `6px solid ${accent}` },
        { bottom: 260, right: 60, borderBottom: `6px solid ${accent}`, borderRight: `6px solid ${accent}` },
      ].map((st, idx) => (
        <div key={idx} style={{ position: 'absolute', width: 70, height: 70, opacity: ringOpacity, ...st }} />
      ))}

      <div style={{ position: 'relative', display: 'flex', flexDirection: 'column', alignItems: 'center', textAlign: 'center', marginTop: -80 }}>
        {scene.serifLead && (
          <div style={{ fontFamily: "'Instrument Serif', serif", fontStyle: 'italic', fontSize: 64, color: '#F8FAFC', marginBottom: 14, textShadow: '0 8px 28px rgba(0,0,0,0.6)' }}>
            {scene.serifLead}
          </div>
        )}
        {metricVal && (
          <div
            style={{
              fontFamily: theme.headlineFont,
              fontWeight: 900,
              fontSize: 158,
              lineHeight: 0.94,
              letterSpacing: '-0.04em',
              background: isDanger ? 'linear-gradient(180deg,#FEF08A 0%,#F97316 100%)' : theme.accentGradient,
              WebkitBackgroundClip: 'text',
              WebkitTextFillColor: 'transparent',
              transform: `scale(${pulse.toFixed(4)})`,
              filter: `drop-shadow(0 18px 40px ${accent}66)`,
              marginBottom: 18,
            }}
          >
            {metricVal}
          </div>
        )}
        {scene.headline && (
          <div
            style={{
              fontFamily: theme.headlineFont,
              fontWeight: 900,
              fontSize: metricVal ? 68 : 108,
              lineHeight: 1.0,
              textTransform: 'uppercase',
              letterSpacing: '-0.03em',
              color: '#FFFFFF',
              maxWidth: 920,
              textShadow: `0 10px 34px rgba(0,0,0,0.65)`,
            }}
          >
            {scene.headline}
          </div>
        )}
        {(data.caption || scene.subPill) && (
          <div
            style={{
              marginTop: 28,
              padding: '14px 34px',
              borderRadius: 999,
              backgroundColor: 'rgba(15,23,42,0.88)',
              border: `2.5px solid ${accent}`,
              fontFamily: "'JetBrains Mono', monospace",
              fontSize: 24,
              fontWeight: 700,
              color: '#FEF08A',
            }}
          >
            {data.caption || scene.subPill}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

const SplitScreenScene: React.FC<{ scene: SceneSpec; theme: ThemeTokens; local: number }> = ({ scene, theme, local }) => {
  const data = scene.cardData || {};
  const left = data.left || { icon: '😵', title: 'Cara Lama', badge: 'Lambat & Kaku' };
  const right = data.right || { icon: '⚡', title: 'Cara Baru', badge: 'Cepat & Rapi' };
  const topIn = interpolate(local, [0, 10], [-140, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
  const botIn = interpolate(local, [3, 13], [140, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
  const vsScale = interpolate(local, [6, 14], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.back(2.0)) });

  return (
    <AbsoluteFill style={{ zIndex: 22 }}>
      {/* Top half: problem / old */}
      <div
        style={{
          position: 'absolute',
          top: 0,
          left: 0,
          right: 0,
          height: '50%',
          background: 'linear-gradient(180deg, #2A0B14 0%, #5B1222 100%)',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          paddingTop: 120,
          transform: `translateY(${topIn.toFixed(1)}px)`,
        }}
      >
        <div style={{ fontSize: 96, marginBottom: 16 }}>{left.icon}</div>
        <div style={{ fontFamily: theme.headlineFont, fontWeight: 900, fontSize: 64, color: '#FFFFFF', textTransform: 'uppercase', letterSpacing: '-0.02em', textAlign: 'center', padding: '0 48px' }}>
          {left.title}
        </div>
        <div style={{ marginTop: 16, padding: '10px 28px', borderRadius: 999, backgroundColor: 'rgba(239,68,68,0.28)', border: '2px solid #F87171', fontFamily: "'JetBrains Mono', monospace", fontSize: 24, fontWeight: 800, color: '#FECACA' }}>
          ✗ {left.badge}
        </div>
      </div>

      {/* Bottom half: solution / new */}
      <div
        style={{
          position: 'absolute',
          bottom: 0,
          left: 0,
          right: 0,
          height: '50%',
          background: theme.id === 'neo_brutalist' ? 'linear-gradient(180deg, #065F46 0%, #064E3B 100%)' : 'linear-gradient(180deg, #064E3B 0%, #022C22 100%)',
          borderTop: '6px solid #FDE047',
          display: 'flex',
          flexDirection: 'column',
          alignItems: 'center',
          justifyContent: 'center',
          paddingBottom: 60,
          transform: `translateY(${botIn.toFixed(1)}px)`,
        }}
      >
        <div style={{ fontSize: 96, marginBottom: 16 }}>{right.icon}</div>
        <div style={{ fontFamily: theme.headlineFont, fontWeight: 900, fontSize: 64, color: '#FFFFFF', textTransform: 'uppercase', letterSpacing: '-0.02em', textAlign: 'center', padding: '0 48px' }}>
          {right.title}
        </div>
        <div style={{ marginTop: 16, padding: '10px 28px', borderRadius: 999, backgroundColor: 'rgba(16,185,129,0.28)', border: '2px solid #34D399', fontFamily: "'JetBrains Mono', monospace", fontSize: 24, fontWeight: 800, color: '#D1FAE5' }}>
          ✓ {right.badge}
        </div>
      </div>

      {/* Center VS lightning badge */}
      <div
        style={{
          position: 'absolute',
          top: '50%',
          left: '50%',
          width: 128,
          height: 128,
          borderRadius: '50%',
          background: 'linear-gradient(135deg, #FDE047 0%, #F97316 100%)',
          border: '6px solid #0B1120',
          boxShadow: '0 14px 40px rgba(0,0,0,0.55)',
          transform: `translate(-50%, -50%) scale(${vsScale.toFixed(3)})`,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontFamily: theme.headlineFont,
          fontWeight: 900,
          fontSize: 42,
          color: '#0B1120',
          zIndex: 25,
        }}
      >
        VS
      </div>
    </AbsoluteFill>
  );
};

const AlertTickerChrome: React.FC<{ local: number; label: string }> = ({ local, label }) => {
  const shift = -((local * 7) % 1080);
  const pulse = 0.45 + Math.abs(Math.sin(local * 0.2)) * 0.55;
  const barText = `⚠ ${label}   •   BREAKING TECH ALERT   •   ⚠ ${label}   •   BREAKING TECH ALERT   •   `;

  return (
    <>
      {/* Subtle urgent red edge vignette */}
      <AbsoluteFill
        style={{
          boxShadow: `inset 0 0 110px rgba(239,68,68,${(0.35 * pulse).toFixed(2)})`,
          pointerEvents: 'none',
          zIndex: 24,
        }}
      />
      <div
        style={{
          position: 'absolute',
          top: 48,
          left: 0,
          right: 0,
          height: 54,
          backgroundColor: '#DC2626',
          borderTop: '3px solid #FEF08A',
          borderBottom: '3px solid #FEF08A',
          display: 'flex',
          alignItems: 'center',
          overflow: 'hidden',
          zIndex: 34,
        }}
      >
        <div
          style={{
            whiteSpace: 'nowrap',
            transform: `translateX(${shift}px)`,
            fontFamily: "'JetBrains Mono', monospace",
            fontWeight: 800,
            fontSize: 22,
            letterSpacing: '0.08em',
            color: '#FFFFFF',
          }}
        >
          {barText.repeat(3)}
        </div>
      </div>
      <div
        style={{
          position: 'absolute',
          bottom: 48,
          left: 0,
          right: 0,
          height: 44,
          backgroundColor: '#0F172A',
          borderTop: '3px solid #FACC15',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          fontFamily: "'JetBrains Mono', monospace",
          fontWeight: 800,
          fontSize: 19,
          letterSpacing: '0.12em',
          color: '#FDE047',
          zIndex: 34,
        }}
      >
        ● LIVE UPDATE — SIMAK SAMPAI HABIS
      </div>
    </>
  );
};

const KineticQuoteScene: React.FC<{ scene: SceneSpec; theme: ThemeTokens; audioLevel: number; local: number }> = ({
  scene,
  theme,
  audioLevel,
  local,
}) => {
  const data = scene.cardData || {};
  const pulse = 1 + audioLevel * 0.045;
  const quoteText = data.lines?.[0] || data.caption || scene.headline || scene.serifLead || '';
  const subText = data.lines?.[1] || scene.subPill || scene.serifLead || '';
  const cardPop = interpolate(local, [0, 10], [0.86, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.back(1.4)) });

  return (
    <AbsoluteFill style={{ alignItems: 'center', zIndex: 22, background: 'radial-gradient(circle at 50% 34%, rgba(249,115,22,0.20) 0%, rgba(5,9,18,0.92) 72%)' }}>
      {/* Enlarged centered avatar reaction spotlight */}
      <div
        style={{
          marginTop: 220,
          width: 310,
          height: 310,
          padding: 10,
          borderRadius: theme.id === 'neo_brutalist' ? 40 : '50%',
          background: theme.accentGradient,
          boxShadow: `0 0 0 ${14 + audioLevel * 22}px ${theme.accentPrimary}26, 0 28px 60px rgba(0,0,0,0.6)`,
          transform: `scale(${pulse.toFixed(4)})`,
        }}
      >
        <div style={{ width: '100%', height: '100%', borderRadius: theme.id === 'neo_brutalist' ? 30 : '50%', overflow: 'hidden', border: '5px solid #0B1120' }}>
          <Img src={staticFile('assets/host_avatar.jpg')} style={{ width: '100%', height: '100%', objectFit: 'cover', objectPosition: '50% 22%' }} />
        </div>
      </div>

      {/* Punchline speech bubble card */}
      <div
        style={{
          marginTop: 58,
          maxWidth: 880,
          width: '84%',
          padding: '44px 42px',
          borderRadius: 30,
          backgroundColor: 'rgba(15,23,42,0.94)',
          border: `4px solid ${theme.accentPrimary}`,
          boxShadow: `0 24px 60px rgba(0,0,0,0.55)`,
          textAlign: 'center',
          transform: `scale(${cardPop.toFixed(3)}) rotate(${local < 8 ? '-1.5deg' : '0deg'})`,
        }}
      >
        <div style={{ fontFamily: "'Instrument Serif', serif", fontStyle: 'italic', fontSize: 112, lineHeight: 0.4, color: theme.accentPrimary, marginBottom: 16 }}>
          “
        </div>
        <div style={{ fontFamily: theme.headlineFont, fontWeight: 900, fontSize: 52, lineHeight: 1.15, color: '#FFFFFF', letterSpacing: '-0.02em' }}>
          {quoteText}
        </div>
        {subText && subText !== quoteText && (
          <div style={{ marginTop: 18, fontFamily: "'JetBrains Mono', monospace", fontSize: 22, fontWeight: 700, color: '#FDE047' }}>
            {subText}
          </div>
        )}
      </div>
    </AbsoluteFill>
  );
};

export const MultiStyleReels: React.FC<{ styleOverride?: StyleId }> = ({ styleOverride }) => {
  const frame = useCurrentFrame();
  const job = defaultJob;
  const activeStyle: StyleId = styleOverride || job.style || 'saas_editorial';
  const theme = THEMES[activeStyle] || saasEditorialTheme;

  const [fontHandle] = useState(() => delayRender('Loading bundled WOFF2 fonts'));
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
        console.error('Font load error:', e);
      } finally {
        continueRender(fontHandle);
      }
    };
    loadFonts();
  }, [fontHandle]);

  const scene = getSceneAtFrame(job, frame);
  const idx = job.scenes.findIndex((s) => s.id === scene.id);
  const prev = idx > 0 ? job.scenes[idx - 1] : null;
  const local = Math.max(0, frame - scene.startFrame);
  const dur = Math.max(12, scene.endFrame - scene.startFrame);

  const layout: LayoutId = scene.cardType === 'outro_cta' ? 'classic' : (scene.layout || 'classic');
  const transition: TransitionId = scene.transition || (idx === 0 ? 'slam_zoom' : 'zoom_through');

  const targetDark = scene.mode === 'dark' ? 1 : 0;
  const prevDark = prev ? (prev.mode === 'dark' ? 1 : 0) : targetDark;
  const darkBlend =
    prevDark === targetDark
      ? targetDark
      : interpolate(frame, [scene.startFrame, scene.startFrame + 8], [prevDark, targetDark], {
          extrapolateLeft: 'clamp',
          extrapolateRight: 'clamp',
          easing: Easing.inOut(Easing.cubic),
        });

  const sceneExit = idx === job.scenes.length - 1 ? 1 : interpolate(frame, [scene.endFrame - 4, scene.endFrame], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const tr = getTransitionTransform(transition, local, dur);
  const hlPunch = getHighlightPunch(job, frame);
  const sceneOpacity = Math.min(tr.opacity, sceneExit);
  const audioLevel = job.audioEnvelope[Math.min(Math.max(0, frame), job.audioEnvelope.length - 1)] ?? 0;

  const isOutro = scene.pip === 'outro-full';
  const showCornerPip = !isOutro && scene.pip !== 'none' && layout !== 'spotlight_impact' && layout !== 'split_screen' && layout !== 'kinetic_quote';
  const showClassicHeader = !isOutro && layout !== 'spotlight_impact' && layout !== 'split_screen' && layout !== 'kinetic_quote';
  const showClassicCard = layout === 'classic' || layout === 'alert_banner' || isOutro;
  const subTopPct =
    isOutro
      ? 56.5
      : layout === 'spotlight_impact'
        ? 72.5
        : layout === 'split_screen'
          ? 7.5
          : layout === 'kinetic_quote'
            ? 77.5
            : layout === 'alert_banner'
              ? 13.5
              : scene.pip === 'hook-square'
                ? 11.2
                : 12.2;

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#050912' }}>
      {job.audioFile && <Audio src={staticFile(job.audioFile)} />}

      {activeStyle === 'saas_editorial' && <SaasBackdrop darkBlend={darkBlend} />}
      {activeStyle === 'neo_brutalist' && <BrutalistBackdrop darkBlend={darkBlend} />}
      {activeStyle === 'dark_terminal' && <TerminalBackdrop darkBlend={darkBlend} />}

      {isOutro && (
        <WaveAuraPresenter pip={scene.pip} sceneStartFrame={scene.startFrame} audioLevel={audioLevel} theme={theme} />
      )}

      {/* Animated scene container with dynamic transition + highlight-word camera punch */}
      <AbsoluteFill
        style={{
          zIndex: 20,
          opacity: sceneOpacity,
          transform: `${tr.transform} scale(${hlPunch.toFixed(4)})`,
          filter: tr.glitchPx > 1 ? `drop-shadow(${tr.glitchPx.toFixed(1)}px 0 0 rgba(255,0,80,0.75)) drop-shadow(-${tr.glitchPx.toFixed(1)}px 0 0 rgba(0,255,220,0.75))` : 'none',
        }}
      >
        {layout === 'spotlight_impact' && <SpotlightImpactScene scene={scene} theme={theme} local={local} />}
        {layout === 'split_screen' && <SplitScreenScene scene={scene} theme={theme} local={local} />}
        {layout === 'kinetic_quote' && <KineticQuoteScene scene={scene} theme={theme} audioLevel={audioLevel} local={local} />}
        {layout === 'alert_banner' && <AlertTickerChrome local={local} label={scene.headline || 'UPDATE PENTING'} />}

        <KineticSubtitle
          words={job.words}
          sceneId={scene.id}
          mode={layout === 'spotlight_impact' || layout === 'split_screen' || layout === 'kinetic_quote' ? 'dark' : scene.mode}
          theme={theme}
          topPercent={subTopPct}
        />

        {showClassicHeader && (
          <ChapterHeader
            eyebrow={scene.eyebrow}
            serifLead={scene.serifLead}
            headline={scene.headline}
            subPill={scene.subPill}
            mode={scene.mode}
            theme={theme}
            sceneStartFrame={scene.startFrame}
            topPercent={layout === 'alert_banner' ? 24.5 : scene.pip === 'hook-square' ? 21.8 : 22.8}
          />
        )}

        {showClassicCard && (
          <UniversalCard scene={scene} theme={theme} clickFrames={job.clickFrames} brandHandle={job.brandHandle} />
        )}
      </AbsoluteFill>

      {showCornerPip && (
        <WaveAuraPresenter pip={scene.pip} sceneStartFrame={scene.startFrame} audioLevel={audioLevel} theme={theme} />
      )}

      {/* White/accent impact flash on slam_zoom & glitch_cut */}
      {tr.flashOpacity > 0.02 && (
        <AbsoluteFill style={{ backgroundColor: '#FFFFFF', opacity: tr.flashOpacity, pointerEvents: 'none', zIndex: 45 }} />
      )}

      {!isOutro && layout !== 'alert_banner' && layout !== 'split_screen' && (
        <div
          style={{
            position: 'absolute',
            top: 84,
            left: '50%',
            transform: 'translateX(-50%)',
            padding: '7px 18px',
            borderRadius: activeStyle === 'neo_brutalist' ? 8 : 999,
            backgroundColor: activeStyle === 'neo_brutalist' ? '#0F172A' : scene.mode === 'dark' || activeStyle === 'dark_terminal' || layout === 'spotlight_impact' || layout === 'kinetic_quote' ? 'rgba(255,255,255,0.12)' : 'rgba(15,23,42,0.08)',
            border: activeStyle === 'neo_brutalist' ? '2.5px solid #FDE047' : '1px solid rgba(255,255,255,0.18)',
            fontFamily: "'JetBrains Mono', monospace",
            fontSize: 17,
            fontWeight: 700,
            color: activeStyle === 'neo_brutalist' ? '#FDE047' : scene.mode === 'dark' || activeStyle === 'dark_terminal' || layout === 'spotlight_impact' || layout === 'kinetic_quote' ? '#E2E8F0' : '#1E293B',
            zIndex: 35,
          }}
        >
          {job.brandHandle}
        </div>
      )}
    </AbsoluteFill>
  );
};
