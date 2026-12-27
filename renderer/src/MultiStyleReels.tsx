import React, { useEffect, useState } from 'react';
import {
  AbsoluteFill,
  Audio,
  continueRender,
  delayRender,
  Easing,
  interpolate,
  staticFile,
  useCurrentFrame,
} from 'remotion';
import './styles/base.css';
import jobRaw from './data/render_job.json';
import type { RenderJob, SceneSpec, StyleId, ThemeTokens } from './types';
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

  const targetDark = scene.mode === 'dark' ? 1 : 0;
  const prevDark = prev ? (prev.mode === 'dark' ? 1 : 0) : targetDark;
  const darkBlend = prevDark === targetDark ? targetDark : interpolate(frame, [scene.startFrame, scene.startFrame + 10], [prevDark, targetDark], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.inOut(Easing.cubic) });

  const sceneEnter = interpolate(frame, [scene.startFrame, scene.startFrame + 8], [0, 1], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.out(Easing.cubic) });
  const sceneExit = idx === job.scenes.length - 1 ? 1 : interpolate(frame, [scene.endFrame - 6, scene.endFrame], [1, 0], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
  const sceneOpacity = Math.min(sceneEnter, sceneExit);
  const audioLevel = job.audioEnvelope[Math.min(Math.max(0, frame), job.audioEnvelope.length - 1)] ?? 0;

  return (
    <AbsoluteFill style={{ overflow: 'hidden', backgroundColor: '#050912' }}>
      {job.audioFile && <Audio src={staticFile(job.audioFile)} />}

      {activeStyle === 'saas_editorial' && <SaasBackdrop darkBlend={darkBlend} />}
      {activeStyle === 'neo_brutalist' && <BrutalistBackdrop darkBlend={darkBlend} />}
      {activeStyle === 'dark_terminal' && <TerminalBackdrop darkBlend={darkBlend} />}

      {scene.pip === 'outro-full' && (
        <WaveAuraPresenter pip={scene.pip} sceneStartFrame={scene.startFrame} audioLevel={audioLevel} theme={theme} />
      )}

      <AbsoluteFill style={{ zIndex: 20, opacity: sceneOpacity, transform: `translateY(${interpolate(sceneEnter, [0, 1], [12, 0])}px)` }}>
        <KineticSubtitle
          words={job.words}
          sceneId={scene.id}
          mode={scene.mode}
          theme={theme}
          topPercent={scene.pip === 'outro-full' ? 56.5 : scene.pip === 'hook-square' ? 11.2 : 12.2}
        />
        {scene.pip !== 'outro-full' && (
          <ChapterHeader
            eyebrow={scene.eyebrow}
            serifLead={scene.serifLead}
            headline={scene.headline}
            subPill={scene.subPill}
            mode={scene.mode}
            theme={theme}
            sceneStartFrame={scene.startFrame}
            topPercent={scene.pip === 'hook-square' ? 21.8 : 22.8}
          />
        )}
        <UniversalCard scene={scene} theme={theme} clickFrames={job.clickFrames} brandHandle={job.brandHandle} />
      </AbsoluteFill>

      {scene.pip !== 'outro-full' && scene.pip !== 'none' && (
        <WaveAuraPresenter pip={scene.pip} sceneStartFrame={scene.startFrame} audioLevel={audioLevel} theme={theme} />
      )}

      {scene.pip !== 'outro-full' && (
        <div
          style={{
            position: 'absolute',
            top: 84,
            left: '50%',
            transform: 'translateX(-50%)',
            padding: '7px 18px',
            borderRadius: activeStyle === 'neo_brutalist' ? 8 : 999,
            backgroundColor: activeStyle === 'neo_brutalist' ? '#0F172A' : scene.mode === 'dark' || activeStyle === 'dark_terminal' ? 'rgba(255,255,255,0.10)' : 'rgba(15,23,42,0.08)',
            border: activeStyle === 'neo_brutalist' ? '2.5px solid #FDE047' : '1px solid rgba(255,255,255,0.14)',
            fontFamily: "'JetBrains Mono', monospace",
            fontSize: 17,
            fontWeight: 700,
            color: activeStyle === 'neo_brutalist' ? '#FDE047' : scene.mode === 'dark' || activeStyle === 'dark_terminal' ? '#E2E8F0' : '#1E293B',
            zIndex: 35,
          }}
        >
          {job.brandHandle}
        </div>
      )}
    </AbsoluteFill>
  );
};
