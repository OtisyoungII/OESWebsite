const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const origin = process.env.OES_LOCAL_PREVIEW || 'http://127.0.0.1:5095';
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(origin)) throw new Error('Use a local loopback preview.');

async function main() {
    const browser = await chromium.launch({ channel: 'msedge', headless: true });
    try {
        const guide = '/chaseingreen/onboarding/aquafunded';
        for (const width of [390, 768, 1440]) {
            const page = await browser.newPage({ viewport: { width, height: 900 }, reducedMotion: 'reduce' });
            const errors = [];
            page.on('pageerror', error => errors.push(error.name));
            await page.route('**/*', route => route.request().url().startsWith(origin + '/') ?
                route.continue() : route.abort());
            for (const path of ['/', '/products', '/chaseingreen', '/chaseingreen/getting-started',
                '/chaseingreen/onboarding', guide, '/chaseingreen/android', '/privacy',
                '/drinks-with-friendz/privacy']) {
                assert.equal((await page.goto(origin + path)).status(), 200, path);
                assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth + 2),
                    width + 'px overflow: ' + path);
            }
            for (const path of ['/', '/chaseingreen']) {
                await page.goto(origin + path);
                const entry = page.locator('.aqua-entry').getByRole('link', { name: /AquaFunded Onboarding . Step-by-Step Guide/ });
                assert.ok(await entry.isVisible());
                await entry.click();
                await page.waitForURL('**' + guide);
            }
            assert.equal(await page.locator('[data-marketing-click="affiliate"]').getAttribute('href'),
                'https://www.aquafunded.com/?afmc=121w');
            const steps = page.getByRole('navigation', { name: 'Guide steps' }).locator('ol').getByRole('link');
            assert.equal(await steps.count(), 13);
            for (const link of await steps.all()) {
                assert.equal(await page.locator(await link.getAttribute('href')).count(), 1);
            }
            await steps.getByText("Sign in to MatchTrader", { exact: true }).focus();
            await page.keyboard.press('Enter');
            await page.waitForURL('**#platform');
            const image = page.locator('.guide-app-reference img');
            await image.scrollIntoViewIfNeeded();
            await image.evaluate(element => element.decode());
            assert.ok(await image.evaluate(element => element.naturalWidth > 0));
            const summary = page.locator('#troubleshoot summary').first();
            await summary.focus();
            await page.keyboard.press('Enter');
            assert.equal(await page.locator('#troubleshoot details[open]').count(), 1);
            assert.equal(await page.locator('.platform-warning:visible').count(), 4);
            await page.locator('#platform .guide-step-links').getByRole('link', { name: /^Previous/ }).click();
            await page.waitForURL('**#account');
            await page.locator('#account .guide-step-links').getByRole('link', { name: /^Next/ }).click();
            await page.waitForURL('**#platform');
            const captures = process.env.OES_REVIEW_SCREENSHOTS;
            if (captures && width === 1440) {
                await page.locator('#matchtrader .platform-warning').screenshot({ path: captures + '/matchtrader-warning.png' });
                await page.locator('#matchtrader .guide-reference').screenshot({ path: captures + '/matchtrader-selection.png' });
                await page.goto(origin + '/');
                await page.locator('[data-product-stage] .aqua-entry').evaluate(element => element.scrollIntoView({ block: 'center' }));
                await page.screenshot({ path: captures + '/homepage-onboarding.png' });
                await page.goto(origin + guide);
            }
            if (captures && width === 390) {
                await page.locator('#matchtrader .guide-reference').evaluate(element => element.scrollIntoView({ block: 'center' }));
                await page.locator('#matchtrader .guide-reference img').evaluate(element => element.decode());
                await page.screenshot({ path: captures + '/mobile-guide.png' });
            }
            const references = page.locator('.guide-reference');
            if (process.env.OES_AQUA_VISUAL_REVIEW === '1') {
                assert.equal(await references.count(), 16);
                for (const figure of await references.all()) {
                    const screenshot = figure.locator('img');
                    await screenshot.scrollIntoViewIfNeeded();
                    await screenshot.evaluate(element => element.decode());
                    assert.ok(await screenshot.evaluate(element => element.naturalWidth > 0));
                    const link = figure.getByText('Enlarge', { exact: true });
                    assert.equal(await link.getAttribute('href'), await screenshot.getAttribute('src'));
                }
                await references.first().getByText('Enlarge', { exact: true }).click();
                await page.waitForURL('**/_review/aquafunded/start.png');
                await page.goBack();
            } else {
                assert.equal(await references.count(), 0);
            }
            await page.goto(origin + '/previews/hamtramck-parks');
            assert.equal(await page.locator('h1').count(), 1);
            assert.deepEqual(errors, []);
            console.log(width + 'px: nine routes, guide links, images and keyboard checks passed');
            await page.close();
        }
    } finally {
        await browser.close();
    }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
