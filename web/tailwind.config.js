export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: { extend: {
    colors: {
      bg: '#0E0E12', surface: '#17171C', surface2: '#1E1E25', line: '#26262E',
      ink: '#ECECF0', sub: '#9A9AA6', brand: '#7C5CFF', brand2: '#9D86FF',
      gold: '#E8B14C', ok: '#3FB68B', warn: '#E8B14C', info: '#5B8DEF', danger: '#E5544B',
    },
    borderRadius: { xl: '14px', '2xl': '20px' },
    boxShadow: {
      card: '0 1px 2px rgba(0,0,0,.4)',
      glow: '0 0 0 1px rgba(124,92,255,.25), 0 8px 30px -8px rgba(124,92,255,.35)',
    },
  } },
  plugins: [],
}
