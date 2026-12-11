import { readFileSync } from "node:fs";
import { resolve } from "node:path";

import { defineConfig } from "vite";
import type { Plugin } from "vite";

import react from "@vitejs/plugin-react";

const GUI_FILENAME = "DocFlow_AI_v22.html";

const VIRTUAL_MODULE_ID = "virtual:docflow-gui";

const RESOLVED_MODULE_ID =
  "\0" + VIRTUAL_MODULE_ID;

interface GuiDesign {
  styles: string[];

  logoLight: string;

  logoDark: string;

  navigationIcons: Record<string, string>;
  showcaseMarkup: string;
}

function readGuiDesign(
  filename: string,
): GuiDesign {
  let source: string;

  try {
    source = readFileSync(filename, "utf8");
  } catch {
    throw new Error(
      [
        "DocFlow AI: GUI design reference could not be opened.",
        `Expected file: ${filename}`,
        "Copy the original GUI HTML file into frontend/design-reference.",
      ].join("\n"),
    );
  }

  const markup = source.replace(
    /<script\b[^>]*>[\s\S]*?<\/script\s*>/gi,
    "",
  );

  const styles = Array.from(
    markup.matchAll(
      /<style\b[^>]*>([\s\S]*?)<\/style\s*>/gi,
    ),
    (match) => match[1],
  );

  if (styles.length !== 19) {
    throw new Error(
      `DocFlow AI: Expected 19 GUI stylesheets, found ${styles.length}.`,
    );
  }

  const images = Array.from(
    markup.matchAll(/<img\b[^>]*>/gi),
    (match) => match[0],
  );

  function getLogo(
    variant: "light" | "dark",
  ): string {
    const image = images.find((tag) =>
      new RegExp(
        `\\bdf-brand-${variant}\\b`,
      ).test(tag),
    );

    const value = image?.match(
      /\bsrc\s*=\s*(["'])(.*?)\1/i,
    )?.[2];

    if (
      !value ||
      !/^data:image\/webp;base64,[A-Za-z0-9+/=]+$/.test(
        value,
      )
    ) {
      throw new Error(
        `DocFlow AI: Original ${variant} logo is missing.`,
      );
    }

    return value;
  }

  const navigationBlock = source.match(
    /const\s+companyNavItems\s*=\s*\[([\s\S]*?)\];/,
  )?.[1];

  if (!navigationBlock) {
    throw new Error(
      "DocFlow AI: Original navigation icons could not be found.",
    );
  }

  const navigationIcons: Record<string, string> =
    {};

  const iconMatches =
    navigationBlock.matchAll(
      /\{\s*id:\s*'([^']+)',\s*label:\s*'([^']+)',\s*icon:\s*'([^']+)'\s*\}/g,
    );

  for (const match of iconMatches) {
    const id = match[1];

    const icon = match[3];

    const invalidElement =
      /<(?!\/?(?:path|rect|circle|line|polyline|polygon|ellipse)\b)/i;

    const invalidAttribute =
      /\bon[a-z]+\s*=|\bhref\s*=|javascript:|<script/i;

    if (
      invalidElement.test(icon) ||
      invalidAttribute.test(icon)
    ) {
      throw new Error(
        `DocFlow AI: Invalid SVG content in icon ${id}.`,
      );
    }

    navigationIcons[id] = icon;
  }

  const requiredIcons = [
    "dashboard",
    "upload",
    "library",
    "review",
    "validation",
    "duplicates",
    "po-matching",
    "analytics",
    "export",
    "team",
  ];

  for (const icon of requiredIcons) {
    if (!navigationIcons[icon]) {
      throw new Error(
        `DocFlow AI: Missing original icon ${icon}.`,
      );
    }
  }

  const showcaseMarkup = markup.match(
    /<aside\b[^>]*class="hidden lg:flex lg:w-\[48%\][^>]*>[\s\S]*?<\/aside>/,
  )?.[0];

  if (!showcaseMarkup) {
    throw new Error(
      "Original v22 showcase is missing.",
    );
  }

  return {
    showcaseMarkup,
    styles,

    logoLight: getLogo("light"),

    logoDark: getLogo("dark"),

    navigationIcons,
  };
}

function docflowGuiPlugin(): Plugin {
  let referencePath = "";

  function getDesign() {
    return readGuiDesign(referencePath);
  }

  return {
    name: "docflow-original-gui",

    enforce: "pre",

    configResolved(config) {
      referencePath = resolve(
        config.root,
        "design-reference",
        GUI_FILENAME,
      );
    },

    buildStart() {
      getDesign();

      this.addWatchFile(referencePath);
    },

    resolveId(id) {
      if (id === VIRTUAL_MODULE_ID) {
        return RESOLVED_MODULE_ID;
      }

      return null;
    },

    load(id) {
      if (id !== RESOLVED_MODULE_ID) {
        return null;
      }

      this.addWatchFile(referencePath);

      const design = getDesign();

      return [
        `export const showcaseMarkup = ${JSON.stringify(design.showcaseMarkup)};`,
        `export const logoLight = ${JSON.stringify(
          design.logoLight,
        )};`,

        `export const logoDark = ${JSON.stringify(
          design.logoDark,
        )};`,

        `export const navigationIcons = ${JSON.stringify(
          design.navigationIcons,
        )};`,
      ].join("\n");
    },

    transformIndexHtml() {
      const design = getDesign();

      return design.styles.map(
        (stylesheet, index) => ({
          tag: "style",

          attrs: {
            "data-docflow-gui-style": String(
              index + 1,
            ),
          },

          children: stylesheet,

          injectTo: "head" as const,
        }),
      );
    },

    configureServer(server) {
      server.watcher.add(referencePath);

      server.watcher.on("change", (filename) => {
        if (
          resolve(filename) ===
          resolve(referencePath)
        ) {
          server.moduleGraph.invalidateAll();

          server.ws.send({
            type: "full-reload",
            path: "*",
          });
        }
      });
    },
  };
}

export default defineConfig({
  plugins: [
    docflowGuiPlugin(),

    react(),
  ],

  server: {
    host: "127.0.0.1",

    port: 5173,

    strictPort: true,

    open: false,
  },

  build: {
    outDir: "dist",

    assetsDir: "assets",

    sourcemap: false,
  },
});