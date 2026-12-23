/** 一栋楼就是一个模型：parts 是三个维度各贡献了多少分，加起来就是楼高 */
export interface Tower {
  id: string;
  parts: number[];
}

interface Shape {
  x: number;
  w: number;
  parts: number[];
}

/** 楼的长相：用哪种窗户，亮灯多不多，楼顶往里收几级，天线多高 */
interface Look {
  pane: number;
  mood: number;
  /** [离楼顶多远以内, 两边各收进去几成] */
  steps: [number, number][];
  mast: number;
}

interface Block extends Shape {
  id: string;
  /** 名次减一。冠军在正中间，第二名在左，第三名在右，往两边依次排开 */
  order: number;
  look: Look;
  /** 屏幕窄，两边排不下的就不画 */
  hidden: boolean;
  from: Shape;
}

interface Pane {
  x: number;
  y: number;
  w: number;
  h: number;
  hue: number;
  /** 在楼里有多高，0 是底楼 */
  at: number;
  level: number;
}

/** 三个维度的灯光，从关着灯到最亮分四档；最后一种是拼名次用的白 */
const LIGHTS = [
  ["#15245c", "#275592", "#4aa0e8", "#a4e0ff"],
  ["#262148", "#7d5524", "#e0a02a", "#ffe27d"],
  ["#291c50", "#77346a", "#d95f95", "#ffb0cd"],
  ["#fff", "#fff", "#fff", "#fff"],
];
const WHITE = 3;
const WALL = "#090e3a";
/** 前三名的楼上，用亮着的窗户拼出名次 */
const DIGITS = [
  ["0110", "1110", "0110", "0110", "0110", "0110", "1111"],
  ["0110", "1001", "0001", "0010", "0100", "1000", "1111"],
  ["1110", "0001", "0001", "0110", "0001", "0001", "1110"],
];
/** 几种窗户：宽、高、横竖间距。第一种给前三名，接着两种窄楼也放得下 */
const PANES = [
  [6, 5, 10, 9],
  [2, 3, 4, 5],
  [2, 5, 4, 7],
  [3, 2, 5, 4],
  [4, 2, 6, 5],
];
const FRONT_LOOKS: Look[] = [
  { pane: 0, mood: 1, steps: [[15, 0.34], [33, 0.17]], mast: 0 },
  { pane: 0, mood: 1, steps: [[15, 0.12]], mast: 0 },
  { pane: 0, mood: 1, steps: [[15, 0.12]], mast: 0 },
];
const POWER_ON_MS = 1900;
const REBUILD_MS = 900;
const FRAME_MS = 33;

const ease = (t: number) => 1 - (1 - Math.min(Math.max(t, 0), 1)) ** 4;
const mix = (a: number, b: number, t: number) => a + (b - a) * t;
const sum = (list: number[]) => list.reduce((a, b) => a + b, 0);

/** 固定的伪随机数，同一栋楼、同一扇窗每次画出来都一样 */
function noise(a: number, b: number, c = 0): number {
  const s = Math.sin(a * 127.1 + b * 311.7 + c * 74.7) * 43758.5453;
  return s - Math.floor(s);
}

function lookOf(order: number): Look {
  if (order < 3) return FRONT_LOOKS[order];
  return {
    pane: 1 + Math.floor(noise(order, 7) * 4),
    mood: 0.6 + noise(order, 9),
    steps: noise(order, 8) > 0.5 ? [[6 + 8 * noise(order, 6), 0.26]] : [],
    mast: noise(order, 2) > 0.68 ? 8 + 12 * noise(order, 3) : 0,
  };
}

/** 页脚里同一座城的剪影，和几盏还没关的灯，画在 1000×100 的格子里。scores 按名次排 */
export function silhouette(scores: number[]): { city: string; lights: string } {
  const front = 62;
  const rest = (500 - front * 1.5) / Math.ceil((scores.length - 3) / 2);
  const rect = (x: number, y: number, w: number, h: number) =>
    `M${x.toFixed(1)} ${y.toFixed(1)}h${w.toFixed(1)}v${h.toFixed(1)}h${(-w).toFixed(1)}z`;
  let city = "";
  let lights = "";
  scores.forEach((score, order) => {
    const slot = Math.ceil(order / 2);
    const out = order < 3 ? slot * front : front * 1.5 + (slot - 1.5) * rest;
    const middle = 500 + (order % 2 ? -out : out);
    const w = (order < 3 ? front : rest) * 0.88;
    const height = (score / scores[0]) * 100;
    let from = 0;
    for (const [down, inset] of [...lookOf(order).steps, [0, 0]]) {
      city += rect(middle - w / 2 + w * inset, 100 - height + from, w * (1 - 2 * inset), height - from);
      from = down * 0.4;
    }
    // 前三名的楼宽，横着错开放几盏
    const spots = order < 3 ? [-0.3, -0.1, 0.1, 0.3] : [0];
    spots.forEach((spot, i) => {
      if (noise(order, i, 5) < 0.45) return;
      lights += rect(middle + w * spot - rest * 0.1, 100 - height * (0.2 + 0.55 * noise(order, i, 7)), rest * 0.2, 3);
    });
  });
  return { city, lights };
}

/** 从旧样子长到新样子，长到 k 这一步时的样子 */
function between(b: Block, k: number): Shape {
  return {
    x: mix(b.from.x, b.x, k),
    w: mix(b.from.w, b.w, k),
    parts: b.parts.map((p, i) => mix(b.from.parts[i], p, k)),
  };
}

function levelOf(seed: number, mood: number): number {
  const v = seed ** (1 / mood);
  return v < 0.2 ? 0 : v < 0.48 ? 1 : v < 0.78 ? 2 : 3;
}

/** 首屏的夜景。尺寸从首屏的样式变量里读：--stage 冠军的楼高，--water 水面，--front 前三名一栋占多宽 */
export class City {
  private ctx: CanvasRenderingContext2D;
  /** 楼单独画在一层上，平时只改其中几扇窗，不用整座城重画 */
  private walls = document.createElement("canvas");
  private glow = document.createElement("canvas");
  private blocks: Block[] = [];
  private best = 1;
  private size = { w: 0, h: 0, dpr: 1, stage: 0, water: 0, front: 0 };
  private born = 0;
  private changed = 0;
  private last = 0;
  private settled = false;
  private raf = 0;
  /** 点亮的那栋，和其余的楼暗下去了几成 */
  private lit: Block | undefined;
  private dim = 0;
  private dimTo = 0;
  private resize = new ResizeObserver(() => this.measure());
  private watch: IntersectionObserver;

  constructor(
    private canvas: HTMLCanvasElement,
    private hero: HTMLElement,
    private still: boolean
  ) {
    this.ctx = canvas.getContext("2d")!;
    this.measure();
    this.resize.observe(hero);
    // 滚出屏幕就停下
    this.watch = new IntersectionObserver(([e]) => {
      cancelAnimationFrame(this.raf);
      if (e.isIntersecting && !still) this.raf = requestAnimationFrame(this.tick);
    });
    this.watch.observe(hero);
  }

  destroy() {
    cancelAnimationFrame(this.raf);
    this.resize.disconnect();
    this.watch.disconnect();
  }

  /** 换一批楼：原来就有的从老位置长过去，新来的从地面升起来 */
  show(towers: Tower[]) {
    const now = performance.now();
    const old = new Map(this.blocks.map((b) => [b.id, between(b, this.grown(now))]));
    this.best = sum(towers[0].parts);
    this.blocks = towers.map(({ id, parts }, order) => {
      const spot = { x: 0, w: 0, parts };
      return { id, order, look: lookOf(order), hidden: false, ...spot, from: spot };
    });
    this.place();
    for (const b of this.blocks) b.from = old.get(b.id) ?? { x: b.x, w: b.w, parts: b.parts.map(() => 0) };
    this.lit = undefined;
    this.dim = this.dimTo = 0;
    this.changed = now;
    this.born ||= now;
    this.settled = false;
    if (this.still) this.paint(now);
  }

  /** 点亮一栋，其余的暗下去；返回它的楼顶在哪儿：横坐标，和离首屏底边多远 */
  light(id: string | null): { x: number; up: number } | null {
    const b = this.blocks.find((b) => b.id === id && !b.hidden);
    this.dimTo = b ? 1 : 0;
    if (b) this.lit = b;
    if (this.still) this.compose(0);
    return b ? { x: b.x + b.w / 2, up: this.up(b) } : null;
  }

  /** 首屏里 (x, y) 这里是哪栋楼；楼缝里也算，免得横着扫过去时一闪一闪 */
  at(x: number, y: number): string | null {
    const b = this.blocks.find((b) => !b.hidden && x >= b.x - 4 && x < b.x + b.w + 4);
    return b && this.size.h - y < this.up(b) + 60 ? b.id : null;
  }

  private up(b: Block): number {
    return this.size.water + this.height(b.parts);
  }

  private grown(now: number): number {
    return this.still ? 1 : ease((now - this.changed) / REBUILD_MS);
  }

  private height(parts: number[]): number {
    return (sum(parts) / this.best) * this.size.stage;
  }

  /** 每栋楼站在哪儿、多宽。前三名一样宽，两边的宽窄不一，像座真的城 */
  private place() {
    const { w, front } = this.size;
    const middle = w / 2;
    const room = middle - front * 1.5;
    const fits = Math.floor(room / 10);
    const girth = (b: Block) => 0.66 + 0.68 * noise(b.order, 4);
    this.blocks.slice(0, 3).forEach((b, i) => {
      b.x = Math.round(middle + ([0, -1, 1][i] - 0.44) * front);
      b.w = Math.round(front * 0.88);
    });
    for (const right of [0, 1]) {
      const row = this.blocks.slice(3).filter((b) => b.order % 2 !== right);
      const share = room / sum(row.slice(0, fits).map(girth));
      let x = front * 1.5;
      row.forEach((b, i) => {
        b.hidden = i >= fits;
        const width = b.hidden ? 0 : girth(b) * share;
        b.w = Math.max(Math.round(width * 0.87) - 2, 0);
        b.x = Math.round(middle + (right ? x : -x - width) + (width - b.w) / 2);
        x += width;
      });
    }
  }

  private measure() {
    const css = getComputedStyle(this.hero);
    const px = (name: string) => parseFloat(css.getPropertyValue(name));
    const { clientWidth: w, clientHeight: h } = this.hero;
    const dpr = Math.min(window.devicePixelRatio, 2);
    this.size = { w, h, dpr, stage: px("--stage"), water: px("--water"), front: px("--front") };
    for (const layer of [this.canvas, this.walls]) {
      layer.width = w * dpr;
      layer.height = h * dpr;
    }
    this.glow.width = w / 6;
    this.glow.height = h / 6;
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.place();
    this.settled = false;
    if (this.blocks.length) this.paint(performance.now());
  }

  private tick = (now: number) => {
    if (!this.settled || now - this.last > FRAME_MS) {
      this.last = now;
      this.paint(now);
    }
    this.raf = requestAnimationFrame(this.tick);
  };

  private paint(now: number) {
    if (this.settled) this.flick();
    else this.build(now);
    this.compose(now);
  }

  /** 楼的外形：从上往下，一级比一级宽 */
  private body(ctx: CanvasRenderingContext2D, look: Look, s: Shape) {
    const height = this.height(s.parts);
    const roof = this.size.h - this.size.water - height;
    let done = 0;
    for (const [down, inset] of [...look.steps, [height, 0]]) {
      const to = Math.min(down, height);
      ctx.fillRect(s.x + s.w * inset, roof + done, s.w * (1 - 2 * inset), to - done);
      done = to;
    }
  }

  /** 一栋楼上所有的窗户，从下往上；roll 给每扇窗一个 0 到 1 的数，定它有多亮 */
  private *panes(b: Block, s: Shape, roll: (row: number, col: number) => number): Generator<Pane> {
    const { pane, mood, steps } = b.look;
    const [w, h, stepX, stepY] = PANES[b.w < 14 ? 1 + (pane % 2) : pane];
    const front = b.order < 3;
    const cols = Math.floor((s.w - 2 + stepX - w) / stepX);
    const left = Math.round(s.x + (s.w - cols * stepX + stepX - w) / 2);
    const height = this.height(s.parts);
    const rows = Math.floor((height - 4) / stepY);
    const total = sum(s.parts);
    const { dpr } = this.size;
    const ground = this.size.h - this.size.water;
    // 对齐到屏幕像素，窗户的边才利落
    const snap = (v: number) => Math.round(v * dpr) / dpr;
    const scale = cols < 8 ? 1 : 2;
    const indent = Math.floor((cols - 4 * scale) / 2);
    const digitTop = rows - Math.ceil(steps.length ? steps[steps.length - 1][0] / stepY : 0) - 2;
    for (let r = 0; r < rows; r++) {
      const share = (r / rows) * total;
      const area = share < s.parts[0] ? 0 : share < s.parts[0] + s.parts[1] ? 1 : 2;
      const y = (r + 1) * stepY;
      const inset = s.w * (steps.find(([down]) => height - y < down)?.[1] ?? 0);
      const line = front ? DIGITS[b.order][Math.floor((digitTop - r) / scale)] : undefined;
      for (let c = 0; c < cols; c++) {
        const x = left + c * stepX;
        if (x < s.x + inset + 1 || x + w > s.x + s.w - inset - 1) continue;
        const digit = line?.[Math.floor((c - indent) / scale)] === "1";
        const seed = roll(r, c);
        yield {
          x: snap(x),
          y: snap(ground - y),
          w: snap(w),
          h: snap(h),
          hue: digit ? WHITE : area,
          at: r / rows,
          // 有数字的那几层，别的灯压暗，名次才看得清
          level: digit ? 3 : line ? Number(seed > 0.35) : levelOf(seed, mood),
        };
      }
    }
  }

  /** 把整座城画一遍：楼从地面长起来，灯从中间往两边、从下往上依次亮 */
  private build(now: number) {
    const ctx = this.walls.getContext("2d")!;
    const { w, h, water, dpr } = this.size;
    const k = this.grown(now);
    const power = this.still ? 1 : (now - this.born) / POWER_ON_MS;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = WALL;

    // 同色同亮度的窗户攒在一起画，少换颜色
    const batches = LIGHTS.map((shades) => shades.map((): Pane[] => []));
    for (const b of this.blocks) {
      if (b.hidden) continue;
      const s = between(b, k);
      this.body(ctx, b.look, s);
      const { mast } = b.look;
      if (mast) ctx.fillRect(Math.round(s.x + s.w / 2), h - water - this.height(s.parts) - mast * k, 1, mast * k);
      const reach = power * 1.9 - Math.abs((b.x + b.w / 2) / (w / 2) - 1) * 0.9;
      for (const p of this.panes(b, s, (r, c) => noise(b.order + 1, r + 1, c + 1)))
        if (p.at <= reach) batches[p.hue][p.level].push(p);
    }
    batches.forEach((levels, hue) =>
      levels.forEach((panes, level) => {
        ctx.fillStyle = LIGHTS[hue][level];
        for (const p of panes) ctx.fillRect(p.x, p.y, p.w, p.h);
      })
    );
    this.settled = k === 1 && power >= 1;
  }

  /** 总有人回家，有人下班：随手开关几盏灯 */
  private flick() {
    const ctx = this.walls.getContext("2d")!;
    const b = this.blocks[Math.floor(Math.random() * this.blocks.length)];
    if (b.hidden) return;
    for (const p of this.panes(b, b, Math.random)) {
      if (p.hue === WHITE || Math.random() > 0.02) continue;
      ctx.fillStyle = LIGHTS[p.hue][p.level];
      ctx.fillRect(p.x, p.y, p.w, p.h);
    }
  }

  /** 合成一帧：星星、冠军背后的光、楼、水里的倒影、灯光的晕 */
  private compose(now: number) {
    const { ctx, glow, lit } = this;
    const { w, h, water } = this.size;
    const ground = h - water;
    const t = this.still ? 0 : now / 1000;
    ctx.clearRect(0, 0, w, h);
    this.stars(t, ground);
    this.halo(ground, now);
    ctx.drawImage(this.walls, 0, 0, w, h);
    this.dim = this.still ? this.dimTo : mix(this.dim, this.dimTo, 0.3);
    this.mirror(0, w, 0.9 - 0.65 * this.dim, t);
    if (lit) this.mirror(lit.x, lit.w, 0.9 * this.dim, t);

    // 楼长好了，天线顶上的红灯才一闪一闪
    ctx.fillStyle = "#ff5f6d";
    for (const b of this.grown(now) === 1 ? this.blocks : []) {
      if (b.hidden || !b.look.mast || Math.sin(t * 2.2 + b.order) < 0) continue;
      ctx.fillRect(Math.round(b.x + b.w / 2) - 1, ground - this.height(b.parts) - b.look.mast - 2, 3, 3);
    }

    if (lit) {
      ctx.fillStyle = `rgb(12 17 66 / ${0.76 * this.dim})`;
      for (const b of this.blocks) if (b !== lit && !b.hidden) this.body(ctx, b.look, b);
    }

    // 缩小、模糊、再放大叠回去，灯光就有了一圈柔和的晕
    const soft = glow.getContext("2d")!;
    soft.clearRect(0, 0, glow.width, glow.height);
    soft.filter = "blur(2px)";
    soft.drawImage(this.canvas, 0, 0, glow.width, glow.height);
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = 0.85;
    ctx.drawImage(glow, 0, 0, w, h);
    ctx.globalCompositeOperation = "source-over";
    ctx.globalAlpha = 1;
  }

  /** 从 x 起 w 这么宽的楼，照在水里的样子：一条一条错开一点，就成了波纹 */
  private mirror(x: number, w: number, strength: number, t: number) {
    const { ctx, walls } = this;
    const { h, water, dpr } = this.size;
    const ground = h - water;
    for (let y = 0; y < water; y += 2) {
      ctx.globalAlpha = strength * (1 - y / water);
      const sway = Math.sin(y * 0.42 + t * 1.7) * (0.5 + y * 0.07);
      ctx.drawImage(walls, x * dpr, (ground - 2 - y * 1.8) * dpr, w * dpr, 2 * dpr, x + sway, ground + y, w, 2);
    }
    ctx.globalAlpha = 1;
  }

  private stars(t: number, ground: number) {
    const { ctx } = this;
    ctx.fillStyle = "#fff";
    for (let i = 0; i < 110; i++) {
      const size = noise(i, 3, 1) > 0.86 ? 2 : 1;
      ctx.globalAlpha = (0.14 + 0.5 * noise(i, 5, 2)) * (0.72 + 0.28 * Math.sin(t * 1.3 + i * 2.1));
      ctx.fillRect(noise(i, 1, 7) * this.size.w, noise(i, 2, 9) ** 1.4 * ground * 0.8, size, size);
    }
    ctx.globalAlpha = 1;
  }

  /** 冠军背后一团柔和的光，灯亮得差不多了才慢慢浮出来 */
  private halo(ground: number, now: number) {
    const { ctx } = this;
    const { w, front, stage } = this.size;
    const x = w / 2;
    const y = ground - stage;
    const r = front * 2.1;
    const on = this.still ? 1 : ease((now - this.born - 900) / 1600);
    const light = ctx.createRadialGradient(x, y, 0, x, y, r);
    light.addColorStop(0, `rgb(178 190 255 / ${0.5 * on})`);
    light.addColorStop(0.4, `rgb(140 150 255 / ${0.22 * on})`);
    light.addColorStop(1, "rgb(120 130 255 / 0)");
    ctx.fillStyle = light;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
  }
}
