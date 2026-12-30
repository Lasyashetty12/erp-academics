"""OMR scanner service (a Gradio app, which is what Hugging Face Spaces runs).

The ERP calls it through Gradio's API: it posts the sheet photo (base64 text), the sheet layout and the shared secret to
the "scan" endpoint and gets back the same JSON that omr_engine/scan_cli.py prints.
"""
import base64
import hmac
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import gradio as gr

# ZeroGPU hardware refuses to run an app with no GPU function. The scanner is CPU-only, so this empty function only
# exists to satisfy that check; on any other hardware the import fails and it is skipped.
try:
    import spaces

    @spaces.GPU
    def gpu_placeholder():
        return "ok"
except Exception:
    def gpu_placeholder():
        return "ok"

ENGINE = Path(__file__).parent / "omr_engine" / "scan_cli.py"
KEY = os.environ.get("OMR_KEY", "")


def scan(image_b64: str, exam: str, key: str):
    if not KEY or not hmac.compare_digest(str(key or ""), KEY):
        return {"success": False, "error": "Not allowed."}
    exam = exam if exam in ("neet", "kcet", "jee") else "neet"
    try:
        data = base64.b64decode(image_b64 or "", validate=False)
    except Exception:
        return {"success": False, "error": "The picture could not be decoded."}
    if not data or len(data) > 25 * 1024 * 1024:
        return {"success": False, "error": "The picture is empty or too large."}
    with tempfile.TemporaryDirectory(prefix="omr_") as tmp:
        img = Path(tmp) / "sheet.jpg"
        img.write_bytes(data)
        try:
            proc = subprocess.run([sys.executable, str(ENGINE), "--image", str(img), "--exam", exam], cwd=tmp, capture_output=True, text=True, timeout=420)
        except subprocess.TimeoutExpired:
            return {"success": False, "error": "Reading the sheet took too long."}
    for line in reversed((proc.stdout or "").strip().splitlines()):
        if line.strip().startswith("{"):
            try:
                return json.loads(line)
            except ValueError:
                break
    return {"success": False, "error": (proc.stderr or "The sheet could not be read.")[-300:]}


with gr.Blocks(title="Manchester OMR Scanner") as demo:
    gr.Markdown("### Manchester OMR Scanner\nThis service reads OMR answer sheets for the Manchester ERP. It has no page of its own; the ERP calls its `scan` API.")
    b64 = gr.Textbox(label="Sheet picture (base64)", visible=False)
    exam = gr.Textbox(label="Layout", visible=False)
    key = gr.Textbox(label="Key", visible=False)
    result = gr.JSON(label="Result", visible=False)
    go = gr.Button("scan", visible=False)
    go.click(scan, [b64, exam, key], result, api_name="scan")
    ping = gr.Button("ping", visible=False)
    ping.click(gpu_placeholder, None, gr.Textbox(visible=False), api_name="ping")

if __name__ == "__main__":
    demo.queue(default_concurrency_limit=2).launch(server_name="0.0.0.0", server_port=int(os.environ.get("PORT", "7860")))
