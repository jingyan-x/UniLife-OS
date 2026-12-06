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
        let timer;
        async function submit(snapshot) {
            if (sync.disabled) return;
            clearInterval(timer);
            sync.disabled = true;
            try {
                const {csv, count} = snapshot || timetableCsv();
                const firstMonday = /学期起始日期\s*[:：]\s*(\d{4}-\d{2}-\d{2})/.exec(document.body.innerText)?.[1];
                const reply = await chrome.runtime.sendMessage({action: 'suat-result', csv, firstMonday});
                if (!reply?.ok) throw new Error('同步连接已失效，请返回 UniLife 重新发起。');
                if (['exams','grades'].includes(reply.next)) {
                    location.assign('https://jw.suat-sz.edu.cn/student/for-std/' + (reply.next==='exams'?'exam-arrange':'grade/sheet'));
                    return;
                }
                status.textContent = `已发送 ${count} 条课程，请在 UniLife 查看导入结果。`;
            } catch (error) {
                status.textContent = error.message;
                sync.disabled = false;
            }
        }
        sync.addEventListener('click', event => { if (event.isTrusted) void submit(); });
        panel.prepend(sync);
        status.textContent = '已连接本机 UniLife。请核对页首为本人、学期及全部周次，再点「同步到 UniLife」。';
        if (response.automatic) {
            status.textContent = '本机工作台已发起导入，正在等待完整的学期课表。';
            let previous = '', toggled = false;
            const deadline = Date.now() + 240000;
            timer = setInterval(() => {
                if (Date.now() >= deadline) { clearInterval(timer); return; }
                const text = document.body.innerText;
                if (!text.split('\n').some(line => line.trim() === '全部周次')) {
                    status.textContent = '请选择「全部周次」以自动导入，或核对完整课表后手动同步。';
                    previous=''; return;
                }
                const lab = [...document.querySelectorAll('input[type=checkbox]')].find(el =>
                    [...(el.labels || [])].some(label => label.innerText.trim()==='含实验') ||
                    el.parentElement?.innerText.trim()==='含实验');
                if (lab && !lab.checked) {
                    if (!toggled) { toggled = true; lab.click(); }
                    previous=''; return;
                }
                try {
                    const snapshot=timetableCsv();
                    if (snapshot.csv === previous) void submit(snapshot);
                    else previous=snapshot.csv;
                } catch { previous=''; }
            }, 650);
            window.addEventListener('pagehide',()=>clearInterval(timer),{once:true});
        }
    }).catch(() => {});
})();
