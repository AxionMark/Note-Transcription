import fs from 'node:fs';
import { connectWs, makeChecker } from './cdp-lib.mjs';

const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf-8'));
const debugHttp = process.argv[3];
const { check, report, checks } = makeChecker();
const targets = await (await fetch(debugHttp + '/json/list')).json();
const page = await connectWs(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
await page.enable();

// 打开原文详情面板，等待 #lines li 渲染完成
async function openTranscript() {
  await page.ev('document.getElementById("source").open = true');
  await page.waitFor('document.querySelectorAll("#lines li").length > 0', 6000);
  await page.sleep(200);
}

// 单次点击 stamp 并等待高亮到位
async function clickStamp(href) {
  const sel = `#view a[href="${href}"]`;
  await page.click(sel);
  await page.sleep(150);
}

// 读取当前唯一的 .on li 的 data-key；若为空或多于一个返回 null
async function onKey() {
  return page.ev(
    '(() => { const on = [...document.querySelectorAll("#lines li.on")]; ' +
    'return on.length === 1 ? on[0].dataset.key : (on.length === 0 ? "__none__" : "__multi__"); })()'
  );
}

// 读计算样式中的 transition 属性（取第一个 li.on，若无则取第一个 li）
async function transitionOf() {
  return page.ev(
    '(() => { const li = document.querySelector("#lines li.on") || document.querySelector("#lines li"); ' +
    'if (!li) return null; const s = getComputedStyle(li); ' +
    'return { property: s.transitionProperty, duration: s.transitionDuration }; })()'
  );
}

// ── 变体共用检查 ──────────────────────────────────────────────────────────────
async function checkVariant(label, url, expectHl, expectDuration) {
  await page.navigate(url, 'zh');
  await openTranscript();

  const hl = await page.ev('document.body.dataset.hl');
  check(`[${label}] body.dataset.hl === "${expectHl}"`, hl === expectHl, hl);

  // 先记录几何尺寸，再点击一次让 li.on 存在并读取样式
  const geometryBefore = await page.ev(
    '(() => { const r = document.querySelector(\'#lines li[data-key="s3"]\').getBoundingClientRect(); ' +
    'return { x:r.x, y:r.y, width:r.width, height:r.height }; })()'
  );
  await clickStamp('#s-3');
  const tr = await transitionOf();
  check(
    `[${label}] li.on transition-duration === ${expectDuration}`,
    tr && tr.duration === expectDuration,
    tr,
  );

  // 句级 stamp：高亮、视频落点、焦点与几何稳定性
  const keyAfterS3 = await onKey();
  const landingS3 = await page.ev('document.getElementById("clip").currentTime');
  const focusAfterS3 = await page.ev('document.activeElement?.getAttribute("href")');
  const geometryAfter = await page.ev(
    '(() => { const r = document.querySelector(\'#lines li[data-key="s3"]\').getBoundingClientRect(); ' +
    'return { x:r.x, y:r.y, width:r.width, height:r.height }; })()'
  );
  check(`[${label}] 点击 #s-3 stamp → li[data-key="s3"] 高亮`, keyAfterS3 === 's3', keyAfterS3);
  check(`[${label}] #s-3 视频实际落点接近 12.0s`, landingS3 >= 12 && landingS3 < 13,
    `${landingS3.toFixed(3)}s`);
  check(`[${label}] stamp 点击后焦点保持在 #s-3`, focusAfterS3 === '#s-3', focusAfterS3);
  check(`[${label}] 高亮前后 transcript 行几何尺寸无抖动`,
    JSON.stringify(geometryBefore) === JSON.stringify(geometryAfter), { geometryBefore, geometryAfter });

  // 段级 stamp：#seg-0 → 2.0s，并高亮该段首句 s1
  await clickStamp('#seg-0');
  const keyAfterSeg0 = await onKey();
  const landingSeg0 = await page.ev('document.getElementById("clip").currentTime');
  check(`[${label}] 点击 #seg-0 stamp → 高亮该段首句 s1`, keyAfterSeg0 === 's1', keyAfterSeg0);
  check(`[${label}] #seg-0 视频实际落点接近 2.0s`, landingSeg0 >= 2 && landingSeg0 < 3,
    `${landingSeg0.toFixed(3)}s`);

  // 键盘激活：聚焦 s1，Enter 后应保持焦点并落到 2.0s
  await page.ev('document.querySelector(\'#lines li[data-key="s1"]\').focus()');
  await page.key('Enter', 'Enter', 13);
  await page.sleep(150);
  const keyAfterKb = await onKey();
  const focusAfterKb = await page.ev('document.activeElement?.dataset?.key');
  const landingKb = await page.ev('document.getElementById("clip").currentTime');
  check(`[${label}] 键盘 Enter 激活 s1 → li[data-key="s1"] 高亮`, keyAfterKb === 's1', keyAfterKb);
  check(`[${label}] 键盘激活后焦点稳定在 s1`, focusAfterKb === 's1', focusAfterKb);
  check(`[${label}] 键盘激活 s1 后视频落点接近 2.0s`, landingKb >= 2 && landingKb < 3,
    `${landingKb.toFixed(3)}s`);

  // 快速连续跳转：s3 → s6 → seg0，末态应为段首句 s1（段引用落到该段首句）
  await clickStamp('#s-3');
  await clickStamp('#s-6');
  await clickStamp('#seg-0');
  await page.sleep(100);
  const keyAfterRapid = await onKey();
  check(`[${label}] 快速连续跳转末态只有段首句 s1 高亮`, keyAfterRapid === 's1', keyAfterRapid);

  // 跟随开启：目标仍可见时不滚；目标离屏时才滚
  const followPressed = await page.ev('document.getElementById("follow").getAttribute("aria-pressed")');
  if (followPressed !== 'true') {
    await page.click('#follow');
    await page.sleep(100);
  }
  await page.ev('document.getElementById("lines").style.maxHeight = "58px"');
  await page.ev('document.getElementById("lines").scrollTop = 0');
  await page.click('#lines li[data-key="s1"]');
  await page.sleep(150);
  const visibleScrollBefore = await page.ev('document.getElementById("lines").scrollTop');
  await page.click('#lines li[data-key="s1"]');
  await page.sleep(150);
  const visibleScrollAfter = await page.ev('document.getElementById("lines").scrollTop');
  check(`[${label}] 跟随开启时目标仍在可视区不滚动`, visibleScrollAfter === visibleScrollBefore,
    { visibleScrollBefore, visibleScrollAfter });

  await clickStamp('#s-6');
  await page.sleep(150);
  const scrollBefore = await page.ev('document.getElementById("lines").scrollTop');
  check(`[${label}] 跟随开启时离屏目标触发最小滚动`, scrollBefore > visibleScrollAfter,
    { visibleScrollAfter, scrollBefore });

  // 关闭跟随后不自动滚动
  await page.click('#follow');
  await page.sleep(100);
  const followOff = await page.ev('document.getElementById("follow").getAttribute("aria-pressed")');
  check(`[${label}] 关闭跟随后 aria-pressed === "false"`, followOff === 'false', followOff);

  // 点击 s-3（距 s6 较远），验证 scrollTop 未变但 s3 高亮
  await clickStamp('#s-3');
  await page.sleep(150);
  const scrollAfter = await page.ev('document.getElementById("lines").scrollTop');
  const keyFollowOff = await onKey();
  check(`[${label}] 关闭跟随后点击 stamp 不改变 scrollTop`, scrollAfter === scrollBefore, { scrollBefore, scrollAfter });
  check(`[${label}] 关闭跟随后高亮仍更新到目标句 s3`, keyFollowOff === 's3', keyFollowOff);

  // 首次可见反馈时间（类切换延迟，同步路径）
  const dtMs = await page.ev(
    '(() => { const a = document.querySelector(\'#view a[href="#s-6"]\'); ' +
    'if (!a) return -1; ' +
    'const t0 = performance.now(); a.dispatchEvent(new MouseEvent("click", {bubbles:true})); ' +
    'return performance.now() - t0; })()'
  );
  check(`[${label}] 首次反馈延迟 < 50ms（同步路径）`, dtMs >= 0 && dtMs < 50, `${dtMs.toFixed(2)}ms`);

  // 无未捕获 JS 异常
  check(`[${label}] 无未捕获 JS 异常`, (await page.ev('(window.__jsErrors||[]).length')) === 0,
    await page.ev('window.__jsErrors || []'));
}

// ── 主流程 ────────────────────────────────────────────────────────────────────
const baseUrl  = cfg.appBase + '/p/' + cfg.pid;
const urlA     = baseUrl;
const urlB     = baseUrl + '?hl=b';

// 变体 A（即时高亮，transition-duration 应为 0s）
await checkVariant('A', urlA, 'a', '0s');
await page.shoot(cfg.evidenceDir + '/ticket-47-variant-a.png');

// 变体 B（120ms 淡入，transition-duration 应为 0.12s）
await checkVariant('B', urlB, 'b', '0.12s');
await page.shoot(cfg.evidenceDir + '/ticket-47-variant-b.png');

// PRM 测试：模拟 prefers-reduced-motion，变体 B 应退回即时（0s）
await page.send('Emulation.setEmulatedMedia', {
  features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
});
await page.navigate(urlB, 'zh');
await page.ev('document.getElementById("source").open = true');
await page.waitFor('document.querySelectorAll("#lines li").length > 0', 6000);
await page.sleep(200);
await page.ev('document.querySelector("#lines li:first-child").classList.add("on")');
await page.sleep(50);
const prmTr = await page.ev(
  '(() => { const li = document.querySelector("#lines li.on"); ' +
  'if (!li) return null; const s = getComputedStyle(li); ' +
  'return { property: s.transitionProperty, duration: s.transitionDuration }; })()'
);
check('[PRM] 变体 B + prefers-reduced-motion → transition-duration === 0s',
  prmTr && prmTr.duration === '0s', prmTr);
check('[PRM] 变体 B + prefers-reduced-motion → body.dataset.hl 仍为 "b"',
  (await page.ev('document.body.dataset.hl')) === 'b', await page.ev('document.body.dataset.hl'));
await page.shoot(cfg.evidenceDir + '/ticket-47-prm.png');

// 恢复媒体模拟
await page.send('Emulation.setEmulatedMedia', { features: [] });

// ── 汇总 ──────────────────────────────────────────────────────────────────────
report();
const failures = checks.filter((c) => !c.passed);
fs.writeFileSync(cfg.out, JSON.stringify({
  ok: failures.length === 0,
  total: checks.length,
  failures,
  checks,
}, null, 2), 'utf-8');
await page.close();
process.exit(failures.length === 0 ? 0 : 1);
