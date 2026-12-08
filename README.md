# 柳桥社区影展双屏联调服务

节目编辑冻结校样，值班员给单厅影展的前屏和侧屏编排页单。放映员分别领页并就地换页。值班员可以核验指定两页是否曾同显，下一班按收场号查询原校样、各屏实显和已签凭单。

## 运行

使用 Python 3.11 标准库。下列回归入口由工作区提供，运行 `tests` 包中的完整套件。演示启动三个环回 HTTP 服务，使用独立的临时数据库，走完实际业务请求后输出凭单与交班件。

```sh
python3 -B check_project.py
python3 -B demo.py
```

也可在同一工作目录的三个终端使用各自的持久数据库启动服务。

```sh
python3 -B -m sessions.service --database console.sqlite --port 8010
python3 -B -m screens.service --database front.sqlite --port 8011 --session willow-saturday --screen hall-front --console http://127.0.0.1:8010
python3 -B -m screens.service --database side.sqlite --port 8012 --session willow-saturday --screen hall-side --console http://127.0.0.1:8010
```

接口都接收 POST 和 UTF-8 JSON 对象。`examples/weekend.json` 列出草稿、场次、屏位和有序计划。独立进程启动后，将其中四份 `proofs` 分别提交到 `/freeze`，再将 `session`、`front` 和 `side` 交给 `/open`。手工启动用对应屏端的环回 URL 给 `front` 和 `side` 各补一个 `origin`，两个源地址必须不同。HTTP 错误返回 `{"error":"错误代码"}`。业务待核及待收场使用 HTTP 200。

## 联调台 API

| 路径 | JSON 字段 | 结果 |
| --- | --- | --- |
| `/freeze` | `draft`, `content`, `language`, 可选 `draft_revision` | 冻结校样，返回 `revision`, `draft`, `draft_revision`, `content`, `language`, `digest` |
| `/proof` | `revision` | 指定冻结原件 |
| `/catalog` | 空对象 | `revisions` 列表 |
| `/open` | `session`, `front`, `side` | 初始编排或同绑定下的已有原编排。每屏传 `screen`, `origin`, `playlist` |
| `/program` | `session` | `phase`, `plan_version` 和两屏有序计划 |
| `/plan` | `session`, `screen`, `playlist` | 替换该屏页单，递增计划版本并返回当前编排 |
| `/cue` | `session`, `screen`, `revision` | 给屏端的 `session`, `screen`, `page`，其中 `page` 包含冻结原件 |
| `/check` | `session`, `request_id`, `front`, `front_revision`, `side`, `side_revision` | `status` 为 `signed` 或 `pending`，对应 `receipt` 为固定原件或 `null` |
| `/receipt` | `session`, `request_id` | 既有核验状态及原凭单 |
| `/seal` | `session` | `status` 为 `sealed` 或 `pending`，对应 `handover` 为固定原件或 `null` |
| `/read` | `seal_id` | 原交班件，含两屏实显与冻结出处，以及已签原凭单 |

校样文本必须是非空白、可编码为 UTF-8 的字符串，支持 `zh-Hans` 和 `en`。摘要用字段顺序为 `content`、`language` 的紧凑 JSON，经 UTF-8 编码后计算 SHA-256。内容字节及语种相同的修订可有相同摘要，各修订仍有独立身份。省略 `draft_revision` 时沿草稿递增，显式修订号为正整数。显式同修订同内容同语种可复用，改写时报 `draft_revision_conflict`。非法语种报 `unsupported_language`，非法内容报 `invalid_content`。

开场时两屏屏位独立，页单可空且按输入顺序保存，任何未知冻结页拒绝整份编排。同场同绑定重投保留现有计划，换绑定时报 `screen_binding_conflict`。重开服务只补数据库结构，样例固定修订及同绑定的开场操作可以重投。计划修改从下一次领页起生效，已领冻结内容保留。

一次核验先绑定原请求号和目标，前屏取证完成后观察侧屏，侧屏取证完成后复查前屏。前屏两个读数须相符且指向同一出画任次，侧屏中间观察须命中自己的目标。凭单的 `front` 和 `side` 各含 `session`, `screen`, `occurrence`, `revision`。证据不足可用原号同参续办。成功后换页、重启和同号同参重投均可领取固定凭单。异参报 `request_conflict`，未知号报 `unknown_request`。

收场从 `open` 进入 `closing`，停止新签发，允许原凭单查领。随后读取各屏独立提交的历史前缀，对照所有已签凭单。空历史是有效材料，缺材料或引用无法定位时保留待收场，重试重新收集。封存成功后场次为 `sealed`，交班件内各屏任次独立升序，同号重现的记录逐条保留。已封存件重投收场或按号查询均返回原件，未知收场号报 `unknown_seal`。屏端本地独立操作仍由放映员控制，已封存前缀保持固定。

## 屏端 API

| 路径 | JSON 字段 | 结果 |
| --- | --- | --- |
| `/load` | `session`, `screen`, `revision` | 校验本机和上游页单并保存冻结素材，返回 `session`, `screen`, `page` |
| `/show` | `session`, `screen`, `revision` | 本地实显结果及该屏实际任次 |
| `/observe` | `session`, `screen` | 同次读取的 `session`, `screen`, `status`, `revision`, `occurrence` |
| `/history` | `session`, `screen`, 可选 `through` | `session`, `screen`, `cut` 和 `appearances`。省略 `through` 取得该次读取的已提交完整历史，传非负整数取得不超过该任次的前缀 |

领页失败保留本机缓存，领页本身不改变当前画面。已领页的 `/show` 可以断联执行。未领页报 `page_not_loaded`，未分配给本屏的领页报 `page_outside_playlist`。实显任次从 1 起随实际换页增长，连续显示同页沿用原任次，离开后再次显示分配新任次。`/observe` 的状态为 `observed`、`no_appearance` 或 `scope_mismatch`。联调台在屏端不可达时将该轮证据视为不足。其他屏端操作的场次或屏位不符时报 `scope_mismatch`。

演示先显示前屏 `F1@1` 和侧屏 `S0@1`，再把侧屏切到 `S1@1`。这时开场核验签入前屏任次 1 和侧屏任次 2。之后前屏切到 `F2@1` 再回 `F1@1`，交班保留前屏三个任次和侧屏两个任次，原凭单仍指向前屏任次 1。完整回归还走错开观察、同号往返、断联、本地不合格换页、提交后失答、重开原号复领与收场材料缺失重试。
