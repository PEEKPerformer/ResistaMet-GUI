// The package has no @types/node. The harness uses a few of Node's modules in
// a few places, and those are left untyped.

declare module "node:child_process";
declare module "node:crypto";
declare module "node:events";
declare module "node:fs";
declare module "node:fs/promises";
declare module "node:path";
declare module "node:readline";
declare module "node:util";

declare const Buffer: any;
declare const process: any;

interface ImportMeta {
  readonly dirname: string;
}
