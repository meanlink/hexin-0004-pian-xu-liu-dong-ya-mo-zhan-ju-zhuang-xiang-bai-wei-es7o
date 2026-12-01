import {casts} from '../cast-api.js';
import {jawLabel, jawLabels, projectionStatusLabels} from '../fixtures.js';
import {bind} from '../forms.js';
import {can, esc, flash, tag} from '../ui.js';

function reportBlock(report) {
  if (!report) return '<p class="empty">首版无复核记录。</p>';
  if (report.error) return `<p class="empty">失败原因：${esc(report.error)}</p>`;
  const head = report.accepted ?
    tag('复核通过：逐件残差均不升', 'usable') :
    tag('复核驳回：存在残差上升的复核件，保留在用版', 'blocked');
  return `${head}<div class="table-frame"><table><thead><tr>
    <th scope="col">复核件</th><th scope="col">在用版残差</th>
    <th scope="col">候选版残差（在用版尺度）</th><th scope="col">结论</th></tr></thead><tbody>
    ${report.items.map(item => `<tr><td>${esc(item.cast)}</td>
      <td>${esc(item.baseline_residual)}</td><td>${esc(item.candidate_residual)}</td>
      <td>${tag(item.increased ? '残差上升' : '不升', item.increased ? 'blocked' : 'usable')}</td>
    </tr>`).join('')}</tbody></table></div>
    <p class="hint">两版残差均按排队时在用版的标准化尺度计算，容差 ${esc(report.tolerance)}。</p>`;
}

function versionCard(row) {
  const tone = row.status === 'active' ? 'usable' :
    (row.status === 'rejected' || row.status === 'failed') ? 'blocked' : '';
  return `<article class="projection-card ${row.active ? 'is-active' : ''}">
    <div class="slip-top"><strong>${esc(row.code)}</strong>
      ${tag(projectionStatusLabels[row.status] ?? row.status, tone)}
      ${row.active ? tag('当前在用', 'usable') : ''}</div>
    <dl class="fit-terms">
      <div><dt>训练件（排队时锁定）</dt><dd>${row.training.map(esc).join('、') || '—'}</dd></div>
      <div><dt>复核件</dt><dd>${row.reviews.map(esc).join('、') || '（无）'}</dd></div>
      <div><dt>排队时在用版</dt><dd>${esc(row.active_at_submit || '首版')}</dd></div>
    </dl>
    <details><summary>复核与残差明细</summary>${reportBlock(row.review_report)}</details>
  </article>`;
}

function groupByJaw(versions) {
  return Object.entries(jawLabels).map(([jaw, label]) => {
    const rows = versions.filter(row => row.jaw === jaw);
    return `<section class="foam"><div class="chest-label"><h3>${label}版本线</h3>
      <span>${rows.length} 版</span></div><div class="projection-list">
      ${rows.length ? rows.map(versionCard).join('') :
        '<p class="empty">还没有投影版，提交一次重训生成首版。</p>'}</div></section>`;
  }).join('');
}

function castCheckboxes(rows, jaw, name) {
  return rows.filter(row => row.jaw === jaw).map(row =>
    '<label class="check"><input type="checkbox" name="' + name + '" value="' + esc(row.code) +
    '"> ' + esc(row.code + ' · ' + row.title) + '</label>').join('');
}

export async function projections(root) {
  const [data, castRows] = await Promise.all([casts.projections(), casts.list()]);
  root.innerHTML = `<div class="page-title"><h2>形态投影版本</h2>
    <p>左右牙弓各一版。补登记教具后排序可能变化，重训在排队时锁定训练件与复核件；换版按在用版尺度逐件复核，不升才切换。</p></div>
    <div class="bench"><div id="version-lines">${groupByJaw(data.versions)}</div>
    ${can('operator', 'admin') ? `<form id="retrain" class="form-rail">
      <h3>提交重训</h3>
      <label>牙弓方向<select name="jaw">
        <option value="L">左弓</option><option value="R">右弓</option></select></label>
      <fieldset><legend>训练件（不勾选则取该弓全部已测件，至少四件）</legend>
        <div class="check-grid" data-train-L>${castCheckboxes(castRows, 'L', 'train')}</div>
        <div class="check-grid" data-train-R hidden>${castCheckboxes(castRows, 'R', 'train')}</div>
      </fieldset>
      <fieldset><legend>另选复核件（首版可空，换版必填；不得与训练件重复）</legend>
        <div class="check-grid" data-review-L>${castCheckboxes(castRows, 'L', 'review')}</div>
        <div class="check-grid" data-review-R hidden>${castCheckboxes(castRows, 'R', 'review')}</div>
      </fieldset>
      <button type="submit">提交重训任务</button><p data-status hidden role="status"></p>
    </form>` : ''}</div>`;

  const jawSelect = root.querySelector('[name=jaw]');
  const toggleJaw = () => {
    for (const jaw of ['L', 'R']) {
      root.querySelector(`[data-train-${jaw}]`).hidden = jaw !== jawSelect.value;
      root.querySelector(`[data-review-${jaw}]`).hidden = jaw !== jawSelect.value;
    }
  };
  jawSelect?.addEventListener('change', toggleJaw);

  bind(root, '#retrain', async (_body, form) => {
    const jaw = form.elements.jaw.value;
    const picked = name => [...form.querySelectorAll(`[name=${name}]:checked`)].map(el => el.value)
      .filter(code => castRows.find(row => row.code === code)?.jaw === jaw);
    const result = await casts.retrain({
      jaw, train_codes: picked('train'), review_codes: picked('review')
    });
    form.reset();
    toggleJaw();
    flash(form, '重训任务完成：' + (result.outcome === 'active' ? `已启用 ${result.version}` :
      result.outcome === 'rejected' ? `${result.version} 复核驳回，保留在用版` :
      result.outcome === 'superseded' ? `${result.version} 已被在用版取代` : result.version));
    const refreshed = await casts.projections();
    root.querySelector('#version-lines').innerHTML = groupByJaw(refreshed.versions);
  });
}
