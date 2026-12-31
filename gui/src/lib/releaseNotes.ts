/**
 * The notes of a release, taken apart into headings, lists, paragraphs and
 * pictures.
 *
 * Only what the changelog uses. The window builds elements from it and never
 * HTML, so nothing in a release's text can run in the window.
 */
export type Block =
  | { kind: "heading"; text: string }
  | { kind: "paragraph"; text: string }
  | { kind: "list"; items: string[] }
  | { kind: "image"; alt: string; src: string };

export type Span = { kind: "text" | "strong" | "em" | "code"; text: string };

const FILES = "https://raw.githubusercontent.com/LabRaTox/EdgeDisplayWidgets/";

/**
 * Where a picture of the notes lies, or null if it is not one of ours.
 *
 * A path as in the changelog means the file as it was in that release.
 */
export function imageUrl(src: string, version: string): string | null {
  const base = `${FILES}v${version}/`;
  try {
    const url = new URL(src, base).href;
    return url.startsWith(FILES) ? url : null;
  } catch {
    return null;
  }
}

export function blocks(notes: string): Block[] {
  const result: Block[] = [];
  let items: string[] = [];
  let paragraph: string[] = [];
  const flush = () => {
    if (paragraph.length) result.push({ kind: "paragraph", text: paragraph.join(" ") });
    if (items.length) result.push({ kind: "list", items });
    paragraph = [];
    items = [];
  };
  for (const line of notes.split(/\r?\n/)) {
    const heading = /^#{1,6}\s+(.*)/.exec(line)?.[1];
    const item = /^[-*]\s+(.*)/.exec(line)?.[1];
    const image = /^\s*!\[([^\]]*)\]\(([^)\s]+)\)\s*$/.exec(line);
    if (heading !== undefined) {
      flush();
      result.push({ kind: "heading", text: heading });
    } else if (image) {
      flush();
      result.push({ kind: "image", alt: image[1]!, src: image[2]! });
    } else if (item !== undefined) {
      if (paragraph.length) flush();
      items.push(item);
    } else if (!line.trim()) {
      flush();
    } else if (items.length) {
      // The indented rest of the last item.
      items[items.length - 1] += ` ${line.trim()}`;
    } else {
      paragraph.push(line.trim());
    }
  }
  flush();
  return result;
}

/** Bold, italic, code and links within a line. A link keeps only its words. */
export function spans(text: string): Span[] {
  return text
    .replace(/\[([^\]]+)\]\([^)\s]+\)/g, "$1")
    .split(/(\*\*[^*]+\*\*|\*[^*\s](?:[^*]*[^*\s])?\*|`[^`]+`)/)
    .filter(Boolean)
    .map((part): Span => {
      if (part.startsWith("**") && part.length > 4) return { kind: "strong", text: part.slice(2, -2) };
      if (part.startsWith("`") && part.length > 2) return { kind: "code", text: part.slice(1, -1) };
      if (/^\*[^*]+\*$/.test(part)) return { kind: "em", text: part.slice(1, -1) };
      return { kind: "text", text: part };
    });
}

/** Whether version `a` is older than `b`; both like `1.9.2`. */
export function isOlder(a: string, b: string): boolean {
  const [left, right] = [a, b].map((v) => v.split(".").map((n) => Number.parseInt(n, 10) || 0));
  for (let i = 0; i < Math.max(left!.length, right!.length); i += 1) {
    const difference = (left![i] ?? 0) - (right![i] ?? 0);
    if (difference !== 0) return difference < 0;
  }
  return false;
}
