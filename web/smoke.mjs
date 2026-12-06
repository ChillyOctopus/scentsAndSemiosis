// Plays the built site in headless Chrome, both modes to the end, under the CSP from dist/_headers:
//
//   node build.mjs && node smoke.mjs                 # Story and Mirror at 390 px, then Story at 1280 px
//   node smoke.mjs --shots ../screenshots            # and save a screenshot of each screen
//
// It fails on a page error, a CSP violation, a request that fails, a cover, menu, or choices that don't come as they
// should, or a final list whose icons don't load. Uses the Chrome that's installed (playwright-core downloads no
// browser); GitHub's Ubuntu runners have one.
import { spawn } from 'node:child_process';
import { mkdirSync } from 'node:fs';
import { chromium } from 'playwright-core';

const shotsAt = process.argv.includes('--shots') ? process.argv[process.argv.indexOf('--shots') + 1] : null;
if (shotsAt) mkdirSync(shotsAt, { recursive: true });
const port = 4390 + Math.floor(Math.random() * 100);
const base = `http://127.0.0.1:${port}/`;

const server = spawn(process.execPath, [new URL('./serve.mjs', import.meta.url).pathname], {
  env: { ...process.env, PORT: String(port) },
  stdio: 'ignore',
});
const browser = await chromium.launch({ channel: 'chrome', args: ['--password-store=basic', ...(process.env.CI ? ['--no-sandbox'] : [])] });

const endings = /^(That's enough for one night|Actually, you're done for the night|That's enough|Enough|You've remembered enough for now|No, you've remembered all you need to|You're done here|It suffices\. Enough|Time for bed)\.$/;

async function play({ mode, width }) {
  const height = width < 600 ? 844 : 900;
  const page = await browser.newPage({ viewport: { width, height } });
  const problems = [];
  page.on('pageerror', (error) => problems.push(`page error: ${error.message}`));
  page.on('console', (message) => message.type() === 'error' && problems.push(`console: ${message.text()}`));
  page.on('requestfailed', (request) => problems.push(`request failed: ${request.url()}`));
  page.on('response', (response) => response.status() >= 400 && problems.push(`${response.status()}: ${response.url()}`));
  await page.addInitScript(() => {
    document.addEventListener('securitypolicyviolation', (e) => console.error(`CSP: ${e.violatedDirective} ${e.blockedURI}`));
  });

  let shot = 0;
  const snap = async (name) => {
    if (shotsAt) await page.screenshot({ path: `${shotsAt}/${mode}-${width}-${String(++shot).padStart(2, '0')}-${name}.png` });
  };
  // Waits until the game has stopped writing: the output unchanged for longer than a beat (a second), so the beat
  // before a screen's choices isn't taken for the end of it.
  const settle = async (quiet = 1300) => {
    let last = '';
    let since = Date.now();
    for (const start = Date.now(); Date.now() - start < 30000; ) {
      const now = await page.evaluate(() => document.querySelector('#output').innerHTML);
      if (now !== last) [last, since] = [now, Date.now()];
      else if (Date.now() - since >= quiet) return;
      await page.waitForTimeout(150);
    }
    throw new Error(`${mode} ${width}: the game never settled`);
  };
  const link = (selector, text) => page.locator(selector, text ? { hasText: text } : {}).first();
  const key = () => page.keyboard.press('Space');
  // At a pause, a click anywhere goes on, as a tap does on a phone; the phone runs click near the window's foot, where
  // a pause has no links.
  const pause = () => (width < 600 ? page.mouse.click(width / 2, height - 40) : key());

  await page.goto(base);
  // Once the game has loaded, the cover fades in over 5 s, with the menu in the row under the site's header: no
  // Heavy Petal card first, and no key to press.
  await link('#menu a', 'Begin').waitFor({ timeout: 30000 });
  if (await page.locator('img[alt="Heavy Petal"]').count()) problems.push('the Heavy Petal card is back');
  await page.waitForTimeout(5600);
  await snap('cover');
  const cover = await page.evaluate(() => getComputedStyle(document.querySelector('.petalfade')).opacity);
  if (cover !== '1') problems.push(`the cover never faded in (opacity ${cover})`);
  const menu = await page.locator('#menu a').allTextContents();
  if (menu.join() !== 'Begin,Modes,Content') problems.push(`the menu is ${JSON.stringify(menu)}`);

  await link('#menu a', 'Content').click();
  await settle();
  await snap('content');
  const warnings = await page.locator('.warntext li').count();
  if (warnings !== 4) problems.push(`the content warnings have ${warnings} items, not 4`);
  await link('#menu a', 'Modes').click();
  await settle();
  await snap('modes');
  await link('.modetxt a', mode === 'story' ? 'Story' : 'Mirror').click();
  await settle();
  if (await page.locator('.subnav').isVisible()) problems.push('the menu stayed once the game began');
  if (mode === 'story') {
    await link('#output a', "A giant's secret heart.").click();
    await link('#output a', 'what they are to you now.').click();
  } else {
    await link('#output a', 'You will not need long.').click();
  }

  let kept = 0;
  let screens = 0;
  for (let turn = 0; turn < 200; turn++) {
    await settle();
    if (await page.locator('table.lastlist').count()) break;
    const choices = await page.locator('table.choicelist a, .interrupt-choice a').allTextContents();
    if (choices.length === 0) {
      if (screens++ < 3 || turn % 12 === 0) await snap('pause');
      await pause();
      continue;
    }
    // Every screen of choices here comes a beat after the text before it, and fades in (scents/screen.py's `beat`).
    // By the time the page has settled, the fade is over.
    const fade = await page.locator('table.choicelist a, .interrupt-choice a').first().evaluate((choice) => {
      const fading = choice.closest('.appear');
      return fading ? getComputedStyle(fading).opacity : null;
    });
    if (fade === null) problems.push('a screen of choices came without a beat');
    else if (fade !== '1') problems.push(`a screen of choices stopped fading in at opacity ${fade}`);
    const meanings = choices.some((text) => text.startsWith('None of these feel right'));
    const target = await page.locator('table.choicelist a, .interrupt-choice a').first().boundingBox();
    if (width < 640 && target.height < 44) problems.push(`a choice is ${target.height} px tall, under 44`);
    if (meanings) {
      if (kept === 0) await snap('meanings');
      await link('table.choicelist a').click();
      kept++;
    } else if (choices.includes("I've got what I need.")) {
      await snap('stop-offer');
      await link('.interrupt-choice a', "I've got what I need.").click();
    } else if (choices.some((text) => endings.test(text))) {
      await snap('bottles-with-end');
      await link('table.choicelist a', choices.find((text) => endings.test(text))).click();
    } else {
      if (kept === 0) await snap('bottles');
      await link('table.choicelist a').click();
    }
  }

  await settle();
  const rows = await page.locator('table.lastlist tr').count();
  await snap('list');
  // A beat after the list, the closing options fade in over 4 s, with no key pressed.
  await page.locator('.finoptions.fadein').waitFor({ state: 'attached', timeout: 5000 });
  await page.waitForTimeout(4600);
  await snap('closing');
  const icons = await page.$$eval('table.lastlist img', (images) => images.map((image) => image.complete && image.naturalWidth > 0));
  if (rows !== kept) problems.push(`the final list has ${rows} rows for ${kept} meanings kept`);
  if (rows === 0 || icons.length !== rows || icons.includes(false)) problems.push(`the final list's icons: ${JSON.stringify(icons)}`);
  const closing = await page.evaluate(() => getComputedStyle(document.querySelector('.finoptions')).opacity);
  if (closing !== '1') problems.push(`the closing options never faded in (opacity ${closing})`);
  const closingLinks = await page.locator('.finoptions a').allTextContents();
  if (closingLinks.join() !== 'endnotes,restart') problems.push(`the closing options are ${JSON.stringify(closingLinks)}`);
  if (await page.evaluate(() => document.documentElement.scrollWidth > window.innerWidth)) problems.push('the page scrolls sideways');
  await link('.finoptions a', 'endnotes').click();
  await settle();
  await snap('endnotes');
  if (!(await page.locator('table.abouttable').count())) problems.push('the endnotes never showed');
  await page.close();
  console.log(`smoke: ${mode} at ${width} px, ${kept} meanings kept, ${problems.length ? 'FAILED' : 'ok'}`);
  return problems.map((problem) => `${mode} ${width}: ${problem}`);
}

let failures = [];
try {
  failures = [
    ...(await play({ mode: 'story', width: 390 })),
    ...(await play({ mode: 'mirror', width: 390 })),
    ...(await play({ mode: 'story', width: 1280 })),
  ];
} finally {
  await browser.close();
  server.kill();
}
if (failures.length) {
  console.error(failures.join('\n'));
  process.exit(1);
}
