// [LOCAL PATCH 2026-10-19] 本文件是本地补丁（上游插件没有这个文件）；随本 profile 启停本地 embedding 服务。
// 本地 embedding 服务的随动启停：profile 启动时拉起，profile 退出时 kill。
// 目标文件位置：<插件包>/dist/local/embed-launcher.js
//
// 设计约束（都很重要）：
//   1. 绝不阻塞 apply、绝不向上抛错 —— embed 只是「风格参考」的增强，
//      它起不来或中途挂掉，bot 必须照常收发消息（fail-open）。
//   2. HMR / 重复 apply 会让这段逻辑短时间内跑两次：先探活、再看 pidfile，
//      避免拉起第二个进程去抢同一个端口。
//   3. 只 kill 自己拉起来的那个进程；如果服务是别人（手动 ./start.sh）拉起的，就不要动它。
//
// 环境变量：
//   EMBED_ROOT=~/embed      服务目录（内含 venv/、embed_server.py）；不设则用默认 ~/embed
//                          不设时默认 ~/embed；本机实际位置由 ~/.dsh/.env 的 EMBED_ROOT 指定
//   EMBED_PORT=8799         服务端口
//   EMBED_LAUNCHER=off      关闭自动拉起（想手动控制时用）
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, openSync, readFileSync, unlinkSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join } from 'node:path';

const ROOT = process.env.EMBED_ROOT ?? join(homedir(), 'embed');
const PY = join(ROOT, 'venv/bin/python');
const SERVER = join(ROOT, 'embed_server.py');
const LOG = join(ROOT, 'logs/embed.log');
const PIDFILE = join(ROOT, 'embed.pid');
const PORT = process.env.EMBED_PORT ?? '8799';
const HEALTH = process.env.EMBED_HEALTH ?? `http://127.0.0.1:${PORT}/health`;

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function healthy(timeoutMs = 700) {
    try {
        const ac = new AbortController();
        const t = setTimeout(() => ac.abort(), timeoutMs);
        const res = await fetch(HEALTH, { signal: ac.signal });
        clearTimeout(t);
        return res.ok;
    }
    catch {
        return false;
    }
}

function alive(pid) {
    try {
        process.kill(pid, 0);
        return true;
    }
    catch {
        return false;
    }
}

/** @returns {null | (() => void)} 清理函数；null 表示这次没有接管任何进程 */
export function startEmbedService(logger = console) {
    if (process.env.EMBED_LAUNCHER === 'off')
        return null;
    // 没装服务就直接跳过：这不是错误，只是没有「风格参考」而已
    if (!existsSync(SERVER) || !existsSync(PY)) {
        logger.info?.(`[embed] 未找到服务（${SERVER}），跳过自动拉起`);
        return null;
    }
    const state = { child: null };
    void (async () => {
        try {
            if (await healthy()) {
                logger.info('[embed] 服务已在运行，直接复用');
                return;
            }
            // 兄弟 fiber / 上一次重载可能正在拉起：给它最多 5 秒
            if (existsSync(PIDFILE)) {
                const pid = Number(readFileSync(PIDFILE, 'utf8').trim());
                if (pid && alive(pid)) {
                    for (let i = 0; i < 25; i++) {
                        await sleep(200);
                        if (await healthy()) {
                            logger.info('[embed] 复用已拉起的服务');
                            return;
                        }
                    }
                }
            }
            mkdirSync(dirname(LOG), { recursive: true });
            const out = openSync(LOG, 'a');
            state.child = spawn(PY, [SERVER], { cwd: ROOT, stdio: ['ignore', out, out] });
            writeFileSync(PIDFILE, String(state.child.pid));
            state.child.on('exit', (code, signal) => logger.warn?.(`[embed] 服务退出 code=${code} signal=${signal}`));
            state.child.on('error', (err) => logger.warn?.(`[embed] 服务启动失败：${err?.message ?? err}`));
            logger.info(`[embed] 已随 profile 拉起 embedding 服务 pid=${state.child.pid}`);
            for (let i = 0; i < 25; i++) {
                await sleep(200);
                if (await healthy()) {
                    logger.info('[embed] 服务就绪');
                    return;
                }
            }
            logger.warn?.('[embed] 服务 5 秒内未就绪（检索降级，bot 不受影响）');
        }
        catch (err) {
            logger.warn?.(`[embed] 启动流程异常（已忽略）：${err?.message ?? err}`);
        }
    })();
    return () => {
        try {
            if (state.child && !state.child.killed) {
                state.child.kill('SIGTERM');
                if (existsSync(PIDFILE))
                    unlinkSync(PIDFILE);
            }
        }
        catch { /* 忽略 */ }
    };
}
