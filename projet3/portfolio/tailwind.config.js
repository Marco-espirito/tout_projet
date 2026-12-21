
/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  prefix: "tw-",                 // cohabite proprement avec Bootstrap
  corePlugins: { preflight: false }, // évite le reset Tailwind
  theme: { extend: {} },
  plugins: [],
};

