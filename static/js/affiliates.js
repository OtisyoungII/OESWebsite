// Copy only the fixed, visible public value. No clipboard reads or analytics payloads.
export async function copyPublicValue(input, clipboard = globalThis.navigator?.clipboard) {
    if (!input) return false;
    try {
        if (!clipboard?.writeText) throw new Error('Clipboard unavailable');
        await clipboard.writeText(input.value);
        return true;
    } catch {
        input.focus();
        input.select();
        return false;
    }
}

for (const button of document.querySelectorAll('[data-affiliate-copy]')) {
    const input = document.getElementById(button.dataset.affiliateCopy);
    const status = button.closest('.affiliate-card')?.querySelector('[role="status"]');
    if (!input || !status) continue;
    button.hidden = false;
    button.addEventListener('click', async () => {
        const copied = await copyPublicValue(input);
        status.textContent = copied ? 'Copied.' : 'Text selected. Use your device’s Copy command.';
    });
}
