import type { Config } from 'tailwindcss'

/** Цвет из CSS-переменной с поддержкой модификатора прозрачности (bg-accent/12). */
const c = (name: string) => `rgb(var(${name}) / <alpha-value>)`

export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  darkMode: ['class', '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        bg: c('--ah-bg'),
        surface: c('--ah-surface'),
        'surface-2': c('--ah-surface-2'),
        'surface-sunken': c('--ah-surface-sunken'),
        'surface-violet': c('--ah-surface-violet'),
        'chip-violet': c('--ah-chip-violet'),
        today: c('--ah-today'),

        fg: c('--ah-fg'),
        'fg-muted': c('--ah-fg-muted'),
        'fg-dim': c('--ah-fg-dim'),
        'fg-faint': c('--ah-fg-faint'),
        'fg-on-accent': c('--ah-fg-on-accent'),

        border: c('--ah-border'),
        accent: c('--ah-accent'),
        'accent-2': c('--ah-accent-2'),
        'accent-3': c('--ah-accent-3'),

        success: c('--ah-success'),
        warning: c('--ah-warning'),
        danger: c('--ah-danger'),
        'danger-surface': c('--ah-danger-surface'),

        skeleton: c('--ah-skeleton'),
        veil: c('--ah-veil'),
        scrim: c('--ah-scrim'),
      },

      fontFamily: {
        sans: ['Geist Variable', 'Geist', 'system-ui', 'sans-serif'],
        mono: ['Geist Mono Variable', 'Geist Mono', 'ui-monospace', 'monospace'],
      },

      // кегли сняты с экспорта дизайна один в один
      fontSize: {
        'mono-2xs': ['9px', { lineHeight: '1.1', letterSpacing: '1px' }],
        'mono-xs': ['10px', { lineHeight: '1.2', letterSpacing: '0.3px' }],
        'mono-sm': ['11px', { lineHeight: '1.3', letterSpacing: '0.4px' }],
        mono: ['12px', { lineHeight: '1.3', letterSpacing: '0.3px' }],
        card: ['14px', { lineHeight: '19px' }],
        'ui-sm': ['13px', { lineHeight: '1.4' }],
        ui: ['14px', { lineHeight: '1.4' }],
        'body-sm': ['14px', { lineHeight: '23px' }],
        body: ['15px', { lineHeight: '24px' }],
        lead: ['17px', { lineHeight: '27px' }],
        h6: ['19px', { lineHeight: '25px', letterSpacing: '-0.2px' }],
        h5: ['21px', { lineHeight: '28px', letterSpacing: '-0.3px' }],
        h4: ['24px', { lineHeight: '30px', letterSpacing: '-0.6px' }],
        stat: ['26px', { lineHeight: '1.1', letterSpacing: '-0.8px' }],
        timer: ['30px', { lineHeight: '1', letterSpacing: '-1px' }],
        title: ['32px', { lineHeight: '38px', letterSpacing: '-1px' }],
        'stat-lg': ['34px', { lineHeight: '1', letterSpacing: '-1.2px' }],
        'title-lg': ['38px', { lineHeight: '44px', letterSpacing: '-1.4px' }],
        'title-xl': ['52px', { lineHeight: '55px', letterSpacing: '-1.6px' }],
        display: ['68px', { lineHeight: '73px', letterSpacing: '-2px' }],
      },

      borderRadius: {
        DEFAULT: '4px',
        lg: '8px',
        pill: '999px',
      },

      maxWidth: {
        page: '1240px', // 1440 макета минус поля по 100px
        canvas: '1440px',
        card: '420px',
      },

      width: {
        sidebar: '264px',
        panel: '380px',
        player: '856px',
        list: '832px',
      },

      boxShadow: {
        'hero-input': '0 0 0 1px rgb(var(--ah-accent) / 0.35), 0 18px 48px -24px rgb(var(--ah-accent) / 0.55)',
        'card-accent': '0 12px 40px -24px rgb(var(--ah-accent) / 0.7)',
        poster: '0 16px 40px -28px rgb(0 0 0 / 0.9)',
        panel: '0 24px 60px -40px rgb(0 0 0 / 0.8)',
        focus: '0 0 0 2px rgb(var(--ah-bg)), 0 0 0 4px rgb(var(--ah-accent) / 0.9)',
        'glow-dot': '0 0 8px rgb(var(--ah-accent-3) / 0.8)',
      },

      backgroundImage: {
        'grad-avatar': 'linear-gradient(-135deg, rgb(var(--ah-accent)) 15%, rgb(var(--ah-accent-2)) 85%)',
        'grad-panel': 'linear-gradient(150deg, var(--ah-panel-a) 0%, var(--ah-panel-b) 100%)',
        'grad-promo': 'linear-gradient(135deg, var(--ah-promo-a) 0%, var(--ah-promo-b) 100%)',
        'grad-poster': 'linear-gradient(165deg, var(--ah-poster-a) 8%, var(--ah-poster-b) 92%)',
        'grad-thumb': 'linear-gradient(160deg, var(--ah-thumb-a) 0%, var(--ah-thumb-b) 100%)',
        'grad-progress': 'linear-gradient(90deg, rgb(var(--ah-accent)) 0%, rgb(var(--ah-accent-2)) 100%)',
        'grad-hero-scrim': 'linear-gradient(180deg, transparent 0%, rgb(var(--ah-bg) / 0.6) 55%, rgb(var(--ah-bg)) 100%)',
      },

      backdropBlur: {
        header: '10px',
      },

      keyframes: {
        shimmer: {
          '0%': { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
        'pulse-dot': {
          '0%, 100%': { opacity: '1' },
          '50%': { opacity: '0.35' },
        },
        caret: {
          '0%, 45%': { opacity: '1' },
          '50%, 100%': { opacity: '0' },
        },
      },

      animation: {
        shimmer: 'shimmer 1.8s linear infinite',
        'pulse-dot': 'pulse-dot 1.6s ease-in-out infinite',
        caret: 'caret 1s step-end infinite',
      },
    },
  },
  plugins: [],
} satisfies Config
