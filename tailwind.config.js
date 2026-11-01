/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,ts,jsx,tsx}",
  ],
  theme: {
    extend: {
      fontFamily: {
        sans: ["'Plus Jakarta Sans'", "system-ui", "-apple-system", "sans-serif"],
        mono: ["'IBM Plex Mono'", "monospace"],
      },
      colors: {
        console: {
          canvas: "#090a0f",
          panel: "#12141c",
          panelHover: "#181b24",
          border: "#1d2230",
          borderHighlight: "#2a3144",
          muted: "#5c657a",
          subtext: "#9aa3b8",
          text: "#f3f4f8",
        },
        signal: {
          green: "#00e599",
          red: "#ff3b5c",
          amber: "#ffb020",
        },
      },
    },
  },
  plugins: [],
};
