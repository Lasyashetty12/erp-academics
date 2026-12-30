---
title: Manchester OMR Scanner
emoji: 📝
colorFrom: red
colorTo: yellow
sdk: gradio
sdk_version: 5.9.1
python_version: "3.11"
app_file: app.py
pinned: false
---

Reads filled OMR answer sheets for the Manchester ERP. `POST /scan` with an image and the sheet layout; needs the secret in `X-OMR-Key`.
