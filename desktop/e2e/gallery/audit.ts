// What is wrong with a page to the eye: read in the page, from what is drawn.

import type { Page } from "@playwright/test";

/** Text under 4.5:1 against what is painted behind it (WCAG 2.2, 1.4.3). */
export function faintText(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const canvas = document.createElement("canvas").getContext("2d", { willReadFrequently: true })!;
    const rgba = (colour: string): number[] => {
      canvas.clearRect(0, 0, 1, 1);
      canvas.fillStyle = colour;
      canvas.fillRect(0, 0, 1, 1);
      return [...canvas.getImageData(0, 0, 1, 1).data];
    };
    const luminance = (colour: string): number => {
      const [r, g, b] = rgba(colour).map((c) => (c / 255 <= 0.04045 ? c / 255 / 12.92 : ((c / 255 + 0.055) / 1.055) ** 2.4));
      return 0.2126 * r! + 0.7152 * g! + 0.0722 * b!;
    };
    const behind = (element: Element): string => {
      for (let at: Element | null = element; at; at = at.parentElement) {
        const { backgroundColor } = getComputedStyle(at);
        if (rgba(backgroundColor)[3] === 255) return backgroundColor;
      }
      return "white";
    };
    const found = new Set<string>();
    const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) {
      const element = walker.currentNode.parentElement!;
      const box = element.getBoundingClientRect();
      const text = walker.currentNode.textContent!.trim();
      // Under a dialog's cover nothing is meant to be read; a 1 px box is for
      // screen readers.
      if (text === "" || box.width <= 1 || element.closest("[inert], script, option")) continue;
      const [low, high] = [luminance(getComputedStyle(element).color), luminance(behind(element))].sort((a, b) => a - b);
      const ratio = (high! + 0.05) / (low! + 0.05);
      if (ratio < 4.5) found.add(`${text.slice(0, 40)}: ${ratio.toFixed(2)}`);
    }
    return [...found];
  });
}

/** Text cut off, or a control that is off the window or under something. */
export function badlyPlaced(page: Page): Promise<string[]> {
  return page.evaluate(() => {
    const found: string[] = [];
    for (const element of document.querySelectorAll<HTMLElement>("body *")) {
      if (element.closest("[inert], svg")) continue;
      const { overflowX } = getComputedStyle(element);
      if (overflowX === "hidden" && element.clientWidth > 1 && element.scrollWidth > element.clientWidth + 1) {
        found.push(`cut off: ${element.textContent!.trim().slice(0, 60)}`);
      }
    }
    // A number that is cut off reads as another number: "100.0" as "100.".
    for (const field of document.querySelectorAll<HTMLInputElement>("input[inputmode=decimal]")) {
      if (!field.closest("[inert]") && field.scrollWidth > field.clientWidth) found.push(`cut off: ${field.value} in ${field.closest("label, div")!.textContent!.trim()}`);
    }
    for (const control of document.querySelectorAll<HTMLElement>("button, input, select")) {
      if (control.closest("[inert]")) continue;
      const { left, top, right, bottom, width, height } = control.getBoundingClientRect();
      if (width === 0) continue;
      const name = control.textContent!.trim() || control.closest("label, div")!.textContent!.trim();
      if (left < 0 || top < 0 || right > innerWidth || bottom > innerHeight) found.push(`off the window: ${name}`);
      const hit = document.elementFromPoint(left + width / 2, top + height / 2);
      if (!hit || !(control.contains(hit) || hit.contains(control))) found.push(`covered: ${name}`);
    }
    return found;
  });
}

const CONTROLS = ["button", "textbox", "combobox", "switch", "radio", "dialog", "alertdialog", "table", "form"] as const;

/** What a screen reader would announce with a role and nothing else. */
export async function unnamed(page: Page): Promise<string[]> {
  const found: string[] = [];
  for (const role of CONTROLS) {
    for (const control of await page.getByRole(role, { name: /^\s*$/ }).all()) {
      found.push(await control.evaluate((element) => element.outerHTML.slice(0, 160)));
    }
  }
  return found;
}
