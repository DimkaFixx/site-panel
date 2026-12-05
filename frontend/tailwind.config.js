/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        panel: {
          950: "#0b0f14",
          900: "#111820",
          850: "#151f29",
          800: "#1b2733",
          700: "#243447",
          600: "#33485f",
          400: "#7c9bb5",
          300: "#a9c2d6",
        },
        accent: {
          500: "#3b82f6",
          400: "#60a5fa",
        },
      },
      fontFamily: {
        mono: [
          "ui-monospace",
          "SFMono-Regular",
          "Menlo",
          "Consolas",
          "monospace",
        ],
      },
    },
  },
  plugins: [],
};
