import { Sparkles, ImagePlus } from "lucide-react";
import night from "./night.svg";
import { useEffect, useReducer, useState, useRef } from "react";
import {
  ui,
  active,
  packs,
  preference,
  remember,
  choice,
  chooseLanguage,
  locales,
} from "./locale";
import midnight from "./themes/midnight.json";
import "./preferences.css";

type Theme = Omit<typeof midnight, "tokens" | "background"> & {
  tokens: Record<string, string>;
  background?: string;
};
const themes = packs(
  import.meta.glob<Theme>("./themes/*.json", {
    import: "default",
    eager: true,
  }),
);
const tokens =
  "bg surface panel shell line hair text muted accent action glow soft gold green red round button sky shadow".split(
    " ",
  );
const images = import.meta.glob<string>("./themes/*.{png,jpg,jpeg,webp}", {
  eager: true,
  import: "default",
  query: "?url",
});
function customBackground(id: string) {
  const src = preference("background." + id);
  return src &&
    /^data:image\/(jpeg|png|webp);base64,[A-Za-z0-9+/]+=*$/.test(src)
    ? src
    : null;
}
let current: Theme = midnight;
function applyTheme(id: string | null) {
  current = themes.find((t) => t.id === id) || midnight;
  const root = document.documentElement;
  root.dataset.theme = current.id;
  for (const key of tokens) {
    const v = current.tokens?.[key];
    root.style.removeProperty("--" + key);
    if (
      typeof v === "string" &&
      /^[a-z0-9 #%.,()-]+$/i.test(v) &&
      !/url|image|var\(/i.test(v)
    )
      root.style.setProperty("--" + key, v);
  }
  const custom = customBackground(current.id);
  root.toggleAttribute("data-custom-background", !!custom);
  const builtIn =
    current.background === "night.svg"
      ? night
      : images["./themes/" + current.background];
  const src = custom || builtIn;
  if (src) root.style.setProperty("--sky", 'url("' + src + '")');
}
applyTheme(preference("theme"));
export function usePreferences() {
  const [, refresh] = useReducer((x) => x + 1, 0);
  useEffect(() => {
    function sync() {
      if (choice === "auto") {
        chooseLanguage(choice);
        refresh();
      }
    }
    window.addEventListener("languagechange", sync);
    window.addEventListener("fun-preferences", refresh);
    return () => {
      window.removeEventListener("languagechange", sync);
      window.removeEventListener("fun-preferences", refresh);
    };
  }, []);
}
export function Preferences() {
  return (
    <div className="preferences">
      {(["theme", "language"] as const).map((key) => (
        <label key={key}>
          {ui[key]}
          <select
            value={key === "theme" ? current.id : choice}
            onChange={(e) => {
              const id = e.target.value;
              remember(key, id);
              if (key === "theme") applyTheme(id);
              else chooseLanguage(id);
              window.dispatchEvent(new Event("fun-preferences"));
            }}
          >
            {key === "language" && <option value="auto">{ui.auto}</option>}
            {(key === "theme" ? themes : locales).map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </label>
      ))}
    </div>
  );
}
export function BackgroundPicker() {
  return <BackgroundInput key={current.id} id={current.id} />;
}
function BackgroundInput({ id }: { id: string }) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState(false);
  const [present, setPresent] = useState(() => !!customBackground(id));
  const [busy, setBusy] = useState(false);
  async function change(file?: File) {
    setError(false);
    setBusy(true);
    try {
      const key = "fun.background." + id;
      if (file) {
        if (
          !["image/jpeg", "image/png", "image/webp"].includes(file.type) ||
          file.size > 2000000
        )
          throw Error();
        const src = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result));
          reader.onerror = reject;
          reader.readAsDataURL(file);
        });
        const img = new Image();
        img.src = src;
        await img.decode();
        localStorage.setItem(key, src);
      } else localStorage.removeItem(key);
      setPresent(!!file);
      if (current.id === id) applyTheme(id);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="background-picker">
      <input
        hidden
        style={{ display: "none" }}
        type="file"
        ref={input}
        accept="image/png,image/jpeg,image/webp"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void change(file);
        }}
      />
      <button
        className="secondary"
        disabled={busy}
        onClick={() => input.current?.click()}
        type="button"
      >
        <ImagePlus size={18} />
        {ui.uploadBg}
      </button>
      {present && (
        <button
          className="link"
          disabled={busy}
          onClick={() => void change()}
          type="button"
        >
          {ui.resetBg}
        </button>
      )}
      <small>{ui.bgHelp}</small>
      {error && <p role="alert">{ui.bgError}</p>}
    </div>
  );
}
export function Credits() {
  return (
    <>
      <div className="ai-credit">
        <Sparkles size={16} aria-hidden="true" />
        {ui.ai}
      </div>
      <dl className="credits">
        {[
          [ui.projectAuthor, "Fun", "Danko118"],
          [ui.themeAuthor, current.name, current.author],
          [ui.translator, active.name, active.author],
        ].map(([label, name, author], i) => (
          <div key={i}>
            <dt>
              {label}
              <small>{name}</small>
            </dt>
            <dd>
              {author === "Danko118" ? (
                <a
                  href="https://github.com/Danko118"
                  target="_blank"
                  rel="noopener noreferrer"
                >
                  {author}
                </a>
              ) : (
                author
              )}
            </dd>
          </div>
        ))}
      </dl>
    </>
  );
}
