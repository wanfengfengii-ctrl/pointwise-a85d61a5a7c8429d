# 溪桥社区配音棚

采录员提交原始对白。剪辑员制作单轨节目并核对校样的来源。审听员按号领取固定材料，离线听完后回传。交付员查看当前成片的缺审区间，补审后封存，节目接收方可随时按号复领。

## 运行

使用 Python 3.11 标准库。服务监听本机 IPv4 回环地址。数据库可用同一路径重复打开，已存材料和修订保持原值。

```sh
python3 -B -m release.http --db studio.sqlite3 --port 8000
python3 -B check_project.py
python3 -B -m tests.test_release
```

完整回归入口 `check_project.py` 在项目物化时由控制台提供。演示在测试临时目录中启动真实 HTTP 服务，展示缺审退回、同号补办、封存、改剪、重开和原号取件。固定小样见 `samples/takes.json`。

## 帧与修订

录音帧是整数样值。坐标从零开始，全部帧窗为半开区间。`start` 是成片坐标，`source_start` 与 `source_stop` 是录音内坐标。片段时长由源窗确定。成片右端是最后一个出现的右端，之前未排对白的位置补静音 `0`。静音出处带空的 `take_id`、`source_window` 和 `source`。原录音中的有效零值照常保留录音出处。

成片先以 `base: 0` 放置首段。此后提交当前正式版为基准。每次成功操作产生一个新版本，返回 `program`、`revision`、`end` 与有序 `clips`。片段有版内使用的 `clip_id`。切分保留左段 ID，分配右段 ID。移动与换音沿用目标 ID，复制分配新 ID。换音保持原位置和时长。部分换音先切出目标段。移动、复制和放置的最终位置均须满足单轨无重叠。

## HTTP JSON

成功响应均为 200。POST 发送 JSON 对象，表中 POST 字段均须提交。录音号、成片号、审听号和交付请求号使用 1 至 64 位 ASCII 字母、数字、点、下划线或连字符，首位须为字母或数字。试听号、版号和交付号使用整数。查询参数各出现一次。

| 请求 | 字段和结果 |
| --- | --- |
| `POST /ingest` | `take_id`, `frames`, `source`。`source` 包含非空字符串 `session` 和 `speaker`。返回原录音、长度及出处。 |
| `GET /take` | `take_id`。返回登记的原录音。 |
| `POST /edit` | `program`, `base`, `op` 和下表列出的操作参数。返回新正式版。 |
| `GET /current` | `program`。返回当前正式版。 |
| `GET /revision` | `program`, `revision`。返回指定正式版。 |
| `GET /history` | `program`。返回按受理顺序排列的原请求和前后版号。 |
| `POST /preview` | `program`, `revision`, `start`, `stop`。返回固定件 `preview_id`、版次、`window`、`frames` 和 `sources`。 |
| `GET /preview` | `preview_id`。按号读固定校样。 |
| `POST /issue` | `review_id`, `preview_id`。返回审听号和固定 `material`。 |
| `GET /issue` | `review_id`。按号读取已领材料。 |
| `POST /return` | `review_id`, `decision`，结论为 `pass` 或 `fail`。返回 `result`（`recorded` 或 `replayed`）和固定 `receipt`。 |
| `GET /receipt` | `review_id`。读已办原执。 |
| `GET /coverage` | `program`。返回当前 `revision`、`end`、`passed`、`missing` 和按审听号排列的 `evidence`。 |
| `POST /seal` | `request_id`, `program`, `revision`。返回固定交付件及 `release_id`。 |
| `GET /release` | `release_id`。按原号读取档内交付件。 |

| `op` | 操作参数 |
| --- | --- |
| `place` | `start`, `take_id`, `source_start`, `source_stop` |
| `split` | `clip_id`, `at`，切点取段内成片坐标 |
| `move` | `clip_id`, `start` |
| `copy` | `clip_id`, `start` |
| `replace` | `clip_id`, `take_id`, `source_start`, `source_stop`，源窗时长等于目标段 |

例如，登记 A 的帧 `[11,12,13,14,15,16]` 后，可向 `/edit` 提交 `{"program":"episode","base":0,"op":"place","start":0,"take_id":"A","source_start":0,"source_stop":6}`。再请求新版的 `[2,5)` 试听，返回 `[13,14,15]` 及原录音窗 `[2,5)`。

领审原件和回执保留真实所听版本。查审只纳入通过结论。同版可通过试听窗内的静音。跨版只继承从原所听出现连续保留的帧，切分和移动会改变适用坐标，换音中断对应部分，另插和复制均为独立出现。跨到新版的静音须按新版审听。查审将重合和相邻的通过区间合并，并列出全长内的缺审区间。证据中的 `window` 是原听窗，`ranges` 是对所查版本的有效贡献。封存件内的 `review_evidence` 与同版 `sources` 一起冻结。

错误含 `error` 和 `message`。无效输入、重叠、源越界和非法听窗返回 400 `invalid`。找不到已指定的资产返回 404 `not_found`。同号异参返回 409 `conflict`，过期基准或封存版本返回 409 `stale_revision`。缺审返回 409 `missing_review`，含 `revision`、`missing` 和 `release_id: null`。缺审未占用请求号，补齐后可对同版重投。已完成请求可在改版后用原号原参读回原封存件。
