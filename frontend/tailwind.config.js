/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: { sans: ['"IBM Plex Sans"', "system-ui", "sans-serif"] },
      colors: {
        bg: "#0D1322",
        panel: "#141C30",
        edge: "#25304B",
        ink: "#E7EBF6",
        mute: "#8893B0",
        blue: "#5B8CFF",
        violet: "#8B7BFF",
        ok: "#34D399",
        warn: "#FBBF24",
        crit: "#F87171",
      },
    },
  },
  plugins: [],
};
