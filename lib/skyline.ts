/** 一栋楼就是一个模型：parts 是三个维度各贡献了多少分，加起来就是楼高 */
export interface Tower {
  id: string;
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

interface Block {
  id: string;
  /** 名次减一。冠军在正中间，第二名在左，第三名在右，往两边依次排开 */
  order: number;
  look: Look;
  x: number;
  w: number;
  /** 屏幕窄，两边排不下的就不画 */
  hidden: boolean;
  /** 三个维度各占冠军楼高的几成，换榜时从 from 慢慢变成 to */
  from: number[];
  to: number[];
  /** 随手开关过的窗户，记着现在有多亮 */
  lamps: number[];
}

interface Pane {
  key: number;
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
const REBUILD_MS = 1200;
/** 换榜时从正中间往两边，隔一栋晚这么久起步 */
const RIPPLE_MS = 12;
const FRAME_MS = 33;

/** 慢慢起步，慢慢停下 */
function glide(t: number): number {
  const x = Math.min(Math.max(t, 0), 1);
  return x * x * x * (x * (x * 6 - 15) + 10);
}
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

/** 页脚里的一扇窗。每 every 秒亮灭一轮，开场时已经走了 since 秒，大家才不会一起亮一起灭 */
interface Lamp {
  x: number;
  y: number;
  w: number;
  every: number;
  since: number;
}

/** 页脚里同一座城的剪影，和里面的灯，画在 1000×100 的格子里。scores 按名次排 */
export function silhouette(scores: number[]): { city: string; lamps: Lamp[] } {
  const front = 62;
  const rest = (500 - front * 1.5) / Math.ceil((scores.length - 3) / 2);
  const rect = (x: number, y: number, w: number, h: number) =>
    `M${x.toFixed(1)} ${y.toFixed(1)}h${w.toFixed(1)}v${h.toFixed(1)}h${(-w).toFixed(1)}z`;
  const round = (v: number) => Math.round(v * 10) / 10;
  let city = "";
  const lamps: Lamp[] = [];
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
    // 前三名的楼宽，横着错开放几盏；两边的一栋最多两盏，一上一下
    const spots = order < 3 ? [-0.32, -0.19, -0.06, 0.07, 0.2, 0.33] : [0, 0];
    spots.forEach((spot, i) => {
      if (noise(order, i, 5) < 0.4) return;
      lamps.push({
        x: round(middle + w * spot - rest * 0.1),
        y: round(100 - height * (0.2 + 0.28 * (i % 2) + 0.25 * noise(order, i, 7))),
        w: round(rest * 0.2),
        every: round(14 + 16 * noise(order, i, 8)),
        since: round(30 * noise(order, i, 9)),
      });
    });
  });
  return { city, lamps };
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
  private size = { w: 0, h: 0, dpr: 1, stage: 0, water: 0, front: 0 };
  /** 动画自己的钟，毫秒。页面卡一下它就慢一点，不会突然跳过去一截 */
  private clock = 0;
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

  /** 换一张榜。每次给的楼一样多，都站在原地，只升降、换灯 */
  show(towers: Tower[]) {
    const best = sum(towers[0].parts);
    const old = this.blocks;
    this.blocks = towers.map(({ id, parts }, order) => ({
      id,
      order,
      look: lookOf(order),
      x: 0,
      w: 0,
      hidden: false,
      from: old[order] ? this.shape(old[order]) : parts.map(() => 0),
      to: parts.map((p) => p / best),
      lamps: old[order]?.lamps ?? [],
    }));
    this.place();
    this.lit = this.lit && this.blocks[this.lit.order];
    this.dimTo = 0;
    this.changed = this.clock;
    this.settled = false;
    if (this.still) this.paint();
  }

  /** 点亮一栋，其余的暗下去；返回它的楼顶在哪儿：横坐标，和离首屏底边多远 */
  light(id: string | null): { x: number; up: number } | null {
    const b = this.blocks.find((b) => b.id === id && !b.hidden);
    this.dimTo = b ? 1 : 0;
    if (b) this.lit = b;
    if (this.still) this.compose();
    return b ? { x: b.x + b.w / 2, up: this.up(b) } : null;
  }

  /** 首屏里 (x, y) 这里是哪栋楼；楼缝里也算，免得横着扫过去时一闪一闪 */
  at(x: number, y: number): string | null {
    const b = this.blocks.find((b) => !b.hidden && x >= b.x - 4 && x < b.x + b.w + 4);
    return b && this.size.h - y < this.up(b) + 60 ? b.id : null;
  }

  private up(b: Block): number {
    return this.size.water + this.height(b.to);
  }

  /** 这栋楼眼下长成什么样 */
  private shape(b: Block): number[] {
    const started = this.clock - this.changed - Math.ceil(b.order / 2) * RIPPLE_MS;
    const k = this.still ? 1 : glide(started / REBUILD_MS);
    return b.to.map((p, i) => mix(b.from[i], p, k));
  }

  private height(parts: number[]): number {
    return sum(parts) * this.size.stage;
  }

  private mast(b: Block, parts: number[]): number {
    return b.look.mast * Math.min(sum(parts) / sum(b.to), 1);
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
    if (this.blocks.length) this.paint();
  }

  private tick = (now: number) => {
    this.raf = requestAnimationFrame(this.tick);
    const passed = now - this.last;
    if (this.settled && passed < FRAME_MS) return;
    this.last = now;
    this.clock += Math.min(passed, 40);
    this.paint();
  };

  private paint() {
    if (this.settled) this.flick();
    else this.build();
    this.compose();
  }

  /** 楼的外形：从上往下，一级比一级宽 */
  private body(ctx: CanvasRenderingContext2D, b: Block, parts: number[]) {
    const height = this.height(parts);
    const roof = this.size.h - this.size.water - height;
    let done = 0;
    for (const [down, inset] of [...b.look.steps, [height, 0]]) {
      const to = Math.min(down, height);
      ctx.fillRect(b.x + b.w * inset, roof + done, b.w * (1 - 2 * inset), to - done);
      done = to;
    }
  }

  /** 一栋楼上所有的窗户，从下往上 */
  private *panes(b: Block, parts: number[]): Generator<Pane> {
    const { pane, mood, steps } = b.look;
    const [w, h, stepX, stepY] = PANES[b.w < 14 ? 1 + (pane % 2) : pane];
    const cols = Math.floor((b.w - 2 + stepX - w) / stepX);
    const left = Math.round(b.x + (b.w - cols * stepX + stepX - w) / 2);
    const height = this.height(parts);
    const rows = Math.floor((height - 4) / stepY);
    const { dpr, stage } = this.size;
    const ground = this.size.h - this.size.water;
    // 对齐到屏幕像素，窗户的边才利落
    const snap = (v: number) => Math.round(v * dpr) / dpr;
    // 名次的位置跟楼高无关，换榜时才不会跳
    const scale = cols < 8 ? 1 : 2;
    const indent = Math.floor((cols - 4 * scale) / 2);
    const digitTop = Math.floor((stage - 4) / stepY) - 6;
    for (let r = 0; r < rows; r++) {
      const share = (r * stepY) / stage;
      const area = share < parts[0] ? 0 : share < parts[0] + parts[1] ? 1 : 2;
      const y = (r + 1) * stepY;
      const inset = b.w * (steps.find(([down]) => height - y < down)?.[1] ?? 0);
      const line = b.order < 3 ? DIGITS[b.order][Math.floor((digitTop - r) / scale)] : undefined;
      for (let c = 0; c < cols; c++) {
        const x = left + c * stepX;
        if (x < b.x + inset + 1 || x + w > b.x + b.w - inset - 1) continue;
        const digit = line?.[Math.floor((c - indent) / scale)] === "1";
        const key = r * 100 + c;
        const seed = b.lamps[key] ?? noise(b.order + 1, r + 1, c + 1);
        yield {
          key,
          x: snap(x),
          y: snap(ground - y),
          w: snap(w),
          h: snap(h),
          hue: digit ? WHITE : area,
          at: (r * stepY) / height,
          // 有数字的那几层，别的灯压暗，名次才看得清
          level: digit ? 3 : line ? Number(seed > 0.35) : levelOf(seed, mood),
        };
      }
    }
  }

  /** 把整座城画一遍：楼从地面长起来，灯从中间往两边、从下往上依次亮 */
  private build() {
    const ctx = this.walls.getContext("2d")!;
    const { w, h, water, dpr } = this.size;
    const power = this.still ? 1 : this.clock / POWER_ON_MS;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.fillStyle = WALL;

    // 同色同亮度的窗户攒在一起画，少换颜色
    const batches = LIGHTS.map((shades) => shades.map((): Pane[] => []));
    for (const b of this.blocks) {
      if (b.hidden) continue;
      const parts = this.shape(b);
      this.body(ctx, b, parts);
      const mast = this.mast(b, parts);
      if (mast) ctx.fillRect(Math.round(b.x + b.w / 2), h - water - this.height(parts) - mast, 1, mast);
      const reach = power * 1.9 - Math.abs((b.x + b.w / 2) / (w / 2) - 1) * 0.9;
      for (const p of this.panes(b, parts)) if (p.at <= reach) batches[p.hue][p.level].push(p);
    }
    batches.forEach((levels, hue) =>
      levels.forEach((panes, level) => {
        ctx.fillStyle = LIGHTS[hue][level];
        for (const p of panes) ctx.fillRect(p.x, p.y, p.w, p.h);
      })
    );
    // 最边上的那栋最后起步，它停了就都停了
    const last = REBUILD_MS + Math.ceil(this.blocks.length / 2) * RIPPLE_MS;
    this.settled = this.still || (power >= 1 && this.clock - this.changed >= last);
  }

  /** 总有人回家，有人下班：随手开关几盏灯 */
  private flick() {
    const ctx = this.walls.getContext("2d")!;
    const b = this.blocks[Math.floor(Math.random() * this.blocks.length)];
    if (b.hidden) return;
    for (const p of this.panes(b, b.to)) if (Math.random() < 0.02) b.lamps[p.key] = Math.random();
    for (const p of this.panes(b, b.to)) {
      ctx.fillStyle = LIGHTS[p.hue][p.level];
      ctx.fillRect(p.x, p.y, p.w, p.h);
    }
  }

  /** 合成一帧：星星、冠军背后的光、楼、水里的倒影、灯光的晕 */
  private compose() {
    const { ctx, glow, lit } = this;
    const { w, h, water } = this.size;
    const ground = h - water;
    const t = this.clock / 1000;
    ctx.clearRect(0, 0, w, h);
    this.stars(t, ground);
    this.halo(ground);
    ctx.drawImage(this.walls, 0, 0, w, h);
    this.dim = this.still ? this.dimTo : mix(this.dim, this.dimTo, 0.3);
    this.mirror(0, w, 0.9 - 0.65 * this.dim, t);
    if (lit) this.mirror(lit.x, lit.w, 0.9 * this.dim, t);

    // 灯都亮了以后，天线顶上的红灯一闪一闪
    ctx.fillStyle = "#ff5f6d";
    for (const b of this.still || this.clock > POWER_ON_MS ? this.blocks : []) {
      if (b.hidden || !b.look.mast || Math.sin(t * 2.2 + b.order) < 0) continue;
      const parts = this.shape(b);
      ctx.fillRect(Math.round(b.x + b.w / 2) - 1, ground - this.height(parts) - this.mast(b, parts) - 2, 3, 3);
    }

    if (lit) {
      ctx.fillStyle = `rgb(12 17 66 / ${0.76 * this.dim})`;
      for (const b of this.blocks) if (b !== lit && !b.hidden) this.body(ctx, b, this.shape(b));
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
  private halo(ground: number) {
    const { ctx } = this;
    const { w, front, stage } = this.size;
    const x = w / 2;
    const y = ground - stage;
    const r = front * 2.1;
    const on = this.still ? 1 : glide((this.clock - 700) / 2000);
    const light = ctx.createRadialGradient(x, y, 0, x, y, r);
    light.addColorStop(0, `rgb(178 190 255 / ${0.5 * on})`);
    light.addColorStop(0.4, `rgb(140 150 255 / ${0.22 * on})`);
    light.addColorStop(1, "rgb(120 130 255 / 0)");
    ctx.fillStyle = light;
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
  }
}
