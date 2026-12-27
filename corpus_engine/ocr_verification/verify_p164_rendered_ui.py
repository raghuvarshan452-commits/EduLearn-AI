"""
Verify the actual rendered frontend of Page 164 (doc=5093 p=164) in real headless Chrome:
  1. Dumps live DOM from http://127.0.0.1:8000/api/v1/ocr-review/ui
  2. Captures full-page screenshot of all 8 rendered question cards
  3. Verifies all 8 cards (Q1..Q8), 40 KaTeX spans, 0 KaTeX errors, and no old full-page editor
"""
import re
import subprocess
import tempfile
from pathlib import Path

CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
OUT_DIR = Path(__file__).resolve().parents[1] / "data" / "phase5" / "tamil_pilot_30" / "recovery_5093_p164"
URL = "http://127.0.0.1:8000/api/v1/ocr-review/ui"


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    shot_path = OUT_DIR / "ui_verification_screenshot.png"
    dom_path = OUT_DIR / "rendered_dom.html"

    with tempfile.TemporaryDirectory() as profile_dir:
        # 1. Capture live rendered DOM
        dom_proc = subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                f"--user-data-dir={profile_dir}",
                "--virtual-time-budget=6000",
                "--dump-dom",
                URL,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        html = dom_proc.stdout
        dom_path.write_text(html, encoding="utf-8")

        # 2. Capture screenshot of rendered Page 164 UI
        subprocess.run(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--no-sandbox",
                f"--user-data-dir={profile_dir}",
                "--window-size=1440,3600",
                "--virtual-time-budget=6000",
                f"--screenshot={shot_path}",
                URL,
            ],
            capture_output=True,
            check=False,
        )

    # Inspect ONLY rendered <main id="detail-panel">...</main> (exclude <script> template strings)
    m_main = re.search(r'<main[^>]*id="detail-panel"[^>]*>(.*?)</main>', html, re.DOTALL)
    assert m_main, "Could not locate rendered <main id='detail-panel'>"
    main_html = m_main.group(1)

    q_cards = re.findall(r'data-question-card="(Q\d+)"', main_html)
    katex_spans = main_html.count('class="katex"')
    katex_errors = main_html.count("katex-error") + main_html.count("katex-err-badge")
    old_editor_shown = 'id="pilot-text-editor"' in main_html
    legacy_collapsed = '<details class="legacy-archive">' in main_html
    rejected_preserved = "Original Page Status Preserved: REJECTED" in main_html

    print("Q_CARDS:", q_cards)
    print("KATEX_SPANS:", katex_spans)
    print("KATEX_ERRORS:", katex_errors)
    print("OLD_FULL_EDITOR_SHOWN:", old_editor_shown)
    print("LEGACY_ARCHIVE_COLLAPSED:", legacy_collapsed)
    print("REJECTED_PRESERVED:", rejected_preserved)
    print("SCREENSHOT_EXISTS:", shot_path.exists(), shot_path.stat().st_size if shot_path.exists() else 0)

    assert q_cards == [f"Q{i}" for i in range(1, 9)], f"Expected Q1..Q8, got {q_cards}"
    assert katex_spans == 40, f"Expected 40 KaTeX spans, got {katex_spans}"
    assert katex_errors == 0, f"Expected 0 KaTeX errors, got {katex_errors}"
    assert not old_editor_shown, "Old full-page editor must not be displayed on Page 164!"
    assert legacy_collapsed, "Legacy rejected full-page archive must be collapsed"
    assert rejected_preserved, "Original REJECTED page status must be preserved"
    print("ALL LIVE RENDERED DOM CHECKS PASSED!")


if __name__ == "__main__":
    main()
