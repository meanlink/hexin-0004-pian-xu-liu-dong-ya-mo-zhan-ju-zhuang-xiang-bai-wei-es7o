import {casts} from '../cast-api.js';
import {jawLabel, jawOptions, measuredFields, measures, sealLabels} from '../fixtures.js';
import {bind} from '../forms.js';
import {can, esc, tag, flash} from '../ui.js';

function samples(rows) {
  if (!rows.length) return '<p class="empty">先登记测绘台上的复制件，再做托槽比对。</p>';
  return rows.map(row => `<article class="sample" data-cast="${esc(row.code)}">
    <div class="sample-meta"><strong>${esc(row.code)}</strong>${jawLabel(row.jaw)}</div>
    <h3>${esc(row.title)}</h3>
    ${measures(row)}
    <footer>${esc(row.mass_g)} g ${tag(sealLabels[row.fill_state] || '未装填')} ${row.slot_code ? esc(row.slot_code) : ''}</footer>
  </article>`).join('');
}

export async function catalogue(root) {
  root.innerHTML = `<div class="page-title"><h2>教学复制件目录</h2><p>巡展前逐件记录四道卡尺读数和净重。</p></div>
    <div class="bench"><section class="specimens" aria-label="复制件"></section>${can('operator','admin') ? `<form id="new-cast" class="form-rail">
    <h3>登记上桌复制件</h3><label>教学编号<input name="code" placeholder="E-17" required></label>
    <label>展签名称<input name="title" required></label><label>牙弓方向<select name="jaw">${jawOptions()}</select></label>
    <div class="measure-form">${measuredFields('净重')}</div><button type="submit">写入目录</button>
    <p data-status hidden role="status"></p></form>` : ''}</div>`;
  const target = root.querySelector('.specimens');
  target.innerHTML = samples(await casts.list());
  bind(root, '#new-cast', async (body, form) => {
    await casts.register(body);
    target.innerHTML = samples(await casts.list());
    form.reset();
    flash(form, body.code + ' 已登记');
  });
}
