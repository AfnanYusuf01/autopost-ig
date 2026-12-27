import React, { useMemo } from 'react';
import { Easing, interpolate, useCurrentFrame } from 'remotion';
import type { ThemeTokens, WordTiming } from '../types';

interface KineticSubtitleProps {
  words: WordTiming[];
  sceneId: string;
  mode: 'light' | 'dark';
  theme: ThemeTokens;
  topPercent?: number;
}

interface WordChunk {
  words: WordTiming[];
  startFrame: number;
  endFrame: number;
}

function buildChunks(words: WordTiming[]): WordChunk[] {
  const chunks: WordChunk[] = [];
  let buf: WordTiming[] = [];
  const flush = () => {
    if (!buf.length) return;
    chunks.push({ words: buf, startFrame: buf[0].startFrame, endFrame: buf[buf.length - 1].endFrame });
    buf = [];
  };
  for (const w of words) {
    if (buf.length > 0 && (buf[0].lineId !== w.lineId || buf[0].sceneId !== w.sceneId || buf.length >= 5)) {
      flush();
    }
    buf.push(w);
    const charLen = buf.reduce((s, x) => s + x.word.length + 1, 0);
    if (buf.length >= 5 || (/[,?.!]$/.test(w.word) && buf.length >= 3) || charLen >= 34) {
      flush();
    }
  }
  flush();
  return chunks;
}

function groupByHighlight(words: WordTiming[]) {
  const out: { highlight: boolean; words: WordTiming[] }[] = [];
  for (const w of words) {
    const prev = out[out.length - 1];
    if (prev && prev.highlight === w.highlight) prev.words.push(w);
    else out.push({ highlight: w.highlight, words: [w] });
  }
  return out;
}

const CornerHandle: React.FC<{ style: React.CSSProperties; color: string }> = ({ style, color }) => (
  <span
    style={{
      position: 'absolute',
      width: 10,
      height: 10,
      backgroundColor: '#FFFFFF',
      border: `2.2px solid ${color}`,
      borderRadius: 1.5,
      boxSizing: 'border-box',
      boxShadow: '0 1px 3px rgba(15,23,42,0.28)',
      ...style,
    }}
  />
);

export const KineticSubtitle: React.FC<KineticSubtitleProps> = ({
  words,
  sceneId,
  mode,
  theme,
  topPercent = 12.2,
}) => {
  const frame = useCurrentFrame();
  const chunks = useMemo(() => buildChunks(words), [words]);
  const sceneChunks = useMemo(() => chunks.filter((c) => c.words[0].sceneId === sceneId), [chunks, sceneId]);

  let active: WordChunk | null = null;
  for (let i = 0; i < sceneChunks.length; i++) {
    const c = sceneChunks[i];
    const next = sceneChunks[i + 1];
    const holdEnd = next ? next.startFrame : c.endFrame + 22;
    if (frame >= c.startFrame - 2 && frame < holdEnd) {
      active = c;
      break;
    }
  }
  if (!active) return null;

  const isDark = theme.id === 'dark_terminal' ? true : mode === 'dark';
  const baseColor = isDark ? theme.textPrimaryDark : theme.textPrimaryLight;
  const groups = groupByHighlight(active.words);

  const renderWord = (w: WordTiming) => {
    const progress = interpolate(frame, [w.startFrame - 2, w.startFrame + 6], [0, 1], {
      extrapolateLeft: 'clamp',
      extrapolateRight: 'clamp',
      easing: Easing.out(Easing.cubic),
    });
    const blurPx = interpolate(progress, [0, 1], [10, 0]);
    const opacity = interpolate(progress, [0, 1], [0.18, 1]);
    const ty = interpolate(progress, [0, 1], [6, 0]);
    return (
      <span
        key={`${w.lineId}-${w.startFrame}-${w.word}`}
        style={{
          display: 'inline-block',
          filter: blurPx > 0.2 ? `blur(${blurPx.toFixed(1)}px)` : 'none',
          opacity,
          transform: `translateY(${ty.toFixed(1)}px)`,
          marginRight: '0.24em',
        }}
      >
        {w.word}
      </span>
    );
  };

  return (
    <div style={{ position: 'absolute', top: `${topPercent}%`, left: 72, right: 72, display: 'flex', justifyContent: 'center', zIndex: 30, pointerEvents: 'none' }}>
      <div
        style={{
          maxWidth: 920,
          textAlign: 'center',
          fontFamily: "'Plus Jakarta Sans', sans-serif",
          fontWeight: 700,
          fontSize: 46,
          lineHeight: 1.32,
          letterSpacing: '-0.02em',
          color: baseColor,
          textShadow: theme.id === 'saas_editorial' ? (isDark ? '0 2px 18px rgba(0,0,0,0.48)' : '0 2px 12px rgba(255,255,255,0.65)') : 'none',
        }}
      >
        {groups.map((grp, gi) => {
          if (!grp.highlight) {
            return <React.Fragment key={gi}>{grp.words.map((w) => renderWord(w))}</React.Fragment>;
          }

          const boxProg = interpolate(frame, [grp.words[0].startFrame - 2, grp.words[0].startFrame + 6], [0, 1], {
            extrapolateLeft: 'clamp',
            extrapolateRight: 'clamp',
            easing: Easing.out(Easing.back(1.4)),
          });

          const text = grp.words.map((w) => w.word).join(' ');

          if (theme.id === 'neo_brutalist') {
            return (
              <span
                key={gi}
                style={{
                  display: 'inline-block',
                  padding: '2px 14px 4px',
                  marginLeft: 2,
                  marginRight: 10,
                  backgroundColor: '#FDE047',
                  color: '#0F172A',
                  fontWeight: 800,
                  border: '3px solid #0F172A',
                  borderRadius: 8,
                  boxShadow: '4px 4px 0 #0F172A',
                  transform: `rotate(-1.2deg) scale(${interpolate(boxProg, [0, 1], [0.9, 1]).toFixed(3)})`,
                  opacity: boxProg,
                }}
              >
                {text}
              </span>
            );
          }

          if (theme.id === 'dark_terminal') {
            return (
              <span
                key={gi}
                style={{
                  display: 'inline-block',
                  padding: '2px 14px 4px',
                  marginLeft: 2,
                  marginRight: 10,
                  fontFamily: "'JetBrains Mono', monospace",
                  fontSize: 40,
                  backgroundColor: 'rgba(16,185,129,0.22)',
                  border: '2px solid #10B981',
                  borderRadius: 8,
                  color: '#6EE7B7',
                  fontWeight: 700,
                  boxShadow: '0 0 18px rgba(16,185,129,0.28)',
                  transform: `scale(${interpolate(boxProg, [0, 1], [0.92, 1]).toFixed(3)})`,
                  opacity: boxProg,
                }}
              >
                {text}
                <span style={{ opacity: Math.floor(frame / 8) % 2 === 0 ? 1 : 0, color: '#38BDF8' }}>_</span>
              </span>
            );
          }

          // saas_editorial Figma blue selection bounding box
          return (
            <span
              key={gi}
              style={{
                position: 'relative',
                display: 'inline-block',
                padding: '2px 14px 4px 14px',
                marginLeft: 2,
                marginRight: 10,
                backgroundColor: isDark ? `rgba(79,107,255,${(0.36 * boxProg).toFixed(2)})` : `rgba(79,107,255,${(0.22 * boxProg).toFixed(2)})`,
                border: `2.5px solid rgba(79,107,255,${boxProg.toFixed(2)})`,
                borderRadius: 3,
                color: isDark ? '#FFFFFF' : '#0F172A',
                fontWeight: 800,
                transform: `scale(${interpolate(boxProg, [0, 1], [0.94, 1]).toFixed(3)})`,
              }}
            >
              {boxProg > 0.15 && (
                <>
                  <CornerHandle color="#4F6BFF" style={{ top: -6, left: -6, opacity: boxProg }} />
                  <CornerHandle color="#4F6BFF" style={{ top: -6, right: -6, opacity: boxProg }} />
                  <CornerHandle color="#4F6BFF" style={{ bottom: -6, left: -6, opacity: boxProg }} />
                  <CornerHandle color="#4F6BFF" style={{ bottom: -6, right: -6, opacity: boxProg }} />
                </>
              )}
              {text}
            </span>
          );
        })}
      </div>
    </div>
  );
};
