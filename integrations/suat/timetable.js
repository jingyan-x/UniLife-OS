function readSuatTimetable(root = document) {
    const days = '一二三四五六日';
    const dayPattern = /(?:星期|周)([一二三四五六日天1-7])/;
    // SUAT puts parity on each week range, e.g. (2~4(双),8~16(双)周) (1-2节).
    const segment = String.raw`(?:第\s*)?\d{1,2}(?:\s*[-~至–—]\s*\d{1,2})?(?:\s*\([单双]周?\))?`;
    const classRecord = new RegExp(String.raw`\(\s*(${segment}(?:\s*[,、;]\s*${segment})*)\s*周(?:\s*([单双])(?:周)?)?\s*\)\s*(?:[^()]{0,30}?)\((?:第\s*)?(\d{1,2}(?:\s*[-~至、,]\s*\d{1,2})*)\s*节\)`, 'g');
    const detached = root !== document;
    const visible = element => detached ? !element.closest('[hidden],[aria-hidden="true"]') :
        Boolean(element.getClientRects().length) && getComputedStyle(element).visibility !== 'hidden';
    function textOf(el) {
        if (!detached) return el.innerText;
        // The file reader uses an inert template; it never attaches school HTML to the page.
        return Array.from(el.childNodes, node => {
            if (node.nodeType === Node.TEXT_NODE) return node.textContent;
            if (node.nodeType !== Node.ELEMENT_NODE || !visible(node)) return '';
            return textOf(node) + (/^(BR|DIV|P)$/.test(node.tagName) ? '\n' : '');
        }).join('');
    }
    const lines = cell => textOf(cell).split('\n').map(text => text.trim()).filter(Boolean);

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
        const header = headings.find(row => Array.from(row.cells).filter(cell => dayPattern.test(textOf(cell))).length >= 5);
        if (!header) return null;
        const columns = tableColumns(table);
        const dayColumns = new Map();
        for (const cell of header.cells) {
            const symbol = dayPattern.exec(textOf(cell))?.[1];
            if (symbol && cell.colSpan === 1) {
                dayColumns.set(columns.get(cell), symbol === '天' ? '日' : days[Number(symbol) - 1] || symbol);
            }
        }
        const rows = [['课程名称', '星期', '节次', '周次', '地点', '教师', '课程代码']];
        const seen = new Set();
        // Some term grids print the bell times in the period column.
        const times = new Map();
        for (const tr of table.rows) {
            const label = tr.cells[0];
            if (!label || columns.get(label) !== 0 || !visible(label) || dayColumns.has(0)) continue;
            const match = /^第?\s*(\d{1,2})\s*节\s*[(（]?\s*(\d{1,2}:\d{2})\s*[-~至—–]\s*(\d{1,2}:\d{2})\s*[)）]?$/.exec(textOf(label).trim().normalize('NFKC'));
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
                else if (node.nodeType === Node.ELEMENT_NODE && visible(node)) content.push(textOf(node));
            }
            const details = content.join(' ').normalize('NFKC');
            const nativeCell = title.parentElement?.classList.contains('tdHtml');
            const codeLine = title.nextElementSibling ? textOf(title.nextElementSibling).trim() : '';
            const courseCode = nativeCell && /^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(codeLine) ? codeLine : '';
            const slots = [...details.matchAll(classRecord)];
            if (!slots.length || slots.length !== [...details.matchAll(/\((?:第\s*)?[\d\s\-~至、,]+节\)/g)].length) throw new Error('当前网格中的课程缺少可识别的周次或节次，请切换到课表列表视图。');
            for (let i = 0; i < slots.length; i += 1) {
                const slot = slots[i];
                const rest = details.slice(slot.index + slot[0].length, slots[i + 1]?.index ?? details.length).trim();
                const namedTeacher = /(?:教师|老师)\s*:\s*(.+)$/.exec(rest);
                // The school's native grid separates the room and lecturer with two NBSPs.
                // NFKC above turns each NBSP into one space. Preserve single spaces inside room names.
                const roomAndTeacher = nativeCell && !namedTeacher ? /^(.+?) {2,}(\S.*)$/.exec(rest) : null;
                const teacher = (namedTeacher?.[1] || roomAndTeacher?.[2] || '').trim();
                const place = (roomAndTeacher?.[1] ?? rest.slice(0, namedTeacher?.index))
                    .replace(/^(?:地点|教室)\s*:\s*/, '').trim();
                const weeks = slot[1].split(/[,、;]/).map(part => slot[2] && !/[单双]/.test(part) ? part + '(' + slot[2] + ')' : part).join(',');
                const periods = slot[3].split(/[、,]/).flatMap(part => {
                    const [a, b = a] = part.trim().split(/[-~至]/).map(Number);
                    return a >= 1 && b >= a && b <= 30 ? Array.from({length:b-a+1}, (_,i)=>a+i) : [0];
                });
                const clocks = periods.every(p => times.get(p)) ? periods.map(p => times.get(p)) : [`第${slot[3]}节`];
                for (const clock of clocks) {
                    const row = [textOf(title).trim(), `周${day}`, clock, weeks, place, teacher, courseCode];
                    const key = JSON.stringify(row);
                    if (!seen.has(key)) { seen.add(key); rows.push(row); }
                }
            }
        }
        return rows.length > 1 ? rows : null;
    }

    function courseList(table) {
        const wanted = /^(课程|课程名称|课程名|教学班名称|课程代码|课程编号|学分|课程学分|星期|星期几|上课星期|周几|时间|上课时间|上课节次|节次|开始节次|结束节次|开始时间|结束时间|开始节数|结束节数|地点|上课地点|教室|教学地点|教室名称|教师|教师姓名|任课教师|授课教师|老师|类型|课程类型|课程性质|课程类别|周次|上课周次|周数|教学周|日期|上课日期)$/;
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
    const tables = Array.from(root.querySelectorAll('table')).filter(visible);
    for (const reader of [courseList, courseGrid]) {
        for (const table of tables) {
            const rows = reader(table);
            if (rows) return rows;
        }
    }
    return null;
}

// Shared with the offline file importer and the legacy browser reader.
globalThis.unilifeReadSuatTimetable = readSuatTimetable;

function readSuatAcademic(kind, documents, offline=false) {
        const visible=el=>offline ? !el.closest('[hidden],[aria-hidden="true"]') : el.getClientRects().length && el.ownerDocument.defaultView.getComputedStyle(el).visibility !== 'hidden';
        const clean=el=>(offline ? el.textContent : el.innerText).normalize('NFKC').trim();
        const termOf=s=>/\b(20\d\d\s*[-~]\s*20\d\d\s*-\s*[123])\b/.exec(s)?.[1].replace(/\s/g,'')||'';
        const output=[]; let identified=false;
        for(const doc of documents) {
            for(const table of [...doc.querySelectorAll('table')].filter(visible)) {
                const rows=[...table.rows].filter(visible);
                const headersOf=r=>[...r.cells].map(c=>clean(c).replace(/\s+/g,''));
                const first=rows.findIndex(r=>{
                    const h=headersOf(r);
                    return h.includes('课程名称') && (kind==='exams'?h.includes('时间地点'):h.includes('学分')&&h.some(x=>x.includes('成绩')));
                });
                if(first<0)continue;
                identified=true;
                const headers=headersOf(rows[first]);
                const before=[...doc.querySelectorAll('h1,h2,h3,h4,legend')].filter(n=>visible(n)&&(n.compareDocumentPosition(table)&Node.DOCUMENT_POSITION_FOLLOWING));
                const term=before.map(n=>termOf(clean(n))).filter(Boolean).pop()||'';
                for(const row of rows.slice(first+1)) {
                    if(row.cells.length!==headers.length)continue;
                    const field=(...names)=>{const i=headers.findIndex(h=>names.includes(h));return i<0?'':clean(row.cells[i]);};
                    const name=field('课程名称');
                    if(!name || name==='课程名称')continue;
                    if(kind==='exams'){
                        const raw=field('时间地点');
                        const slot=/(\d{4}[-/]\d{1,2}[-/]\d{1,2})\s+(\d{1,2}:\d\d)\s*[~～至—–-]\s*(\d{1,2}:\d\d)/.exec(raw);
                        if(!slot)return null;
                        const rest=raw.slice(slot.index+slot[0].length).trim();
                        const seat=/座位号?\s*[:：]?\s*\(?([^()\s]+)\)?/.exec(rest);
                        const cat=/(期末|期中|补考|缓考|重考|口试|笔试)(?:考试)?$/.exec(name);
                        const [y,m,d]=slot[1].split(/[-/]/);
                        output.push({course:name.slice(0,cat?.index).trim(),exam_type:cat?.[0]||'',term,
                            day:y+'-'+m.padStart(2,'0')+'-'+d.padStart(2,'0'),start:slot[2].padStart(5,'0'),end:slot[3].padStart(5,'0'),
                            location:rest.replace(seat?.[0]||'','').replace(/\s+/g,' ').trim(),seat:seat?.[1]||'',status:field('状态')});
                    } else {
                        const semester=field('学年学期','学期') || term;
                        if(!semester)return null;
                        output.push({term:semester,course:name,code:field('课程代码','课程编号','课程号'),
                            credits:field('学分'),point:field('绩点','课程绩点'),grade:field('总评成绩','最终成绩')||field('成绩'),
                            attempt:field('修读性质','考试性质')});
                    }
                }
            }
        }
        return identified?output:null;
    }
globalThis.unilifeReadAcademic=readSuatAcademic;
