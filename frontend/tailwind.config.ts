import type { Config } from "tailwindcss";
import typography from "@tailwindcss/typography";

const v = (n: string) => `rgb(var(--${n}) / <alpha-value>)`;
export default {
  darkMode: "media",
  content: ["./app/**/*.{ts,tsx}", "./components/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: { bg: v("bg"), panel: v("panel"), sunken: v("sunken"), line: v("line"), ink: v("ink"), mute: v("mute"), accent: v("accent"), "accent-ink": v("accent-ink"), danger: v("danger") },
      fontFamily: { sans: ["ui-sans-serif", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"] },
    },
  },
  plugins: [typography],
} satisfies Config;
