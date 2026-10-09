/** Tailwind preset mirroring tokens.css so utilities never use raw hex values (Style Guide §4). */
const v = (name) => `var(--${name})`;

export default {
  darkMode: ["selector", '[data-theme="dark"]'],
  theme: {
    extend: {
      colors: {
        page: v("page"),
        screen: v("screen"),
        card: v("card"),
        ink: v("ink"),
        muted: v("muted"),
        line: v("line"),
        chip: v("chip"),
        btn: v("btn"),
        link: v("link"),
        sky: v("sky"),
        "blue-soft": v("blue-soft"),
        pink: v("pink"),
        "pink-text": v("pink-text"),
        "pink-soft": v("pink-soft"),
        green: v("green"),
        "green-soft": v("green-soft"),
        amber: v("amber"),
        "amber-soft": v("amber-soft"),
      },
      borderRadius: { sm: v("radius-sm"), md: v("radius-md"), lg: v("radius-lg"), pill: v("radius-pill") },
      fontFamily: { sans: ["Plus Jakarta Sans", "system-ui", "-apple-system", "Segoe UI", "sans-serif"] },
      spacing: { 4.5: "18px" },
    },
  },
};
