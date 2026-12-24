const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
    global.document = {querySelectorAll: () => []};
    const source = fs.readFileSync(path.join(__dirname, '../static/js/affiliates.js'), 'utf8');
    const {copyPublicValue} = await import('data:text/javascript;base64,' + Buffer.from(source).toString('base64'));
    let copied, focused = false, selected = false;
    const input = {value:'oessystems01', focus: () => {focused=true;}, select: () => {selected=true;}};
    assert.equal(await copyPublicValue(input, {writeText: async value => {copied = value;}}), true);
    assert.equal(copied, 'oessystems01');
    assert.equal(focused, false);
    input.value = 'https://otisexecutionsystems.com/affiliates/aquaperps';
    assert.equal(await copyPublicValue(input, {writeText: async value => {copied = value;}}), true);
    assert.equal(copied, input.value);
    assert.equal(await copyPublicValue(input, {writeText: async () => {throw new Error('denied');}}), false);
    assert.equal(focused, true);
    assert.equal(selected, true);
    assert.equal(await copyPublicValue(null, {}), false);
    console.log('PASS public code and share-link clipboard behavior');
})().catch(error => {console.error(error); process.exitCode=1;});
