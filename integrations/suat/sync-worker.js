const COURSE_PATH = /^\/student\/for-std\/course-table(?:\/|$)/;
const SESSION_MS = 5 * 60 * 1000;
const MAX_BYTES = 4 * 1024 * 1024;

chrome.runtime.onMessage.addListener((message, sender, respond) => {
    if (!['suat-connect', 'suat-ready', 'suat-result'].includes(message?.action)) return;
    handleSync(message, sender).then(respond, () => respond({ok: false}));
    return true;
});

chrome.tabs.onRemoved.addListener(tabId => {
    chrome.storage.session.remove(`suat:${tabId}`);
});

async function handleSync(message, sender) {
    if (!Number.isInteger(sender.tab?.id) || sender.frameId !== 0 || !sender.url) return {ok: false};
    const location = new URL(sender.url);
    const key = `suat:${sender.tab.id}`;
    if (message.action === 'suat-connect') {
        if (location.protocol !== 'http:' || location.hostname !== '127.0.0.1' || !location.port ||
            location.pathname !== '/suat-connect' || !/^[a-f0-9]{64}$/.test(message.token || '')) return {ok: false};
        await chrome.storage.session.set({[key]: {
            origin: location.origin, token: message.token, expires: Date.now() + SESSION_MS,
        }});
        return {ok: true};
    }

    if (location.origin !== 'https://jw.suat-sz.edu.cn' || !COURSE_PATH.test(location.pathname)) return {ok: false};
    const binding = (await chrome.storage.session.get(key))[key];
    if (!binding || Date.now() >= binding.expires) {
        if (binding) await chrome.storage.session.remove(key);
        return {ok: false};
    }

    const submitting = message.action === 'suat-result';
    const headers = {Authorization: `Bearer ${binding.token}`};
    if (submitting) {
        if (typeof message.csv !== 'string' || !message.csv || new TextEncoder().encode(message.csv).length > MAX_BYTES) {
            return {ok: false};
        }
        headers['Content-Type'] = 'text/csv; charset=utf-8';
    }
    const response = await fetch(`${binding.origin}/${submitting ? 'suat-result' : 'suat-ready'}`, {
        method: 'POST', headers, body: submitting ? message.csv : undefined, credentials: 'omit', redirect: 'error',
        signal: AbortSignal.timeout(6000),
    });
    if ((response.ok && submitting) || response.status === 410) await chrome.storage.session.remove(key);
    return {ok: response.ok};
}
