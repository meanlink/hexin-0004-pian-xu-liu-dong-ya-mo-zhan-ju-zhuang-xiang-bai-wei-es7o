import {api, pollJob} from './http.js';

const post = (path, body) => api(path, {method: 'POST', body});

export const casts = {
  list: () => api('/casts'),
  register: body => post('/casts', body),
  slots: () => api('/slots'),
  addSlot: body => post('/slots', body),
  async fit(code) {
    const job = await post('/casts/' + encodeURIComponent(code) + '/slot-fit');
    return pollJob(job.job_id);
  },
  manifest: () => api('/seals'),
  stage: body => post('/seals', body),
  changeSeal: (code, action) => post('/seals/' + encodeURIComponent(code) + '/' + action),
  projections: () => api('/projections'),
  async retrain(body) {
    const job = await post('/projections/retrain', body);
    return pollJob(job.job_id);
  }
};
