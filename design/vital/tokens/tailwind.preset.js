/**
 * VITAL — Tailwind preset (Tailwind v3 config format; for v4 copy the values into @theme).
 * Usage in tailwind.config.js:  presets: [require('./tokens/tailwind.preset.js')]
 * Pair with tokens/tokens.css for the .vt-glass / .vt-ambient helpers and keyframes.
 */
module.exports = {
  theme: {
    extend: {
      colors: {
        vt: {
          bg: '#0A110E',
          surface: '#121A16',
          text: '#F2EFE9',
          muted: 'rgba(242,239,233,.64)',
          label: 'rgba(242,239,233,.60)',
          ink: '#0A110E',
          glass: 'rgba(255,255,255,.06)',
          'glass-hover': 'rgba(255,255,255,.085)',
          border: 'rgba(255,255,255,.10)',
          'border-hover': 'rgba(255,255,255,.22)',
          divider: 'rgba(255,255,255,.08)',
          track: 'rgba(255,255,255,.07)',
          warm: '#FF9F6E',
          'warm-text': '#FFC4A3',
          cool: '#8FE3B9',
          'cool-text': '#BFF2D6',
        },
      },
      fontFamily: {
        sans: ['Geist', 'system-ui', 'sans-serif'],
        mono: ['"Geist Mono"', 'ui-monospace', 'monospace'],
      },
      fontSize: {
        label: ['10.5px', { letterSpacing: '0.12em', lineHeight: '1' }],
        unit: ['11px', { letterSpacing: '0.04em', lineHeight: '1' }],
        'metric-s': ['26px', { letterSpacing: '-0.055em', lineHeight: '0.92' }],
        'metric-m': ['40px', { letterSpacing: '-0.055em', lineHeight: '0.92' }],
        'metric-l': ['44px', { letterSpacing: '-0.055em', lineHeight: '0.92' }],
        'metric-xl': ['64px', { letterSpacing: '-0.055em', lineHeight: '0.92' }],
        display: ['60px', { letterSpacing: '-0.055em', lineHeight: '0.92' }],
        'display-m': ['30px', { letterSpacing: '-0.035em', lineHeight: '1.3' }],
      },
      borderRadius: { tile: '30px', 'tile-m': '26px', card: '20px', inner: '12px' },
      maxWidth: { app: '1320px' },
      spacing: { gutter: '32px', gap: '14px' },
      backdropBlur: { glass: '28px', ambient: '90px' },
      boxShadow: {
        tile: 'inset 0 1px 0 rgba(255,255,255,.08), 0 24px 60px rgba(0,0,0,.28)',
        dock: '0 30px 70px rgba(0,0,0,.45), inset 0 1px 0 rgba(255,255,255,.9)',
        window: 'inset 0 1px 0 rgba(255,255,255,.1), 0 60px 140px rgba(0,0,0,.55)',
        'glow-warm': '0 0 24px rgba(255,159,110,.35)',
        'glow-cool': '0 0 12px rgba(143,227,185,.6)',
      },
      transitionTimingFunction: {
        vt: 'cubic-bezier(.2,.7,.2,1)',
        panel: 'cubic-bezier(.2,.8,.2,1)',
        pop: 'cubic-bezier(.3,1.4,.5,1)',
      },
      keyframes: {
        'vt-up': { from: { opacity: '0', transform: 'translateY(18px)', filter: 'blur(6px)' }, to: { opacity: '1', transform: 'none', filter: 'none' } },
        'vt-drift': { from: { transform: 'translate3d(0,0,0) scale(1)' }, to: { transform: 'translate3d(-3%,2%,0) scale(1.08)' } },
        'vt-grow': { from: { transform: 'scaleY(0)' }, to: { transform: 'scaleY(1)' } },
        'vt-fill': { from: { transform: 'scaleX(0)' }, to: { transform: 'scaleX(1)' } },
        'vt-breathe': { '0%,100%': { boxShadow: '0 0 0 0 rgba(255,159,110,.55)' }, '60%': { boxShadow: '0 0 0 12px rgba(255,159,110,0)' } },
        'vt-wave': { '0%,100%': { transform: 'scaleY(.3)' }, '50%': { transform: 'scaleY(1)' } },
        'vt-panel': { from: { opacity: '0', transform: 'translateY(40px) scale(.96)', filter: 'blur(10px)' }, to: { opacity: '1', transform: 'none', filter: 'none' } },
        'vt-inhale': { '0%,100%': { transform: 'scale(.62)', opacity: '.55' }, '45%,55%': { transform: 'scale(1)', opacity: '1' } },
      },
      animation: {
        'vt-in': 'vt-up .9s cubic-bezier(.2,.7,.2,1) both',
        'vt-drift': 'vt-drift 26s ease-in-out infinite alternate',
        'vt-grow': 'vt-grow 1s cubic-bezier(.2,.7,.2,1) both',
        'vt-fill': 'vt-fill 1.2s cubic-bezier(.2,.7,.2,1) both',
        'vt-breathe': 'vt-breathe 2.4s ease-out infinite',
        'vt-wave': 'vt-wave 1s ease-in-out infinite',
        'vt-panel': 'vt-panel 1s cubic-bezier(.2,.8,.2,1) both',
        'vt-inhale': 'vt-inhale 8s ease-in-out infinite',
      },
    },
  },
};
