import type {
  FilterEffectOverlay,
  FilterPreset,
  LightingAdjustments,
} from "@/lib/camera/types";

export const DEFAULT_LIGHTING: LightingAdjustments = {
  brightness: 0,
  contrast: 0,
  saturation: 0,
};

function lerp(neutral: number, target: number | undefined, ratio: number): number {
  if (typeof target !== "number") return neutral;
  return neutral + (target - neutral) * ratio;
}

export function clampIntensity(value: number): number {
  if (!Number.isFinite(value)) return 0;
  return Math.max(0, Math.min(100, Math.round(value)));
}

export const CameraFilterService = {
  buildCssFilter(
    preset: FilterPreset,
    intensityPct: number,
    lighting: LightingAdjustments = DEFAULT_LIGHTING
  ): string {
    const ratio = clampIntensity(intensityPct) / 100;
    const cfg = preset.configuration;

    const brightness =
      lerp(1, cfg.brightness, ratio) + lighting.brightness / 100;
    const contrast = lerp(1, cfg.contrast, ratio) + lighting.contrast / 100;
    const saturate = lerp(1, cfg.saturate, ratio) + lighting.saturation / 100;
    const sepia = lerp(0, cfg.sepia, ratio);
    const grayscale = lerp(0, cfg.grayscale, ratio);
    const hueDeg = lerp(0, cfg.hueRotateDeg, ratio);
    const blurPx = lerp(0, cfg.blurPx, ratio);

    const parts: string[] = [];
    if (Math.abs(brightness - 1) > 0.005) parts.push(`brightness(${brightness.toFixed(3)})`);
    if (Math.abs(contrast - 1) > 0.005) parts.push(`contrast(${contrast.toFixed(3)})`);
    if (Math.abs(saturate - 1) > 0.005) parts.push(`saturate(${saturate.toFixed(3)})`);
    if (sepia > 0.005) parts.push(`sepia(${sepia.toFixed(3)})`);
    if (grayscale > 0.005) parts.push(`grayscale(${grayscale.toFixed(3)})`);
    if (Math.abs(hueDeg) > 0.2) parts.push(`hue-rotate(${hueDeg.toFixed(1)}deg)`);
    if (blurPx > 0.05) parts.push(`blur(${blurPx.toFixed(2)}px)`);

    return parts.length > 0 ? parts.join(" ") : "none";
  },

  resolveOverlay(preset: FilterPreset, intensityPct: number): FilterEffectOverlay {
    const ratio = clampIntensity(intensityPct) / 100;
    const o = preset.configuration.overlay;
    if (!o || ratio <= 0) return {};
    return {
      grain: o.grain ? o.grain * ratio : 0,
      glow: o.glow ? o.glow * ratio : 0,
      vignette: o.vignette ? o.vignette * ratio : 0,
      tintColor: o.tintColor,
      tintAlpha: o.tintAlpha ? o.tintAlpha * ratio : 0,
      edgeBlur: o.edgeBlur ? o.edgeBlur * ratio : 0,
    };
  },
};

export const CameraEffectService = {
  /**
   * Vẽ các hiệu ứng creative (vignette, color tint, glow, grain, soft edge blur) trực tiếp lên Canvas 2D
   * để ảnh chụp & video quay phản ánh đồng nhất hiệu ứng đang xem trước.
   */
  applyCanvasOverlays(
    ctx: CanvasRenderingContext2D,
    width: number,
    height: number,
    overlay: FilterEffectOverlay,
    sourceForEdgeBlur?: HTMLVideoElement | null
  ): void {
    if (overlay.edgeBlur && overlay.edgeBlur > 0.02 && sourceForEdgeBlur) {
      // Soft background/edge focus fallback bằng Canvas 2D radial mask đơn giản
      ctx.save();
      const borderGrad = ctx.createRadialGradient(
        width / 2,
        height / 2,
        Math.min(width, height) * 0.24,
        width / 2,
        height / 2,
        Math.max(width, height) * 0.72
      );
      borderGrad.addColorStop(0, "rgba(9, 9, 15, 0)");
      borderGrad.addColorStop(1, `rgba(9, 9, 15, ${(overlay.edgeBlur * 0.65).toFixed(3)})`);
      ctx.fillStyle = borderGrad;
      ctx.fillRect(0, 0, width, height);
      ctx.restore();
    }

    if (overlay.tintColor && overlay.tintAlpha && overlay.tintAlpha > 0.01) {
      ctx.save();
      ctx.globalAlpha = overlay.tintAlpha;
      ctx.fillStyle = overlay.tintColor;
      ctx.fillRect(0, 0, width, height);
      ctx.restore();
    }

    if (overlay.glow && overlay.glow > 0.01) {
      ctx.save();
      const glowGrad = ctx.createRadialGradient(
        width * 0.5,
        height * 0.35,
        10,
        width * 0.5,
        height * 0.5,
        Math.max(width, height) * 0.65
      );
      glowGrad.addColorStop(0, `rgba(255, 255, 255, ${(overlay.glow * 0.32).toFixed(3)})`);
      glowGrad.addColorStop(1, "rgba(255, 255, 255, 0)");
      ctx.globalCompositeOperation = "screen";
      ctx.fillStyle = glowGrad;
      ctx.fillRect(0, 0, width, height);
      ctx.restore();
    }

    if (overlay.vignette && overlay.vignette > 0.01) {
      ctx.save();
      const rOuter = Math.hypot(width, height) * 0.58;
      const rInner = Math.min(width, height) * 0.28;
      const grad = ctx.createRadialGradient(width / 2, height / 2, rInner, width / 2, height / 2, rOuter);
      grad.addColorStop(0, "rgba(0, 0, 0, 0)");
      grad.addColorStop(1, `rgba(0, 0, 0, ${Math.min(0.85, overlay.vignette).toFixed(3)})`);
      ctx.fillStyle = grad;
      ctx.fillRect(0, 0, width, height);
      ctx.restore();
    }

    if (overlay.grain && overlay.grain > 0.02) {
      ctx.save();
      ctx.fillStyle = `rgba(255, 255, 255, ${(overlay.grain * 0.18).toFixed(3)})`;
      const speckCount = Math.min(180, Math.round(overlay.grain * 320));
      // Pseudo-deterministic hạt nhiễu nhẹ để tránh giật FPS
      const seed = (Date.now() % 97) + 1;
      for (let i = 0; i < speckCount; i++) {
        const px = ((i * 73 * seed) % width);
        const py = ((i * 139 * seed) % height);
        ctx.fillRect(px, py, 2, 2);
      }
      ctx.restore();
    }
  },
};
