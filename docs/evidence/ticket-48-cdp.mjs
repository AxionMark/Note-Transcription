import fs from 'node:fs';
import { connectWs, makeChecker } from './cdp-lib.mjs';

const cfg = JSON.parse(fs.readFileSync(process.argv[2], 'utf-8'));
const debugHttp = process.argv[3];
const { check, report, checks } = makeChecker();
const targets = await (await fetch(debugHttp + '/json/list')).json();
const page = await connectWs(targets.find((t) => t.type === 'page').webSocketDebuggerUrl);
await page.enable();

async function prepare() {
  await page.navigate(cfg.appBase + '/p/' + cfg.pid, 'zh');
  await page.ev('document.getElementById("source").open = true');
  await page.waitFor('document.querySelectorAll("#lines li").length > 0', 6000);
  await page.click('#view a[href="#s-3"]');
  await page.sleep(180);
  return page.ev(`(() => {
    const li = document.querySelector('#lines li.on');
    const s = li && getComputedStyle(li);
    return {
      key: li?.dataset.key,
      property: s?.transitionProperty,
      duration: s?.transitionDuration,
      timing: s?.transitionTimingFunction,
      bodyHl: document.body.dataset.hl ?? null,
      currentTime: document.getElementById('clip').currentTime,
      paused: document.getElementById('clip').paused,
      focusHref: document.activeElement?.getAttribute('href'),
    };
  })()`);
}

const normal = await prepare();
check('[正式] 不再设置 body.dataset.hl', normal.bodyHl === null, normal);
check('[正式] 默认高亮使用 background-color 120ms ease-in',
  normal.property === 'background-color' && normal.duration === '0.12s' && normal.timing === 'ease-in', normal);
check('[正式] 点击 #s-3 后高亮、播放与焦点正确',
  normal.key === 's3' && normal.currentTime >= 12 && normal.currentTime < 13 && !normal.paused && normal.focusHref === '#s-3', normal);
await page.shoot(cfg.evidenceDir + '/ticket-48-formal-highlight.png');

await page.send('Emulation.setEmulatedMedia', {
  features: [{ name: 'prefers-reduced-motion', value: 'reduce' }],
});
const reduced = await prepare();
check('[减少动态效果] transition-duration 为 0s', reduced.duration === '0s', reduced);
check('[减少动态效果] 跳转、高亮和播放仍正常',
  reduced.key === 's3' && reduced.currentTime >= 12 && reduced.currentTime < 13 && !reduced.paused, reduced);
await page.send('Emulation.setEmulatedMedia', { features: [] });

report();
const failures = checks.filter((c) => !c.passed);
fs.writeFileSync(cfg.out, JSON.stringify({
  ok: failures.length === 0,
  total: checks.length,
  failures,
  normal,
  reduced,
  checks,
}, null, 2), 'utf-8');
await page.close();
process.exit(failures.length === 0 ? 0 : 1);
