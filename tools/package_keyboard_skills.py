"""Build standalone keyboard skill archives, dereferencing shared scripts and docs."""
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

SKILLS = Path(__file__).resolve().parents[1] / "skills"
PACKAGES = SKILLS / "packages"


def package(folder):
    required = ["SKILL.md", "agents/openai.yaml", "references/local-animation.md",
                "references/skeletal-motion.md", "scripts/skeleton.py",
                "scripts/motion_example.py", "scripts/render_motion.py",
                "scripts/render_idle.mjs", "scripts/encode_loop.py",
                f"scripts/verify_{folder.name.split('-')[1]}_gif.py"]
    for item in required:
        if not (folder / item).is_file():
            raise FileNotFoundError(folder / item)
    files = []
    for p in sorted(folder.rglob("*")):
        relative = p.relative_to(folder)
        if any(part.startswith(".") or part == "__pycache__" for part in relative.parts):
            continue
        if p.is_dir() or p.suffix == ".pyc":
            continue
        if not p.is_file() or not p.resolve().is_relative_to(SKILLS):
            raise ValueError(f"Unexpected file or broken link: {p}")
        files.append(p)
    with TemporaryDirectory(dir=PACKAGES) as temp:
        archive = Path(temp) / f"{folder.name}.zip"
        with ZipFile(archive, "w", compression=ZIP_DEFLATED) as z:
            for p in files:
                z.write(p, p.relative_to(SKILLS))
        with ZipFile(archive) as z:
            if z.testzip() is not None:
                raise ValueError(f"Invalid archive: {archive}")
        archive.replace(PACKAGES / archive.name)
    print(folder.name, len(files), "files")


if __name__ == "__main__":
    PACKAGES.mkdir(exist_ok=True)
    for model in ("qk65", "qk100", "rt85", "rt100pro"):
        package(SKILLS / f"generating-{model}-gifs")
