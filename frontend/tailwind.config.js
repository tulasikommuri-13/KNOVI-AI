/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        obsidian: '#0C0F14',
        canvas: '#0A0D12',
        surface: '#131822',
        secondary: '#19202D',
        inset: '#0E131B',
        ivory: '#F5F2EB',
        muted: '#A6ADB8',
        gold: '#D4B475',
        teal: '#58B6B2',
        emeraldSave: '#20A48C',
        danger: '#C94A4A',
        mergeBtn: '#232A36',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'sans-serif'],
        serif: ['Playfair Display', 'Georgia', 'serif'],
        mono: ['JetBrains Mono', 'ui-monospace', 'monospace'],
      },
      boxShadow: {
        panel: '0 8px 30px rgba(0, 0, 0, 0.35)',
        goldGlow: '0 0 0 1px rgba(212,180,117,0.45), 0 0 22px rgba(212,180,117,0.18)',
      },
    },
  },
  plugins: [],
};
