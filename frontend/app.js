import {catalogue} from './pages/catalogue.js';
import {slots} from './pages/slots.js';
import {fit} from './pages/fit.js';
import {projections} from './pages/projections.js';
import {manifest} from './pages/manifest.js';

export default {
  title: '片序 · 流动牙模展具装箱摆位',
  subtitle: '北枝牙科教育巡讲组',
  pages: [
    {id: 'catalogue', title: '复制件目录', render: catalogue},
    {id: 'slots', title: '托槽切面', render: slots},
    {id: 'fit', title: '形态比对', render: fit},
    {id: 'projections', title: '投影版本', render: projections},
    {id: 'manifest', title: '封签交接', render: manifest}
  ]
};
