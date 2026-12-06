# dsh-qqbot-qm-chat

把 [dsh](https://github.com/deepseek-ai/dsh) 的官方 QQ 机器人插件
[`@tencent-connect/dsh-qqbot`](https://github.com/tencent-connect/dsh-qqbot)
改造成一个**会看气氛、有性格、会分条说话**的群聊少女。

> 纯聊天机器人：**不写代码、不查文件、不接第三方系统**，只陪群友说话。
> 本项目的全部产出 = 一份对上游插件的补丁 + 三个自写模块 + 一个本地语义检索服务。

[简体中文] | English: *A patch set that turns the official dsh QQ bot plugin into a
character-driven group chat companion — probabilistic replies, keyword wake-up,
message splitting on `|||`, and a local semantic-retrieval style reference.*

---

## 效果

以下是**真实运行记录**（取自 bot 的会话日志，非示意）。

群友说「你好」，bot 收到的是这样一段（末尾是自动检索出来的风格参考）：

```
[Chat history begins]
[群友] /new
[Chat history ends]
[Current message]
[群友] 你好 (@you)

[风格参考 begins]
- 「你好」
  · 不好
  · 你，你好啊~
  · 早...早上好，baka！别以为本小姐会和你打招呼。哼╯^╰
  · 您好
  · 有什么需要我～帮忙的么
- 「你你好」
  · 你好呀～(￣▽￣～)~
- 「你好啊」
  · 哼哼~又来找我玩了吗？
[风格参考 ends]
```

bot 的回话：

```
你好呀 ||| 又来找我玩了吗
```

`|||` 是分条标记 —— 群友看到的不是这一行，而是**两条独立的消息**，间隔 250ms 左右，
像人打字那样。回复的内容借用了语料里「你好呀～」「又来找我玩了吗？」的语气，
但没有照搬整句。

---

## 特性

**1. 概率回话 —— 不刷屏，也不会漏掉点名**

群里的非 @ 消息按概率回（默认 5%）。@ 和私聊永远回。
但群里喊 bot 的名字或梗时（可配置的关键词表，默认「肥鱼 / 白饭 / 小鲸鱼」），
**跳过概率直接回** —— 被点名的消息不能靠 5% 去撞。

**2. 分条发送 —— 像人一样打字**

模型在回复里写 `|||`，插件就按它拆成多条依次发出，每条之间按字数延迟
（`250ms + 字数 × 70ms`，封顶 2.5 秒）。
人设里明确告诉模型"一次最多用三次分隔符"，所以最多 4 条 —— 正好卡在 QQ
单次被动回复 5 次的上限之内。

**3. 语义检索风格参考 —— 用真实语料教它说话**

本地跑一个 `bge-small-zh-v1.5` 的 embedding 服务，把 AnimeThesaurus 的
**15,401 条 key / 20,448 条台词**全部向量化。每次收到消息就检索最相近的 3 个 key，
把 key 和它的台词一起注入到消息末尾（就是上面那段 `[风格参考]`）。

带上 key 是关键：模型能看出「这句台词是在回应什么」，对不上就只借语气、不借内容。
阈值 0.65、top-3、每个 key 最多 5 条（超出随机取样）—— 全部可通过环境变量调。

**4. 人设自己写、规则自己定**

提示词只有一段 `personaPrefix`（6 行），规定说话长短、分条规则、不许拒绝群友、
怎么使用风格参考。不含任何第三方人设卡内容。

**5. 只看图，不给工具**

工具白名单只留联网搜索（人设里让它查自己不懂的东西），文件读写 / 执行命令 /
子代理全部禁用。识图开着（模型能看懂截图和表情包），媒体文件限 20MB、24 小时清理。

**6. 不把身份信息喂给模型**

群聊标签和群历史里只留昵称，正文里的 `@` 提令牌和 32 位 openid 全部被删掉 ——
聊天机器人不需要身份识别。

---

## 工作原理

```
QQ 消息
   │
   ├─ 去自回声（skipSelfEcho）
   ├─ 权限策略（群/私聊 open 或白名单）
   ├─ 群历史缓冲（最近 10 条）
   ├─ @ 门控 ── @ 或私聊 → 直接放行
   │           非 @ 群消息 → 关键词命中？跳过抽样：否则按 5% 抽样
   ├─ 组装上下文（昵称标签 + 群历史 + 当前消息，**不含 openid**）
   ├─ 语义检索 → 注入 [风格参考]（超时 600ms，失败就跳过，绝不阻塞）
   └─ 交给模型
          │
          ├─ 回复里含 `|||` → 拆成多条，按字数延迟依次发出
          ├─ 出站前删掉 emoji
          └─ 每次发送后清空群历史缓冲
```

细节与踩坑记录见 [`docs/how-it-works.md`](docs/how-it-works.md)。

---

## 安装

### 前置条件

| 要求 | 说明 |
|---|---|
| dsh | `0.2.2-rc.1` 实测可用（`npm i -g @deepseek-ai/dsh`） |
| `@tencent-connect/dsh-qqbot` | **必须 0.5.5**（补丁按这个版本生成） |
| 一个能用的模型 provider | 示例配置用 `@mars-sea/dsh-commandcode-provider`，换成你自己的也行 |
| 一个 QQ 机器人 | 在 [QQ 开放平台](https://q.qq.com/) 建，拿到 appId / appSecret |
| Node.js + git | 打补丁用 |
| Python 3.10+ | 只有检索服务需要 |

### 1. 建 profile 并装插件

```bash
dsh plugin --profile qqbot2 add \
  @tencent-connect/dsh-qqbot@0.5.5 \
  @mars-sea/dsh-commandcode-provider@0.17.7
```

`dsh plugin --profile` 第一次用会自动初始化 profile（`$DSH_HOME/profiles/qqbot2/` 下建好
`package.json`、`pnpm-workspace.yaml`、`cordis.patch.yml`），用 pnpm 装包，并把包自动写进
`dsh.profile.bundles`。装完大概长这样，一般不用手改：

```json
{
  "name": "dsh-profile-qqbot2",
  "private": true,
  "dependencies": {
    "@tencent-connect/dsh-qqbot": "0.5.5",
    "@mars-sea/dsh-commandcode-provider": "0.17.7"
  },
  "dsh": {
    "profile": {
      "bundles": [
        "@deepseek-ai/dsh-base",
        "@tencent-connect/dsh-qqbot",
        "@mars-sea/dsh-commandcode-provider"
      ]
    }
  }
}
```

**不要**在这个目录里手敲 `npm i`：dsh 用 pnpm 管 profile 依赖，多出来的
`package-lock.json` 会和 `pnpm-lock.yaml` 打架。

### 2. 打补丁

```bash
git clone https://github.com/QiongMing53/dsh-qqbot-qm-chat
cd dsh-qqbot-qm-chat
./install.sh qqbot2          # 加 -n 只检查不改动
```

脚本会：核对版本 → 备份将被改动的文件 → 铺入 3 个自写模块 → 打补丁 →
（profile 还没有真实配置时）生成一份配置模板。
它**不会**重启 bot，也**不会**覆盖你已有的配置。

想撤销：`./uninstall.sh qqbot2`（从备份还原，实测能还原到与上游一字不差）。

### 3. 配人设与参数

编辑 `~/.dsh/profiles/qqbot2/cordis.patch.yml`，对照
[`config/cordis.patch.yml.example`](config/cordis.patch.yml.example) 改三处：

- `cwd` → 你自己的目录（绝对路径，`~` 不会被展开）
- `appId` / `appSecret` → 建议写 `__FROM_ENV__`，然后启动前 `export QQBOT_APPID=... QQBOT_SECRET=...`
- `groupSampleRate` / `groupKeywordBypass` → 抽样率和关键词表

### 4. 装本地检索服务（不用它也能跑，只是没有风格参考）

```bash
cd embed
./setup.sh
```

它会建 venv、装依赖、从镜像下模型（约 120MB）、建索引（15401 条 × 512 维，约 2 分钟）。
服务只监听 `127.0.0.1:8799`，**随 dsh profile 一起启停**
（`plugin-ext/embed-launcher.js`：先探活再查 pidfile，profile 退出时只 kill 自己拉起的那个）。

### 5. 启动

```bash
export QQBOT_APPID=你的appId QQBOT_SECRET=你的appSecret
dsh --profile qqbot2
```

看到 `[im-qqbot] Bot ready!` 就成了。

---

## 配置速查

| 字段 | 默认 | 说明 |
|---|---|---|
| `requireMention` | `false` | 群消息不要求 @ |
| `groupSampleRate` | `0.05` | 非 @ 群消息的回话概率 |
| `groupKeywordBypass` | `[]` | 命中即跳过抽样的关键词 |
| `streaming` | `false` | **必须关**，否则绕过分条 |
| `bubbleSplit` | `true` | 按 `\|\|\|` 分条 |
| `bubbleMax` | `4` | 最多几条（上限 5，卡在 QQ 被动回复限制内） |
| `bubbleDelayMs` / `bubblePerCharMs` | `250` / `70` | 分条之间的延迟 |
| `historyLimit` | `10` | 每次附带多少条群历史 |
| `vision.enabled` | `true` | 识图 |
| `vision.reasoningEffort` | `low` | 识图推理强度。**不要设 `off`**：走 `/provider/v1/messages` 时该接口只接受 `low/medium/high/xhigh/max`，`off` 会被 400 拒绝 |

检索服务的环境变量：

| 变量 | 默认 | 说明 |
|---|---|---|
| `THESAURUS_MIN` | `0.65` | 相似度阈值 |
| `THESAURUS_TOP_K` | `3` | 最多几个 key |
| `THESAURUS_PER_KEY` | `5` | 每个 key 给几条台词 |
| `THESAURUS_TIMEOUT_MS` | `600` | 超时上限 |
| `THESAURUS_HINT` | — | `off` 完全关闭注入 |
| `EMBED_VARIANT` | `fp32` | `int8` 用 24MB 量化模型 |
| `EMBED_LAUNCHER` | — | `off` 不自动拉起服务 |

调参见 [`docs/tuning.md`](docs/tuning.md)。

---

## 目录结构

```
├── install.sh                  安装器（核对版本 → 备份 → 铺模块 → 打补丁）
├── uninstall.sh                从备份回滚
├── patches/
│   └── dsh-qqbot-0.5.5-lib.patch   对上游 5 个文件的修改（291 行）
├── plugin-ext/                 3 个自写模块（安装时铺进 lib/local/）
│   ├── embed-launcher.js       检索服务的随动启停
│   ├── thesaurus-hint.js       风格参考注入
│   └── keyword-bypass.js       关键词旁路
├── config/
│   └── cordis.patch.yml.example    配置模板（含人设，已脱敏）
├── embed/                      本地语义检索服务
│   ├── embed_server.py         HTTP 服务（/health /embed /search /sim）
│   ├── build_index.py          把词库全量向量化
│   ├── retrieve.py             离线检索 / 阈值评估
│   ├── test_embed.py           自检（正确性 / 延迟 / 内存）
│   ├── setup.sh                一键装好
│   └── thesaurus/              语料（MIT，来源见 SOURCE.md）
└── docs/
    ├── how-it-works.md         消息流水线与改动清单
    ├── tuning.md               参数怎么调
    └── upstream-upgrade.md     上游升级后怎么重打补丁
```

---

## 补丁到底改了什么

| 功能 | 改动的上游文件 | 自写模块 |
|---|---|---|
| 抽样回话 + 关键词旁路 | `middleware-setup.js`、`config.js` | `keyword-bypass.js` |
| 分条发送（`\|\|\|`） | `outbound.js`、`config.js` | — |
| 出站删除 emoji | `outbound.js` | — |
| 非 @ 群消息也带群历史 | `inbound.js` | — |
| 从提示词里移除 openid | `inbound.js` | — |
| 风格参考注入 | `inbound.js` | `thesaurus-hint.js` |
| 检索服务随动启停 | `index.js` | `embed-launcher.js` |

安装后可以用 `grep -rn "LOCAL PATCH" <插件目录>/dist/` 找出全部改动点。

---

## 已知限制

- **补丁绑定插件版本**。上游改写了同样这几个文件就贴不上；`docs/upstream-upgrade.md`
  写了重打流程。npm 一升级插件，这些改动会被覆盖 —— 这是选择补丁方案必须接受的代价
  （换来的是不需要编译工具链、不改上游源码仓库）。
- **概率回话意味着会漏消息**。被抽掉的消息**没有任何日志**，别用日志条数推断群友发了多少。
- **风格参考会照搬句子**。语料是真实台词，检索到很近的 key 时模型可能直接借用整句
  （上面的例子就是）。想降低照搬率，把 `THESAURUS_PER_KEY` 调到 2~3。
- **语料未做内容筛选**（15,401 条全量）。输出合规靠模型自身的对齐，请自行评估风险。
- **embedding 服务需要约 230MB 内存**（fp32）。小内存机器可以用 `EMBED_VARIANT=int8`。
- `/proc` 读取只适用于 Linux（`/health` 里的 RSS 字段）。

---

## 许可与致谢

本项目以 **MIT** 授权（见 [`LICENSE`](LICENSE)）。

- 上游插件 [`@tencent-connect/dsh-qqbot`](https://github.com/tencent-connect/dsh-qqbot) — MIT，Copyright (c) 2026 Tencent Connect
- 词库 [AnimeThesaurus](https://github.com/Kyomotoi/AnimeThesaurus) — MIT，Copyright (c) 2020 NoneBot Team
- 模型 [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) — MIT；ONNX 转换件来自 [Xenova](https://huggingface.co/Xenova/bge-small-zh-v1.5)
- 运行宿主 [deepseek-harness (dsh)](https://github.com/deepseek-ai/dsh) — MIT

完整的第三方许可与再分发说明见 [`THIRD-PARTY-NOTICES.md`](THIRD-PARTY-NOTICES.md)。

## 免责声明

- 本项目**不是**腾讯或 DeepSeek 的官方项目，与上述公司无隶属关系。
- 使用前请阅读并遵守 [QQ 开放平台](https://q.qq.com/) 的机器人运营规范。
  概率回话、自动回复等功能在部分平台规则下可能受限，请自行确认。
- 语料为动漫台词，**未经内容审核**，可能包含不适合你所在群聊的表述。
  本项目不提供内容过滤，请自行评估并承担使用后果。
- 软件按「现状」提供，不附带任何担保。
