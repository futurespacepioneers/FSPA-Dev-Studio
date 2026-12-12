"""Student tutorial curriculum and per-learning-path local progress persistence."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .paths import get_curriculum_dir, get_user_data_dir


DEFAULT_PATH_ID = "nulllab_maker_esp32__cpp"


class ProgressService:
    """Tracks student onboarding state, active learning path, per-path lessons, and exports."""

    def __init__(self, lessons_path: Path | None = None, state_path: Path | None = None) -> None:
        self._custom_lessons_path = lessons_path
        self.state_path = state_path or (get_user_data_dir() / "progress.json")
        self._lessons_cache: dict[str, dict[str, Any]] = {}
        self.state = self._load_state()

    @property
    def default_lessons_path(self) -> Path:
        return self._custom_lessons_path or (get_curriculum_dir() / "lessons.json")

    def clear_curriculum_cache(self) -> None:
        self._lessons_cache.clear()

    def _default_path_bucket(self) -> dict[str, Any]:
        return {
            "activeLessonId": "step1",
            "completedTasks": {},
            "initializedLessons": [],
            "completedSections": {},
            "events": {
                "compiledTemplates": [],
                "uploadedTemplates": [],
                "matchedSerialPatterns": [],
                "panelConnected": False,
                "portSelected": False,
            },
        }

    def _default_state(self) -> dict[str, Any]:
        return {
            "studentName": "Space Pioneer",
            "activePathId": None,  # None => show Welcome / Onboarding screen on startup
            "paths": {},
            "updatedAt": datetime.now(timezone.utc).isoformat(),
        }

    def _load_state(self) -> dict[str, Any]:
        if self.state_path.exists():
            try:
                data = json.loads(self.state_path.read_text(encoding="utf-8"))
                state = self._default_state()
                state["studentName"] = data.get("studentName", "Space Pioneer")
                state["activePathId"] = data.get("activePathId")
                state["paths"] = data.get("paths", {})
                state["updatedAt"] = data.get("updatedAt", state["updatedAt"])

                # Migrate legacy single-path state if present
                if "completedTasks" in data and DEFAULT_PATH_ID not in state["paths"]:
                    bucket = self._default_path_bucket()
                    bucket["activeLessonId"] = data.get("activeLessonId", "step1")
                    bucket["completedTasks"] = data.get("completedTasks", {})
                    bucket["events"] = {**bucket["events"], **data.get("events", {})}
                    state["paths"][DEFAULT_PATH_ID] = bucket
                return state
            except Exception:
                pass
        return self._default_state()

    def _save_state(self) -> None:
        self.state["updatedAt"] = datetime.now(timezone.utc).isoformat()
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        self.state_path.write_text(json.dumps(self.state, indent=2), encoding="utf-8")

    def _current_path_id(self, path_id: str | None = None) -> str:
        return path_id or self.state.get("activePathId") or DEFAULT_PATH_ID

    def _bucket(self, path_id: str | None = None) -> dict[str, Any]:
        pid = self._current_path_id(path_id)
        paths = self.state.setdefault("paths", {})
        if pid not in paths:
            paths[pid] = self._default_path_bucket()
        bucket = paths[pid]
        bucket.setdefault("activeLessonId", "step1")
        bucket.setdefault("completedTasks", {})
        bucket.setdefault("initializedLessons", [])
        bucket.setdefault("completedSections", {})
        bucket["events"] = {**self._default_path_bucket()["events"], **bucket.get("events", {})}
        return bucket

    def _load_curriculum(self, lessons_path: Path | None = None) -> dict[str, Any]:
        target = lessons_path or self.default_lessons_path
        key = str(target)
        if key not in self._lessons_cache:
            self._lessons_cache[key] = json.loads(target.read_text(encoding="utf-8"))
        return self._lessons_cache[key]

    @property
    def active_path_id(self) -> str | None:
        return self.state.get("activePathId")

    def set_active_path(self, path_id: str | None) -> None:
        self.state["activePathId"] = path_id
        if path_id:
            self._bucket(path_id)
        self._save_state()

    def set_student_name(self, name: str) -> None:
        clean = name.strip() or "Space Pioneer"
        self.state["studentName"] = clean
        self._save_state()

    def set_active_lesson(self, lesson_id: str, path_id: str | None = None) -> None:
        self._bucket(path_id)["activeLessonId"] = lesson_id
        self._save_state()

    def is_task_manual(self, task_id: str, lessons_path: Path | None = None) -> bool:
        curriculum = self._load_curriculum(lessons_path)
        for lesson in curriculum.get("lessons", []):
            for task in lesson.get("tasks", []):
                if task.get("id") == task_id:
                    return task.get("autoCheck") == "manual"
        return False

    def mark_lesson_initialized(self, lesson_id: str, path_id: str | None = None) -> None:
        bucket = self._bucket(path_id)
        init_list = bucket.setdefault("initializedLessons", [])
        if lesson_id not in init_list:
            init_list.append(lesson_id)
        self._save_state()

    def mark_section_completed(self, lesson_id: str, section_id: str, path_id: str | None = None) -> None:
        bucket = self._bucket(path_id)
        sec_map = bucket.setdefault("completedSections", {})
        done = sec_map.setdefault(lesson_id, [])
        if section_id not in done:
            done.append(section_id)
        self._save_state()

    def set_task_completed(self, task_id: str, completed: bool, path_id: str | None = None) -> None:
        self._bucket(path_id)["completedTasks"][task_id] = bool(completed)
        self._save_state()

    def record_event(self, event_name: str, value: Any = True, path_id: str | None = None) -> None:
        events = self._bucket(path_id)["events"]
        if event_name in ("compiledTemplates", "uploadedTemplates", "matchedSerialPatterns"):
            items = events.setdefault(event_name, [])
            if value and value not in items:
                items.append(value)
        else:
            events[event_name] = value
        self._save_state()

    def check_serial_line(
        self,
        line: str,
        lessons_path: Path | None = None,
        path_id: str | None = None,
    ) -> list[str]:
        """Match incoming serial line against active path curriculum expected patterns."""
        curriculum = self._load_curriculum(lessons_path)
        bucket = self._bucket(path_id)
        matched = bucket["events"].setdefault("matchedSerialPatterns", [])
        newly_matched: list[str] = []
        for lesson in curriculum.get("lessons", []):
            pattern = lesson.get("expectedSerialPattern")
            if pattern and pattern in line and pattern not in matched:
                matched.append(pattern)
                newly_matched.append(lesson["id"])
        if newly_matched:
            self._save_state()
        return newly_matched

    def reset_progress(self, path_id: str | None = None, clear_active_path: bool = False) -> None:
        if clear_active_path:
            pid = self.state.get("activePathId")
            if pid and pid in self.state.get("paths", {}):
                del self.state["paths"][pid]
            self.state["activePathId"] = None
        else:
            pid = self._current_path_id(path_id)
            self.state.setdefault("paths", {})[pid] = self._default_path_bucket()
        self._save_state()

    def evaluate_curriculum(
        self,
        *,
        path_id: str | None = None,
        lessons_path: Path | None = None,
        core_installed: bool = False,
        driver_ready: bool = False,
        port_selected: bool = False,
        installed_library_names: set[str] | None = None,
        library_catalog: dict[str, dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Compute live completion status for every lesson and task in the active learning path."""
        pid = self._current_path_id(path_id)
        curriculum = self._load_curriculum(lessons_path)
        bucket = self._bucket(pid)
        installed_names_lower = {n.lower() for n in (installed_library_names or set())}
        catalog = library_catalog or {}
        events = bucket["events"]
        manual_map = bucket["completedTasks"]

        if port_selected and not events.get("portSelected"):
            events["portSelected"] = True
            self._save_state()

        lessons_out: list[dict[str, Any]] = []
        total_tasks = 0
        done_tasks = 0
        first_incomplete_id: str | None = None
        all_prev_complete = True

        for lesson in curriculum.get("lessons", []):
            req_lib_ids = lesson.get("requiredLibraries", [])
            libs_ready = (
                all(
                    catalog.get(lid, {}).get("arduinoCliName", "").lower() in installed_names_lower
                    or catalog.get(lid, {}).get("displayName", "").lower() in installed_names_lower
                    for lid in req_lib_ids
                )
                if req_lib_ids
                else True
            )

            tpl = lesson.get("templateFolder") or lesson["id"]
            expected_pat = lesson.get("expectedSerialPattern")

            tasks_out = []
            lesson_done_count = 0
            for task in lesson.get("tasks", []):
                tid = task["id"]
                auto = task.get("autoCheck")
                is_done = bool(manual_map.get(tid, False))

                if not is_done:
                    if auto == "core_installed":
                        is_done = core_installed
                    elif auto == "driver_ready":
                        is_done = driver_ready
                    elif auto == "port_selected":
                        is_done = bool(port_selected or events.get("portSelected"))
                    elif auto == "libs_installed":
                        is_done = libs_ready
                    elif auto == "compiled":
                        is_done = tpl in events.get("compiledTemplates", [])
                    elif auto == "uploaded":
                        is_done = tpl in events.get("uploadedTemplates", [])
                    elif auto == "serial_match":
                        is_done = bool(expected_pat and expected_pat in events.get("matchedSerialPatterns", []))
                    elif auto == "panel_connected":
                        is_done = bool(events.get("panelConnected"))

                if is_done:
                    lesson_done_count += 1
                    done_tasks += 1
                total_tasks += 1

                tasks_out.append({**task, "completed": is_done})

            lesson_total = len(tasks_out)
            lesson_complete = lesson_total > 0 and lesson_done_count == lesson_total
            lesson_unlocked = all_prev_complete
            if not lesson_complete:
                all_prev_complete = False
                if first_incomplete_id is None:
                    first_incomplete_id = lesson["id"]

            lessons_out.append({
                **lesson,
                "tasks": tasks_out,
                "completedCount": lesson_done_count,
                "totalCount": lesson_total,
                "completed": lesson_complete,
                "unlocked": lesson_unlocked,
                "libsReady": libs_ready,
                "initialized": lesson["id"] in bucket.get("initializedLessons", []),
                "completedSections": bucket.get("completedSections", {}).get(lesson["id"], []),
            })

        percent = int(round((done_tasks / total_tasks) * 100)) if total_tasks else 0
        resume_id = first_incomplete_id or (lessons_out[-1]["id"] if lessons_out else "step1")
        return {
            "pathId": pid,
            "hasActivePath": bool(self.state.get("activePathId")),
            "title": curriculum.get("title"),
            "subtitle": curriculum.get("subtitle"),
            "studentName": self.state.get("studentName", "Space Pioneer"),
            "activeLessonId": bucket.get("activeLessonId", "step1"),
            "resumeLessonId": resume_id,
            "percent": percent,
            "completedTasks": done_tasks,
            "totalTasks": total_tasks,
            "lessons": lessons_out,
            "updatedAt": self.state.get("updatedAt"),
        }

    def export_markdown_report(self, evaluated: dict[str, Any]) -> str:
        lines = [
            "# FSPA Dev Studio — Student Progress Report",
            f"- **Student:** {evaluated['studentName']}",
            f"- **Learning Path:** {evaluated.get('title') or evaluated.get('pathId')}",
            f"- **Overall Progress:** {evaluated['completedTasks']}/{evaluated['totalTasks']} ({evaluated['percent']}%)",
            f"- **Updated:** {evaluated.get('updatedAt', '')}",
            "",
        ]
        for lesson in evaluated["lessons"]:
            mark = "DONE" if lesson["completed"] else f"{lesson['completedCount']}/{lesson['totalCount']}"
            lines.append(f"## Lesson {lesson['number']}: {lesson['title']} [{mark}]")
            for task in lesson["tasks"]:
                box = "[x]" if task["completed"] else "[ ]"
                lines.append(f"- {box} {task['label']}")
            lines.append("")
        return "\n".join(lines)
