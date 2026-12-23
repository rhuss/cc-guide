#!/usr/bin/env node
// Browser probe for project themes (specs/010-theme-packs): open built pages in Chromium at
// 1280 x 800 with every http(s) request blocked and counted, and print one JSON object with
// the computed colors and fonts and the font faces that loaded. Values come from the first
// page that has the element. The caller asserts on it.
//
//   node tests/adapters/measure_theme.mjs <guide root> <format> <page.html>...
//   node tests/adapters/measure_theme.mjs --shot <guide root> <page.html> <out.png>
//
// Playwright comes from the guide project's node_modules. Exits 2 on a usage error.
import { createRequire } from 'node:module';
import { existsSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';

const args = process.argv.slice(2);
const shot = args[0] === '--shot';
if (shot) args.shift();
const [rootArg, ...rest] = args;
const format = shot ? null : rest.shift();
const pages = shot ? [rest[0]] : rest;
const SELECTORS = {
  antora: { header: '.navbar', body: 'body', text: '.doc', link: '.doc .paragraph a[href]:not(.unresolved), .doc .ulist a[href]:not(.unresolved)', heading: '.doc h1', code: '.doc pre code, .doc pre', side: '.nav-panel-explore' },
  mkdocs: { header: '.md-header', body: 'body', text: '.md-typeset', link: '.md-content .md-typeset p a[href], .md-content .md-typeset li a[href]', heading: '.md-typeset h1', code: '.md-typeset pre code', side: null },
  gfm: { header: null, body: 'body', text: 'body', link: 'body a[href]', heading: 'h1', code: 'pre', side: null },
};
if (!rootArg || !pages.length || (!shot && !SELECTORS[format]) || pages.some((p) => !p || !existsSync(p))) {
  console.error(`usage: measure_theme.mjs <guide root> <format> <page.html>... (missing: ${pages.filter((p) => !existsSync(p))})`);
  process.exit(2);
}

const require = createRequire(join(resolve(rootArg), 'package.json'));
const { chromium } = require('playwright');
const browser = await chromium.launch();
try {
  const tab = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  let remote = 0;
  await tab.route(/^https?:/, (route) => { remote += 1; return route.abort(); });
  const result = {};
  const loaded = new Set();
  for (const page of pages) {
    await tab.goto(pathToFileURL(resolve(page)).href, { waitUntil: 'load' });
    await tab.evaluate(() => document.fonts.ready);
    if (shot) { await tab.screenshot({ path: rest[1], fullPage: true }); continue; }
    const got = await tab.evaluate((sel) => {
      const style = (s) => { const el = s && document.querySelector(s); return el ? getComputedStyle(el) : null; };
      const out = {};
      const put = (key, css, prop) => { if (css) out[key] = css[prop]; };
      const header = style(sel.header);
      put('headerBackground', header, 'backgroundColor');
      put('headerColor', header, 'color');
      put('headerShadow', header, 'boxShadow');
      put('headerFont', header, 'fontFamily');
      put('pageBackground', style(sel.body), 'backgroundColor');
      put('sideBackground', style(sel.side), 'backgroundColor');
      put('textColor', style(sel.text), 'color');
      put('bodyFont', style(sel.text), 'fontFamily');
      put('linkColor', style(sel.link), 'color');
      put('headingFont', style(sel.heading), 'fontFamily');
      put('codeFont', style(sel.code), 'fontFamily');
      put('codeBackground', style(sel.code), 'backgroundColor');
      // The bundle's stylesheet keeps #e00 for unresolved links, so the computed values count.
      const parts = sel.header ? [...document.querySelectorAll(`${sel.header}, ${sel.header} *`)] : [];
      out.redHeader = parts.some((el) => {
        const css = getComputedStyle(el);
        return [css.boxShadow, css.backgroundColor, css.borderBottomWidth === '0px' ? '' : css.borderBottomColor]
          .some((v) => v.includes('rgb(238, 0, 0)'));
      });
      out.redHatFont = [...document.querySelectorAll('body, body *')]
        .some((el) => /red ?hat/i.test(getComputedStyle(el).fontFamily));
      out.loaded = [...document.fonts].filter((f) => f.status === 'loaded').map((f) => f.family.replace(/"/g, ''));
      return out;
    }, SELECTORS[format]);
    got.loaded.forEach((f) => loaded.add(f));
    for (const [key, value] of Object.entries(got)) {
      if (key.startsWith('red')) result[key] = result[key] || value;
      else if (!(key in result)) result[key] = value;
    }
  }
  if (!shot) console.log(JSON.stringify({ ...result, loaded: [...loaded].sort(), remoteRequests: remote }));
} finally {
  await browser.close();
}
