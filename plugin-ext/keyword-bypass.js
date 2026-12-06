// [LOCAL PATCH 2026-10-19] 本文件是本地补丁（上游插件没有这个文件）。
// 非 @ 群消息的「关键词旁路」。
// 目标文件位置：<插件包>/dist/local/keyword-bypass.js
//
// 背景：为了不刷屏，群里的非 @ 消息只按一个小概率（groupSampleRate）回话。
// 但群里喊 bot 的名字、或者它的梗时，必须接得住 —— 那是被点名，不能被概率丢掉。
// 命中即跳过抽样、直接送 AI；群历史照旧带上。
//
// 关键词表来自 profile 配置 `im-qqbot.config.groupKeywordBypass`（数组），
// 加减词只改配置，不用动代码。
//
// 匹配规则：大小写不敏感的**子串**匹配（中文不做分词，子串最省事也最符合直觉）。
export function matchedKeyword(text, keywords) {
    const t = String(text ?? '').trim().toLowerCase();
    if (!t)
        return null;
    for (const raw of keywords ?? []) {
        const kw = String(raw ?? '').trim().toLowerCase();
        if (kw && t.includes(kw))
            return kw;
    }
    return null;
}
