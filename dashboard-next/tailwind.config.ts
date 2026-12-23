import type { Config } from "tailwindcss";

const config: Config = {
  content: [
    "./pages/**/*.{js,ts,jsx,tsx,mdx}",
    "./components/**/*.{js,ts,jsx,tsx,mdx}",
    "./app/**/*.{js,ts,jsx,tsx,mdx}",
  ],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        // Dynamic CSS-variable based palette for perfect Light / Dark switching
        bg: {
          primary: "var(--bg-primary)",
          secondary: "var(--bg-secondary)",
          card: "var(--bg-card)",
          hover: "var(--bg-hover)",
          accent: "var(--bg-accent)",
        },
        profit: {
          DEFAULT: "var(--profit)",
          light: "var(--profit-light)",
          dark: "#059669",
          glow: "rgba(16, 185, 129, 0.2)",
        },
        loss: {
          DEFAULT: "var(--loss)",
          light: "var(--loss-light)",
          dark: "#dc2626",
          glow: "rgba(239, 68, 68, 0.2)",
        },
        accent: {
          amber: "#f59e0b",
          gold: "#fbbf24",
          cyan: "#06b6d4",
          emerald: "#10b981",
          rose: "#f43f5e",
          purple: "#a855f7",
          blue: "#3b82f6",
        },
        border: {
          subtle: "var(--border-subtle)",
          active: "var(--border-active)",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "sans-serif"],
        mono: ["JetBrains Mono", "monospace"],
      },
      boxShadow: {
        glow: "0 0 20px rgba(16, 185, 129, 0.15)",
        "glow-profit": "0 0 20px rgba(16, 185, 129, 0.25)",
        "glow-loss": "0 0 20px rgba(239, 68, 68, 0.25)",
        "glow-amber": "0 0 20px rgba(245, 158, 11, 0.25)",
        glass: "0 12px 36px rgba(0, 0, 0, 0.7)",
      },
      backgroundImage: {
        "gradient-radial": "radial-gradient(var(--tw-gradient-stops))",
        "glass-gradient":
          "linear-gradient(135deg, rgba(255,255,255,0.04), rgba(255,255,255,0.01))",
      },
      animation: {
        "pulse-slow": "pulseGlow 2.5s ease-in-out infinite",
        "fade-in": "fadeIn 0.2s cubic-bezier(0.16, 1, 0.3, 1) forwards",
        "slide-up": "slideUp 0.25s cubic-bezier(0.16, 1, 0.3, 1) forwards",
      },
    },
  },
  plugins: [],
};

export default config;
