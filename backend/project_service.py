"""Manages student CubeSat sketches, multi-language starter files, and local Web Control Panel files."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from .paths import get_curriculum_dir, get_workspace_dir


class ProjectService:
    """Creates, reads, edits, and templates CubeSat firmware/scripts + local web UI projects."""

    DEFAULT_PROJECT = "MyCubeSat"

    def __init__(self, workspace_dir: Path | None = None, templates_dir: Path | None = None) -> None:
        self.workspace_dir = workspace_dir or get_workspace_dir()
        self._custom_templates_dir = templates_dir
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.active_project = self.DEFAULT_PROJECT
        self.ensure_project(self.DEFAULT_PROJECT)

    @property
    def templates_dir(self) -> Path:
        return self._custom_templates_dir or (get_curriculum_dir() / "templates")

    def _safe_project_name(self, name: str) -> str:
        cleaned = "".join(c for c in name.strip() if c.isalnum() or c in ("-", "_"))
        if not cleaned:
            raise ValueError("Project name must contain letters or numbers.")
        return cleaned

    def get_project_dir(self, name: str | None = None) -> Path:
        proj = self._safe_project_name(name or self.active_project)
        return self.workspace_dir / proj

    def _meta_path(self, proj_dir: Path) -> Path:
        return proj_dir / ".fspa_meta.json"

    def _read_meta(self, proj_dir: Path) -> dict[str, Any]:
        mp = self._meta_path(proj_dir)
        if mp.exists():
            try:
                return json.loads(mp.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"activeTemplate": "step2_rgb_blink", "languageId": "cpp"}

    def _write_meta(self, proj_dir: Path, meta: dict[str, Any]) -> None:
        self._meta_path(proj_dir).write_text(json.dumps(meta, indent=2), encoding="utf-8")

    def ensure_project(self, name: str) -> Path:
        proj = self._safe_project_name(name)
        proj_dir = self.workspace_dir / proj
        proj_dir.mkdir(parents=True, exist_ok=True)

        ino_file = proj_dir / f"{proj}.ino"
        if not ino_file.exists():
            ino_file.write_text(
                "// FSPA CubeSat Sketch\n"
                "// Complete Lesson 1 (Board, Drivers & Port Setup) before loading Lesson 2 code.\n\n"
                "void setup() {\n"
                "  Serial.begin(115200);\n"
                "}\n\n"
                "void loop() {\n"
                "}\n",
                encoding="utf-8",
            )

        web_dir = proj_dir / "web"
        tpl_web = self.templates_dir / "web_panel"
        if not web_dir.exists() and tpl_web.exists():
            shutil.copytree(tpl_web, web_dir)

        if not self._meta_path(proj_dir).exists():
            self._write_meta(proj_dir, {"activeTemplate": None, "languageId": "cpp"})

        return proj_dir

    def list_projects(self) -> list[dict[str, Any]]:
        items: list[dict[str, Any]] = []
        for path in sorted(self.workspace_dir.iterdir()):
            if path.is_dir() and not path.name.startswith("."):
                meta = self._read_meta(path)
                items.append({
                    "name": path.name,
                    "active": path.name == self.active_project,
                    "activeTemplate": meta.get("activeTemplate"),
                    "languageId": meta.get("languageId", "cpp"),
                })
        return items

    def select_project(self, name: str) -> dict[str, Any]:
        proj = self._safe_project_name(name)
        self.ensure_project(proj)
        self.active_project = proj
        return self.get_project_tree()

    def create_project(self, name: str, template_folder: str | None = None) -> dict[str, Any]:
        proj = self._safe_project_name(name)
        self.ensure_project(proj)
        self.active_project = proj
        if template_folder:
            self.load_template(template_folder)
        return self.get_project_tree()

    def get_primary_code_file(self, language_id: str | None = None) -> str:
        proj_dir = self.get_project_dir()
        meta = self._read_meta(proj_dir)
        lang = language_id or meta.get("languageId", "cpp")
        if lang == "python":
            return "main.py"
        if (proj_dir / "main.cpp").exists() and not (proj_dir / f"{self.active_project}.ino").exists():
            return "main.cpp"
        if meta.get("runner") == "rpi_cpp":
            return "main.cpp"
        return f"{self.active_project}.ino"

    def prepare_for_path(self, path_cfg: dict[str, Any], first_template: str | None = None) -> dict[str, Any]:
        """Ensure the active project has the right starter file for the chosen board + language path."""
        proj_dir = self.get_project_dir()
        meta = self._read_meta(proj_dir)
        lang = path_cfg.get("languageId", "cpp")
        runner = path_cfg.get("runner", "arduino_cli")
        meta["languageId"] = lang
        meta["runner"] = runner
        meta["pathId"] = path_cfg.get("id")
        self._write_meta(proj_dir, meta)

        if first_template:
            return self.load_template(first_template, runner=runner)

        target_name = "main.py" if lang == "python" else ("main.cpp" if runner == "rpi_cpp" else f"{self.active_project}.ino")
        target = proj_dir / target_name
        if not target.exists():
            if lang == "python":
                target.write_text("# CubeSat Python Mission Control\nprint('System Check: Ready!')\n", encoding="utf-8")
            elif runner == "rpi_cpp":
                target.write_text("#include <iostream>\nint main() {\n  std::cout << \"System Check: Ready!\" << std::endl;\n  return 0;\n}\n", encoding="utf-8")
        return {"openedFile": target_name, "tree": self.get_project_tree()}

    def get_project_tree(self) -> dict[str, Any]:
        proj_dir = self.get_project_dir()
        meta = self._read_meta(proj_dir)
        files: list[dict[str, Any]] = []
        for path in sorted(proj_dir.rglob("*")):
            if path.is_file() and not path.name.startswith("."):
                rel = path.relative_to(proj_dir).as_posix()
                kind = "web" if rel.startswith("web/") else "firmware"
                files.append({
                    "path": rel,
                    "name": path.name,
                    "kind": kind,
                    "size": path.stat().st_size,
                })
        return {
            "projectName": self.active_project,
            "projectPath": str(proj_dir),
            "activeTemplate": meta.get("activeTemplate"),
            "languageId": meta.get("languageId", "cpp"),
            "runner": meta.get("runner", "arduino_cli"),
            "files": files,
        }

    def _resolve_file(self, rel_path: str) -> Path:
        proj_dir = self.get_project_dir().resolve()
        target = (proj_dir / rel_path).resolve()
        if target != proj_dir and proj_dir not in target.parents:
            raise ValueError("Invalid file path outside active project.")
        return target

    def read_file(self, rel_path: str) -> str:
        target = self._resolve_file(rel_path)
        if not target.is_file():
            raise FileNotFoundError(f"File not found: {rel_path}")
        return target.read_text(encoding="utf-8")

    def write_file(self, rel_path: str, content: str) -> dict[str, Any]:
        target = self._resolve_file(rel_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
        return {
            "path": rel_path,
            "isWebAsset": rel_path.startswith("web/"),
            "bytes": len(content.encode("utf-8")),
        }

    def load_template(self, template_folder: str, runner: str | None = None) -> dict[str, Any]:
        tpl_dir = (self.templates_dir / template_folder).resolve()
        if self.templates_dir.resolve() not in tpl_dir.parents or not tpl_dir.exists():
            raise FileNotFoundError(f"Template not found: {template_folder}")

        proj_dir = self.get_project_dir()
        meta = self._read_meta(proj_dir)

        if template_folder == "web_panel":
            web_dir = proj_dir / "web"
            if web_dir.exists():
                shutil.rmtree(web_dir)
            shutil.copytree(tpl_dir, web_dir)
            opened_file = "web/index.html"
        else:
            ino_sources = list(tpl_dir.glob("*.ino"))
            py_sources = list(tpl_dir.glob("*.py"))
            cpp_sources = list(tpl_dir.glob("*.cpp"))

            if ino_sources:
                dest = proj_dir / f"{self.active_project}.ino"
                dest.write_text(ino_sources[0].read_text(encoding="utf-8"), encoding="utf-8")
                meta["languageId"] = "cpp"
                meta["runner"] = runner or "arduino_cli"
                opened_file = dest.name
            elif py_sources:
                dest = proj_dir / "main.py"
                dest.write_text(py_sources[0].read_text(encoding="utf-8"), encoding="utf-8")
                meta["languageId"] = "python"
                if runner:
                    meta["runner"] = runner
                opened_file = dest.name
            elif cpp_sources:
                dest = proj_dir / "main.cpp"
                dest.write_text(cpp_sources[0].read_text(encoding="utf-8"), encoding="utf-8")
                meta["languageId"] = "cpp"
                meta["runner"] = runner or "rpi_cpp"
                opened_file = dest.name
            else:
                raise FileNotFoundError(f"No starter code file found in template: {template_folder}")

            meta["activeTemplate"] = template_folder
            self._write_meta(proj_dir, meta)

        return {
            "openedFile": opened_file,
            "tree": self.get_project_tree(),
        }

    def write_lesson_scaffold(self, lesson: dict[str, Any], runner: str) -> dict[str, Any]:
        """Replace active firmware/script with a fresh commented scaffold for the given lesson."""
        proj_dir = self.get_project_dir()
        meta = self._read_meta(proj_dir)
        explainer = lesson.get("explainer") or {}
        scaffold = explainer.get("scaffold")

        if runner in ("micropython", "rpi_python"):
            filename = "main.py"
            lang = "python"
            default_stub = f"# Lesson {lesson.get('number')}: {lesson.get('title')}\n"
        elif runner == "rpi_cpp":
            filename = "main.cpp"
            lang = "cpp"
            default_stub = f"// Lesson {lesson.get('number')}: {lesson.get('title')}\n"
        else:
            filename = f"{self.active_project}.ino"
            lang = "cpp"
            default_stub = (
                f"// Lesson {lesson.get('number')}: {lesson.get('title')}\n\n"
                "void setup() {\n  Serial.begin(115200);\n}\n\nvoid loop() {\n}\n"
            )

        dest = proj_dir / filename
        dest.write_text(scaffold if scaffold is not None else default_stub, encoding="utf-8")

        meta["languageId"] = lang
        meta["runner"] = runner
        meta["activeTemplate"] = lesson.get("templateFolder")
        meta["activeLessonId"] = lesson.get("id")
        self._write_meta(proj_dir, meta)

        return {
            "openedFile": filename,
            "tree": self.get_project_tree(),
        }

    def has_pending_step_markers(self, runner: str) -> bool:
        """Return True if the active code file still has un-inserted [STEP ...] comment markers."""
        proj_dir = self.get_project_dir()
        if runner in ("micropython", "rpi_python"):
            target = proj_dir / "main.py"
        elif runner == "rpi_cpp":
            target = proj_dir / "main.cpp"
        else:
            target = proj_dir / f"{self.active_project}.ino"
        if not target.exists():
            return False
        text = target.read_text(encoding="utf-8")
        return "[STEP " in text
