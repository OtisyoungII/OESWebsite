const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
    const source = fs.readFileSync(
        path.join(__dirname, '../static/js/product-intelligence.js'), 'utf8');
    const module = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
    assert.equal(module.platformCategory(500), 'mobile');
    assert.equal(module.platformCategory(900), 'tablet');
    assert.equal(module.platformCategory(1200), 'desktop');

    const element = { closest: selector => selector === '[data-product-event]' ? {
        dataset: { productEvent:'testflight_link_activated', productTarget:'chaseingreen' }
    } : null };
    const logical = module.activationFrom(element);
    assert.deepEqual(logical, {event:'testflight_link_activated', productTarget:'chaseingreen'});
    // Mouse, touch and keyboard activation all converge on the browser's single click event.
    for (const source of ['mouse', 'touch', 'keyboard']) {
        assert.deepEqual(module.activationFrom(element), logical, source);
    }
    assert.deepEqual(module.productEventPayload(logical), {
        event:'testflight_link_activated', dimensions:{product_target:'chaseingreen'}
    });
    assert.deepEqual(module.productEventPayload({event:'eyeball_clarification_rephrase',
        clarificationReason:'ambiguous_typo'}), {event:'eyeball_clarification_rephrase',
        dimensions:{clarification_reason:'ambiguous_typo'}});
    for (const invalid of [
        {event:'unknown'},
        {event:'testflight_link_activated', productTarget:'private'},
        {event:'eyeball_opened', language:'en', message:'private'},
        {event:'website_session_started', platform:'raw user agent', language:'en'},
        {event:'eyeball_clarification_rephrase', clarificationReason:'private text'},
    ]) assert.equal(module.validProductEvent(invalid), false);
    const affiliate = module.activationFrom({closest: () => ({dataset: {
        productEvent:'affiliate_link_activated', affiliateTarget:'aquaperps'
    }})});
    assert.deepEqual(module.productEventPayload(affiliate), {
        event:'affiliate_link_activated', dimensions:{affiliate_target:'aquaperps'}
    });
    for (const detail of [
        {event:'affiliate_link_activated'},
        {event:'affiliate_link_activated', affiliateTarget:'https://example.com/?code=private'},
        {event:'affiliate_link_activated', affiliateTarget:'aquaperps', url:'private'},
        {event:'affiliate_link_activated', affiliateTarget:'aquaperps', productTarget:'chaseingreen'},
        {event:'external_product_link_activated', affiliateTarget:'aquaperps'}
    ]) assert.equal(module.validProductEvent(detail), false);
    console.log('PASS product intelligence bounded client assertions');
})().catch(error => { console.error(error); process.exitCode = 1; });
