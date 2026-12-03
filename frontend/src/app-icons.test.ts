import { existsSync, readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";

import { Route } from "./routes/__root";

// The icon links and theme-color that __root.tsx puts in every page's head,
// and the files under public/ they point to. The files are generated from
// public/favicon.svg by scripts/make_icons.py.
//
// This file sits outside src/routes/ so that TanStack's route generator does
// not treat it as a route.

const PUBLIC = fileURLToPath(new URL("../public/", import.meta.url));

type Tag = Record<string, string | undefined>;

async function head(): Promise<{ meta: Tag[]; links: Tag[] }> {
  const h = await Route.options.head!({} as never);
  return {
    meta: (h.meta ?? []) as unknown as Tag[],
    links: (h.links ?? []) as unknown as Tag[],
  };
}

const isIcon = (link: Tag) => (link["rel"] ?? "").split(/\s+/).some((r) => r.endsWith("icon"));

function png(name: string) {
  const b = readFileSync(PUBLIC + name);
  expect(b.subarray(0, 8)).toEqual(Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]));
  const chunks: string[] = [];
  for (let at = 8; at < b.length; at += 12 + b.readUInt32BE(at)) {
    chunks.push(b.toString("latin1", at + 4, at + 8));
  }
  return {
    width: b.readUInt32BE(16),
    height: b.readUInt32BE(20),
    colourType: b[25],
    chunks,
  };
}

function svgTileFill(): string | undefined {
  const svg = readFileSync(PUBLIC + "favicon.svg", "utf8");
  return /<rect\b[^>]*\bfill="([^"]+)"/.exec(svg)?.[1];
}

describe("app icons in the root head", () => {
  it("links the .ico fallback, the SVG icon and the apple-touch icon, and no other icon", async () => {
    const { links } = await head();
    expect(links.filter(isIcon)).toEqual([
      { rel: "icon", href: "/favicon.ico", sizes: "32x32" },
      { rel: "icon", href: "/favicon.svg", type: "image/svg+xml" },
      { rel: "apple-touch-icon", href: "/apple-touch-icon.png" },
    ]);
  });

  it("keeps the stylesheet and font links", async () => {
    const { links } = await head();
    expect(links.filter((l) => !isIcon(l)).map((l) => l["rel"])).toEqual([
      "stylesheet",
      "preconnect",
      "preconnect",
      "stylesheet",
    ]);
  });

  it("sets theme-color to the icon's tile colour, the app's primary gold", async () => {
    const { meta } = await head();
    const theme = meta.filter((m) => m["name"] === "theme-color");
    expect(theme).toEqual([{ name: "theme-color", content: "#e8ab3e" }]);
    expect(svgTileFill()).toBe("#e8ab3e");
  });

  it("every linked icon file exists in public/", async () => {
    const { links } = await head();
    const hrefs = links.filter(isIcon).map((l) => l["href"] ?? "");
    expect(hrefs.length).toBeGreaterThan(0);
    for (const href of hrefs) {
      expect(href.startsWith("/"), href).toBe(true);
      expect(existsSync(PUBLIC + href.slice(1)), `${href} missing from public/`).toBe(true);
    }
  });
});

describe("app icon files", () => {
  it("favicon.svg draws the letter as paths, not font text", () => {
    const svg = readFileSync(PUBLIC + "favicon.svg", "utf8");
    expect(svg).toContain('viewBox="0 0 64 64"');
    expect(svg).toContain("<path");
    expect(svg).not.toContain("<text");
  });

  it("favicon.ico holds 16, 32 and 48 px images", () => {
    const b = readFileSync(PUBLIC + "favicon.ico");
    expect(b.readUInt16LE(0)).toBe(0);
    expect(b.readUInt16LE(2)).toBe(1); // 1 = icon
    const count = b.readUInt16LE(4);
    const sizes = Array.from({ length: count }, (_, i) => [b[6 + 16 * i], b[7 + 16 * i]]);
    expect(sizes.sort((x, y) => (x[0] ?? 0) - (y[0] ?? 0))).toEqual([
      [16, 16],
      [32, 32],
      [48, 48],
    ]);
  });

  it("apple-touch-icon.png is 180 x 180 and fully opaque", () => {
    const p = png("apple-touch-icon.png");
    expect([p.width, p.height]).toEqual([180, 180]);
    expect(p.colourType).toBe(2); // truecolour without an alpha channel
    expect(p.chunks).not.toContain("tRNS"); // and no transparent colour key
  });

  it("icon-512.png is 512 x 512", () => {
    const p = png("icon-512.png");
    expect([p.width, p.height]).toEqual([512, 512]);
  });
});
