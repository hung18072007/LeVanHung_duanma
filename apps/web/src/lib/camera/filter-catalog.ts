import type { FilterCategory, FilterPreset } from "@/lib/camera/types";

export const DEFAULT_FILTER_CATALOG: FilterPreset[] = [
  // A. COLOR FILTERS
  {
    id: "original",
    name: "Gốc",
    category: "color",
    description: "Hình ảnh nguyên bản từ cảm biến camera.",
    preview: "linear-gradient(135deg, #27272a, #52525b)",
    intensity: 100,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {},
    is_enabled: true,
  },
  {
    id: "warm",
    name: "Warm",
    category: "color",
    description: "Tông nắng vàng ấm áp, nổi bật sắc da tự nhiên.",
    preview: "linear-gradient(135deg, #f59e0b, #fb7185)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { sepia: 0.2, saturate: 1.2, brightness: 1.04 },
    is_enabled: true,
  },
  {
    id: "cool",
    name: "Cool",
    category: "color",
    description: "Tông xanh lạnh hiện đại và sạch nét.",
    preview: "linear-gradient(135deg, #06b6d4, #6366f1)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      contrast: 1.08,
      saturate: 0.94,
      hueRotateDeg: -10,
      overlay: { tintColor: "#22d3ee", tintAlpha: 0.08 },
    },
    is_enabled: true,
  },
  {
    id: "vintage",
    name: "Vintage",
    category: "color",
    description: "Màu ảnh film hoài cổ dịu nhẹ.",
    preview: "linear-gradient(135deg, #a16207, #78350f)",
    intensity: 85,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      sepia: 0.36,
      contrast: 0.94,
      brightness: 1.03,
      saturate: 0.85,
      overlay: { vignette: 0.25 },
    },
    is_enabled: true,
  },
  {
    id: "cinema",
    name: "Cinema",
    category: "color",
    description: "Tương phản điện ảnh với chiều sâu tối sáng rõ rệt.",
    preview: "linear-gradient(135deg, #0f172a, #0e7490)",
    intensity: 85,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      contrast: 1.22,
      saturate: 0.9,
      brightness: 0.96,
      overlay: { vignette: 0.35, tintColor: "#0f766e", tintAlpha: 0.07 },
    },
    is_enabled: true,
  },
  {
    id: "retro",
    name: "Retro",
    category: "color",
    description: "Sắc màu thập niên 90 pha nhẹ ánh tím ấm.",
    preview: "linear-gradient(135deg, #8b5cf6, #ec4899)",
    intensity: 75,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      contrast: 1.12,
      saturate: 1.26,
      sepia: 0.14,
      hueRotateDeg: -6,
      overlay: { grain: 0.16 },
    },
    is_enabled: true,
  },
  {
    id: "soft",
    name: "Soft",
    category: "color",
    description: "Màu dịu mắt, giảm tương phản gắt.",
    preview: "linear-gradient(135deg, #cbd5e1, #f5d0fe)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { brightness: 1.06, contrast: 0.9, saturate: 0.95 },
    is_enabled: true,
  },
  {
    id: "bright",
    name: "Bright",
    category: "color",
    description: "Tăng độ sáng trong trẻo và tươi tắn.",
    preview: "linear-gradient(135deg, #fde047, #ffffff)",
    intensity: 75,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { brightness: 1.15, saturate: 1.12, contrast: 1.04 },
    is_enabled: true,
  },
  {
    id: "contrast",
    name: "Contrast",
    category: "color",
    description: "Nhấn mạnh khối hình và độ nổi bật màu sắc.",
    preview: "linear-gradient(135deg, #18181b, #8b5cf6)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { contrast: 1.28, saturate: 1.12 },
    is_enabled: true,
  },
  {
    id: "bw",
    name: "Black & White",
    category: "color",
    description: "Đơn sắc đen trắng cổ điển độ tương phản cao.",
    preview: "linear-gradient(135deg, #09090b, #e4e4e7)",
    intensity: 100,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { grayscale: 1, contrast: 1.18 },
    is_enabled: true,
  },

  // B. BEAUTY / LIGHTING FILTERS (Canvas lighting adjustments, không giả lập AI)
  {
    id: "soft_light",
    name: "Soft Light",
    category: "lighting",
    description: "Ánh sáng dịu giúp bề mặt hình mịn và cân bằng vùng tối.",
    preview: "linear-gradient(135deg, #fef3c7, #e0e7ff)",
    intensity: 75,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { brightness: 1.08, contrast: 0.93, saturate: 1.04, overlay: { glow: 0.14 } },
    is_enabled: true,
  },
  {
    id: "natural_light",
    name: "Natural Light",
    category: "lighting",
    description: "Cân sáng tự nhiên như ánh sáng ban ngày ngoài trời.",
    preview: "linear-gradient(135deg, #bae6fd, #fef08a)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { brightness: 1.07, contrast: 1.03, saturate: 1.08 },
    is_enabled: true,
  },
  {
    id: "warm_skin",
    name: "Warm Skin Tone",
    category: "lighting",
    description: "Tông ánh sáng hồng ấm tự nhiên cho khung hình chân dung.",
    preview: "linear-gradient(135deg, #fdba74, #fda4af)",
    intensity: 75,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      brightness: 1.06,
      saturate: 1.1,
      sepia: 0.1,
      overlay: { tintColor: "#fb7185", tintAlpha: 0.05 },
    },
    is_enabled: true,
  },

  // C. CREATIVE FILTERS
  {
    id: "dreamy",
    name: "Dreamy",
    category: "creative",
    description: "Ánh sáng mờ ảo nhẹ tạo không khí mơ màng.",
    preview: "linear-gradient(135deg, #c084fc, #67e8f9)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      brightness: 1.07,
      saturate: 1.1,
      overlay: { glow: 0.28, tintColor: "#a855f7", tintAlpha: 0.07 },
    },
    is_enabled: true,
  },
  {
    id: "film_grain",
    name: "Film Grain",
    category: "creative",
    description: "Thêm hạt nhiễu phim analog cổ điển.",
    preview: "linear-gradient(135deg, #44403c, #a8a29e)",
    intensity: 75,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      contrast: 1.08,
      saturate: 0.92,
      overlay: { grain: 0.34, vignette: 0.2 },
    },
    is_enabled: true,
  },
  {
    id: "glow",
    name: "Glow",
    category: "creative",
    description: "Tăng độ tỏa sáng dịu ở vùng highlight.",
    preview: "linear-gradient(135deg, #22d3ee, #f472b6)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { brightness: 1.08, contrast: 1.04, overlay: { glow: 0.35 } },
    is_enabled: true,
  },
  {
    id: "soft_blur_bg",
    name: "Blur Background",
    category: "creative",
    description: "Làm mờ nhẹ vùng viền khung hình tập trung vào chủ thể trung tâm.",
    preview: "linear-gradient(135deg, #1e1b4b, #8b5cf6)",
    intensity: 80,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      contrast: 1.04,
      overlay: { edgeBlur: 0.35, vignette: 0.18 },
    },
    is_enabled: true,
  },
  {
    id: "vignette",
    name: "Vignette",
    category: "creative",
    description: "Làm tối 4 góc tạo điểm nhấn thị giác ở trung tâm.",
    preview: "linear-gradient(135deg, #09090f, #3f3f46)",
    intensity: 85,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: { contrast: 1.06, overlay: { vignette: 0.55 } },
    is_enabled: true,
  },
  {
    id: "color_tint",
    name: "Color Tint",
    category: "creative",
    description: "Ám sắc Neon Violet & Cyan đặc trưng của VYRO.",
    preview: "linear-gradient(135deg, #8b5cf6, #22d3ee)",
    intensity: 75,
    supported_modes: ["PHOTO", "VIDEO", "QUICK"],
    configuration: {
      contrast: 1.1,
      saturate: 1.15,
      overlay: { tintColor: "#8b5cf6", tintAlpha: 0.16, vignette: 0.2 },
    },
    is_enabled: true,
  },
];

export const FILTER_CATEGORY_LABELS: Record<"all" | FilterCategory, string> = {
  all: "Tất cả",
  color: "Màu sắc",
  lighting: "Ánh sáng",
  creative: "Sáng tạo",
};

export const FilterCatalogService = {
  getAll(customPresets: FilterPreset[] = []): FilterPreset[] {
    const merged = [...DEFAULT_FILTER_CATALOG, ...customPresets];
    return merged.filter((p) => p.is_enabled);
  },

  byId(id: string, customPresets: FilterPreset[] = []): FilterPreset {
    return (
      this.getAll(customPresets).find((f) => f.id === id) ?? DEFAULT_FILTER_CATALOG[0]
    );
  },

  parseCustomPresetJson(rawJson: string): FilterPreset | null {
    try {
      const parsed = JSON.parse(rawJson) as Partial<FilterPreset>;
      if (!parsed.id || !parsed.name || !parsed.configuration) return null;
      return {
        id: String(parsed.id),
        name: String(parsed.name),
        category:
          parsed.category === "color" ||
          parsed.category === "lighting" ||
          parsed.category === "creative"
            ? parsed.category
            : "color",
        description: parsed.description ?? "Custom JSON filter preset",
        preview: parsed.preview ?? "linear-gradient(135deg, #8b5cf6, #22d3ee)",
        intensity: typeof parsed.intensity === "number" ? Math.max(0, Math.min(100, parsed.intensity)) : 80,
        supported_modes: parsed.supported_modes ?? ["PHOTO", "VIDEO", "QUICK"],
        configuration: parsed.configuration,
        is_enabled: parsed.is_enabled ?? true,
      };
    } catch {
      return null;
    }
  },
};
