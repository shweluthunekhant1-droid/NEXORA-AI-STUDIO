#!/usr/bin/env python3
"""Static and JavaScript syntax checks for the phone-first NEXORA Studio UI."""
from html.parser import HTMLParser
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "app" / "static" / "index.html"


class InlineScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.in_script = False
        self.current = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag.lower() == "script":
            attrs = dict(attrs)
            self.in_script = not bool(attrs.get("src"))
            self.current = []

    def handle_data(self, data):
        if self.in_script:
            self.current.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self.in_script:
            self.scripts.append("".join(self.current))
            self.current = []
            self.in_script = False


def main():
    source = HTML.read_text(encoding="utf-8")
    required_ids = (
        "dashboardOverview", "metricProjects", "metricScenes", "metricStorage",
        "metricProviders", "projectSearch", "createProjectPanel", "projectsPanel",
        "backupPanel", "backupPassphrase", "createBackupButton", "restoreBackupButton", "restoreBackupFile", "backupMessage",
        "details", "scenes", "renderMessage", "separateExports",
        "generationStatus", "generationCapability", "generationScene", "generationPaidConfirm",
        "generationPollButton", "generatedMedia", "providerStatusPanel", "cloudSmokeButton", "cloudSmokeMessage",\n        "openSourceActions", "openSourceActionStatus", "openSourceActionMedia", "wanPollButton", "acePollButton",
    )
    missing = [item for item in required_ids if f'id="{item}"' not in source]
    if missing:
        raise SystemExit("FAIL: missing Studio UI elements: " + ", ".join(missing))

    required_routes = (
        "/health", "/providers", "/projects", "/scenes/",
        "/image", "/video", "/audio/", "/render", "/admin/storage-smoke",
        "/admin/cloud-backup", "/admin/cloud-restore", "/generation-jobs",\n        "/ai/video-worker/readiness", "/ai/video", "/ai/voice", "/ai/music",
    )
    missing_routes = [route for route in required_routes if route not in source]
    if missing_routes:
        raise SystemExit("FAIL: missing UI/API route wiring: " + ", ".join(missing_routes))

    required_generation_wiring = (
        "async function loadProviderJobs()",
        "await loadProviderJobs();",
        "sceneSelect.appendChild(option)",
        "async function checkProviderGeneration()",
    )
    missing_generation = [marker for marker in required_generation_wiring if marker not in source]
    if missing_generation:
        raise SystemExit("FAIL: provider generation recovery UI is incomplete: " +
                         ", ".join(missing_generation))

    required_navigation = ("setupStudioWorkspaceViews", "showStudioView", "aria-current", "studioAiNotice",
                           "studioViewOverview", "studioViewNewProject", "studioViewMyProjects",
                           "studioViewSceneEditor", "studioViewAiStatus")
    missing_navigation = [marker for marker in required_navigation if marker not in source]
    if missing_navigation:
        raise SystemExit("FAIL: section-based Studio navigation is incomplete: " + ", ".join(missing_navigation))

    required_generation_ux = (
        "generation-flow", "generation-step", "generationPromptPreset",
        "applyNexoraPromptPreset", "generationPromptCount",
        "Provider check required", "Review",\n        "checkWanWorkerReadiness", "startWanVideo", "pollWanVideo",\n        "generateKokoroVoice", "startAceMusic", "pollAceMusic",
    )
    missing_generation_ux = [marker for marker in required_generation_ux if marker not in source]
    if missing_generation_ux:
        raise SystemExit("FAIL: guided AI generation workspace is incomplete: " +
                         ", ".join(missing_generation_ux))

    if "Live စမ်းသပ်ပြီး အောင်မြင်ထားသည်" in source:
        raise SystemExit("FAIL: UI still overstates storage health as a completed round-trip test.")

    parser = InlineScripts()
    parser.feed(source)
    if not parser.scripts:
        raise SystemExit("FAIL: no inline Studio JavaScript was found.")

    node = shutil.which("node")
    if not node:
        print("SKIP: Node.js is unavailable; HTML contract checks passed.")
        return 0

    with tempfile.TemporaryDirectory(prefix="nexora-ui-check-") as temp:
        for index, code in enumerate(parser.scripts, start=1):
            path = Path(temp) / f"inline-{index}.js"
            path.write_text(code, encoding="utf-8")
            result = subprocess.run(
                [node, "--check", str(path)],
                text=True,
                capture_output=True,
                check=False,
            )
            if result.returncode:
                print(result.stdout, end="")
                print(result.stderr, end="", file=sys.stderr)
                raise SystemExit(f"FAIL: inline JavaScript block {index} has a syntax error.")

    print(f"PASS: {len(required_ids)} UI elements, {len(required_routes)} API route markers, "
          f"and {len(parser.scripts)} inline JavaScript blocks checked.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
