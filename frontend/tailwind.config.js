/** Все цвета и радиусы берутся из CSS-переменных src/styles/tokens.css. */
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        bg: "var(--bg)",
        hero: "var(--bg-hero)",
        surface: "var(--surface)",
        ink: "var(--ink)",
        text: "var(--text)",
        muted: "var(--muted)",
        line: "var(--line)",
        primary: { DEFAULT: "var(--primary)", dark: "var(--primary-dark)", soft: "var(--primary-soft)" },
        green: { DEFAULT: "var(--green)", ink: "var(--green-ink)" },
        olive: { soft: "var(--olive-soft)", line: "var(--olive-line)" },
        yellow: { soft: "var(--yellow-soft)", line: "var(--yellow-line)", ink: "var(--yellow-ink)" },
        lavender: "var(--lavender)",
        purple: "var(--purple)",
        red: { DEFAULT: "var(--red)", soft: "var(--red-soft)" },
      },
      borderRadius: {
        card: "var(--radius-card)",
        input: "var(--radius-input)",
        pill: "999px",
      },
      boxShadow: {
        accent: "var(--shadow-accent)",
        soft: "0 1px 2px rgba(14, 18, 32, 0.06)",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
        display: ['"Inter Tight"', "Inter", "system-ui", "sans-serif"],
        serif: ["Fraunces", "Georgia", "serif"],
      },
      letterSpacing: { tightest: "-0.04em", eyebrow: "0.14em" },
    },
  },
  plugins: [],
};
