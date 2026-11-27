import {casts} from '../cast-api.js';
import {sealLabels} from '../fixtures.js';
import {can, esc, flash, tag} from '../ui.js';

function slips(rows) {
  if (!rows.length) return '<p class="empty">完成一次托槽装填后，这里会出现可封箱的装填签。</p>';
  return rows.map(row => {
    const action = {staged: ['close', '核对并封签'], sealed: ['unpack', '确认拆箱']}[row.state];
    return `<article class="seal-slip">
      <div class="slip-top"><span>${esc(row.code)}</span>${tag(sealLabels[row.state], row.state)}</div>
      <h3>${esc(row.title)}</h3>
      <dl><div><dt>目的地</dt><dd>${esc(row.site)}</dd></div>
      <div><dt>${row.state === 'released' ? '上次箱位' : '当前装填'}</dt>
      <dd>${esc(row.slot_code ? row.chest + ' / ' + row.slot_code : row.previous_slot)}</dd></div></dl>
      ${can('admin') && action ? '<button type="button" data-seal="' + esc(row.code) + '" data-action="' + action[0] + '">' + action[1] + '</button>' : ''}
    </article>`;
  }).join('');
}

export async function manifest(root) {
  root.innerHTML = `<div class="page-title"><h2>封签与接箱单</h2><p>运送前封签，巡讲收场后确认拆箱，空槽回到托槽切面。</p></div>
    <p data-status hidden role="status"></p><section class="seal-bundle" aria-label="封签"></section>`;
  const bundle = root.querySelector('.seal-bundle');
  bundle.innerHTML = slips(await casts.manifest());
  bundle.addEventListener('click', async event => {
    const button = event.target.closest('[data-action]');
    if (!button) return;
    button.disabled = true;
    try {
      const row = await casts.changeSeal(button.dataset.seal, button.dataset.action);
      bundle.innerHTML = slips(await casts.manifest());
      flash(root, row.code + ' · ' + sealLabels[row.state]);
    } catch (error) {
      flash(root, error.message, 'error');
      button.disabled = false;
    }
  });
}
