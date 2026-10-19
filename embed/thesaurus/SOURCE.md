# 语料来源

`tsundere.json`（傲娇系）与 `cute.json`（可爱系）来自 **AnimeThesaurus**（动漫台词库）。

| 项 | 内容 |
|---|---|
| 上游仓库 | https://github.com/Kyomotoi/AnimeThesaurus |
| 许可 | MIT |
| 版权 | Copyright (c) 2020 NoneBot Team |

本仓库原样收录这两个 JSON（共约 1.5MB），**未做内容筛选**，仅重命名文件；
构建索引时只做同 key 合并（同一个 key 在两个库里都有时把回复合并、标注来源）。

再分发的许可依据见仓库根目录 [`THIRD-PARTY-NOTICES.md`](../../THIRD-PARTY-NOTICES.md)。

## 数据规模（实测）

| 库 | key 数 |
|---|---|
| 傲娇系 `tsundere.json` | 4,776 |
| 可爱系 `cute.json` | 12,210 |
| 合并同 key 后 | **15,401** |
| 回复总条数 | 20,448 |

分布：84.1% 的 key 只有 1 条回复；回复最多的是 key `你`（77 条）；
33% 的回复里含有颜文字；613 条回复里带有 `{segment}` 占位符（注入前会被剔除）。
