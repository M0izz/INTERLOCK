import { useEffect, useRef } from "react";

// Decorative, interactive 3D particle topology (Canvas 2D + perspective projection).
// It is an illustration of a dependency network, not a rendering of model data.

interface Point {
  x: number;
  y: number;
  z: number;
  hub: boolean;
  phase: number;
}

interface Packet {
  edge: number;
  t: number;
  speed: number;
}

const HUBS = 28;
const SATELLITES_PER_HUB = 16;
const LINK_DISTANCE = 110;
const CAMERA = 1150;
const FOV = 900;
const AUTO_ROTATE = 0.0018;

// Deterministic PRNG so the topology is identical on every load.
function mulberry32(seed: number) {
  return () => {
    seed |= 0;
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function buildTopology() {
  const rand = mulberry32(20260418);
  const gauss = () => (rand() + rand() + rand() - 1.5) * 1.15;
  const points: Point[] = [];
  const hubIdx: number[] = [];
  for (let h = 0; h < HUBS; h++) {
    const u = rand() * 2 - 1;
    const a = rand() * Math.PI * 2;
    const r = 300 + rand() * 170;
    const s = Math.sqrt(1 - u * u);
    const hx = Math.cos(a) * s * r;
    const hy = u * r * 0.58;
    const hz = Math.sin(a) * s * r;
    hubIdx.push(points.length);
    points.push({ x: hx, y: hy, z: hz, hub: true, phase: rand() * 6.28 });
    for (let i = 0; i < SATELLITES_PER_HUB; i++) {
      points.push({ x: hx + gauss() * 70, y: hy + gauss() * 52, z: hz + gauss() * 70, hub: false, phase: rand() * 6.28 });
    }
  }
  const edges: [number, number][] = [];
  const degree = new Array(points.length).fill(0);
  for (let i = 0; i < points.length; i++) {
    for (let j = i + 1; j < points.length; j++) {
      if (degree[i] > 3 || degree[j] > 3) continue;
      const dx = points[i].x - points[j].x;
      const dy = points[i].y - points[j].y;
      const dz = points[i].z - points[j].z;
      if (dx * dx + dy * dy + dz * dz < LINK_DISTANCE * LINK_DISTANCE) {
        edges.push([i, j]);
        degree[i]++;
        degree[j]++;
      }
    }
  }
  // Long-range "transmission" links: each hub to its two nearest hubs.
  const trunk: number[] = [];
  hubIdx.forEach((a) => {
    const near = hubIdx
      .filter((b) => b !== a)
      .map((b) => ({ b, d: (points[a].x - points[b].x) ** 2 + (points[a].y - points[b].y) ** 2 + (points[a].z - points[b].z) ** 2 }))
      .sort((p, q) => p.d - q.d)
      .slice(0, 2);
    near.forEach(({ b }) => {
      if (!edges.some(([p, q]) => (p === a && q === b) || (p === b && q === a))) {
        trunk.push(edges.length);
        edges.push([a, b]);
      }
    });
  });
  const packets: Packet[] = Array.from({ length: 34 }, () => ({
    edge: trunk[Math.floor(rand() * trunk.length)],
    t: rand(),
    speed: 0.0025 + rand() * 0.004,
  }));
  return { points, edges, trunk: new Set(trunk), packets, trunkList: trunk, rand };
}

function makeSprite(color: string, size: number): HTMLCanvasElement {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  const g = c.getContext("2d")!;
  const grad = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2);
  grad.addColorStop(0, color);
  grad.addColorStop(0.25, color.replace(/[\d.]+\)$/, "0.35)"));
  grad.addColorStop(1, "rgba(0,0,0,0)");
  g.fillStyle = grad;
  g.fillRect(0, 0, size, size);
  return c;
}

export function TopologyCanvas() {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const { points, edges, trunk, packets, trunkList, rand } = buildTopology();
    const blue = makeSprite("rgba(52,76,255,0.9)", 64);
    const ice = makeSprite("rgba(184,203,255,0.95)", 64);
    const proj = new Float32Array(points.length * 3);

    let width = 0;
    let height = 0;
    let yaw = 0.6;
    let pitch = -0.22;
    let velocity = AUTO_ROTATE;
    let dragging = false;
    let lastX = 0;
    let lastY = 0;
    let pointerX = -9999;
    let pointerY = -9999;
    let frame = 0;
    let visible = true;
    let time = 0;

    const resize = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      width = canvas.clientWidth;
      height = canvas.clientHeight;
      canvas.width = Math.round(width * dpr);
      canvas.height = Math.round(height * dpr);
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      if (reduced) draw();
    };

    const draw = () => {
      const wide = width > 900;
      const scaleBase = (wide ? Math.min(width * 0.62, height * 1.25) : Math.max(width, height * 0.62)) / 760;
      const cx = wide ? width * 0.64 : width * 0.5;
      const cy = height * 0.52;
      const cosY = Math.cos(yaw);
      const sinY = Math.sin(yaw);
      const cosX = Math.cos(pitch);
      const sinX = Math.sin(pitch);

      for (let i = 0; i < points.length; i++) {
        const p = points[i];
        const breathe = reduced ? 0 : Math.sin(time * 0.8 + p.phase) * 4;
        const x1 = p.x * cosY - p.z * sinY;
        const z1 = p.x * sinY + p.z * cosY;
        const y1 = (p.y + breathe) * cosX - z1 * sinX;
        const z2 = (p.y + breathe) * sinX + z1 * cosX;
        const s = (FOV / (CAMERA + z2)) * scaleBase;
        proj[i * 3] = cx + x1 * s;
        proj[i * 3 + 1] = cy + y1 * s;
        proj[i * 3 + 2] = z2;
      }

      ctx.clearRect(0, 0, width, height);
      ctx.globalCompositeOperation = "lighter";

      // Edges, batched into depth buckets to keep stroke calls low.
      const buckets: Path2D[] = [new Path2D(), new Path2D(), new Path2D()];
      const trunkPath = new Path2D();
      edges.forEach(([a, b], idx) => {
        const z = (proj[a * 3 + 2] + proj[b * 3 + 2]) / 2;
        const path = trunk.has(idx) ? trunkPath : buckets[z < -150 ? 2 : z < 200 ? 1 : 0];
        path.moveTo(proj[a * 3], proj[a * 3 + 1]);
        path.lineTo(proj[b * 3], proj[b * 3 + 1]);
      });
      ctx.lineWidth = 0.6;
      ["rgba(52,76,255,0.16)", "rgba(70,96,255,0.32)", "rgba(120,150,255,0.5)"].forEach((c, i) => {
        ctx.strokeStyle = c;
        ctx.stroke(buckets[i]);
      });
      ctx.lineWidth = 0.9;
      ctx.strokeStyle = "rgba(133,164,255,0.34)";
      ctx.stroke(trunkPath);

      // Nodes.
      for (let i = 0; i < points.length; i++) {
        const x = proj[i * 3];
        const y = proj[i * 3 + 1];
        const z = proj[i * 3 + 2];
        const depth = Math.max(0.15, Math.min(1, (650 - z) / 1100));
        const dx = x - pointerX;
        const dy = y - pointerY;
        const near = dx * dx + dy * dy < 140 * 140;
        const size = (points[i].hub ? 34 : 12) * depth * (near ? 1.7 : 1);
        ctx.globalAlpha = depth * (near ? 1 : 0.85);
        ctx.drawImage(near || points[i].hub ? ice : blue, x - size / 2, y - size / 2, size, size);
      }

      // Packets flowing along trunk links.
      ctx.globalAlpha = 1;
      packets.forEach((pk) => {
        const [a, b] = edges[pk.edge];
        const x = proj[a * 3] + (proj[b * 3] - proj[a * 3]) * pk.t;
        const y = proj[a * 3 + 1] + (proj[b * 3 + 1] - proj[a * 3 + 1]) * pk.t;
        ctx.drawImage(ice, x - 7, y - 7, 14, 14);
      });
      ctx.globalCompositeOperation = "source-over";
      ctx.globalAlpha = 1;
    };

    const tick = () => {
      frame = requestAnimationFrame(tick);
      if (!visible) return;
      time += 0.016;
      if (!dragging) {
        yaw += velocity;
        velocity += (AUTO_ROTATE - velocity) * 0.02;
      }
      packets.forEach((pk) => {
        pk.t += pk.speed;
        if (pk.t > 1) {
          pk.t = 0;
          pk.edge = trunkList[Math.floor(rand() * trunkList.length)];
        }
      });
      draw();
    };

    const onDown = (e: PointerEvent) => {
      dragging = true;
      lastX = e.clientX;
      lastY = e.clientY;
      canvas.setPointerCapture(e.pointerId);
      canvas.dataset.dragging = "true";
    };
    const onMove = (e: PointerEvent) => {
      const rect = canvas.getBoundingClientRect();
      pointerX = e.clientX - rect.left;
      pointerY = e.clientY - rect.top;
      if (dragging) {
        const dx = e.clientX - lastX;
        const dy = e.clientY - lastY;
        lastX = e.clientX;
        lastY = e.clientY;
        yaw += dx * 0.005;
        velocity = dx * 0.0008;
        pitch = Math.max(-0.9, Math.min(0.9, pitch + dy * 0.004));
      }
      if (reduced) draw();
    };
    const onUp = (e: PointerEvent) => {
      dragging = false;
      delete canvas.dataset.dragging;
      if (canvas.hasPointerCapture(e.pointerId)) canvas.releasePointerCapture(e.pointerId);
    };
    const onLeave = () => {
      pointerX = pointerY = -9999;
      if (reduced) draw();
    };

    const ro = new ResizeObserver(resize);
    ro.observe(canvas);
    const io = new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting && !document.hidden;
    });
    io.observe(canvas);
    const onVisibility = () => {
      visible = !document.hidden;
    };
    document.addEventListener("visibilitychange", onVisibility);
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", onUp);
    canvas.addEventListener("pointerleave", onLeave);

    resize();
    if (!reduced) frame = requestAnimationFrame(tick);

    return () => {
      cancelAnimationFrame(frame);
      ro.disconnect();
      io.disconnect();
      document.removeEventListener("visibilitychange", onVisibility);
      canvas.removeEventListener("pointerdown", onDown);
      canvas.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerup", onUp);
      canvas.removeEventListener("pointercancel", onUp);
      canvas.removeEventListener("pointerleave", onLeave);
    };
  }, []);

  return <canvas ref={canvasRef} className="topology-canvas" aria-hidden="true" data-testid="landing-topology-canvas" />;
}
