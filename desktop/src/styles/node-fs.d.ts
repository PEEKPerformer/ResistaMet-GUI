// The package has no @types/node; the contrast test reads the token file.

declare module "node:fs" {
  export function readFileSync(path: URL, encoding: "utf8"): string;
}
