/** @type {import('tailwindcss').Config} */
module.exports = {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        soc: {
          bg: "#030712",
          secondary: "#0B1220",
          card: "#111827",
          border: "#1F2937",
          green: "#00FF88",
          cyan: "#00E5FF",
          warning: "#F59E0B",
          danger: "#F43F5E",
          text: "#E5E7EB",
          muted: "#9CA3AF",
        },
      },
      fontFamily: {
        heading: ['"Chakra Petch"', "Inter", "system-ui", "sans-serif"],
        mono: ['"JetBrains Mono"', "Consolas", "monospace"],
        sans: ["Inter", "system-ui", "sans-serif"],
      },
    },
  },
  plugins: [],
};
