/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      colors: {
        'wh-bg':      '#0f172a',
        'wh-panel':   '#1e293b',
        'wh-border':  '#334155',
        'wh-accent':  '#38bdf8',
        'wh-green':   '#22c55e',
        'wh-orange':  '#fb923c',
        'wh-red':     '#f87171',
        'wh-yellow':  '#fbbf24',
      },
      fontFamily: {
        mono: ['JetBrains Mono', 'Fira Code', 'monospace'],
      },
    },
  },
  plugins: [],
}
