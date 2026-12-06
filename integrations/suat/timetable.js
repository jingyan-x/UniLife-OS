function readSuatTimetable() {
    const days = '一二三四五六日';
    const dayPattern = /(?:星期|周)([一二三四五六日天1-7])/;
    const classRecord = /\((\d{1,2}(?:\s*[-~至,、]\s*\d{1,2})*)\s*周(?:\s*([单双])(?:周)?)?\)\s*(?:[^()]{0,30})\((\d{1,2}(?:\s*[-~、,]\s*\d{1,2})*)\s*节\)/g;
    const lines = cell => cell.innerText.split('\n').map(text => text.trim()).filter(Boolean);
    const visible = element => Boolean(element.getClientRects().length) && getComputedStyle(element).visibility === 'visible';

    function tableColumns(table) {
        const columns = new Map();
        for (const section of [table.tHead, ...table.tBodies].filter(Boolean)) {
            const occupiedUntil = [];
            Array.from(section.rows).forEach((row, rowIndex) => {
                let column = 0;
                for (const cell of row.cells) {
                    while (occupiedUntil[column] > rowIndex) column += 1;
                    columns.set(cell, column);
                    for (let offset = 0; offset < cell.colSpan; offset += 1) {
                        occupiedUntil[column + offset] = rowIndex + (cell.rowSpan || section.rows.length);
                    }
                    column += cell.colSpan;
                }
            });
        }
        return columns;
    }

    function courseGrid(table) {
        const headings = Array.from(table.tHead?.rows ?? table.rows);
        const header = headings.find(row => Array.from(row.cells).filter(cell => dayPattern.test(cell.innerText)).length >= 5);
        if (!header) return null;
        const columns = tableColumns(table);
        const dayColumns = new Map();
        for (const cell of header.cells) {
            const symbol = dayPattern.exec(cell.innerText)?.[1];
            if (symbol && cell.colSpan === 1) {
                dayColumns.set(columns.get(cell), symbol === '天' ? '日' : days[Number(symbol) - 1] || symbol);
            }
        }
        const rows = [['课程名称', '星期', '节次', '周次', '地点', '教师']];
        // Some term grids print the bell times in the period column.
        const times = new Map();
        for (const tr of table.rows) {
            const label = tr.cells[0];
            if (!label || columns.get(label) !== 0 || !visible(label) || dayColumns.has(0)) continue;
            const match = /^第?\s*(\d{1,2})\s*节\s*[(（]?\s*(\d{1,2}:\d{2})\s*[-~至—–]\s*(\d{1,2}:\d{2})\s*[)）]?$/.exec(label.innerText.trim().normalize('NFKC'));
            if (match) {
                const key = Number(match[1]), clock = match[2] + '-' + match[3];
                times.set(key, times.has(key) && times.get(key) !== clock ? null : clock);
            }
        }
        for (const title of table.querySelectorAll('.course-name')) {
            if (!visible(title)) continue;
            const td = title.closest('td');
            const day = dayColumns.get(columns.get(td));
            if (!day || td.colSpan !== 1) {
                throw new Error('无法识别网格中的星期，请切换到课表列表视图。');
            }
            const content = [];
            for (let node = title.nextSibling; node && !node.classList?.contains('course-name'); node = node.nextSibling) {
                if (node.nodeType === Node.TEXT_NODE) content.push(node.textContent);
                else if (node.nodeType === Node.ELEMENT_NODE && visible(node)) content.push(node.innerText);
            }
            const details = content.join(' ').normalize('NFKC');
            const slots = [...details.matchAll(classRecord)];
            if (!slots.length) throw new Error('当前网格中的课程缺少可识别的周次或节次，请切换到课表列表视图。');
            for (let i = 0; i < slots.length; i += 1) {
                const slot = slots[i];
                const rest = details.slice(slot.index + slot[0].length, slots[i + 1]?.index ?? details.length).trim();
                const teacher = /(?:教师|老师)\s*:\s*([^\s]+)(?:\s|$)/.exec(rest)?.[1] || '';
                const place = rest.replace(/(?:教师|老师)\s*:\s*[^\s]+/, '').replace(/^(?:地点|教室)\s*:\s*/, '').trim();
                const weeks = slot[1] + (slot[2] ? `(${slot[2]})` : '');
                const periods = slot[3].split(/[、,]/).flatMap(part => {
                    const [a, b = a] = part.trim().split(/[-~]/).map(Number);
                    return a >= 1 && b >= a && b <= 30 ? Array.from({length:b-a+1}, (_,i)=>a+i) : [0];
                });
                const clocks = periods.every(p => times.get(p)) ? periods.map(p => times.get(p)) : [`第${slot[3]}节`];
                for (const clock of clocks) rows.push([title.innerText.trim(), `周${day}`, clock, weeks, place, teacher]);
            }
        }
        return rows.length > 1 ? rows : null;
    }

    function courseList(table) {
        const wanted = /^(课程|课程名称|课程名|教学班名称|课程代码|课程编号|学分|课程学分|星期|星期几|上课星期|周几|时间|上课时间|上课节次|节次|开始节次|结束节次|开始时间|结束时间|开始节数|结束节数|地点|上课地点|教室|教学地点|教室名称|教师|教师姓名|任课教师|授课教师|老师|类型|课程类型|课程性质|周次|上课周次|周数|教学周|日期|上课日期)$/;
        const rows = Array.from(table.rows).filter(visible);
        for (const [index, row] of rows.entries()) {
            const headers = Array.from(row.cells).map(cell => lines(cell).join(''));
            if (!headers.some(value => /^(课程|课程名称|课程名|教学班名称)$/.test(value)) ||
                !headers.some(value => /^(时间|上课时间|上课节次|节次|开始时间|开始节次|开始节数)$/.test(value))) continue;
            const indices = headers.flatMap((value, i) => wanted.test(value) ? [i] : []);
            const data = rows.slice(index + 1).filter(item => item.cells.length === headers.length)
                .map(item => indices.map(i => lines(item.cells[i]).join(' ')));
            if (data.length) return [indices.map(i => headers[i]), ...data];
        }
        return null;
    }
    const tables = Array.from(document.querySelectorAll('table')).filter(visible);
    for (const reader of [courseList, courseGrid]) {
        for (const table of tables) {
            const rows = reader(table);
            if (rows) return rows;
        }
    }
    return null;
}
