import type { Config } from 'tailwindcss'
import plugin from 'tailwindcss/plugin'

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

      // Кегли сняты с экспорта дизайна один в один. Девять младших идут через переменные:
      // чистое ×1.5 от корня оставило бы их на 13–20px, что с трёх метров не читается,
      // поэтому в ТВ-режиме они поднимаются непропорционально (см. tokens.css). Значения
      // по умолчанию совпадают с макетом, так что на десктопе ничего не меняется.
      fontSize: {
        'mono-2xs': ['var(--ah-fs-mono-2xs)', { lineHeight: '1.1', letterSpacing: '1px' }],
        'mono-xs': ['var(--ah-fs-mono-xs)', { lineHeight: '1.2', letterSpacing: '0.3px' }],
        'mono-sm': ['var(--ah-fs-mono-sm)', { lineHeight: '1.3', letterSpacing: '0.4px' }],
        mono: ['var(--ah-fs-mono)', { lineHeight: '1.3', letterSpacing: '0.3px' }],
        card: ['var(--ah-fs-card)', { lineHeight: 'var(--ah-lh-card)' }],
        'ui-sm': ['var(--ah-fs-ui-sm)', { lineHeight: '1.4' }],
        ui: ['var(--ah-fs-ui)', { lineHeight: '1.4' }],
        'body-sm': ['var(--ah-fs-body-sm)', { lineHeight: 'var(--ah-lh-body-sm)' }],
        body: ['var(--ah-fs-body)', { lineHeight: 'var(--ah-lh-body)' }],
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
        // 1240 = 1440 макета минус поля по 100px. В ТВ-режиме переменная становится none:
        // на экране 1920 этот потолок оставлял по 340px мёртвого поля с каждой стороны.
        page: 'var(--ah-page-max)',
        canvas: '1440px',
      },

      width: {
        sidebar: '264px',
        panel: '380px',
      },

      spacing: {
        'safe-x': 'var(--ah-overscan-x)',
        'safe-y': 'var(--ah-overscan-y)',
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
  plugins: [
    // Вариант tv: для точечных структурных отличий (tv:hidden, tv:grid-cols-5).
    // Именно селектор-потомок с атрибутом, а не :where(): у :where() специфичность 0,
    // и он проиграл бы обычным утилитам вроде xl:grid-cols-4. Атрибут даёт (0,2,0)
    // и надёжно перебивает любой одиночный класс независимо от порядка вывода.
    plugin(({ addVariant }) => {
      addVariant('tv', '[data-density="tv"] &')
    }),
  ],
} satisfies Config
