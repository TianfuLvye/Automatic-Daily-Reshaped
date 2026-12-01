# 检查移动前后文件内容是否一致。清单只保存路径、文件大小和 SHA-256。
import hashlib
import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
ARCHIVE = ROOT / "archive"
MANIFEST = ARCHIVE / "manifest.json"
ITEMS = (
    ".dockerignore", ".env", ".env.example", ".python-version",
    "Dockerfile", "README.md", "collectors", "config", "console", "core",
    "data", "docker", "docker-compose.wewe-rss.yml", "docker-compose.yml",
    "enrich", "main.py", "notify", "pipeline", "pyproject.toml", "render",
    "scheduler", "tests", "tmp", "uv.lock",
)


def describe(path: Path) -> dict:
    if path.is_symlink():
        return {"kind": "symlink", "target": str(path.readlink())}
    if path.is_dir():
        return {"kind": "directory"}
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"kind": "file", "bytes": path.stat().st_size, "sha256": digest}


def collect(base: Path) -> dict:
    records = {}
    for name in ITEMS:
        item = base / name
        if not item.exists():
            raise FileNotFoundError(item)
        records[name] = describe(item)
        if item.is_dir():
            for path in sorted(item.rglob("*")):
                records[str(path.relative_to(base))] = describe(path)
    return records


def main() -> None:
    mode = sys.argv[1]
    if mode == "before":
        if MANIFEST.exists():
            raise FileExistsError(MANIFEST)
        records = collect(ROOT)
        unchanged = {
            str(path.relative_to(ROOT)): describe(path)
            for path in sorted((ROOT / "plan").rglob("*"))
        }
        unchanged[".gitignore"] = describe(ROOT / ".gitignore")
        MANIFEST.write_text(
            json.dumps({"moved": records, "unchanged": unchanged}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        print(f"已记录 {len(records)} 个文件和目录。")
        return
    if mode != "after":
        raise ValueError(f"未知操作：{mode}")
    saved = json.loads(MANIFEST.read_text(encoding="utf-8"))
    actual = collect(ARCHIVE)
    if actual != saved["moved"]:
        raise ValueError("移动后的文件与清单不一致。")
    for name, expected in saved["unchanged"].items():
        if describe(ROOT / name) != expected:
            raise ValueError(f"原处文件发生变化：{name}")
    for name in ITEMS:
        if (ROOT / name).exists():
            raise ValueError(f"原处仍存在已经归档的内容：{name}")
    files = [record for record in actual.values() if record["kind"] == "file"]
    print(f"核对通过：{len(files)} 个文件，{sum(record['bytes'] for record in files)} 字节。")
    print("plan/ 和根目录 .gitignore 保持原样。")


if __name__ == "__main__":
    main()
