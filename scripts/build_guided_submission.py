"""Build the evaluator ZIP from committed source. Run on the preparation machine."""

import argparse
import hashlib
import io
import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
BASELINE = "3cf7fc224342b79261379237ae56437cdff7a614"
PDF_SHA = "c34f1bec5c9416265670b7fcb24556bb8616ba95e8de2f2890460b6bbca1a472"
PACKAGE = "NutriAgent_Submission"
ROOT_FILES = {
    ".python-version", ".streamlit/config.toml", "README.md", "requirements.txt",
    "agent.py", "app.py", "demo_prompts.py", "guided_demo.py", "nutrition.py",
    "nutrigap.py", "kfind_catalog.py", "ui.py", "data/foods.json", "data/foods_kfind_v1.json",
}
SOURCE_DIRS = ("assets/", "docs/", "evaluation/", "tests/")
RUNTIME_SCRIPTS = {
    "scripts/evaluate_tool_architecture.ps1", "scripts/validate_nutrigap.ps1",
    "scripts/verify_kfind_source.py", "scripts/inspect_kfind.py",
}


def build(output, pdf=None, workbook=None, spec_pdf=None, spec_docx=None, evidence=None):
    if pdf and hashlib.sha256(pdf.read_bytes()).hexdigest() != PDF_SHA:
        raise ValueError("Unverified reference PDF")
    if workbook:
        subprocess.run([sys.executable, str(ROOT / "scripts/verify_kfind_source.py"), str(workbook)],
                       cwd=ROOT, check=True)
    if evidence:
        with ZipFile(evidence) as archive:
            metadata = json.loads(archive.read("metadata.json"))
            assessed = [json.loads(line) for line in archive.read("results.jsonl").splitlines()]
        if (metadata.get("git_sha") != BASELINE or metadata.get("source") != "ollama"
                or metadata.get("status") != "complete" or len(assessed) != 396
                or any(row.get("status") != "evaluated" for row in assessed)):
            raise ValueError("Evidence must contain the 396 real, evaluated trials of the baseline commit")
    supplemental = {
        "source/data/reference.pdf": pdf, "source/data/raw/음식 DB.xlsx": workbook,
        "NutriAgent_Specification.pdf": spec_pdf, "NutriAgent_Specification.docx": spec_docx,
        "evidence/rtx-v1.4.2.zip": evidence,
    }
    for file in supplemental.values():
        if file is not None and not file.is_file():
            raise FileNotFoundError(file)
    snapshot = subprocess.check_output(["git", "archive", "--format=zip", "HEAD"], cwd=ROOT)
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(io.BytesIO(snapshot)) as source, ZipFile(output, "x", ZIP_DEFLATED) as package:
        for name in sorted(source.namelist()):
            if name.endswith("/"):
                continue
            if name in ROOT_FILES or name in RUNTIME_SCRIPTS or name.startswith(SOURCE_DIRS):
                package.writestr(f"{PACKAGE}/source/{name}", source.read(name))
            elif name.startswith("submission/"):
                payload = source.read(name)
                if name.endswith(".cmd"):
                    payload = payload.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
                if name.endswith(".txt"):
                    payload = payload.decode("utf-8").encode("utf-8-sig")
                package.writestr(f"{PACKAGE}/{Path(name).name}", payload)
        for name, file in supplemental.items():
            if file is not None:
                package.write(file, f"{PACKAGE}/{name}")
        missing = [name for name, file in supplemental.items() if file is None]
        if missing:
            note = "준비되지 않아 이 ZIP에서 생략한 파일\r\n\r\n" + "\r\n".join(missing) + "\r\n"
            package.writestr(f"{PACKAGE}/02_선택파일안내.txt", note.encode("utf-8-sig"))
    print(output.resolve())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "pdf", "workbook", "spec-pdf", "spec-docx", "evidence"):
        parser.add_argument(f"--{name}", type=Path, required=name == "output")
    build(**vars(parser.parse_args()))
