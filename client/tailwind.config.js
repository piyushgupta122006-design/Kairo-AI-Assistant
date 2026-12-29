/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        obsidian: {
          DEFAULT: '#060B14',
          900: '#04080F',
          800: '#060B14',
          700: '#0B1220',
          600: '#111B2E',
        },
        neural: {
          cyan: '#22D3EE',
          violet: '#8B5CF6',
        },
        surface: {
          glass: '#0B1220',
          border: 'rgba(148, 163, 184, 0.14)',
          card: '#0E1728',
        },
        accent: {
          idle: '#3B82F6',       // Electric Blue
          listening: '#EF4444',  // Crimson Pulse
          thinking: '#F59E0B',   // Amber Spin
          speaking: '#10B981',   // Emerald Wave
        },
        hud: {
          primary: '#F8FAFC',
          muted: '#94A3B8',
          dim: '#64748B',
          border: 'rgba(148, 163, 184, 0.16)',
        },
      },
      fontFamily: {
        sans: ['Inter', 'Plus Jakarta Sans', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      boxShadow: {
        'glow-idle': '0 0 22px rgba(34, 211, 238, 0.24)',
        'glow-listening': '0 0 26px rgba(239, 68, 68, 0.36)',
        'glow-thinking': '0 0 24px rgba(245, 158, 11, 0.32)',
        'glow-speaking': '0 0 26px rgba(16, 185, 129, 0.36)',
      },
      keyframes: {
        'neural-breathe': {
          '0%, 100%': { transform: 'scale(1)', opacity: '0.78' },
          '50%': { transform: 'scale(1.045)', opacity: '1' },
        },
        'spin-reverse': {
          '0%': { transform: 'rotate(360deg)' },
          '100%': { transform: 'rotate(0deg)' },
        },
        'trace-flow': {
          '0%': { strokeDashoffset: '48' },
          '100%': { strokeDashoffset: '0' },
        },
        'hud-pulse': {
          '0%, 100%': { opacity: '0.68' },
          '50%': { opacity: '1' },
        },
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'spin-slow': 'spin 12s linear infinite',
        'spin-reverse-slow': 'spin-reverse 18s linear infinite',
        'neural-breathe': 'neural-breathe 4s ease-in-out infinite',
        'trace-flow': 'trace-flow 1.4s linear infinite',
        'hud-pulse': 'hud-pulse 2.6s ease-in-out infinite',
      },
    },
  },
  plugins: [],
};
