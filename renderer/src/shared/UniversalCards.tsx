import React from 'react';
import { Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import type { SceneSpec, ThemeTokens } from '../types';

interface UniversalCardProps {
  scene: SceneSpec;
  theme: ThemeTokens;
  clickFrames: number[];
  brandHandle: string;
}

export const UniversalCard: React.FC<UniversalCardProps> = ({
  scene,
  theme,
  clickFrames,
  brandHandle,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const local = Math.max(0, frame - scene.startFrame);
  const dur = Math.max(1, scene.endFrame - scene.startFrame);
  const isDark = theme.id === 'dark_terminal' ? true : scene.mode === 'dark';

  const cardBg = isDark ? theme.cardBgDark : theme.cardBgLight;
  const cardBorder = isDark ? theme.cardBorderDark : theme.cardBorderLight;
  const cardShadow = isDark ? theme.cardShadowDark : theme.cardShadowLight;
  const txt = isDark ? theme.textPrimaryDark : theme.textPrimaryLight;
  const muted = isDark ? theme.textMutedDark : theme.textMutedLight;
  const data = scene.cardData || {};

  const enter = spring({ frame: local, fps, config: { damping: 16, stiffness: 170 } });

  const shellStyle: React.CSSProperties = {
    width: '100%',
    maxWidth: 900,
    borderRadius: theme.cardRadius,
    backgroundColor: cardBg,
    border: cardBorder,
    boxShadow: cardShadow,
    overflow: 'hidden',
    opacity: enter,
    transform: `translateY(${interpolate(enter, [0, 1], [30, 0])}px)`,
  };

  if (scene.cardType === 'vs_compare') {
    const left = data.left || { icon: '💳', title: 'Cara Lama', badge: 'Mahal' };
    const right = data.right || { icon: '⚡', title: 'Cara Baru', badge: 'Gratis ✓' };
    const lIn = spring({ frame: Math.max(0, local - 4), fps, config: { damping: 14, stiffness: 160 } });
    const rIn = spring({ frame: Math.max(0, local - 12), fps, config: { damping: 14, stiffness: 160 } });

    return (
      <div style={{ position: 'absolute', top: '44%', left: 0, right: 0, display: 'flex', justifyContent: 'center', alignItems: 'center', gap: 26, zIndex: 22 }}>
        <div style={{ width: 320, padding: '26px 24px', borderRadius: theme.cardRadius, backgroundColor: cardBg, border: `3px solid ${theme.negative}`, boxShadow: theme.isHardShadow ? `8px 8px 0 ${theme.negative}` : '0 22px 46px rgba(0,0,0,0.34)', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14, opacity: lIn, transform: `translateX(${interpolate(lIn, [0, 1], [-40, 0])}px) rotate(-2deg)` }}>
          <div style={{ fontSize: 52 }}>{left.icon}</div>
          <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 27, color: txt, textAlign: 'center' }}>{left.title}</div>
          <div style={{ padding: '6px 16px', borderRadius: 999, backgroundColor: `${theme.negative}24`, border: `1.5px solid ${theme.negative}`, fontFamily: "'JetBrains Mono', monospace", fontSize: 18, fontWeight: 700, color: theme.negative }}>{left.badge}</div>
        </div>

        <div style={{ width: 72, height: 72, borderRadius: theme.id === 'neo_brutalist' ? 14 : '50%', background: theme.accentGradient, border: theme.isHardShadow ? '4px solid #0F172A' : 'none', boxShadow: theme.isHardShadow ? '5px 5px 0 #0F172A' : '0 10px 26px rgba(0,0,0,0.3)', display: 'flex', alignItems: 'center', justifyContent: 'center', fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 900, fontSize: 26, color: '#0F172A' }}>
          VS
        </div>

        <div style={{ width: 320, padding: '26px 24px', borderRadius: theme.cardRadius, backgroundColor: cardBg, border: `3px solid ${theme.accentPrimary}`, boxShadow: theme.isHardShadow ? `8px 8px 0 ${theme.accentPrimary}` : '0 22px 46px rgba(0,0,0,0.34)', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 14, opacity: rIn, transform: `translateX(${interpolate(rIn, [0, 1], [40, 0])}px) rotate(2deg)` }}>
          <div style={{ fontSize: 52 }}>{right.icon}</div>
          <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 27, color: txt, textAlign: 'center' }}>{right.title}</div>
          <div style={{ padding: '6px 16px', borderRadius: 999, backgroundColor: `${theme.positive}24`, border: `1.5px solid ${theme.positive}`, fontFamily: "'JetBrains Mono', monospace", fontSize: 18, fontWeight: 700, color: theme.positive }}>{right.badge}</div>
        </div>
      </div>
    );
  }

  if (scene.cardType === 'list_checklist') {
    const items: any[] = Array.isArray(data.items) ? data.items.slice(0, 5) : [];
    return (
      <div style={{ position: 'absolute', top: '42%', left: 68, right: 68, display: 'flex', flexDirection: 'column', alignItems: 'center', zIndex: 22 }}>
        <div style={shellStyle}>
          {data.title && (
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '18px 26px', borderBottom: `1.5px solid ${isDark ? 'rgba(255,255,255,0.12)' : 'rgba(15,23,42,0.10)'}` }}>
              <span style={{ fontFamily: theme.id === 'dark_terminal' ? "'JetBrains Mono', monospace" : "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 24, color: txt }}>{data.title}</span>
              <span style={{ padding: '5px 14px', borderRadius: 999, backgroundColor: `${theme.positive}24`, fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, fontSize: 15, color: theme.positive }}>{items.length}/{items.length} ✓</span>
            </div>
          )}
          {items.map((it, idx) => {
            const pop = spring({ frame: Math.max(0, local - Math.floor(dur * (0.12 + idx * 0.14))), fps, config: { damping: 15, stiffness: 200 } });
            return (
              <div key={idx} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '18px 26px', borderBottom: idx < items.length - 1 ? `1px solid ${isDark ? 'rgba(255,255,255,0.08)' : 'rgba(15,23,42,0.08)'}` : 'none', opacity: pop, transform: `translateX(${interpolate(pop, [0, 1], [-20, 0])}px)` }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                  <span style={{ fontSize: 26 }}>{it.icon || '⚡'}</span>
                  <div>
                    <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 23, color: txt }}>{it.label}</div>
                    {it.sub && <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 15, color: muted }}>{it.sub}</div>}
                  </div>
                </div>
                {it.badge && (
                  <span style={{ padding: '6px 14px', borderRadius: 999, backgroundColor: `${theme.positive}22`, border: `1.5px solid ${theme.positive}`, fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, fontSize: 16, color: theme.positive }}>{it.badge}</span>
                )}
              </div>
            );
          })}
        </div>
        {data.ctaPill && (
          <div style={{ marginTop: 24, padding: '12px 32px', borderRadius: theme.id === 'neo_brutalist' ? 12 : 999, background: theme.accentGradient, border: theme.isHardShadow ? '3px solid #0F172A' : 'none', boxShadow: theme.isHardShadow ? '5px 5px 0 #0F172A' : '0 12px 28px rgba(0,0,0,0.3)', fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 22, color: theme.id === 'dark_terminal' ? '#050912' : '#FFFFFF' }}>
            {data.ctaPill}
          </div>
        )}
      </div>
    );
  }

  if (scene.cardType === 'flow_nodes') {
    const hub = data.hub || 'Trigger';
    const nodes: any[] = Array.isArray(data.nodes) ? data.nodes.slice(0, 3) : [];
    const dashOffset = -local * 2.4;
    return (
      <div style={{ position: 'absolute', top: '42%', left: 60, right: 60, display: 'flex', flexDirection: 'column', alignItems: 'center', zIndex: 22 }}>
        <div style={{ padding: '20px 38px', borderRadius: theme.cardRadius, background: theme.accentGradient, border: theme.isHardShadow ? '4px solid #0F172A' : '2px solid rgba(255,255,255,0.45)', boxShadow: theme.isHardShadow ? '8px 8px 0 #0F172A' : '0 18px 42px rgba(0,0,0,0.3)', fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 28, color: theme.id === 'dark_terminal' ? '#050912' : '#FFFFFF' }}>
          {hub}
        </div>
        <svg width="860" height="100" viewBox="0 0 860 100">
          <path d="M 430 0 C 430 50, 145 36, 145 96" fill="none" stroke={theme.accentPrimary} strokeWidth="4" strokeDasharray="10 8" strokeDashoffset={dashOffset} />
          <path d="M 430 0 L 430 96" fill="none" stroke={theme.accentSecondary} strokeWidth="4" strokeDasharray="10 8" strokeDashoffset={dashOffset} />
          <path d="M 430 0 C 430 50, 715 36, 715 96" fill="none" stroke={theme.positive} strokeWidth="4" strokeDasharray="10 8" strokeDashoffset={dashOffset} />
        </svg>
        <div style={{ display: 'grid', gridTemplateColumns: `repeat(${Math.max(1, nodes.length)}, 1fr)`, gap: 18, width: '100%', maxWidth: 920 }}>
          {nodes.map((n, i) => {
            const pop = spring({ frame: Math.max(0, local - Math.floor(dur * (0.28 + i * 0.16))), fps, config: { damping: 14, stiffness: 190 } });
            return (
              <div key={i} style={{ padding: '24px 18px', borderRadius: theme.cardRadius, backgroundColor: cardBg, border: cardBorder, boxShadow: cardShadow, textAlign: 'center', opacity: pop, transform: `translateY(${interpolate(pop, [0, 1], [22, 0])}px)` }}>
                <div style={{ fontSize: 38, marginBottom: 8 }}>{n.icon || '★'}</div>
                <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 23, color: txt }}>{n.label}</div>
                {n.sub && <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 15, color: muted, marginTop: 4 }}>{n.sub}</div>}
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  if (scene.cardType === 'click_steps') {
    const steps: any[] = Array.isArray(data.steps) ? data.steps.slice(0, 3) : [
      { title: 'Langkah 1', sub: 'siapkan' },
      { title: 'Langkah 2', sub: 'atur' },
      { title: 'Langkah 3', sub: 'jalankan' },
    ];
    const cf = clickFrames.length >= 3
      ? clickFrames.slice(0, 3).map((f) => f - scene.startFrame)
      : [Math.floor(dur * 0.36), Math.floor(dur * 0.58), Math.floor(dur * 0.78)];
    const rowYs = [166, 276, 386];
    const cursorY = interpolate(local, [0, Math.max(8, cf[0] - 8), cf[0] + 10, Math.max(cf[0] + 16, cf[1] - 6), cf[1] + 10, Math.max(cf[1] + 16, cf[2] - 6)], [125, rowYs[0], rowYs[0], rowYs[1], rowYs[1], rowYs[2]], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.inOut(Easing.cubic) });

    return (
      <div style={{ position: 'absolute', top: '42%', left: 72, right: 72, display: 'flex', justifyContent: 'center', zIndex: 22 }}>
        <div style={{ ...shellStyle, position: 'relative', padding: '28px 30px 32px' }}>
          <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 28, color: txt, marginBottom: 22 }}>
            {data.title || '3 Klik Selesai'}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {steps.map((s, idx) => {
              const clicked = local >= cf[idx] + 2;
              return (
                <div key={idx} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '20px 22px', borderRadius: 16, backgroundColor: clicked ? `${theme.positive}1E` : isDark ? 'rgba(255,255,255,0.05)' : '#F8FAFC', border: `2px solid ${clicked ? theme.positive : isDark ? 'rgba(255,255,255,0.14)' : '#CBD5E1'}` }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
                    <div style={{ width: 42, height: 42, borderRadius: '50%', backgroundColor: clicked ? theme.positive : theme.accentPrimary, color: '#FFF', fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 21, display: 'flex', alignItems: 'center', justifyContent: 'center' }}>{clicked ? '✓' : idx + 1}</div>
                    <div>
                      <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 23, color: txt }}>{s.title}</div>
                      <div style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 15, color: muted }}>{s.sub}</div>
                    </div>
                  </div>
                  <div style={{ minWidth: 118, padding: '11px 22px', borderRadius: 999, backgroundColor: clicked ? theme.positive : '#0F172A', color: '#FFF', fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 19, textAlign: 'center' }}>
                    {clicked ? '✓ Aktif' : 'Klik'}
                  </div>
                </div>
              );
            })}
          </div>
          <svg width="50" height="50" viewBox="0 0 28 28" style={{ position: 'absolute', left: 752, top: cursorY, filter: 'drop-shadow(0 8px 12px rgba(0,0,0,0.3))', pointerEvents: 'none' }}>
            <path d="M 5 3 L 22 13 L 14 15.2 L 10.2 23 Z" fill="#0F172A" stroke="#FFFFFF" strokeWidth="2.2" strokeLinejoin="round" />
          </svg>
        </div>
      </div>
    );
  }

  if (scene.cardType === 'bar_leaderboard') {
    const rows: any[] = Array.isArray(data.rows) ? data.rows.slice(0, 5) : [];
    return (
      <div style={{ position: 'absolute', top: '42%', left: 60, right: 60, display: 'flex', justifyContent: 'center', zIndex: 22 }}>
        <div style={{ ...shellStyle, padding: '26px 28px' }}>
          <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 25, color: txt, marginBottom: 20 }}>
            {data.title || 'Ranking Viral'}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {rows.map((r, i) => {
              const showAt = Math.floor(dur * (0.12 + i * 0.13));
              const w = interpolate(local, [showAt, showAt + 18], [0, Number(r.pct ?? 75)], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' });
              return (
                <div key={i} style={{ display: 'flex', alignItems: 'center', gap: 14 }}>
                  <div style={{ width: 255, fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, fontSize: 18, color: txt, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{r.label}</div>
                  <div style={{ flex: 1, height: 14, borderRadius: 999, backgroundColor: isDark ? 'rgba(255,255,255,0.1)' : '#E2E8F0', overflow: 'hidden' }}>
                    <div style={{ width: `${w}%`, height: '100%', borderRadius: 999, background: theme.accentGradient }} />
                  </div>
                  <div style={{ width: 96, textAlign: 'right', fontFamily: "'JetBrains Mono', monospace", fontWeight: 800, fontSize: 18, color: theme.accentPrimary }}>{r.value}</div>
                </div>
              );
            })}
          </div>
        </div>
      </div>
    );
  }

  if (scene.cardType === 'code_or_quote') {
    const lines: string[] = Array.isArray(data.lines) ? data.lines : [String(data.text || 'npm run viral')];
    return (
      <div style={{ position: 'absolute', top: '43%', left: 68, right: 68, display: 'flex', justifyContent: 'center', zIndex: 22 }}>
        <div style={{ ...shellStyle, backgroundColor: '#0B1120', border: `2px solid ${theme.accentPrimary}`, padding: '26px 30px' }}>
          <div style={{ display: 'flex', gap: 8, marginBottom: 18 }}>
            <span style={{ width: 12, height: 12, borderRadius: '50%', background: '#EF4444' }} />
            <span style={{ width: 12, height: 12, borderRadius: '50%', background: '#F59E0B' }} />
            <span style={{ width: 12, height: 12, borderRadius: '50%', background: '#22C55E' }} />
            <span style={{ marginLeft: 10, fontFamily: "'JetBrains Mono', monospace", fontSize: 15, color: '#94A3B8' }}>{data.title || 'terminal.sh'}</span>
          </div>
          {lines.map((ln, idx) => {
            const vis = local >= idx * 10;
            return (
              <div key={idx} style={{ fontFamily: "'JetBrains Mono', monospace", fontSize: 23, lineHeight: 1.75, color: ln.startsWith('$') || ln.startsWith('#') ? '#34D399' : '#F8FAFC', opacity: vis ? 1 : 0 }}>
                {ln}
              </div>
            );
          })}
        </div>
      </div>
    );
  }

  if (scene.cardType === 'big_metric') {
    const val = String(data.value || '100%');
    const caption = String(data.caption || 'terbukti & gratis');
    return (
      <div style={{ position: 'absolute', top: '43%', left: 48, right: 48, display: 'flex', flexDirection: 'column', alignItems: 'center', zIndex: 22 }}>
        <div style={{ fontFamily: theme.headlineFont, fontWeight: 800, fontSize: 148, lineHeight: 0.98, letterSpacing: '-0.04em', background: theme.accentGradient, WebkitBackgroundClip: 'text', WebkitTextFillColor: 'transparent', filter: theme.isHardShadow ? 'drop-shadow(6px 6px 0 #0F172A)' : 'drop-shadow(0 12px 32px rgba(0,0,0,0.3))', transform: `scale(${interpolate(enter, [0, 1], [0.8, 1])})` }}>
          {val}
        </div>
        <div style={{ marginTop: 26, padding: '12px 30px', borderRadius: theme.id === 'neo_brutalist' ? 12 : 999, backgroundColor: isDark ? theme.subPillBgDark : theme.subPillBgLight, border: theme.isHardShadow ? '3px solid #0F172A' : `1.5px solid ${theme.accentPrimary}66`, fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, fontSize: 23, color: isDark ? theme.subPillTextDark : theme.subPillTextLight }}>
          {caption}
        </div>
      </div>
    );
  }

  // outro_cta
  const keyword = String(data.keyword || 'INFO');
  const dmSentText = String(data.dmSentText || 'Link terkirim ke DM ✓');
  const sent = local >= Math.floor(dur * 0.56);
  const dotPhase = Math.floor(local / 6) % 3;
  return (
    <div style={{ position: 'absolute', bottom: 145, left: 72, right: 72, display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 20, zIndex: 28 }}>
      <div style={{ width: '100%', maxWidth: 780, borderRadius: theme.cardRadius, backgroundColor: '#FFFFFF', border: theme.isHardShadow ? '4px solid #0F172A' : 'none', boxShadow: theme.isHardShadow ? '8px 8px 0 #0F172A' : '0 22px 54px rgba(0,0,0,0.42)', padding: '22px 28px', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 18 }}>
          <div style={{ width: 58, height: 58, borderRadius: '50%', background: theme.accentGradient, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 28 }}>🧑‍💻</div>
          <div>
            <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 600, fontSize: 18, color: '#64748B', marginBottom: 6 }}>kamu · baru saja</div>
            <span style={{ display: 'inline-block', padding: '6px 18px', borderRadius: 10, backgroundColor: '#0F172A', fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, fontSize: 23, color: '#FFFFFF' }}>{keyword}</span>
          </div>
        </div>
        <div style={{ fontSize: 36 }}>❤️</div>
      </div>
      <div style={{ width: '100%', maxWidth: 780, borderRadius: theme.cardRadius, backgroundColor: 'rgba(11,17,32,0.92)', border: `2px solid ${theme.accentPrimary}`, padding: '20px 28px', display: 'flex', alignItems: 'center', gap: 18 }}>
        <div style={{ width: 54, height: 54, borderRadius: '50%', backgroundColor: theme.accentPrimary, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 24 }}>📩</div>
        <div>
          <div style={{ fontFamily: "'JetBrains Mono', monospace", fontWeight: 700, fontSize: 17, color: theme.accentSecondary }}>{brandHandle} · DM</div>
          <div style={{ fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 700, fontSize: 24, color: sent ? '#86EFAC' : '#E2E8F0' }}>{sent ? dmSentText : `mengetik${'.'.repeat(dotPhase + 1)}`}</div>
        </div>
      </div>
      <div style={{ marginTop: 6, padding: '16px 42px', borderRadius: 999, background: theme.accentGradient, border: theme.isHardShadow ? '4px solid #0F172A' : 'none', fontFamily: "'Plus Jakarta Sans', sans-serif", fontWeight: 800, fontSize: 26, color: theme.id === 'dark_terminal' ? '#050912' : '#FFFFFF' }}>
        {data.followLabel || `+ Ikuti ${brandHandle}`}
      </div>
    </div>
  );
};
