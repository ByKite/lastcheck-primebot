export const benchmarkMetrics = {
  samples: 20,
  resolution: '1920 × 1080',
  metrics: [
    ['三态判定正确率', '20 / 20（合成样本）'],
    ['疑似异常召回 / 误判安全', '8 / 8 · 0 / 8 误判安全'],
    ['转人工复核召回', '6 / 6'],
    ['CPU 均值 / 中位耗时', '33.77 ms / 36.86 ms'],
    ['平均 1080p JPEG 体积', '381.9 KB'],
  ],
  caseHighlights: [
    {
      title: 'Case #07 · T1 Pro 厨房灶台（旋钮 +35°）',
      detail: 'ANOMALY_FLAGGED · 配准内点 727 · 差分 0.0207 · 红框 [949, 431, 79, 113] · 34.4 ms',
    },
    {
      title: 'Case #19 · Q1 探索版 58 cm 桌底',
      detail: 'NEEDS_HUMAN_CHECK · capture_requested = false · UNREACHABLE_LOW_CLEARANCE',
    },
  ],
  command: 'cd ros2_mcp && uv run python scripts/verify_e2e_baseline_diff.py',
}
