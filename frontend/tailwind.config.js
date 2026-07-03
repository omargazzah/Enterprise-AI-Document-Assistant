/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      colors: {
        ink: '#172026',
        panel: '#f7f8fa',
        accent: '#2f6f73',
        action: '#c54f35'
      }
    }
  },
  plugins: []
};

