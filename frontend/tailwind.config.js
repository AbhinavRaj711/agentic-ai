/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      colors: {
        navy: {
          950: "#090d16",
          900: "#0f1623",
          850: "#141d2e",
          800: "#1a253a",
          700: "#24324d",
        },
      },
    },
  },
  plugins: [],
};
