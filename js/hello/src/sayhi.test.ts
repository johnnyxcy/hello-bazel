import { describe, expect, it } from "vitest";

import { greeting } from "./say";

describe("greeting", () => {
  it("uses a default name", () => {
    expect(greeting()).toBe("Hello, World!");
  });

  it("accepts an explicit name", () => {
    expect(greeting("Bazel")).toBe("Hello, Bazel!");
  });
});
