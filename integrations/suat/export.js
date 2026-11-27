(() => {
    const route = /^\/student\/for-std\/course-table(?:\/|$)/;
    if (!route.test(location.pathname)) return;

    function timetableCsv() {
        const rows = readSuatTimetable();
        if (!rows) throw new Error('未找到课表。请打开个人课表的列表或学期网格视图。');
        if (rows.length > 3001) throw new Error('课程条数超出支持范围。');
        const csv = rows.map(row => row.map(value => '"' + value.replaceAll('"', '""') + '"').join(',')).join('\r\n');
        return {csv, count: rows.length - 1};
    }

    function exportTimetable() {
        const {csv, count} = timetableCsv();
        const url = URL.createObjectURL(new Blob(['\ufeff', csv], {type: 'text/csv;charset=utf-8'}));
        const link = document.createElement('a');
        link.href = url;
        link.download = 'SUAT-personal-timetable.csv';
        link.click();
        setTimeout(() => URL.revokeObjectURL(url), 1000);
        return count;
    }

    const panel = document.createElement('section');
    panel.style.cssText = 'position:fixed;bottom:24px;right:24px;z-index:9999;max-width:320px;padding:12px;background:#fff;border:1px solid #ccc;border-radius:8px;color:#1a1a1a;font:14px sans-serif';
    const button = document.createElement('button');
    button.type = 'button';
    button.textContent = '导出到 UniLife OS';
    const status = document.createElement('div');
    status.setAttribute('role', 'status');
    button.addEventListener('click', () => {
        try {
            status.textContent = `已导出 ${exportTimetable()} 条课程，请在 UniLife OS 中预览并导入。`;
        } catch (error) {
            status.textContent = error.message;
        }
    });
    panel.append(button, status);
    document.body.append(panel);

    chrome.runtime.sendMessage({action: 'suat-ready'}).then(response => {
        if (!response?.ok) return;
        const sync = document.createElement('button');
        sync.type = 'button';
        sync.textContent = '同步到 UniLife';
        sync.addEventListener('click', async event => {
            if (!event.isTrusted) return;
            sync.disabled = true;
            try {
                const {csv, count} = timetableCsv();
                const reply = await chrome.runtime.sendMessage({action: 'suat-result', csv});
                if (!reply?.ok) throw new Error('同步连接已失效，请返回 UniLife 重新发起。');
                status.textContent = `已发送 ${count} 条课程，请在 UniLife 查看导入结果。`;
            } catch (error) {
                status.textContent = error.message;
                sync.disabled = false;
            }
        });
        panel.prepend(sync);
        status.textContent = '已连接本机 UniLife。课表显示后可点击「同步到 UniLife」。';
    }).catch(() => {});
})();
