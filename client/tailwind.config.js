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
          DEFAULT: '#090D16',
          900: '#060910',
          800: '#090D16',
          700: '#0F172A',
        },
        surface: {
          glass: 'rgba(17, 24, 39, 0.75)',
          border: 'rgba(255, 255, 255, 0.08)',
          card: 'rgba(15, 23, 42, 0.65)',
        },
        accent: {
          idle: '#3B82F6',       // Electric Blue
          listening: '#EF4444',  // Crimson Pulse
          thinking: '#F59E0B',   // Amber Spin
          speaking: '#10B981',   // Emerald Wave
        },
        hud: {
          primary: '#F9FAFB',
          muted: '#9CA3AF',
          dim: '#4B5563',
          border: 'rgba(255, 255, 255, 0.1)',
        },
      },
      fontFamily: {
        sans: ['Inter', 'Plus Jakarta Sans', 'system-ui', 'sans-serif'],
        mono: ['JetBrains Mono', 'monospace'],
      },
      boxShadow: {
        'glow-idle': '0 0 25px rgba(59, 130, 246, 0.35)',
        'glow-listening': '0 0 30px rgba(239, 68, 68, 0.45)',
        'glow-thinking': '0 0 25px rgba(245, 158, 11, 0.4)',
        'glow-speaking': '0 0 30px rgba(16, 185, 129, 0.45)',
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'spin-slow': 'spin 8s linear infinite',
      },
    },
  },
  plugins: [],
};
