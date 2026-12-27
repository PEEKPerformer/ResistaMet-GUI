// Stands in for the Tauri process round the page: it answers the page's
// commands and sends it the events the real one does (src-tauri/src/lib.rs).
// The backend behind it is a real one. What the page asked is kept, so that a
// spec can say what reached the shell.

import type { Page } from "@playwright/test";
import type { Backend } from "./backend.ts";

/** A shell command and how it is answered: a value, or an Error to refuse. */
export type Answers = Record<string, (args: any) => unknown>;

export class DesktopShell {
  /** The commands the page has sent, in order. */
  readonly commands: string[] = [];

  constructor(
    private readonly page: Page,
    private readonly answers: Answers,
  ) {}

  static async around(page: Page, backend: Backend, answers: Answers = {}): Promise<DesktopShell> {
    const shell = new DesktopShell(page, {
      backend_info: () => ({ url: backend.url, token: backend.token, simulated: true }),
      data_folder_state: () => null,
      ...answers,
    });
    await page.exposeFunction("__shellCommand", (command: string, args: unknown) => shell.answer(command, args));
    await page.addInitScript(() => {
      const w = window as any;
      const callbacks = new Map<number, (payload: unknown) => void>();
      const listeners: { event: string; handler: number }[] = [];
      let next = 1;
      w.__emit = (event: string, payload: unknown) => {
        for (const l of listeners.filter((l) => l.event === event)) callbacks.get(l.handler)?.({ event, id: l.handler, payload });
      };
      w.__TAURI_INTERNALS__ = {
        transformCallback: (callback: (payload: unknown) => void) => {
          callbacks.set(next, callback);
          return next++;
        },
        invoke: async (command: string, args: any) => {
          if (command === "plugin:event|listen") return listeners.push({ event: args.event, handler: args.handler });
          if (command.startsWith("plugin:event|")) return null;
          const { value, refused } = await w.__shellCommand(command, args);
          if (refused !== undefined) throw refused;
          return value;
        },
      };
      w.__TAURI_EVENT_PLUGIN_INTERNALS__ = { unregisterListener: () => undefined };
    });
    return shell;
  }

  private async answer(command: string, args: unknown): Promise<{ value?: unknown; refused?: string }> {
    this.commands.push(command);
    try {
      return { value: (await this.answers[command]?.(args)) ?? null };
    } catch (reason) {
      return { refused: reason instanceof Error ? reason.message : String(reason) };
    }
  }

  /** Send the page an event, as the Rust side emits it. */
  async emit(event: string, payload: unknown = null): Promise<void> {
    await this.page.evaluate(([name, body]) => (window as any).__emit(name, body), [event, payload] as const);
  }
}
