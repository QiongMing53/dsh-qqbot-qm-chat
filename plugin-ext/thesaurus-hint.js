// [LOCAL PATCH 2026-10-19] 本文件是本地补丁（上游插件没有这个文件）；「风格参考」注入。
// 「风格参考」注入：语义检索 AnimeThesaurus 的 15401 条 key，
// 命中 key 对应的台词作为 few-shot 语感样本，拼在 user 消息末尾。
// 目标文件位置：<插件包>/dist/local/thesaurus-hint.js
//
// 设计约束（fail-open，和 embed-launcher 同一原则）：
//   1. 服务没起、超时、返回异常、没有命中 —— 一律原样返回 body，绝不影响收发消息。
//   2. 超时 600ms（正常一次检索 ~14ms）；等不到就当没有。
//   3. 必须带上 key：模型才能看出「这句台词是在回应什么」。
//      只给一堆孤立的回复，会让「加班」被「陪我去逛街」这类错配的回复带跑；
//      有了 key，模型可以判断话题对不对得上 —— 对不上就只借用语气。
//
// 环境变量：
//   THESAURUS_ENDPOINT=http://127.0.0.1:8799/search
//   THESAURUS_MIN=0.65        相似度阈值（低于此值不算命中）
//   THESAURUS_TOP_K=3         最多取几个 key
//   THESAURUS_PER_KEY=5       每个 key 最多给几条回复（超出则随机取样）
//   THESAURUS_TIMEOUT_MS=600  超时上限
//   THESAURUS_HINT=off        完全关闭注入
const PORT = process.env.EMBED_PORT ?? '8799';
const ENDPOINT = process.env.THESAURUS_ENDPOINT ?? `http://127.0.0.1:${PORT}/search`;
const MIN = Number(process.env.THESAURUS_MIN ?? 0.65);
const TOP_K = Number(process.env.THESAURUS_TOP_K ?? 3);
const PER_KEY = Number(process.env.THESAURUS_PER_KEY ?? 5);
const TIMEOUT_MS = Number(process.env.THESAURUS_TIMEOUT_MS ?? 600);

/** 去掉 [昵称]、[图片]、@提令牌 之类的噪声，只留人真正说的那句话。
 *  实测：@ 提令牌会显著带偏检索（「你好」1.000 → 0.819，再加上 (@you) 更差）。 */
function cleanQuery(text) {
    return String(text ?? '')
        .replace(/\[[^\]]{0,60}\]/g, ' ')      // [昵称]、[图片]、[Chat history] 这类标签
        .replace(/<@!?[A-Za-z0-9]+>/g, ' ')    // QQ 的 @ 提令牌
        .replace(/\(@you\)/g, ' ')             // 插件给被 @ 的消息加上的标记
        .replace(/@[^\s()]{1,32}/g, ' ')       // 群友手打的 @某人
        .replace(/\s+/g, ' ')
        .trim();
}

export async function withThesaurusHint(body, rawText, logger) {
    if (process.env.THESAURUS_HINT === 'off')
        return body;
    const query = cleanQuery(rawText);
    if (query.length < 2)
        return body;
    try {
        const ac = new AbortController();
        const timer = setTimeout(() => ac.abort(), TIMEOUT_MS);
        const res = await fetch(ENDPOINT, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ text: query, k: TOP_K, min: MIN, per_key: PER_KEY }),
            signal: ac.signal,
        });
        clearTimeout(timer);
        if (!res.ok)
            return body;
        const data = await res.json();
        const blocks = [];
        let count = 0;
        for (const hit of data.hits ?? []) {
            const reps = (hit.replies ?? [])
                .map((r) => String(r).replace(/\{segment\}/g, ' ').replace(/\s+/g, ' ').trim())
                .filter(Boolean);
            if (!reps.length)
                continue;
            count += reps.length;
            blocks.push(`- 「${hit.key}」\n${reps.map((r) => `  · ${r}`).join('\n')}`);
        }
        if (!blocks.length)
            return body;
        logger?.info?.(`[thesaurus] 注入风格参考 ${count} 条 / ${blocks.length} 个 key（池 ${data.pool}，最高 ${data.hits[0].score}，${data.ms}ms）`);
        // [LOCAL PATCH 2026-10-19] 提示语整段去掉（用户要求）：怎么用改由 persona 承担，
        // 注入块只留标记 + 分组内容，少一段啰嗦。
        return `${body}\n\n[风格参考 begins]\n${blocks.join('\n')}\n[风格参考 ends]`;
    }
    catch (err) {
        logger?.warn?.(`[thesaurus] 检索失败（忽略，本轮不加参考）：${err?.message ?? err}`);
        return body;
    }
}
