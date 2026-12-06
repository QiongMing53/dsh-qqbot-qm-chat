# 调参

所有参数都只改 `~/.dsh/profiles/<profile>/cordis.patch.yml`（`install.sh` 生成的模板见
[`config/cordis.patch.yml.example`](../config/cordis.patch.yml.example)），
以及检索服务的环境变量。**改完要重启 dsh profile 才生效。**

> 改配置前先备份：`cp cordis.patch.yml ~/cordis.patch.yml.bak`

---

## 1. 回话频率：先决定你要的「人格密度」

| `groupSampleRate` | 体感 | 适合 |
|---|---|---|
| `0.01` | 一天冒泡几次 | 几百人的大群，bot 只是点缀 |
| `0.05`（默认） | 一小时几次 | 十几人的活跃小群 |
| `0.15` | 常常插话 | 想让它更像常驻成员 |
| `1` | 每条都回 | **会刷屏**，只在测试或双人小群用 |

⚠️ 概率是**每条非 @ 消息**独立掷的。群里一分钟 20 条，即使 0.05 也有约 64% 的概率
被叫出来至少一次 —— 大群请往下调。

### 关键词表比概率更值得花时间

`groupKeywordBypass` 决定「什么时候必须接住」。值得加的：

- **bot 的名字、昵称、缩写** —— 群里喊它名字就是在叫它
- **只有你们群懂的梗** —— 这是它「像群里的人」的关键
- **别人 @ 它但没触发 @ 门控的变体**（有人手打名字而不点 @）

注意**子串匹配会误伤**：关键词写「白饭」，那么「白饭很好吃啊」也会命中并触发一次回话。
如果误伤太频繁，把关键词写长一点（`白饭你要不要来` 这种就不合适了 —— 关键词应该是
**称呼**而不是句子）。

排查命中情况：日志里有 `sample-gate:keyword-bypass(<命中的词>)`。

---

## 2. 分条节奏

| 参数 | 默认 | 调整方向 |
|---|---|---|
| `bubbleMax` | `4` | 范围 2~5。**别调到 5 以上**：被硬夹在 5，且 QQ 单次被动回复上限就是 5 次 |
| `bubbleDelayMs` | `250` | 每条的基础间隔 |
| `bubblePerCharMs` | `70` | 每条按字数追加的间隔（模拟打字），封顶 2.5 秒 |

`bubbleMax: 2` 会明显更「惜字如金」，适合冷淡一点的人设。

### 「分条粘在一起了」怎么查

1. `streaming` 是不是 `true`？**流式会绕开拆分**，必须关。
2. 模型压根没写 `|||`？看会话日志里 `type: text` 的内容有没有分隔符。
   - 有 → 插件侧问题
   - 没有 → 人设里对 `|||` 的说明不够显眼，或者被压缩吃掉了（persona 每轮重装，不会被压缩）
3. 末尾那条特别长是正常的：超出 `bubbleMax` 的内容会被合并进最后一条（宁可长，
   不能丢）。

---

## 3. 群历史：`historyLimit`

默认 10 条。这是**每次请求的 token 成本**，也是「它记不记得刚才聊了什么」的上限。

- 太小的症状：bot 答非所问，像没听见前一句
- 太大的代价：每轮多几千 token。群里刷屏时 30 条历史可能就有两三千 token

语义提醒：缓冲在每次真正回话后**清空**，所以它是「自上次回话以来最近 N 条」，
不是滑动窗口。

---

## 4. 风格参考：三个参数的相互作用

| 变量 | 默认 | 作用 |
|---|---|---|
| `THESAURUS_MIN` | `0.65` | 相似度下限 |
| `THESAURUS_TOP_K` | `3` | 取几个 key |
| `THESAURUS_PER_KEY` | `5` | 每个 key 给几条台词 |

**关键认知：0.65 这个阈值是松的。** 对「今天好累啊」这种常见话，有 133 个 key 能过线。
真正在过滤的是 `TOP_K = 3`。所以：

- 想少注入一点 → 先降 `TOP_K`（3 → 2），再考虑降 `PER_KEY`（5 → 3）
- 想更精准 → 提 `THESAURUS_MIN`。实测真实群消息的最高相似度多在 **0.6~0.87**，
  提到 0.75 以上会筛掉一大半注入（也更少「强行套用」的痕迹）
- 完全不想要 → `THESAURUS_HINT=off`

### 「太像在照抄语料」

语料是真实台词，检索到很近的 key 时模型会直接借用整句（这是设计允许的，
但可能不是你要的）。按影响从大到小：

1. `THESAURUS_PER_KEY` 降到 `2`~`3`
2. `THESAURUS_MIN` 提到 `0.72`~`0.78`
3. 在 persona 里加一句「不要整句照抄」——**最后才用这招**：
   人设里的禁止项通常会让模型变得畏手畏脚，整体活泼度会掉

### 「完全没有风格参考」

```bash
# 1. 服务在不在
curl -s http://127.0.0.1:8799/health

# 2. 索引有没有加载（"index": {"loaded": true, "count": 15401}）
curl -s http://127.0.0.1:8799/health | python3 -m json.tool | head -30

# 3. 直接问它一句话（应该返回 hits）
curl -s -X POST http://127.0.0.1:8799/search \
  -H 'Content-Type: application/json' \
  -d '{"text":"今天好累啊","k":3,"min":0.65,"per_key":3}'

# 4. 服务没起就手动起（日志在 embed/logs/embed.log）
cd <项目目录>/embed && ./start.sh
```

常见原因：索引没建（`build_index.py` 没跑）、跑完没重启服务（索引只在启动时加载）、
`EMBED_LAUNCHER=off` 忘了改回来。

---

## 5. 内存与性能

| 变量 | 默认 | 说明 |
|---|---|---|
| `EMBED_VARIANT` | `fp32` | 改 `int8` 用 24MB 量化模型（RSS 明显下降，检索质量略降） |
| `EMBED_THREADS` | `1` | ONNX 线程数 |
| `EMBED_MAXLEN` | `128` | 截断长度 |

实测（2 vCPU / 1.9GB 内存的机器）：fp32 RSS ≈ 230MB，加载索引前 ≈ 180MB，
一次检索 12~15ms。如果机器内存紧张，`int8` + 单线程是最省的组合。

---

## 6. 人设（`personaPrefix`）怎么写

这是投入产出比最高的一处。经验：

- **短句 + 明确禁止项** 比「你是一个温柔可爱的少女」这种形容有效得多。
  前者是规则，后者模型只能自己发挥。
- **给正面的理由，不要只给禁令。** 例如「群友看见你扮演可爱或傲娇的角色会很开心」
  比「你必须可爱」效果好 —— 它把动力从「照规则做」换成了「这样做讨人喜欢」。
- **规则之间会互相抵消**：「都尽量贴着风格参考走」和「不要整句照抄」同时写，
  模型会变得畏缩。改动后要看几轮实际效果再决定留哪条。
- **`|||` 的说明必须放在人设里**（不要指望模型看代码），而且要给出例子。
- **每轮重新组装，不受压缩影响** —— 所以可以放心写长一点，但没有免费的 token。

改人设不需要备份配置（文案迭代很频繁），改完重启即可。

---

## 7. 省 token 的三个旋钮

| 旋钮 | 做法 | 效果 |
|---|---|---|
| 工具白名单 | 把用不到的工具 `disabled: true` | 每个工具的 description + schema 都会随每次请求注入 |
| 上下文窗口 | `contextWindow: 131072` + `maxOutputTokens: 8192` + `thresholdRatio: 0.7` + `headroomTokens: 16384` | 压缩阈值降到约 90k |
| 群历史 | `historyLimit` 降到 6~8 | 每轮少几千 token |

⚠️ 上下文那四项**必须一起改**，公式是
`min(窗口 × ratio, 窗口 − 预留输出 − headroomTokens)` ——
只改 `contextWindow` 会算出 0 预算，压缩反而彻底失效（详见
[`how-it-works.md`](how-it-works.md) 第 10 节）。

---

## 8. 怎么量，不要凭感觉

```bash
# 阈值定得对不对：跑一批仿真群消息，看最大相似度分布
cd <项目目录>/embed && ./venv/bin/python retrieve.py --bench

# 服务自检：正例/负例相似度、延迟、内存
./venv/bin/python test_embed.py

# 看某次检索到底命中了什么
./venv/bin/python retrieve.py --mode query --k 3 "今天好累啊"

# 看 bot 实际收到了什么（含注入块）、回了什么
f=$(ls -t ~/.dsh/sessions/--home-ubuntu-<profile>--/*/session.v4.jsonl.zstd | head -1)
zstd -dc "$f" | python3 -c "
import json,sys
for l in sys.stdin:
    r=json.loads(l); d=r.get('data',{})
    if r.get('type')=='user/message':
        c=d['content']; print('收到:', (c if isinstance(c,str) else str(c))[:400])
    elif r.get('type')=='assistant/message':
        for p in d['message'].get('content',[]):
            if isinstance(p,dict) and p.get('type')=='text': print('回复:', p['text'])
"
```

最后一段特别有用：只有 `type: text` 的内容会被发出去，
`type: reasoning` 是模型的思考过程（不会发给群友）。
