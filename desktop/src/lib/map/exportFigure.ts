// A drawing as the bytes of a file: the SVG, and a PNG rendered from it.

import type { Scene } from "./scene.ts";
import { sceneToSvg } from "./scene.ts";

export function fileToDataUrl(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result));
    reader.onerror = () => reject(reader.error ?? new Error("the image could not be read"));
    reader.readAsDataURL(file);
  });
}

export const sceneToSvgFile = (scene: Scene): Blob => new Blob([sceneToSvg(scene)], { type: "image/svg+xml" });

/** Rasterise the scene at `pixelScale` times its nominal size. The SVG is
 *  handed over as a data URL with any photograph inlined, so the canvas is
 *  not tainted and toBlob is allowed. */
export function sceneToPng(scene: Scene, pixelScale: number): Promise<Blob> {
  const svg = sceneToSvg(scene, pixelScale);
  const width = Math.round(scene.width * pixelScale);
  const height = Math.round(scene.height * pixelScale);
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => {
      const canvas = document.createElement("canvas");
      canvas.width = width;
      canvas.height = height;
      const context = canvas.getContext("2d");
      if (!context) return reject(new Error("no 2D canvas in this webview"));
      context.drawImage(image, 0, 0, width, height);
      canvas.toBlob((blob) => (blob ? resolve(blob) : reject(new Error("the PNG could not be encoded"))), "image/png");
    };
    image.onerror = () => reject(new Error("the SVG could not be rendered"));
    image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
  });
}

/** Hand a file to the webview as a download. Whether it arrives, and where, is
 *  the webview's affair: WKWebView drops it unless the shell takes downloads. */
export function download(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.style.display = "none";
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  // The click only queues the download; give it time to read the Blob.
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
