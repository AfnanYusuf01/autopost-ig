export type StyleId = 'saas_editorial' | 'neo_brutalist' | 'dark_terminal';
export type CardType =
  | 'vs_compare'
  | 'list_checklist'
  | 'flow_nodes'
  | 'click_steps'
  | 'bar_leaderboard'
  | 'code_or_quote'
  | 'big_metric'
  | 'outro_cta';

export interface WordTiming {
  word: string;
  startFrame: number;
  endFrame: number;
  lineId: string;
  sceneId: string;
  highlight: boolean;
}

export type EmotionId = 'shock' | 'suspense' | 'hype' | 'deadpan' | 'urgent' | 'warm';
export type TransitionId = 'slam_zoom' | 'whip_left' | 'whip_right' | 'glitch_cut' | 'flip_up' | 'zoom_through';
export type LayoutId = 'classic' | 'spotlight_impact' | 'split_screen' | 'alert_banner' | 'kinetic_quote';

export interface SceneSpec {
  id: string;
  mode: 'light' | 'dark';
  pip: 'hook-square' | 'pip-right' | 'pip-left' | 'none' | 'outro-full';
  eyebrow: string | null;
  serifLead: string | null;
  headline: string | null;
  subPill: string | null;
  startFrame: number;
  endFrame: number;
  cardType: CardType;
  cardData: Record<string, any>;
  emotion?: EmotionId;
  transition?: TransitionId;
  layout?: LayoutId;
}

export interface CoverSpec {
  kicker?: string;
  headline?: string;
  badge?: string;
  categoryLabel?: string;
}

export interface RenderJob {
  style: StyleId;
  brandHandle: string;
  audioFile: string;
  fps: number;
  totalFrames: number;
  clickFrames: number[];
  audioEnvelope: number[];
  words: WordTiming[];
  scenes: SceneSpec[];
  cover?: CoverSpec;
}

export interface ThemeTokens {
  id: StyleId;
  accentPrimary: string;
  accentSecondary: string;
  accentGradient: string;
  highlightBgLight: string;
  highlightBgDark: string;
  highlightBorder: string;
  cardBgLight: string;
  cardBgDark: string;
  cardBorderLight: string;
  cardBorderDark: string;
  cardShadowLight: string;
  cardShadowDark: string;
  cardRadius: number;
  textPrimaryLight: string;
  textPrimaryDark: string;
  textMutedLight: string;
  textMutedDark: string;
  pillBgLight: string;
  pillBgDark: string;
  subPillBgLight: string;
  subPillBgDark: string;
  subPillTextLight: string;
  subPillTextDark: string;
  positive: string;
  negative: string;
  borderWidth: number;
  isHardShadow: boolean;
  headlineFont: string;
  headlineWeight: number;
  promptPrefix: string;
}
