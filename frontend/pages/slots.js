import {casts} from '../cast-api.js';
import {jawLabel, jawOptions, measuredFields, measures} from '../fixtures.js';
import {bind} from '../forms.js';
import {can, esc, flash, tag} from '../ui.js';

function chests(rows) {
  const groups = Map.groupBy(rows, row => row.chest);
  return Array.from(groups, ([chest, slots]) => `<section class="foam">
    <div class="chest-label"><h3>${esc(chest)}</h3><span>${slots.filter(row => !row.occupied_by).length} / ${slots.length} 空槽</span></div>
    <div class="trays">${slots.map(row => `<article class="slot ${row.occupied_by ? 'filled' : ''}">
      <div class="spec"><strong>${esc(row.code)}</strong>${jawLabel(row.jaw)}</div>
      ${measures(row)}
      <div class="footplate">≤ ${esc(row.mass_g)} g · 缓冲 ${esc(row.allowance_mm)} mm</div>
      ${tag(row.occupied_by ? '占槽 ' + row.occupied_by : '空槽')}
    </article>`).join('')}</div></section>`).join('') || '<p class="empty">登记箱号与托槽后会按箱分组。</p>';
}

export async function slots(root) {
  root.innerHTML = `<div class="page-title"><h2>泡棉托槽切面</h2><p>底纹标出已占槽位置，横向读数为各切面净空。</p></div>
    <div class="bench"><div id="chests"></div>${can('admin') ? `<form id="new-slot" class="form-rail">
    <h3>登记替换托槽</h3><label>托槽编号<input name="code" placeholder="L-B2" required></label>
    <label>箱号<input name="chest" required></label><label>方向<select name="jaw">${jawOptions()}</select></label>
    <div class="measure-form">${measuredFields('最大承重')}<label>最低缓冲 (mm)<input name="allowance_mm" type="number" min=".5" max="8" step=".1" required></label></div>
    <button type="submit">写入箱位</button><p data-status hidden role="status"></p></form>` : ''}</div>`;
  const target = root.querySelector('#chests');
  target.innerHTML = chests(await casts.slots());
  bind(root, '#new-slot', async (body, form) => {
    await casts.addSlot(body);
    target.innerHTML = chests(await casts.slots());
    form.reset();
    flash(form, body.code + ' 已登记');
  });
}
