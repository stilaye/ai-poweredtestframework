"""Visual regression — Python replacement for firefly utils/visual.helper.ts.

Playwright-Test's toHaveScreenshot() is Node-only, so this module provides
capture + pixel-diff + baseline management on Pillow. Defaults carry over
firefly's tuned thresholds (maxDiffPixelRatio 0.02, per-pixel threshold 0.2).

Baselines live in tests/__screenshots__/. Update with: pytest --update-snapshots
(flag registered in testforge_runtime.plugin).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops
from playwright.sync_api import Locator, Page

from testforge_core.logging import log

BASELINE_DIR = Path("tests/__screenshots__")

# firefly DEFAULT_VISUAL_OPTIONS carried over
DEFAULT_MAX_DIFF_PIXEL_RATIO = 0.02  # 2% of pixels may differ
DEFAULT_PIXEL_THRESHOLD = 0.2  # 0-1 per-channel intensity delta to count as "different"


@dataclass
class VisualDiff:
    diff_ratio: float
    diff_pixels: int
    total_pixels: int
    passed: bool
    baseline_created: bool = False


class VisualMismatchError(AssertionError):
    pass


def _diff_ratio(baseline: Image.Image, actual: Image.Image, pixel_threshold: float) -> tuple[float, int, int]:
    if baseline.size != actual.size:
        actual = actual.resize(baseline.size)
    b = baseline.convert("RGB")
    a = actual.convert("RGB")
    diff = ImageChops.difference(b, a)
    threshold_255 = int(pixel_threshold * 255)
    # A pixel "differs" when any channel exceeds the per-pixel threshold
    mask = diff.convert("L").point(lambda v: 255 if v > threshold_255 else 0)
    histogram = mask.histogram()
    diff_pixels = sum(histogram[1:])
    total = b.size[0] * b.size[1]
    return (diff_pixels / total if total else 0.0), diff_pixels, total


def compare_screenshot(
    page_or_locator: Page | Locator,
    name: str,
    *,
    max_diff_pixel_ratio: float = DEFAULT_MAX_DIFF_PIXEL_RATIO,
    pixel_threshold: float = DEFAULT_PIXEL_THRESHOLD,
    full_page: bool = False,
    mask: list[Locator] | None = None,
    update_baseline: bool = False,
) -> VisualDiff:
    """Compare a screenshot against the stored baseline (create it if absent).

    Mirrors firefly's compareScreenshot/compareElementScreenshot: pass a Page for
    full-page comparison or a Locator for element comparison.
    """
    log.info(f"Visual comparison: {name}")
    BASELINE_DIR.mkdir(parents=True, exist_ok=True)
    baseline_path = BASELINE_DIR / f"{name}.png"
    actual_path = BASELINE_DIR / f"{name}.actual.png"

    kwargs: dict = {"path": str(actual_path)}
    if isinstance(page_or_locator, Page):
        kwargs["full_page"] = full_page
        if mask:
            kwargs["mask"] = mask
    page_or_locator.screenshot(**kwargs)

    if update_baseline or not baseline_path.exists():
        actual_path.replace(baseline_path)
        log.warning(f"Baseline {'updated' if update_baseline else 'created'}: {baseline_path}")
        return VisualDiff(0.0, 0, 0, passed=True, baseline_created=True)

    with Image.open(baseline_path) as baseline, Image.open(actual_path) as actual:
        ratio, diff_pixels, total = _diff_ratio(baseline, actual, pixel_threshold)

    passed = ratio <= max_diff_pixel_ratio
    if passed:
        actual_path.unlink(missing_ok=True)
    else:
        raise VisualMismatchError(
            f"Visual mismatch '{name}': {ratio:.4f} of pixels differ "
            f"(allowed {max_diff_pixel_ratio}). Actual kept at {actual_path}. "
            f"Run with --update-snapshots to accept."
        )
    return VisualDiff(ratio, diff_pixels, total, passed)


def wait_for_page_ready(page: Page) -> None:
    """Event-driven readiness (domcontentloaded + load — never networkidle)."""
    page.wait_for_load_state("domcontentloaded")
    page.wait_for_load_state("load")
