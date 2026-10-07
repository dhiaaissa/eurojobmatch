import type { Config } from "tailwindcss";

export default {
  content: ["./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: { brand: { 50: "#eef4ff", 100: "#dbe7ff", 500: "#2f5bea", 600: "#2348c7", 700: "#1d3a9e" } },
    },
  },
  plugins: [],
} satisfies Config;
