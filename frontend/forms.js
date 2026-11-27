import {flash} from './ui.js';

export function bind(root, selector, run) {
  const form = root.querySelector(selector);
  if (!form) return;
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const submit = form.querySelector('button[type=submit]');
    const body = Object.fromEntries(new FormData(form));
    for (const field of form.querySelectorAll('input[type=number]')) body[field.name] = Number(field.value);
    submit.disabled = true;
    flash(form, '正在处理…');
    try {
      await run(body, form);
    } catch (error) {
      flash(form, error.message, 'error');
    } finally {
      submit.disabled = false;
    }
  });
}
