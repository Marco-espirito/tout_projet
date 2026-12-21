// Liste des "bases" de classes Tailwind valides (préfixes de propriété)
const VALID_PREFIXES = [
  "text", "bg", "border", "rounded", "p", "px", "py", "pt", "pb", "pl", "pr",
  "m", "mx", "my", "mt", "mb", "ml", "mr", "w", "h", "min-w", "max-w", "min-h", "max-h",
  "flex", "grid", "gap", "justify", "items", "self", "order", "col", "row",
  "font", "leading", "tracking", "uppercase", "lowercase", "capitalize", "italic",
  "shadow", "opacity", "z", "top", "bottom", "left", "right", "inset",
  "block", "inline", "hidden", "absolute", "relative", "fixed", "sticky", "static",
  "object", "overflow", "cursor", "transition", "duration", "ease", "transform",
  "scale", "rotate", "translate", "space", "divide", "ring", "outline",
];

// Couleurs Tailwind valides
const VALID_COLORS = [
  "slate", "gray", "zinc", "neutral", "stone", "red", "orange", "amber", "yellow",
  "lime", "green", "emerald", "teal", "cyan", "sky", "blue", "indigo", "violet",
  "purple", "fuchsia", "pink", "rose", "white", "black", "transparent", "current",
];

// Modificateurs (préfixes responsive / état)
const VALID_MODIFIERS = [
  "sm", "md", "lg", "xl", "2xl", "hover", "focus", "active", "disabled",
  "group-hover", "dark", "first", "last", "odd", "even",
];

// Vérifie qu'une classe (sans ses modificateurs) est valide
function isBaseClassValid(base: string): boolean {
  // Valeur arbitraire : bg-[#1da1f2], w-[300px], etc.
  if (/^[a-z-]+\[.+\]$/.test(base)) return true;

  // Si la classe contient une couleur connue, on l'accepte
  for (const color of VALID_COLORS) {
    if (base.includes(`-${color}`) || base.endsWith(color)) return true;
  }

  // Sinon on vérifie le préfixe de propriété
  const prefix = base.split("-")[0];
  return VALID_PREFIXES.includes(prefix) || VALID_PREFIXES.includes(base);
}

// Valide une classe complète, modificateurs inclus (ex: md:hover:bg-blue-500)
export function isValidTailwindClass(cls: string): boolean {
  if (!cls || !cls.trim()) return false;
  const parts = cls.split(":");
  const base = parts.pop() as string;
  const modifiers = parts;

  // Tous les modificateurs doivent être connus
  for (const mod of modifiers) {
    if (!VALID_MODIFIERS.includes(mod)) return false;
  }

  return isBaseClassValid(base);
}

// Filtre une liste : ne garde que les classes valides
export function filterValidClasses(classes: string[]): string[] {
  return classes.filter((c) => isValidTailwindClass(c.trim()));
}