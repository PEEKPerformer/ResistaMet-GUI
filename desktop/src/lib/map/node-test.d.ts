// Just enough of Node's test runner for the type checker. The package has no
// @types/node and the tests use nothing beyond this.

declare module "node:test" {
  interface TestContext {
    mock: { timers: { enable(options: { apis: ("setTimeout" | "Date")[]; now?: number }): void; tick(ms: number): void; setTime(ms: number): void } };
  }
  export function test(name: string, fn: (t: TestContext) => void | Promise<void>): void;
}

declare function setImmediate(callback: () => void): void;

declare module "node:assert/strict" {
  interface Assert {
    (value: unknown, message?: string): asserts value;
    ok(value: unknown, message?: string): asserts value;
    equal(actual: unknown, expected: unknown, message?: string): void;
    notEqual(actual: unknown, expected: unknown, message?: string): void;
    deepEqual(actual: unknown, expected: unknown, message?: string): void;
    rejects(promise: Promise<unknown>, expected?: RegExp): Promise<void>;
    match(actual: string, pattern: RegExp, message?: string): void;
    doesNotMatch(actual: string, pattern: RegExp, message?: string): void;
  }
  const assert: Assert;
  export default assert;
}
