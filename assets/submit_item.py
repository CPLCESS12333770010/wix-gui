# 把 item.xml 通过 stdin 提交给 design-cli +create（Windows 兼容写法）
import json
import subprocess
from pathlib import Path

workdir = Path(__file__).resolve().parent
workspace_id = "cws_64258837142756098"
xml_text = (workdir / "item.xml").read_text(encoding="utf-8")
payload = xml_text.encode("utf-8")

argv = ["design-cli", "design-workspace", "+create",
        "--canvas-workspace-id", workspace_id, "--input", "-"]
result = subprocess.run(argv, input=payload, shell=False, cwd=str(workdir),
                        capture_output=True, timeout=120)
(workdir / "submit.stdout.bin").write_bytes(result.stdout)
(workdir / "submit.stderr.bin").write_bytes(result.stderr)
print("exit:", result.returncode)
text = result.stdout.decode("utf-8", errors="strict")
print(text)
data = json.loads(text)
if data.get("code") == 0:
    print("XML:", data.get("xml_data"))
