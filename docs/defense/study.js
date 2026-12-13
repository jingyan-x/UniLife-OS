'use strict';

// Interactive HITL Approval Lab
const ticketOutput = document.querySelector('#ticket-output');
const ticketButtons = [...document.querySelectorAll('[data-ticket]')];
const tickets = {
  confirm: ['saved', '✅ 版本 v12 校验通过 → 事务落盘成功（版本升至 v13）→ 账本更新为 ¥332，签发写入凭据'],
  cancel: ['rejected', '✕ 已取消 → 挂起协程终止，草案丢弃 → 账本纹丝未动，仍为 ¥350'],
  stale: ['rejected', '⚠️ 拦截！检测到别处已将版本升至 v13 → 旧审批单（v12）自动作废，拒绝覆盖，请重新预览'],
  reset: ['pending', '等待本人审批 · 协程已挂起 · 账本仍为 ¥350'],
};
for (const button of ticketButtons) {
  button.addEventListener('click', () => {
    const [state, result] = tickets[button.dataset.ticket];
    ticketOutput.dataset.state = state;
    ticketOutput.value = result;
    for (const candidate of ticketButtons) {
      candidate.disabled = state !== 'pending' && candidate.dataset.ticket !== 'reset';
    }
  });
}

// Energy Scheduler Hand-calc Lab
const inputs = ['budget', 'gap', 'work', 'weight'].map(name => document.querySelector('#' + name + '-study'));
const energy = document.querySelector('#energy-output');
function recalculate() {
  if (!energy || inputs.some(el => !el)) return;
  const [budget, gap, work, weight] = inputs.map(input => Math.max(0, Number(input.value) || 0));
  if (!work) {
    energy.dataset.state = 'pending';
    energy.value = '任务剩余 0 分钟，无需再排。';
    return;
  }
  const remainBudget = Math.max(0, budget - 240);
  if (remainBudget === 0) {
    energy.dataset.state = 'rejected';
    energy.value = '今天已耗 240 精力点，预算已满——即便有空档也不能再塞新任务。';
    return;
  }
  const allowance = Math.floor(remainBudget / weight);
  const candidate = Math.min(work, gap, allowance, 60);
  const feasible = candidate >= Math.min(15, work);
  energy.dataset.state = feasible ? 'saved' : 'rejected';
  energy.value = '剩余 ' + remainBudget + ' 精力点 → 预算允许 ' + allowance + ' 分钟 · 本段可排 ' + candidate + ' 分钟 · ' +
    (feasible ? '通过最短有效片段检查' : '片段过短或空档不足，暂不强塞');
}
for (const input of inputs) {
  if (input) input.addEventListener('input', recalculate);
}
recalculate();

// Lightweight Python syntax highlight (shared style with deck.js)
for (const code of document.querySelectorAll('code[data-python]')) {
  const source = code.textContent;
  const pattern = /(#[^\n]*|"(?:[^"\\]|\\.)*"|\b(?:def|if|for|in|not|or|continue|raise|return|await)\b|\b\d+\b|\b[A-Za-z_]\w*(?=\())/g;
  let until = 0;
  code.replaceChildren();
  for (const match of source.matchAll(pattern)) {
    code.append(source.slice(until, match.index));
    const span = document.createElement('span');
    const value = match[0];
    span.className = 'tok-' + (value.startsWith('#') ? 'comment' : /^(?:"|\d)/.test(value) ? 'literal' :
      /^(?:def|if|for|in|not|or|continue|raise|return|await)$/.test(value) ? 'keyword' : 'call');
    span.textContent = value;
    code.append(span);
    until = match.index + value.length;
  }
  code.append(source.slice(until));
}

// Active TOC indicator
const sections = [...document.querySelectorAll('main section[id]')];
const nav = [...document.querySelectorAll('.contents nav a')];
function indicateSection() {
  const active = sections.filter(section => section.getBoundingClientRect().top < innerHeight * .36).at(-1) || sections[0];
  for (const link of nav) {
    if (active && link.hash === '#' + active.id) link.setAttribute('aria-current', 'location');
    else link.removeAttribute('aria-current');
  }
}
addEventListener('scroll', indicateSection, { passive: true });
indicateSection();
