/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx,ts,tsx}'],
  theme: {
    extend: {
      colors: {
        navy: {
          DEFAULT: '#0B1F3A',
          50: '#F0F4F8',
          100: '#D9E2EC',
          200: '#BCCCDC',
          600: '#1B3A63',
          700: '#132D50',
          800: '#0B1F3A',
          900: '#071528',
        },
        medical: {
          DEFAULT: '#0F4C81',
          light: '#1D6FA5',
          soft: '#EAF3FA',
          hover: '#0C3D68',
        },
        tealcare: {
          DEFAULT: '#147D72',
          light: '#1B9A8C',
          soft: '#EAF7F5',
        },
        surface: '#F6F9FC',
        emergency: {
          DEFAULT: '#C9433A',
          dark: '#A8322A',
          soft: '#FDF2F1',
        },
        // 9-Domain Functional Healthcare Palette (AA-safe text companions included)
        domain: {
          emergency: { DEFAULT: '#C9433A', text: '#A8322A', soft: '#FDF2F1', border: '#F5CCC9' },
          route: { DEFAULT: '#C77717', text: '#9A5A0F', soft: '#FEF7EC', border: '#F2D6B3' },
          hospital: { DEFAULT: '#147D72', text: '#10635A', soft: '#EAF7F5', border: '#B9E2DC' },
          capacity: { DEFAULT: '#7547A8', text: '#5E3887', soft: '#F3EEF9', border: '#D8C9EB' },
          doctor: { DEFAULT: '#315EA8', text: '#274B87', soft: '#EEF3FA', border: '#C7D6EE' },
          pharmacy: { DEFAULT: '#47833B', text: '#3A6E30', soft: '#EFF6ED', border: '#C5DEC0' },
          afford: { DEFAULT: '#997016', text: '#856010', soft: '#FAF4E6', border: '#E8D5A8' },
          records: { DEFAULT: '#327FAD', text: '#26668C', soft: '#EDF5FA', border: '#C1DCF0' },
          family: { DEFAULT: '#B04C88', text: '#8E3B6D', soft: '#F8EEF4', border: '#E5C3D8' },
        },
      },
      fontFamily: {
        sans: ['"Inter"', 'system-ui', '-apple-system', 'sans-serif'],
        display: ['"Plus Jakarta Sans"', '"Inter"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'monospace'],
      },
      borderRadius: {
        card: '1rem',
        control: '0.75rem',
      },
      boxShadow: {
        card: '0 2px 12px rgba(11, 31, 58, 0.05), 0 1px 3px rgba(11, 31, 58, 0.04)',
        'card-hover': '0 10px 30px rgba(11, 31, 58, 0.09), 0 2px 8px rgba(11, 31, 58, 0.05)',
        soft: '0 1px 4px rgba(11, 31, 58, 0.06)',
      },
      spacing: {
        touch: '2.75rem', // 44px minimum accessible mobile touch target
      },
      transitionDuration: {
        fast: '150ms',
        base: '220ms',
      },
    },
  },
  plugins: [],
};
