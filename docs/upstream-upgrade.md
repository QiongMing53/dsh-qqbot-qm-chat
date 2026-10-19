# 上游升级后怎么重打补丁

补丁是绑定版本的：`patches/dsh-qqbot-0.5.2-dist.patch` 只对 **0.5.2** 的编译产物有效。
上游一旦改写了同样这几个文件，补丁就贴不上。

这个代价换来的是：不需要编译工具链、不需要维护 fork 仓库、改动一眼可读。

---

## 情况一：升级后补丁还能贴上

```bash
# 1. 先看能不能贴（什么都不改）
./install.sh -n qqbot2

# 2. 能贴就打
./install.sh qqbot2
```

⚠️ `git apply` 有模糊匹配能力，**「贴上了」不等于「改对了」**。升级后请务必：

```bash
grep -rn "LOCAL PATCH" ~/.dsh/profiles/qqbot2/node_modules/@tencent-connect/dsh-qqbot/dist/
```

逐个确认 7 个改动点都在，然后重启 bot 实测：
@ 一条、非 @ 一条、喊一次关键词、发一条要分条的回复。

---

## 情况二：补丁贴不上

大概率是上游重写了 `transport/inbound.js` 或 `transport/outbound.js`。
按下面的流程重做一份：

### 1. 备份「已改好的版本」

```bash
cp -a ~/.dsh/profiles/qqbot2/node_modules/@tencent-connect/dsh-qqbot/dist /tmp/ours-dist
grep -rn "LOCAL PATCH" /tmp/ours-dist/     # 找出全部改动点
```

### 2. 下载新版本的干净包

```bash
cd /tmp
npm pack @tencent-connect/dsh-qqbot@<新版本>
mkdir pristine && tar xzf tencent-connect-dsh-qqbot-<新版本>.tgz -C pristine
```

### 3. 逐个文件 diff，把改动搬过去

```bash
for f in config.js gateway/middleware-setup.js index.js transport/inbound.js transport/outbound.js; do
  echo "════ $f"
  diff -u pristine/package/dist/$f /tmp/ours-dist/$f
done
```

对着 diff 在新版本上重新做一遍修改。改完**一定要加 `// [LOCAL PATCH <日期>]` 标记** ——
下次升级就靠 `grep "LOCAL PATCH"` 找齐所有改动点。

### 4. 重新生成补丁

```bash
cd /tmp
rm -rf a b && mkdir -p a/dist b/dist
cp -a pristine/package/dist/. a/dist/          # a = 上游原版
cp -a pristine/package/dist/. b/dist/
for f in config.js gateway/middleware-setup.js index.js transport/inbound.js transport/outbound.js; do
  cp /tmp/ours-dist/$f b/dist/$f               # b = 改好的
done
rm -rf b/dist/local                            # 自写模块不进补丁（它们放 plugin-ext/）

diff -ruN a b > dsh-qqbot-<新版本>-dist.patch
```

### 5. 验证补丁

```bash
rm -rf v && cp -a pristine/package v && cd v
git apply --check -p1 ../dsh-qqbot-<新版本>-dist.patch && echo "✓ 可以干净应用"
git apply -p1 ../dsh-qqbot-<新版本>-dist.patch
diff -rq dist /tmp/ours-dist | grep -v "^Only in /tmp/ours-dist: local"   # 应该没有输出
```

最后一步是关键：**装完的结果必须和「你正在跑的版本」逐字节一致**。

### 6. 更新仓库

- 新补丁放进 `patches/`，改 `install.sh` 里的 `WANT_VERSION`
- 旧补丁保留（别人可能还在用旧版本插件）
- 在 `docs/how-it-works.md` 里同步改动点清单

---

## 情况三：想彻底摆脱补丁

1. **做 fork**：把上游仓库 fork 一份，把 8 处改动用 TypeScript 写进 `src/`，
   然后 profile 里直接依赖你的 fork（`npm i github:<你>/dsh-qqbot`）。
   好处是改动是「真代码」，坏处是要装编译工具链、且要长期跟着上游解冲突。
2. **给上游提 PR**：如果改动足够通用（比如「非 @ 群消息也带群历史」这种），
   直接提给上游最省事 —— 合进去了你就不用维护补丁了。

---

## 附：怎么快速判断上游有没有动过这些文件

```bash
# 比较新版本与旧版本的 5 个目标文件
diff -rq pristine-old/package/dist pristine-new/package/dist | grep -E "config.js|middleware-setup|index.js|inbound.js|outbound.js"
```

没有输出 = 补丁大概率还能贴。
