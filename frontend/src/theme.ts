export type ThemeId = "noir" | "prussian" | "sandstone";

export interface ThemeOption {
  id: ThemeId;
  name: string;
  description: string;
  swatches: [string, string, string];
  chartPrimary: string;
  chartSecondary: string;
  chartTertiary: string;
  tooltipBg: string;
}

export const THEMES: ThemeOption[] = [
  {
    id: "noir",
    name: "Film Noir",
    description: "Warm obsidian charcoal, burgundy & shallow yellow",
    swatches: ["#11100f", "#9b2235", "#e2c275"],
    chartPrimary: "#e2c275",
    chartSecondary: "#9b2235",
    chartTertiary: "#c2956e",
    tooltipBg: "#1b1917",
  },
  {
    id: "prussian",
    name: "Prussian Burgundy",
    description: "Deep prussian blue, burgundy red & shallow yellow",
    swatches: ["#08141e", "#a62639", "#e5c76b"],
    chartPrimary: "#e5c76b",
    chartSecondary: "#a62639",
    chartTertiary: "#5a9bd4",
    tooltipBg: "#0f202e",
  },
  {
    id: "sandstone",
    name: "Sandstone",
    description: "Charcoal slate, warm taupe & cream",
    swatches: ["#222831", "#948979", "#dfd0b8"],
    chartPrimary: "#dfd0b8",
    chartSecondary: "#948979",
    chartTertiary: "#cbd5e1",
    tooltipBg: "#2d333b",
  },
];

const STORAGE_KEY = "mira_theme";

export function getSavedTheme(): ThemeId {
  const val = localStorage.getItem(STORAGE_KEY);
  if (val === "noir" || val === "prussian" || val === "sandstone") return val;
  return "noir";
}

export function getThemeOption(id: ThemeId): ThemeOption {
  return THEMES.find((t) => t.id === id) ?? THEMES[0];
}

export function applyTheme(id: ThemeId): void {
  localStorage.setItem(STORAGE_KEY, id);
  document.documentElement.setAttribute("data-theme", id);
}
