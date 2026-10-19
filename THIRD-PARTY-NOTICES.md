# 第三方组件与许可说明

本项目**只分发自己的代码、配置说明与一份补丁**，不分发任何第三方包的代码副本。
下面逐项说明用到的东西、它们的许可、以及本项目与它们的关系。

## 1. 被补丁修改的包

### `@tencent-connect/dsh-qqbot` 0.5.2

| 项 | 内容 |
|---|---|
| 许可 | MIT |
| 版权 | Copyright (c) 2026 Tencent Connect |
| 上游 | https://github.com/tencent-connect/dsh-qqbot |

`patches/dsh-qqbot-0.5.2-dist.patch` 对该包的**编译产物**（`dist/*.js`）做了 8 处修改。
该补丁只是一个 diff，**不包含原包代码**；使用者需自行安装该包：

```bash
npm i @tencent-connect/dsh-qqbot@0.5.2
```

MIT 允许修改与再分发，但要求保留原版权声明 —— 本项目不分发原包，该声明随原包一同分发。
补丁属于「对 MIT 代码的修改」，因此同样以 MIT 授权（见仓库根目录 `LICENSE`）。

## 2. 运行宿主与运行依赖（不随本仓库分发，由使用者自行安装）

| 包 | 许可 | 版权 |
|---|---|---|
| `@deepseek-ai/dsh` 0.2.0-rc.2 | MIT | Copyright (c) 2026 DeepSeek |
| `@tencent-connect/dsh-qqbot` 0.5.2 | MIT | Copyright (c) 2026 Tencent Connect |
| `@mars-sea/dsh-commandcode-provider` 0.14.2 | MIT | Copyright (c) 2026 Mars-Sea |

## 3. 随本仓库分发的数据

### AnimeThesaurus 词库

| 项 | 内容 |
|---|---|
| 许可 | MIT |
| 版权 | Copyright (c) 2020 NoneBot Team |
| 上游 | https://github.com/Kyomotoi/AnimeThesaurus |

`embed/thesaurus/` 下两个文件来自该仓库，**内容一字未改**，仅重命名：

| 本仓库文件 | 上游原名 | 字节数 |
|---|---|---|
| `tsundere.json` | `傲娇系二次元bot词库5千词V1.2.json` | 465,209 |
| `cute.json` | `可爱系二次元bot词库1.5万词V1.2.json` | 1,010,715 |

字节数与上游一致，可自行核对。

> 说明：本项目收录的是**全量、未做内容过滤**的词库。使用者如果对输出内容有合规要求，
> 请自行在 `embed/build_index.py` 里加过滤，或调整 `THESAURUS_*` 参数收窄检索。

## 4. 通过脚本下载（不随本仓库分发）

### `BAAI/bge-small-zh-v1.5`（embedding 模型权重）

| 项 | 内容 |
|---|---|
| 许可 | MIT（HuggingFace 模型卡标注 `license:mit`） |
| 上游 | https://huggingface.co/BAAI/bge-small-zh-v1.5 |

### `Xenova/bge-small-zh-v1.5`（ONNX 转换件）

`embed/setup.sh` 实际下载的是这份 ONNX 转换件（原始仓库只提供 PyTorch 权重）。

| 项 | 内容 |
|---|---|
| 许可 | **该仓库未提供 LICENSE 文件、模型卡也未标注许可** |
| 上游 | https://huggingface.co/Xenova/bge-small-zh-v1.5 |

本项目**不分发**任何模型文件，只提供一个下载脚本。原始模型为 MIT，转换件本身属于对 MIT 权重
的格式转换，但转换者未声明许可；如果你需要更明确的授权链，可以自己从原始权重导出：

```bash
pip install optimum[onnxruntime]
optimum-cli export onnx --model BAAI/bge-small-zh-v1.5 ./models/bge-small-zh-v1.5
```

## 5. Python 依赖（用 pip 安装，不随仓库分发）

| 包 | 许可 |
|---|---|
| onnxruntime | MIT |
| tokenizers | Apache-2.0 |
| numpy | BSD-3-Clause |

## 6. 明确未包含：`@tencent-connect/qqbot-connector`

| 项 | 内容 |
|---|---|
| 许可 | **UNLICENSED（无许可证）** |

它是 `@tencent-connect/dsh-qqbot` 的依赖，由 npm 在安装时自行拉取。
本项目**不包含、不分发、不修改、不引用**该包的任何文件。

> ⚠️ 如果你在自己的衍生物里打包依赖，请注意不要把这个包的文件复制进仓库 ——
> 它没有授予再分发权利。

## 7. 本项目原创部分

`plugin-ext/`、`embed/`、`install.sh`、`docs/`、`README.md`、`patches/` 均为原创，
以 MIT 授权，版权归 Copyright (c) 2026 QiongMing53。`config/cordis.patch.yml.example` 中的
人设文本（`personaPrefix`）同为原创，不含任何第三方人设卡内容。
