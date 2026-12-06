(() => {
    if (location.pathname === '/' && document.querySelector('meta[name="application-name"]')?.content === 'UniLife OS') {
        document.documentElement.dataset.unilifeSuatVersion = chrome.runtime.getManifest().version;
        return;
    }
    const state = document.querySelector('[data-unilife-suat-bridge] #unilife-bridge-status');
    const token = location.hash.slice(1);
    if (!state || !/^[a-f0-9]{64}$/.test(token)) return;

    chrome.runtime.sendMessage({action: 'suat-connect', token}).then(reply => {
        if (!reply?.ok) throw new Error();
        state.textContent = '扩展已连接，正在打开学校的个人课表。';
        history.replaceState(null, '', location.pathname);
        const first=document.body.dataset.academicPortal;
        location.replace('https://jw.suat-sz.edu.cn/student/for-std/'+({exams:'exam-arrange',grades:'grade/sheet'}[first]||'course-table'));
    }).catch(() => {
        state.textContent = '扩展未能连接。请返回 UniLife 重新发起同步，或刷新扩展后重试。';
    });
})();
