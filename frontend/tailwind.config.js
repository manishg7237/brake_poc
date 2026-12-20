/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        ink: { 950: "#0b0d0c", 900: "#111413", 800: "#181c1a", 700: "#222826", 600: "#2f3733", 500: "#4a554f" },
        am: { DEFAULT: "#2f9e78", light: "#5fd0a6", dark: "#1d6e54" },
      },
      fontFamily: { sans: ["Inter", "Segoe UI", "system-ui", "sans-serif"] },
    },
  },
  plugins: [],
};
