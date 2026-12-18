/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#07131F",
          900: "#0B1C2D",
          800: "#102A43",
          700: "#1C3D5A",
        },
        gold: {
          500: "#C59B27",
          400: "#D9B44A",
          100: "#FBF5E2",
        },
      },
      fontFamily: {
        serif: ["Georgia", "Cambria", "Times New Roman", "serif"],
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
      },
    },
  },
  plugins: [],
};
