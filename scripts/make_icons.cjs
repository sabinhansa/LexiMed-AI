#!/usr/bin/env node
// Rebuild the app icon files from web/icons/app-icon.svg.
//   node scripts/make_icons.cjs
// Needs Node and Playwright with Chromium (npx playwright install chromium).
// Writes web/icons/apple-touch-icon.png, assets/macos/icon-1024.png and
// assets/macos/LexiMed.icns (PNG payloads, which macOS reads directly).
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");

const ROOT = path.resolve(__dirname, "..");
const svg = fs.readFileSync(path.join(ROOT, "web/icons/app-icon.svg"), "utf8");

// ICNS entry types that carry PNG data, by pixel size.
const ICNS = [["icp4", 16], ["icp5", 32], ["icp6", 64], ["ic07", 128], ["ic08", 256],
              ["ic09", 512], ["ic10", 1024], ["ic11", 32], ["ic12", 64], ["ic13", 256], ["ic14", 512]];

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  const render = async (size) => {
    await page.setViewportSize({ width: size, height: size });
    await page.setContent(`<html><body style="margin:0;background:transparent">${svg.replace("<svg ", `<svg width="${size}" height="${size}" `)}</body></html>`);
    return page.screenshot({ omitBackground: true, clip: { x: 0, y: 0, width: size, height: size } });
  };
  const cache = {};
  const png = async (s) => (cache[s] ??= await render(s));

  fs.mkdirSync(path.join(ROOT, "assets/macos"), { recursive: true });
  fs.writeFileSync(path.join(ROOT, "assets/macos/icon-1024.png"), await png(1024));
  // iOS/Safari pinned icon: no transparent margin, a full square.
  await page.setViewportSize({ width: 180, height: 180 });
  await page.setContent(`<html><body style="margin:0">${svg.replace("<svg ", '<svg width="236" height="236" style="margin:-28px" ')}</body></html>`);
  fs.writeFileSync(path.join(ROOT, "web/icons/apple-touch-icon.png"),
    await page.screenshot({ clip: { x: 0, y: 0, width: 180, height: 180 } }));

  const parts = [];
  for (const [type, size] of ICNS) {
    const data = await png(size);
    const head = Buffer.alloc(8);
    head.write(type, 0, "ascii");
    head.writeUInt32BE(data.length + 8, 4);
    parts.push(head, data);
  }
  const body = Buffer.concat(parts);
  const head = Buffer.alloc(8);
  head.write("icns", 0, "ascii");
  head.writeUInt32BE(body.length + 8, 4);
  fs.writeFileSync(path.join(ROOT, "assets/macos/LexiMed.icns"), Buffer.concat([head, body]));
  await browser.close();
  console.log("icons written");
})();
