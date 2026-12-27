// Every primitive and every state of the frame, from fixed data and without a
// backend. For looking at while developing (npm run dev, then /gallery/) and
// for the visual suite. It is no input of the app's build, so it never ships.
//
//   /gallery/                              the list
//   /gallery/#scene=running&theme=light    one scene, filling the window

import { StrictMode, useEffect, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { followTheme } from "../src/lib/theme";
import { SCENES } from "./scenes";
import "../src/styles/theme.css";
import "./gallery.css";

type Theme = "dark" | "light" | "system";

function useHash(): URLSearchParams {
  const hash = useSyncExternalStore(
    (listener) => {
      window.addEventListener("hashchange", listener);
      return () => window.removeEventListener("hashchange", listener);
    },
    () => window.location.hash,
  );
  return new URLSearchParams(hash.slice(1));
}

function Gallery() {
  const hash = useHash();
  const theme = (hash.get("theme") ?? "system") as Theme;
  useEffect(
    () =>
      followTheme(theme, window.matchMedia("(prefers-color-scheme: dark)"), (shown) => {
        document.documentElement.dataset.theme = shown;
      }),
    [theme],
  );

  const name = hash.get("scene");
  const Scene = name === null ? undefined : SCENES[name];
  if (Scene) return <Scene key={name} />;
  return (
    <ul className="list">
      {Object.keys(SCENES).map((scene) => (
        <li key={scene}>
          {scene}: <a href={`#scene=${scene}&theme=dark`}>dark</a> <a href={`#scene=${scene}&theme=light`}>light</a>
        </li>
      ))}
    </ul>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <Gallery />
  </StrictMode>,
);
