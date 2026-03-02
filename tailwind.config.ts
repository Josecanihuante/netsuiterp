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
      fontFamily: {
        sans:  ["var(--font-geist-sans)", "system-ui", "sans-serif"],
        mono:  ["var(--font-geist-mono)", "monospace"],
        serif: ["var(--font-dm-serif)", "Georgia", "serif"],
      },
      colors: {
        gold:    "#e8b84b",
        cyan:    "#34d399",
        blue:    "#5b9cf6",
        purple:  "#a78bfa",
        red:     "#f87171",
        orange:  "#fb923c",
        "bg":    "#07090f",
        "bg-1":  "#0d1117",
        "bg-2":  "#161b27",
        "bg-3":  "#1e2535",
        "bg-4":  "#252d3d",
        "txt":   "#e2e8f0",
        "txt2":  "#94a3b8",
        "txt3":  "#475569",
      },
      borderRadius: { DEFAULT: "6px" },
      keyframes: {
        "fade-up": {
          "0%":   { opacity: "0", transform: "translateY(8px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        "slide-in": {
          "0%":   { opacity: "0", transform: "translateX(20px)" },
          "100%": { opacity: "1", transform: "translateX(0)" },
        },
      },
      animation: {
        "fade-up":  "fade-up .25s ease",
        "slide-in": "slide-in .2s ease",
      },
    },
  },
  plugins: [],
};

export default config;
