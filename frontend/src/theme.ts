export type ThemeId =
  | "bauhaus"
  | "noir"
  | "prussian"
  | "sandstone"
  | "aurora"
  | "artdeco"
  | "light";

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
    id: "bauhaus",
    name: "Bauhaus",
    description: "0px modernist geometry, primary red-blue-yellow & grid",
    swatches: ["#121316", "#dc2626", "#eab308"],
    chartPrimary: "#eab308",
    chartSecondary: "#dc2626",
    chartTertiary: "#2563eb",
    tooltipBg: "#1b1d22",
  },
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
  {
    id: "aurora",
    name: "Aurora",
    description: "Iridescent northern lights, glass blur & soft glows",
    swatches: ["#070b18", "#8b5cf6", "#4ee6c8"],
    chartPrimary: "#4ee6c8",
    chartSecondary: "#8b5cf6",
    chartTertiary: "#38bdf8",
    tooltipBg: "#10172b",
  },
  {
    id: "artdeco",
    name: "Art Deco",
    description: "1920s geometric gold, emerald jewel tones & sharp lines",
    swatches: ["#090d0c", "#10b981", "#e8c468"],
    chartPrimary: "#e8c468",
    chartSecondary: "#10b981",
    chartTertiary: "#f59e0b",
    tooltipBg: "#111817",
  },
  {
    id: "light",
    name: "Daylight",
    description: "Crisp light canvas, white cards, warm amber & sky accents",
    swatches: ["#f8fafc", "#0284c7", "#f59e0b"],
    chartPrimary: "#d97706",
    chartSecondary: "#0284c7",
    chartTertiary: "#7c3aed",
    tooltipBg: "#ffffff",
  },
];

const STORAGE_KEY = "mira_theme";

export function getSavedTheme(): ThemeId {
  const val = localStorage.getItem(STORAGE_KEY) as ThemeId | null;
  if (val && THEMES.some((t) => t.id === val)) return val;
  return "bauhaus";
}

export function getThemeOption(id: ThemeId): ThemeOption {
  return THEMES.find((t) => t.id === id) ?? THEMES[0];
}

export function applyTheme(id: ThemeId): void {
  localStorage.setItem(STORAGE_KEY, id);
  document.documentElement.setAttribute("data-theme", id);
}
