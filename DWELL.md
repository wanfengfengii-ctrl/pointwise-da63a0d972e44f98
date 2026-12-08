# 影展留读办理约定

按 README 的开场与领页流程准备两台屏，沿用原场次登记的前屏及侧屏，两台各用自己的库。留读可以从已领页的实显起测。准备完成后，两屏互通即可在联调台断联期间起测和办妥。场务请求不提供实显任次或时间读数。

| POST 入口 | 请求字段 |
| --- | --- |
| 前屏 `/dwell` | `session`、`watch_id`、`action`。`action` 为 `start` 时再传 `front_revision`、`side_revision` |
| 联调台 `/dwell-certify` | `session`、`watch_id` |
| 两屏原 `/show` | 沿用原字段。显式中断换页另传 `interrupt: true`，省略时按普通换页办理 |

`start` 登记目标并发起测时。未完成可用原号和原目标再发起。`finish` 可推进测时。`status` 查当前办理结果，不代办完成。每场只受理一个测时号。测时从本号开始，换走再亮回原修订仍须用新实显任次取得连续足时证据。

前屏待办返回 HTTP 202，正文的 `status` 为 `pending`、`evidence` 为 `null`。办妥返回 HTTP 200，`status` 为 `complete`，`evidence` 为持久完成的现场件。两种响应都含固定的 `policy`。`immediate` 下普通换页照常生效。`hold-side` 下，正在为本号守页的侧屏暂缓普通换走，当次请求返回 HTTP 202，放行后可重投。前屏正常换页和两屏显式中断换页在两种口径下均可照办。

**本工程固定口径为 `immediate`**（见 `dwell/__init__.py` 的 `DWELL_POLICY`，每个 `/dwell` 响应都回带该值）：普通 `/show` 换页一律立即生效，`interrupt` 字段不改变这一行为，前屏换页与两屏显式中断换页始终可办。留读状态保存在前屏自己的库（`dwell_watches`），前屏经 `/load` 时从联调台 `/program` 缓存两屏 `origin`（`peer_bindings`），测时完成时直接读取侧屏 `/observe`；因此联调台断联（乃至其代理返回 503）期间仍可起测与办妥。正式签件由联调台 `/dwell-certify` 凭前屏持久现场件签发并保存在联调台库（`dwell_certificates`），联调台重开或前屏关闭后同号同参仍领回原签件。

联调台已知测时号而证据不足时返回 HTTP 202，`status` 为 `pending`、`receipt` 为 `null`。签成时返回 HTTP 200，`status` 为 `signed`、`receipt` 为正式留读件。现场件和正式件均含 `session`、`watch_id`、`front`、`side`、`continuous_ms`。两屏出处各用原实显字段 `session`、`screen`、`occurrence`、`revision`。`continuous_ms` 是有据可查的连续整毫秒数，须至少为 3000。签发用该号持久完成的现场证据，原任次已经换走仍可签。

成功后同号同参重投可领原结果。已登记号改目标、场次不符或证据串场返回 HTTP 409，未知号返回 HTTP 404。其余格式沿用原 API。留读件单独领取，原瞬时凭单及交班原件沿原入口办理。

## 请求样例

用周末例的前屏 `F1@1` 和侧屏 `S1@1` 开始。两页均已领并实显后，向前屏发送 `{"session":"willow-saturday","watch_id":"read-opening","action":"start","front_revision":"F1@1","side_revision":"S1@1"}`。同场同号用 `action` 为 `finish` 办理，或用 `status` 查询。保持两页的同一对任次，测至 2999 毫秒仍应待办，至 3000 毫秒可办妥。两页换走后，联调台收到 `{"session":"willow-saturday","watch_id":"read-opening"}` 仍能签出两条原任次。

另开一场，在测时约一秒时显式将侧屏换成 `S0@1`，再显 `S1@1`。这时不能在首次起测后的第三秒用旧区间成件。按原号重新测足后，签件应引用后一任次。

## 运行入口

现有 `.pointwise-runtime.json` 使用 `version` 为 1 的 `cli` 运行清单来编排本地 HTTP 演练。`setup` 是命令参数数组的列表，`verify` 和 `demo` 各是一条命令的参数数组。初始清单仍运行完整 V1 回归和原演示。`python3 -B dwell_scenarios.py baseline` 额外核对原瞬时签单与换页后的查询。新增入口接通后，`python3 -B dwell_scenarios.py feature` 可走上述留读与失答流程；`python3 -B check_project.py` 的 `tests` 套件也已包含 `tests/test_dwell.py`（内含同一 feature 走查与临界点、冲突、404、重开复领用例）。场景通过 `station_clock.monotonic_ns()` 控制经过时间，不修改系统时钟。用同一时钟入口即可重跑临界点，现场仍由服务端取时。
