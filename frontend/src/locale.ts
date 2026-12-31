import en from "./locales/en.json";

type Meta = { version: number; id: string; name: string; author: string };
export function packs<T extends Meta>(files: Record<string, T>) {
  return Object.values(files).filter(
    (p) =>
      p?.version === 1 &&
      typeof p.id === "string" &&
      p.id !== "auto" &&
      typeof p.name === "string" &&
      p.name.trim() &&
      typeof p.author === "string" &&
      p.author.trim() &&
      /^[a-z][a-z0-9-]*$/.test(p.id),
  );
}
export function preference(key: string) {
  try {
    return localStorage.getItem("fun." + key);
  } catch {
    return null;
  }
}
export function remember(key: string, value: string) {
  try {
    localStorage.setItem("fun." + key, value);
  } catch {}
}
type Dictionary = Record<string, string>;
type Locale = Meta & {
  ui: Dictionary;
  network: Dictionary;
  save: Dictionary;
  games: Record<string, Dictionary>;
};
export const locales = packs(
  import.meta.glob<Locale>("./locales/*.json", {
    import: "default",
    eager: true,
  }),
);
export let choice = preference("language") || "auto";
export let active: Locale = en;
export let language = "en";
export const messages = {
  ui: { ...en.ui },
  network: { ...en.network },
  save: { ...en.save },
};
export const ui = messages.ui;
export function format(
  template: string,
  values: Record<string, string | number>,
) {
  return template.replace(/\{(\w+)\}/g, (token, key) =>
    Object.hasOwn(values, key) ? String(values[key]) : token,
  );
}
export function gameLabel(id: string, key: string, fallback: string): string {
  const value = active.games?.[id]?.[key];
  const base: Locale = en;
  return typeof value === "string" && value.trim()
    ? value
    : base.games[id]?.[key] || fallback;
}
export function chooseLanguage(value: string) {
  const find = (tag: string) => locales.find((p) => p.id === tag);
  choice = find(value) ? value : "auto";
  const preferred = navigator.languages?.length
    ? navigator.languages
    : [navigator.language];
  active =
    find(choice) ||
    preferred
      .map((v) => v.toLowerCase())
      .map((tag) => find(tag) || find(tag.split("-")[0]))
      .find(Boolean) ||
    en;
  language = active.id;
  for (const section of ["ui", "network", "save"] as const) {
    const target: Dictionary = messages[section];
    for (const [key, fallback] of Object.entries(en[section])) {
      const text = active[section]?.[key];
      target[key] = typeof text === "string" && text.trim() ? text : fallback;
    }
  }
  document.documentElement.lang = language;
  document.title = "Fun · " + ui.title;
}
chooseLanguage(choice);
