import type { Config } from "tailwindcss";

const config: Config = {
  darkMode: ["class"],
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        canvas: "var(--vyro-bg-canvas)",
        surface: "var(--vyro-bg-surface)",
        elevated: "var(--vyro-bg-elevated)",
        ink: {
          primary: "var(--vyro-text-primary)",
          secondary: "var(--vyro-text-secondary)",
        },
        brand: {
          indigo: "#8B5CF6",
          violet: "#7C3AED",
          pulse: "#22D3EE",
          cyan: "#06B6D4",
          coral: "#FF5C7C",
        },
      },
      fontFamily: {
        display: ["var(--font-display)", "sans-serif"],
        sans: ["var(--font-sans)", "sans-serif"],
        mono: ["var(--font-mono)", "monospace"],
      },
      borderRadius: {
        studio: "16px",
      },
    },
  },
  plugins: [],
};

export default config;
