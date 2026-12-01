# 片序 · 流动牙模展具装箱摆位

北枝牙科教育巡讲组用这张工艺记录把教学复制件登记、泡棉托槽装填和巡讲场次交接串在一起。

## 场景

六人教具小组把合成教学复制件送到各职业学校。过去用纸质尺寸单选泡棉槽，遇到相近尺寸靠反复试塞，左右方向易混，异地拆箱后也常忘记更新空位。上游由测绘人员提交四道卡尺读数和净重。本应用完成台账、比对和占槽。下游接箱员按去向、场次和封签逐件交接。

| 角色 | 主要页面 | 权限和动作 |
|---|---|---|
| 查阅 | 目录、切面、投影版本、封签 | 查尺寸、当前箱位、版本线及接箱单 |
| 操作员 | 目录、形态比对、投影版本 | 登记复制件、提交重训、触发比对、占槽 |
| 负责人 | 切面、投影版本、封签交接 | 所有操作员权限，登记托槽、封箱及拆箱 |

## 09:00 讲座前后

1. 08:15 检查 `carton-a-dimensions.csv` 中的教具 E-12，左弓跨度 52 mm、深 39 mm。
2. 08:18 调出讲具箱 A。L-A2 被 E-14 占用，L-A3 的弓宽只有 52 mm。
3. 08:21 以五件左弓教具拟合两个主成分，确认 E-12 的残差和托槽排序。
4. 08:24 将 E-12 放入 L-A1，关联「北枝流动讲座 09:00」并登记装填签。
5. 08:26 拒绝把 E-13 重复装入 L-A1，值班人核对件号和槽码后封箱。
6. 10:45 报收场，负责人确认拆箱。交接单保留上次箱位 L-A1。
7. 10:50 操作员在 L-A1 暂装 E-13，箱位台账同步显示新占槽。

## 运行

```sh
cp .env.example .env
docker compose up -d --build --wait
docker compose exec -T backend python -m scripts.seed_demo
```

网页 http://127.0.0.1:18343 ，FastAPI 文档 http://127.0.0.1:19343/docs ，MySQL 宿主端口 17843。默认启用 demo seed，直接登录。

| 角色 | 邮箱 | 演示密码 |
|---|---|---|
| 查阅 | viewer@demo.test | Demo2026! |
| 操作员 | operator@demo.test | Demo2026! |
| 负责人 | admin@demo.test | Demo2026! |

| 层 | 技术 |
|---|---|
| 浏览器 | HTML、CSS、ES modules |
| API | FastAPI、PyMySQL、JWT |
| 计算 | Python 3.11、NumPy、scikit-learn |
| 持久化 | MySQL 8、Redis 7 |
| 代理 | Nginx |

服务为 frontend、backend、worker、db 和 redis。三类命名卷分别保存 MySQL、Redis、共享产物。使用 `docker compose down` 可停栈并保留卷。移除演示数据时增加 `-v`。本地开发可编辑 `backend/castfit/` 和 `frontend/pages/`，随后运行 `docker compose up -d --build`，用 `docker compose logs -f backend worker` 观察请求。环境变量及默认端口见 `.env.example`，`SEED_DEMO=false` 可关闭演示 seed，`JWT_SECRET`、`DEMO_PASSWORD`、`DB_PASSWORD` 管理本地凭据。Redis 记录计算状态 24 小时。

## 计算与数据

训练取当前方向、按编号排序的测绘记录，以四个几何尺寸和净重标准化，完整 SVD 拟合 2 个主成分。托槽目标向量用切面净空减缓冲和 80% 承重表示。在同一空间取欧氏距离，重建残差为标准化五维的 RMSE。少于四件同向训练件或矩阵秩小于 2 即中止。尺寸、承重、方向及槽位占用由后端重新校验。演示数据和排序逐次可复现，适用范围是合成教具摆位。

### 投影版本线

补登记教具会改变同向训练矩阵，同一件复制件的托槽排序可能因此变化。为此左右牙弓各维护一条独立的投影版本线，规则如下：

1. **排队即锁件**：提交重训时，训练件和另选的复核件连同当时的五维测量一起快照到 `projection_training_sets`，之后补登记或修改教具不影响已排队任务。首版训练成功即启用，无需复核件。
2. **换版逐件复核**：换版必须另选至少一件与训练件不重复的复核件。用同一批复核件分别走在用版和候选版，两版残差统一按**在用版的标准化尺度**计算；逐件残差不升（容差 1e-9）才切换，并把旧版标为 `superseded`；任一件上升则候选版标为 `rejected`，保留旧版。
3. **同向并发不顶替**：同一牙弓可同时排队多个重训。任务完成时若在用版已不是其排队时的版本（后交的先启用），早交的任务判为 `superseded`，即使先算完也不会顶替当前在用版。
4. **比对绑定版本**：托槽比对在排队瞬间锁定该牙弓的在用版，距离与排序都按该版投影计算，结果页面注明所用版本；换版后仍引用旧版的排队任务会被拒绝，需要重新排队。

- `backend/migrations/` 保存业务表和外键（含 `jaw_states`、`projection_versions`、`projection_training_sets`），`backend/castfit/` 保存量测、PCA 工件、版本线、目录和封签逻辑；版本工件以 JSON 落库，不使用 pickle。
- `frontend/cast-api.js` 封装 API，`frontend/pages/` 按测绘、切面、比对、投影版本和交接组织。
- 角色和任务枚举见 `backend/infra/roles.py`、`frontend/session.js`。方向、封签和投影状态见 `backend/castfit/geometry.py`、`backend/migrations/`、`backend/castfit/seals.py`、`backend/castfit/projections.py`、`frontend/fixtures.js`。
- 后端测试在 `backend/tests/`，用 `python -I -m pytest tests/` 运行；计算部分使用真实 NumPy/scikit-learn，版本编排用内存假库覆盖首版启用、复核换版、并发取代与快照隔离。

MIT，见 LICENSE。
