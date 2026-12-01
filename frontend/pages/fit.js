import {casts} from '../cast-api.js';
import {dimensions, fillOptions, jawLabels} from '../fixtures.js';
import {bind} from '../forms.js';
import {can, esc, flash, table, tag} from '../ui.js';

function fitResults(model) {
  return `<h3>${esc(model.cast)} 的形态残差与空间排序</h3>
    <dl class="fit-terms"><div><dt>本次投影版（排队时绑定）</dt>
      <dd>${esc(model.projection_version)} · ${esc(jawLabels[model.jaw] ?? model.jaw)}</dd></div>
    <div><dt>两分量解释方差</dt><dd>${model.explained.map(value => (value * 100).toFixed(1) + '%').join(' / ')}</dd></div>
    <div><dt>重建残差</dt><dd>${esc(model.residual)}</dd></div></dl>
    <p class="hint">托槽距离与排序按排队时锁定的投影版计算；补登记教具或换版不会改变本次结果，版本详情见「投影版本」页。</p>
    ${table(['托槽','距离','各切面剩余 (mm)','装填条件'],model.candidates.map(row => [
      row.slot, row.distance, dimensions.map(([key,label]) => label + ' ' + row.clearance[key]).join(' · '),
      {html: tag(row.blockers.join('、') || '可装填', row.blockers.length ? 'blocked' : 'usable')}
    ]))}
    ${model.candidates.some(row => !row.blockers.length) ? `<form id="stage" class="stage-form">
      <input type="hidden" name="cast_code" value="${esc(model.cast)}">
      <label>可用托槽<select name="slot_code">${model.candidates.filter(row => !row.blockers.length).map(row =>
        '<option value="' + esc(row.slot) + '">' + esc(row.slot + ' · ' + row.chest) + '</option>').join('')}</select></label>
      <label>去向及场次<input name="site" value="北枝流动讲座 09:00" required></label>
      <button type="submit">占槽并留装填签</button><p data-status hidden role="status"></p>
    </form>` : '<p class="empty">没有同时满足方向、占位、承重和缓冲的托槽。可返回箱位页添加合适的替换槽。</p>'}`;
}

export async function fit(root) {
  const rows = await casts.list();
  root.innerHTML = `<div class="page-title"><h2>托槽比对与装填</h2><p>主成分距离决定查看次序，排序按排队时绑定的投影版计算。正式装填时还会核对实际余量和占用。</p></div>
    ${can('operator','admin') ? `<form id="calculate" class="search-line">
    <label>待比对复制件<select name="cast">${fillOptions(rows, row => row.code + ' · ' + row.title, 'E-12')}</select></label>
    <button type="submit">计算形态位置</button><p data-status hidden role="status"></p></form>
    <section id="fit-output" class="work-mat"><p class="empty">选一件模型，计算其形态位置和各槽约束。</p></section>` :
      '<p class="empty">由操作员或巡讲负责人执行比对。已装填结果见封签交接。</p>'}`;
  bind(root, '#calculate', async ({cast}, form) => {
    const output = root.querySelector('#fit-output');
    output.innerHTML = '<p>正在计算形态位置…</p>';
    try {
      const result = await casts.fit(cast);
      output.innerHTML = fitResults(result);
    } catch (error) {
      output.innerHTML = '<p class="empty">' + esc(error.message) + '</p>';
      throw error;
    }
    flash(form, '');
    bind(output, '#stage', async (body, stage) => {
      const seal = await casts.stage(body);
      flash(stage, seal.code + ' 已占槽，等待负责人封箱');
      stage.querySelector('button').hidden = true;
    });
  });
}
