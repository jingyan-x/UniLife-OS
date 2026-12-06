const COURSE_PATH = /^\/student\/for-std\/course-table(?:\/|$)/;
const SESSION_MS = 5 * 60 * 1000;
const MAX_BYTES = 4 * 1024 * 1024;

chrome.runtime.onMessage.addListener((message, sender, respond) => {
    if (!['suat-connect', 'suat-ready', 'suat-result','suat-exams','suat-grades'].includes(message?.action)) return;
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

    const course=COURSE_PATH.test(location.pathname), portal=/^\/student\/for-std\/(?:exam-arrange|grade\/sheet)\/?$/.test(location.pathname);
    if (location.origin !== 'https://jw.suat-sz.edu.cn' || !(course || portal)) return {ok: false};
    const binding = (await chrome.storage.session.get(key))[key];
    if (!binding || Date.now() >= binding.expires) {
        if (binding) await chrome.storage.session.remove(key);
        return {ok: false};
    }

    const submitting = message.action !== 'suat-ready';
    const headers = {Authorization: `Bearer ${binding.token}`,'X-UniLife-Version':chrome.runtime.getManifest().version};
    let body;
    if (message.action==='suat-result') {
        if(!course)return {ok:false};
        if (typeof message.csv !== 'string' || !message.csv || new TextEncoder().encode(message.csv).length > MAX_BYTES) {
            return {ok: false};
        }
        headers['Content-Type'] = 'text/csv; charset=utf-8';
        body=message.csv;
        if (typeof message.firstMonday === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(message.firstMonday))
            headers['X-UniLife-Term-Start'] = message.firstMonday;
    } else if(submitting) {
        const expectedPath=message.action==='suat-exams'?'/student/for-std/exam-arrange':'/student/for-std/grade/sheet';
        if(!portal || location.pathname.replace(/\/$/,'')!==expectedPath || !(Array.isArray(message.rows) || message.rows?.unavailable===true))return {ok:false};
        body=JSON.stringify(message.rows);
        if(new TextEncoder().encode(body).length>MAX_BYTES)return {ok:false};
        headers['Content-Type']='application/json';
    }
    const response = await fetch(`${binding.origin}/${message.action}`, {
        method: 'POST', headers, body, credentials: 'omit', redirect: 'error',
        signal: AbortSignal.timeout(6000),
    });
    const next=response.headers.get('X-UniLife-Next') || 'done';
    if ((response.ok && submitting && next==='done') || response.status === 410) await chrome.storage.session.remove(key);
    return {ok: response.ok, next, automatic: !submitting && response.headers.get('X-UniLife-Mode') === 'auto'};
}
