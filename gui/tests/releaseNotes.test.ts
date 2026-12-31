import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import { blocks, imageUrl, isOlder, spans } from "../src/lib/releaseNotes.ts";

test("headings, lists with wrapped lines and paragraphs", () => {
  assert.deepEqual(blocks("### New\n\n- **One.** First\n  goes on\n- Two\n\nWords\nmore"), [
    { kind: "heading", text: "New" },
    { kind: "list", items: ["**One.** First goes on", "Two"] },
    { kind: "paragraph", text: "Words more" },
  ]);
  assert.deepEqual(blocks(""), []);
});

test("bold, code and the words of a link", () => {
  assert.deepEqual(spans("**Bold** with `code` ([#9](https://example.org/9))"), [
    { kind: "strong", text: "Bold" },
    { kind: "text", text: " with " },
    { kind: "code", text: "code" },
    { kind: "text", text: " (#9)" },
  ]);
});

test("a picture stands on its own, with its caption below", () => {
  assert.deepEqual(blocks("- One\n\n![A theme](docs/a.png)\n*Like this*"), [
    { kind: "list", items: ["One"] },
    { kind: "image", alt: "A theme", src: "docs/a.png" },
    { kind: "paragraph", text: "*Like this*" },
  ]);
  assert.deepEqual(spans("*Like this*, 2 * 3 * 4"), [
    { kind: "em", text: "Like this" },
    { kind: "text", text: ", 2 * 3 * 4" },
  ]);
});

test("pictures come from the release and from nowhere else", () => {
  const files = "https://raw.githubusercontent.com/LabRaTox/EdgeDisplayWidgets/";
  assert.equal(imageUrl("docs/a.png", "1.9.4"), `${files}v1.9.4/docs/a.png`);
  assert.equal(imageUrl(`${files}main/docs/a.png`, "1.9.4"), `${files}main/docs/a.png`);
  for (const src of ["https://example.org/a.png", "//example.org/a.png", "../../../x/y/a.png", "data:image/png,x"]) {
    assert.equal(imageUrl(src, "1.9.4"), null, src);
  }
});

test("versions compare by number", () => {
  assert.ok(isOlder("1.9.2", "1.10.0"));
  assert.ok(isOlder("1.9", "1.9.1"));
  assert.ok(!isOlder("1.9.0", "1.9"));
  assert.ok(!isOlder("2.0.0", "1.9.9"));
});

test("every error of the backend has a text", () => {
  const read = (path: string) => readFileSync(new URL(`../../${path}`, import.meta.url), "utf8");
  const codes = new Set([
    ...[...read("backend/updates.py").matchAll(/UpdateError\("(\w+)"\)/g)].map((m) => m[1]),
    ...[...read("backend/update.sh").matchAll(/(?:state failed |error=)(\w+)/g)].map((m) => m[1]),
  ]);
  assert.ok(codes.size > 12);
  for (const language of ["de", "en"]) {
    const texts = JSON.parse(read(`gui/src/i18n/${language}.json`)) as Record<string, string>;
    assert.deepEqual([...codes].filter((code) => !texts[`update.error.${code}`]), [], language);
  }
});
