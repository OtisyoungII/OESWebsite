const assert = require('node:assert/strict');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

const origin = process.env.OES_LOCAL_PREVIEW || 'http://127.0.0.1:5057';
assert.match(origin, /^http:\/\/127\.0\.0\.1:\d+$/);
const api = '**/api/chat';
const generation = 'Eyeball could not generate a reply. Try again.';
const invalid = 'Eyeball returned an incomplete or invalid reply. Try again.';
const connection = 'The connection to Eyeball was interrupted. Try again.';

function frame(event, data) {
    return 'event: ' + event + '\ndata: ' + JSON.stringify(data) + '\n\n';
}
function stream(route, body) {
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body });
}
function reply(route, text) {
    return stream(route, frame('start', {}) + frame('delta', { text }) + frame('done', {}));
}

async function main() {
    const browser = await chromium.launch({ channel: 'msedge', headless: true });
    try {
        for (const width of [1440, 390]) {
            const page = await browser.newPage({ viewport: { width, height: 900 }, reducedMotion: 'reduce' });
            await page.route('**/*', route => route.request().url().startsWith(origin + '/') ? route.continue() : route.abort());
            async function open() {
                await page.goto(origin);
                await page.locator('[data-oes-core]').focus();
                await page.keyboard.press('Enter');
            }
            async function send(text) {
                await page.locator('textarea').fill(text);
                await page.locator('[data-chat-send]').click();
            }
            async function failure(text) {
                await page.getByText(text, { exact: true }).waitFor();
                assert.equal(await page.getByRole('button', { name: 'Retry message' }).count(), 1);
                assert.equal(await page.locator('[data-chat-send]').isDisabled(), false);
            }

            await open();
            await send('hello');
            await failure(generation); // Real disabled Flask endpoint.

            for (const [name, expected, simulate] of [
                ['generation failed', generation, route => stream(route, frame('error', { code: 'generation_failed' }))],
                ['invalid response', invalid, route => stream(route, frame('error', { code: 'invalid_response' }))],
                ['empty response', invalid, route => stream(route, frame('done', {}))],
                ['incomplete response', invalid, route => stream(route, frame('start', {}))],
                ['malformed response', invalid, route => stream(route, 'event: delta\ndata: {\n\n')],
                ['interrupted connection', connection, route => route.abort('connectionreset')],
            ]) {
                await open();
                let attempts = 0;
                await page.route(api, route => ++attempts === 1 ? simulate(route) : reply(route, 'RETRY RESPONSE'));
                await send(name);
                await failure(expected);
                assert.equal(attempts, 1);
                await page.getByRole('button', { name: 'Retry message' }).click();
                await page.getByText('RETRY RESPONSE', { exact: true }).waitFor();
                assert.equal(attempts, 2);
                assert.equal(await page.locator('.eyeball-chat__message--user').count(), 1);
                await page.unroute(api);
            }

            await open();
            let held;
            await page.route(api, route => {
                if (route.request().postDataJSON().message === 'first') held = route;
                else return reply(route, 'NEW RESPONSE');
            });
            const firstRequested = page.waitForRequest(api);
            await send('first');
            await firstRequested;
            await page.locator('[data-chat-stop]').click();
            await send('second');
            await page.getByText('NEW RESPONSE', { exact: true }).waitFor();
            await held.fulfill({ status: 200, contentType: 'text/event-stream', body: frame('delta', { text: 'STALE RESPONSE' }) }).catch(() => {});
            assert.equal(await page.getByText('STALE RESPONSE', { exact: true }).count(), 0);
            await page.unroute(api);

            await open();
            await page.clock.install();
            await page.route(api, () => {});
            const requested = page.waitForRequest(api);
            await send('timeout');
            await requested;
            await page.getByText('Thinking', { exact: true }).waitFor();
            await page.clock.fastForward(12001);
            await page.getByText('Still working', { exact: true }).waitFor();
            await page.clock.fastForward(318000);
            await failure('Eyeball took too long to respond. Try again.');
            console.log(width + 'px PASS: real disabled endpoint, SSE success and failure categories, manual retry, Stop and timeout');
            await page.close();
        }
    } finally {
        await browser.close();
    }
}
main().catch(error => { console.error(error); process.exitCode = 1; });
