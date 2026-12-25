// Render an already built Mesh Avatar Studio character layer at source scale.
// Run from the Studio checkout. Scene-specific layers stay in the compositor.
import {mkdir, readFile, readdir, writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {resolve, join} from 'node:path';

// For the layered renderer only supply facial animation. The skeleton owns
// root, head, breathing, limbs and rigid attachments in this mode.
const faceOnly = process.argv.includes('--face-only');
const [project, output, secondsArg, fpsArg = '25', margins = '0,0,0,0'] = process.argv.slice(2).filter(v => v !== '--face-only');
const seconds = Number(secondsArg), fps = Number(fpsArg);
const pads = margins.split(',').map(Number);
const count = Math.round(seconds * fps);
if (!project || !output || !Number.isInteger(fps) || fps < 1 || !Number.isFinite(count) ||
    count < 2 || pads.length !== 4 || pads.some(v => !Number.isInteger(v) || v < 0)) {
  console.error('Usage: node render_idle.mjs PROJECT NEW_FRAME_DIR SECONDS [FPS] [LEFT,TOP,RIGHT,BOTTOM] [--face-only]');
  process.exit(2);
}

const fromStudio = createRequire(resolve('package.json'));
const {chromium} = fromStudio('@playwright/test');
const {build} = fromStudio('esbuild');
const rig = JSON.parse(await readFile(join(project, 'rig.json'), 'utf8'));
const built = resolve(project, 'built');
const assets = {};
for (const entry of await readdir(built, {recursive: true, withFileTypes: true})) {
  if (!entry.isFile() || !/\.(png|json)$/.test(entry.name)) continue;
  const path = join(entry.parentPath, entry.name);
  const key = path.slice(built.length + 1).replaceAll('\\', '/');
  const type = key.endsWith('.png') ? 'image/png' : 'application/json';
  assets[key] = 'data:' + type + ';base64,' + (await readFile(path)).toString('base64');
}
const bundle = await build({
  entryPoints: ['packages/runtime/src/index.ts'], bundle: true, write: false,
  platform: 'browser', format: 'iife', globalName: 'Studio'
});
await mkdir(output); // Refuse to mix existing frames into a new take.
const browser = await chromium.launch();
try {
  const page = await browser.newPage({deviceScaleFactor: 1});
  await page.route('**/*', route => route.abort());
  await page.addScriptTag({content: bundle.outputFiles[0].text});
  await page.exposeFunction('savePose', async (index, png, pose) => {
    const stem = join(output, String(index));
    await writeFile(stem + '.png', Buffer.from(png.split(',')[1], 'base64'), {flag: 'wx'});
    await writeFile(stem + '.json', JSON.stringify(pose), {flag: 'wx'});
  });
  await page.evaluate(async ({rig, assets, count, fps, seconds, pads, faceOnly}) => {
    const [left, top, right, bottom] = pads;
    const canvas = document.body.appendChild(document.createElement('canvas'));
    canvas.style.width = (rig.image.width + left + right) + 'px';
    canvas.style.height = (rig.image.height + top + bottom) + 'px';
    const av = await Studio.createMeshAvatar(canvas, {
      rig, assets, manual: true, viewport: {x: -left, y: -top, scale: 1}
    });
    av.setAutoIdle(false);
    av.setAutoMotion(false);
    const defaults = Object.fromEntries(Studio.PARAMS.map(p => [p.id, p.def]));
    const {sin, cos, PI} = Math;
    const breaths = Math.max(1, Math.round(seconds / 3.4));
    const blinks = Math.max(1, Math.round(seconds / 3.7));
    function smooth(x) {
      const t = Math.min(1, Math.max(0, x));
      return t * t * (3 - 2 * t);
    }
    function pose(phase) {
      const a = 2 * PI * phase;
      const b = a * breaths;
      const dt = ((phase * blinks + 0.18) % 1 - 0.5) * seconds / blinks;
      const eye = 1 - smooth((dt + 0.12) / 0.12) * smooth((0.22 - dt) / 0.18);
      if (faceOnly) return {...defaults, breath: 0, eyeLOpen: eye, eyeROpen: eye,
        gazeX: -0.08 * sin(a), gazeY: 0.04 * sin(b)};
      return {...defaults, eyeLOpen: eye, eyeROpen: eye,
        breath: 0.5 - 0.46 * cos(b) + 0.065 * sin(2 * b),
        angleX: 6 * sin(a) + 2 * sin(2 * a), angleY: 4 * sin(b),
        angleZ: 6 * sin(a) - 2 * sin(2 * a), gazeX: -0.08 * sin(a),
        bodyAngleX: -3.4 * sin(a), bodyAngleZ: 4.5 * sin(a) + sin(2 * a)};
    }
    // Pre-roll the spring chains, then evaluate the same phase at both boundaries.
    for (let i = -Math.min(count - 1, 2 * fps); i < count; i++) {
      av.setParameters(pose((i + count - 1) / (count - 1)));
      av.advance(1 / fps, fps);
      if (i >= 0) await window.savePose(i, canvas.toDataURL(), av.getParameters());
    }
    av.destroy();
  }, {rig, assets, count, fps, seconds, pads, faceOnly});
  console.log(JSON.stringify({output, count, fps, seconds: count / fps, pads}));
} finally {
  await browser.close();
}
