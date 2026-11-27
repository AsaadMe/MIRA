/** @type {import('tailwindcss').Config} */
import defaultColors from "tailwindcss/colors";

export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        slate: {
          ...defaultColors.slate,
          950: "rgb(var(--mira-bg) / <alpha-value>)",
          900: "rgb(var(--mira-surface) / <alpha-value>)",
          800: "rgb(var(--mira-elevated) / <alpha-value>)",
          700: "rgb(var(--mira-border) / <alpha-value>)",
        },
        amber: {
          ...defaultColors.amber,
          300: "rgb(var(--mira-accent) / <alpha-value>)",
          400: "rgb(var(--mira-accent) / <alpha-value>)",
          500: "rgb(var(--mira-accent) / <alpha-value>)",
        },
        sky: {
          ...defaultColors.sky,
          300: "rgb(var(--mira-secondary) / <alpha-value>)",
          400: "rgb(var(--mira-secondary) / <alpha-value>)",
          500: "rgb(var(--mira-secondary) / <alpha-value>)",
        },
      },
    },
  },
  plugins: [],
};
