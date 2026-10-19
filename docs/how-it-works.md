# 工作原理

本文记录这个 bot 的消息流水线、7 个改动点的设计理由，以及开发过程中实测出来的
平台行为与踩坑 —— 这些都是「不看日志就想不到」的结论。

---

## 1. 消息流水线

上游插件用中间件链处理入站消息，顺序是固定的（改功能前先看清顺序，插错位置会失效）：

```
messageFilter(skipSelfEcho: true)      ← 改动①：防全量模式自激
   ↓
accessPolicy                           群/私聊 open 或白名单
   ↓
historyBuffer                          把消息压进群历史环形缓冲
   ↓
mentionGate                            requireMention: false 时全放行
   ↓
sample gate                            改动②：非 @ 群消息按概率放行 + 改动⑩关键词旁路
   ↓
slashCommand / questionAnswer / concurrencyGuard
   ↓
envelopeFormatter                      拼 [昵称] 标签、剥掉 openid（改动⑪）
   ↓
handleInbound → assembleAgentBody      改动④：非 @ 也带群历史
   ↓
withThesaurusHint                      改动⑨：注入 [风格参考]
   ↓
agent.followup                         交给模型
```

**改动①是必须的**：`requireMention: false` 让 bot 看到所有群消息，如果同时把
`skipSelfEcho` 留着 `false`，bot 自己的发言会被当成新消息再处理一遍 —— 自激循环。

---

## 2. 抽样回话与关键词旁路

`groupSampleRate: 0.05` 是「非 @ 群消息被送进 AI 的概率」。@ 的消息和私聊**永远放行**。

关键词旁路插在 `Math.random()` **之前**：

```js
const kw = matchedKeyword(text, config.groupKeywordBypass);
if (kw) { /* 日志 sample-gate:keyword-bypass(kw) */ return next(); }
if (Math.random() >= config.groupSampleRate) return; // 丢弃，无日志
```

顺序很重要：先判关键词，再掷骰子。否则被点名的消息还是要靠 5% 去撞。

⚠️ **被抽掉的消息没有任何日志**。排障时不要用「日志里的消息条数」去推断群友发了多少条 ——
你只能看到被放行的那部分。

匹配规则是大小写不敏感的子串匹配。中文不做分词，子串最省事也最符合直觉
（喊「肥鱼」时，不管前后还跟着什么都该被接住）。

---

## 3. 群历史：语义是「自上次送进 AI 以来」

`historyLimit: 10` 限制每次附带的历史条数，**不含当前这条**。
每次有消息真正送进 AI（`agent.followup` 被调用）就会清空缓冲。

所以它的语义不是「最近 10 条」而是「自上次回话以来最近 10 条」。群里刷得快时，
bot 看到的是一段连续对话，而不是滑动的窗口。

上游只在**被 @ 的群消息**上拼群历史（`buildAgentBody` 里 `!isGroup || !wasMentioned`
就直接返回）。全量模式下这会导致抽中的非 @ 消息看不到上下文，所以改动④去掉了
`!wasMentioned` 这个条件。

---

## 4. openid 剥离（改动⑪）

上游把发送者标签拼成 `[昵称 (32位openid)]`，群历史行也一样。
聊天机器人不需要身份识别（对比：跑团机器人需要 openid 做存档键，那是相反的选择）。

`stripOpenIds()` 做四件事：

```js
.replace(/<@!?[0-9A-Za-z]+>/g, ' ')   // QQ 的 @ 提令牌
.replace(/\b[0-9A-Fa-f]{32}\b/g, '')  // 裸的 32 位 hex
.replace(/<\s*>/g, ' ')               // 剥空后留下的空尖括号
.replace(/[ \t]{2,}/g, ' ')           // 合并多余空格
```

昵称缺失时用 `群友` 占位（上游会退化成 openid 前 8 位，那也是一种泄露）。
引用消息（quote）里的正文同样过一遍。

> 实测结论：openid **只在同一个 appId 内**稳定。同一个人在跑团 bot 和聊天 bot 里拿到的
> openid 是两个不同的值 —— 所以任何以 openid 为键的数据都不能跨 bot 复用。

---

## 5. 出站分条（改动⑤）

模型写 `|||`，插件按它拆分：

```js
const max = clamp(config.bubbleMax, 2, 5);
const parts = text.split('|||');
if (parts.length <= max) 直接发；
else out[max - 1] = parts.slice(max - 1).join('');   // 溢出的合并进最后一条
```

- `max` 被硬夹在 2~5：QQ 单次被动回复上限是 5 次，留 1 次余量给别的地方。
- 输出 4 条时，第 4 条可能很长 —— 因为它是「剩余全部」。这是有意的：宁可最后一条长，
  也不要因为发不满而丢掉内容。
- **必须同时 `streaming: false`**：流式会把整段文本直接推给网关，绕开拆分逻辑。
- 每条之间按 `bubbleDelayMs + 下一条字数 × bubblePerCharMs` 延迟（封顶 2.5 秒），
  让节奏像人在打字。

> 试过但**放弃**的方案：注册一个 `qqbot_send_text` 工具让模型主动调用来发消息。
> 工具能正常注册进请求，但模型在群里和私聊里都只写换行、从不调用它。
> 结论：分条只能靠 `|||` 标记 —— 换行不会被拆。

---

## 6. 出站删 emoji（改动⑦）

提示词里写了「禁止使用emoji」，但模型会把 emoji 当签名用（比如句尾固定加一个 🐟）。
**提示词禁止不掉**，所以出站前确定性地删一遍。

---

## 7. 风格参考注入（改动⑨）

流程：取当前消息 → 清洗 → 向量化 → 与 15401 条词库 key 做余弦相似 → 取 top-3 →
按 key 分组取台词 → 拼到 user 消息末尾。

**为什么必须带 key**：早期版本只给一堆孤立的回复，结果「今天加班好累」被检索到
「陪我去逛街」的回复带跑 —— 模型没有依据判断该不该参考。带上 key 之后，
模型能看出「这句台词是在回应什么」，话题对不上就只借语气。

**清洗是必要的**：`@` 提令牌会显著带偏检索 ——
实测「你好」的相似度从 1.000 掉到 0.819，再加上插件加的 `(@you)` 标记更差，
会命中 `你你好` 这种脏 key。所以 `cleanQuery()` 会剥掉 `[...]` 标签、`<@id>`、
`(@you)`、手打的 `@某人`。

**fail-open**：服务没起、超时（600ms）、返回异常、没有命中 —— 一律原样返回，
消息照常收发。检索只是增强，不是依赖。

**注入块不带使用说明**：早期版本在块里写了一段「请参考以下台词」的说明，后来删掉了 ——
怎么用由 persona 负责说一次就够了，每轮重复注入只是浪费 token。

---

## 8. 本地 embedding 服务

`embed_server.py` 是个只用标准库 HTTP server + ONNX Runtime 的单进程服务，
只监听 `127.0.0.1:8799`。

- **模型**：`bge-small-zh-v1.5` 的 ONNX 转换件，fp32 95MB（int8 量化版 24MB）
- **池化**：CLS pooling（取 `last_hidden_state[:, 0]`）后 L2 归一化 → 点积即余弦
- **维度**：512，`maxlen: 128`（群聊短句足够）
- **query 前缀**：BGE 检索模型约定，query 侧要加指令前缀
  （`为这个句子生成表示以用于检索相关文章：`），passage 侧不加。
  索引里两种模式的向量**各存了一份**，方便事后 A/B。

实测（fp32，1 线程，2 vCPU 机器）：

| 指标 | 数值 |
|---|---|
| 模型加载 | 200–340 ms |
| 单条编码 | 5.2 ms |
| 批量 32 条 | 3.6 ms/条 |
| 一次检索（含 HTTP） | 12–15 ms |
| 进程 RSS | ≈ 230 MB（加载索引前 ≈ 180 MB） |
| 正例余弦 | 0.85–0.94 |
| 负例余弦 | 0.19–0.25 |

**阈值 0.65 是松的**：对「今天好累啊」这种话，有 133 个 key 能过线。
所以真正起过滤作用的是 top-3，不是阈值。阈值的作用是兜底挡掉完全不相关的情况。

### 索引构建

`build_index.py` 把两个语料 JSON 全量向量化：

- 4,776（傲娇系）+ 12,210（可爱系）= 16,986 条原始 key
- 同 key 合并后 **15,401** 条（跨库重复合并 1,585 处）
- 回复总条数 20,448；84.1% 的 key 只有 1 条回复，最多的是 `你`（77 条）
- **不做任何内容筛选**（设计选择：完整语料交给模型，是否输出依赖模型自身的对齐）
- 产出 62MB 二进制（两个 512 维 float32 矩阵 + keys.jsonl + meta.json）

---

## 9. 检索服务的生命周期

`embed-launcher.js` 让服务跟着 dsh profile 走，三条设计约束：

1. **fail-open**：绝不阻塞 `apply`、绝不向上抛错。服务起不来只是没有风格参考。
2. **防重复拉起**：先探活 → 再读 pidfile 查进程是否还活着。
   开发时 HMR 会让 `apply` 短时间内跑两次，不防的话第二个进程会去抢 8799 端口。
3. **只 kill 自己的**：记录自己 spawn 出来的 child，`ctx.on('dispose')` 时只 kill 它；
   如果服务是手动 `./start.sh` 拉起的，就不动它。

---

## 10. 配置机制的两个坑

**按 id 定位的 `config` 是整体替换，不是深合并。**
覆盖 `im-qqbot` 时必须把所有想保留的字段都写出来 —— 只写一个 `cwd` 会把
`appId`、`access`、`debug` 等全部丢掉。

**自动压缩阈值不是「窗口 × 80%」。** 公式是：

```
min(窗口 × thresholdRatio, 窗口 − 预留输出 − headroomTokens)
```

`预留输出` 取请求头里的 `maxTokens`（这个模型是 131072），`headroomTokens` 默认 65536。
所以**只调小 `contextWindow` 会算出 0 预算 → 压缩直接失效（每轮报错后跳过）**。
必须三个一起调：

```yaml
contextWindow: 131072     # dsh 侧记账窗口
maxOutputTokens: 8192     # 预留输出压到 8k
thresholdRatio: 0.7       # 131072 × 0.7 ≈ 91,750
headroomTokens: 16384
```

真实模型窗口不受影响（仍然是 1M），这里改的只是 dsh 自己的记账与压缩时机。
