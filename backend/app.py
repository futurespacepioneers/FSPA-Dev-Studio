"""FastAPI application wiring IDE frontend, local Web Panel host, and multi-path hardware services."""

from __future__ import annotations

import asyncio
import mimetypes
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .arduino_service import ArduinoService
from .board_registry import BoardRegistry
from .github_service import GitHubService
from .mdns_service import MdnsService
from .paths import get_app_root, get_curriculum_dir
from .progress_service import DEFAULT_PATH_ID, ProgressService
from .project_service import ProjectService
from .runner_service import RunnerService
from .serial_service import SerialService
from .update_service import UpdateService


class EventHub:
    """Thread-safe WebSocket broadcaster for build logs, serial stream, and hot-reload events."""

    def __init__(self) -> None:
        self.clients: set[WebSocket] = set()
        self.loop: asyncio.AbstractEventLoop | None = None

    def set_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self.loop = loop

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.clients.add(ws)

    def disconnect(self, ws: WebSocket) -> None:
        self.clients.discard(ws)

    def emit(self, event_type: str, payload: Any) -> None:
        if not self.loop or self.loop.is_closed():
            return
        msg = {"type": event_type, "payload": payload}
        asyncio.run_coroutine_threadsafe(self._broadcast(msg), self.loop)

    async def _broadcast(self, msg: dict[str, Any]) -> None:
        stale: list[WebSocket] = []
        for ws in list(self.clients):
            try:
                await ws.send_json(msg)
            except Exception:
                stale.append(ws)
        for ws in stale:
            self.clients.discard(ws)


class AppState:
    """Holds singleton service instances for the running IDE."""

    def __init__(self) -> None:
        self.hub = EventHub()
        self.boards = BoardRegistry()
        self.arduino = ArduinoService()
        self.runner = RunnerService(self.arduino)
        self.serial = SerialService()
        self.projects = ProjectService()
        self.progress = ProgressService()
        self.github = GitHubService()
        self.mdns = MdnsService()
        self.updates = UpdateService()

        active_pid = self.progress.active_path_id or DEFAULT_PATH_ID
        path_cfg = self.boards.get_path(active_pid)
        self.active_board_id: str = path_cfg.get("boardId", "nulllab_maker_esp32")
        self.selected_port: str | None = None

        self.serial.on_line = self._handle_serial_line
        self.serial.on_ip_detected = self._handle_esp_ip
        self.serial.on_status_change = lambda st: self.hub.emit("serial_status", st)

    def active_path(self) -> dict[str, Any]:
        return self.boards.get_path(self.progress.active_path_id or DEFAULT_PATH_ID)

    def active_lessons_path(self) -> Path:
        rel = self.active_path().get("lessonsFile", "curriculum/lessons.json")
        if rel.startswith("curriculum/"):
            return get_curriculum_dir() / rel.removeprefix("curriculum/")
        return get_app_root() / rel

    def active_board(self) -> dict[str, Any]:
        return self.boards.get_board(self.active_board_id)

    def _handle_serial_line(self, line: str) -> None:
        self.hub.emit("serial_line", line)
        matched = self.progress.check_serial_line(
            line,
            lessons_path=self.active_lessons_path(),
            path_id=self.active_path()["id"],
        )
        if matched:
            self.hub.emit("progress_updated", {"matchedLessons": matched})

    def _handle_esp_ip(self, ip: str) -> None:
        self.hub.emit("esp_ip", {"ip": ip})

    def evaluate_progress(self, env_status: dict[str, Any] | None = None) -> dict[str, Any]:
        board = self.active_board()
        path_cfg = self.active_path()
        libs = self.boards.get_libraries_for_board(board["id"])
        env = env_status or self.arduino.get_environment_status(board, libs)
        ports = self.serial.list_ports(board)
        driver = self.boards.get_driver_status(board["id"], ports)
        return self.progress.evaluate_curriculum(
            path_id=path_cfg["id"],
            lessons_path=self.active_lessons_path(),
            core_installed=env["coreInstalled"],
            driver_ready=driver["ready"],
            port_selected=bool(self.selected_port),
            installed_library_names=env["installedLibraryNames"],
            library_catalog=self.boards.libraries,
        )


# Request Models
class SelectBoardReq(BaseModel):
    boardId: str


class SelectPathReq(BaseModel):
    pathId: str
    studentName: str | None = None
    prepareStarter: bool = True


class StartOverReq(BaseModel):
    clearPath: bool = True


class SelectPortReq(BaseModel):
    port: str | None = None


class InstallLibsReq(BaseModel):
    libraries: list[str]


class CompileReq(BaseModel):
    boardId: str | None = None


class UploadReq(BaseModel):
    port: str | None = None
    boardId: str | None = None


class ClearBoardReq(BaseModel):
    port: str | None = None
    boardId: str | None = None
    eraseFlash: bool = False


class SerialConnectReq(BaseModel):
    port: str
    baud: int = 115200


class SerialSendReq(BaseModel):
    text: str


class ProjectNameReq(BaseModel):
    name: str
    templateFolder: str | None = None


class FileWriteReq(BaseModel):
    path: str
    content: str


class LoadTemplateReq(BaseModel):
    templateFolder: str


class TaskToggleReq(BaseModel):
    taskId: str
    completed: bool


class LessonSelectReq(BaseModel):
    lessonId: str


class LessonStartReq(BaseModel):
    lessonId: str
    forceReset: bool = False


class SectionCompleteReq(BaseModel):
    lessonId: str
    sectionId: str


class StudentNameReq(BaseModel):
    name: str


class PanelConnReq(BaseModel):
    connected: bool
    target: str | None = None


class GitHubTokenReq(BaseModel):
    token: str


class GitHubDeviceStartReq(BaseModel):
    clientId: str | None = None


class GitHubDevicePollReq(BaseModel):
    deviceCode: str
    clientId: str | None = None


class GitHubCreateRepoReq(BaseModel):
    name: str
    private: bool = False


class GitHubPushReq(BaseModel):
    repoFullName: str
    commitMessage: str = "Update CubeSat mission code from FSPA Dev Studio"


class UpdateConfigReq(BaseModel):
    appRepo: str | None = None
    lessonsRepo: str | None = None
    lessonsBranch: str | None = None
    lessonsSubpath: str | None = None
    autoCheckOnStartup: bool | None = None


def create_app(state: AppState | None = None) -> FastAPI:
    app_state = state or AppState()

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        app_state.hub.set_loop(asyncio.get_running_loop())
        yield
        app_state.serial.disconnect()

    app = FastAPI(title="FSPA Dev Studio", lifespan=lifespan)
    app.state.studio = app_state

    def build_bootstrap() -> dict[str, Any]:
        board = app_state.active_board()
        path_cfg = app_state.active_path()
        libs = app_state.boards.get_libraries_for_board(board["id"])
        ports = app_state.serial.list_ports(board)
        if not app_state.selected_port:
            likely = next((p["device"] for p in ports if p["isLikelyBoard"]), None)
            if likely:
                app_state.selected_port = likely

        driver = app_state.boards.get_driver_status(board["id"], ports)
        env = app_state.arduino.get_environment_status(board, libs)
        env_public = {k: v for k, v in env.items() if k != "installedLibraryNames"}

        return {
            "boards": app_state.boards.list_boards(),
            "languages": app_state.boards.list_languages(),
            "paths": app_state.boards.list_paths(),
            "activePathId": app_state.progress.active_path_id,
            "activePath": path_cfg,
            "activeBoardId": board["id"],
            "activeBoard": board,
            "ports": ports,
            "selectedPort": app_state.selected_port,
            "driver": driver,
            "arduino": env_public,
            "serial": app_state.serial.status(),
            "projects": app_state.projects.list_projects(),
            "activeProject": app_state.projects.get_project_tree(),
            "progress": app_state.evaluate_progress(env),
            "github": app_state.github.status(),
            "updates": app_state.updates.get_status(),
        }

    @app.get("/api/bootstrap")
    def api_bootstrap() -> dict[str, Any]:
        return build_bootstrap()

    @app.get("/api/boards")
    def api_boards() -> dict[str, Any]:
        app_state.boards.reload()
        return {
            "boards": app_state.boards.list_boards(),
            "languages": app_state.boards.list_languages(),
            "paths": app_state.boards.list_paths(),
            "activeBoardId": app_state.active_board_id,
        }

    @app.post("/api/boards/select")
    def api_select_board(req: SelectBoardReq) -> dict[str, Any]:
        board = app_state.boards.get_board(req.boardId)
        app_state.active_board_id = board["id"]
        app_state.selected_port = None
        return {"activeBoard": board}

    @app.post("/api/paths/select")
    def api_select_path(req: SelectPathReq) -> dict[str, Any]:
        if req.pathId not in app_state.boards.paths:
            raise HTTPException(status_code=404, detail=f"Learning path not found: {req.pathId}")
        path_cfg = app_state.boards.get_path(req.pathId)
        app_state.progress.set_active_path(path_cfg["id"])
        if req.studentName:
            app_state.progress.set_student_name(req.studentName)
        app_state.active_board_id = path_cfg["boardId"]

        opened_file = None
        if req.prepareStarter:
            # Start on Lesson 1 setup skeleton; Lesson 2+ code is only loaded when entering Lesson 2+
            prep = app_state.projects.prepare_for_path(path_cfg, first_template=None)
            opened_file = prep.get("openedFile")

        boot = build_bootstrap()
        boot["openedFile"] = opened_file
        return boot

    @app.post("/api/paths/start-over")
    def api_start_over(req: StartOverReq) -> dict[str, Any]:
        app_state.progress.reset_progress(clear_active_path=req.clearPath)
        return build_bootstrap()

    @app.get("/api/ports")
    def api_ports(boardId: str | None = None) -> dict[str, Any]:
        board = app_state.boards.get_board(boardId or app_state.active_board_id)
        ports = app_state.serial.list_ports(board)
        driver = app_state.boards.get_driver_status(board["id"], ports)
        return {"ports": ports, "selectedPort": app_state.selected_port, "driver": driver}

    @app.post("/api/ports/select")
    def api_select_port(req: SelectPortReq) -> dict[str, Any]:
        app_state.selected_port = req.port
        if req.port:
            app_state.progress.record_event("portSelected", True, path_id=app_state.active_path()["id"])
        return {"selectedPort": app_state.selected_port, "progress": app_state.evaluate_progress()}

    @app.post("/api/arduino/install-cli")
    def api_install_cli() -> dict[str, Any]:
        try:
            path = app_state.arduino.install_arduino_cli(log_cb=lambda l: app_state.hub.emit("build_log", l))
            return {"success": True, "cliPath": str(path)}
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc)) from exc

    @app.post("/api/arduino/install-core")
    def api_install_core(req: CompileReq | None = None) -> dict[str, Any]:
        board = app_state.boards.get_board((req.boardId if req and req.boardId else None) or app_state.active_board_id)
        app_state.active_board_id = board["id"]
        res = app_state.arduino.install_core(board, log_cb=lambda l: app_state.hub.emit("build_log", l))
        res["progress"] = app_state.evaluate_progress()
        return res

    @app.post("/api/arduino/probe")
    def api_arduino_probe(req: SelectPortReq | None = None) -> dict[str, Any]:
        board = app_state.active_board()
        port = (req.port if req and req.port is not None else app_state.selected_port)
        if port:
            app_state.selected_port = port
            app_state.progress.record_event("portSelected", True, path_id=app_state.active_path()["id"])
        ports = app_state.serial.list_ports(board)
        driver = app_state.boards.get_driver_status(board["id"], ports)
        probe = app_state.arduino.probe_connection(board, port, ports)
        return {
            "probe": probe,
            "driver": driver,
            "ports": ports,
            "selectedPort": app_state.selected_port,
            "progress": app_state.evaluate_progress(),
        }

    @app.post("/api/arduino/install-libraries")
    def api_install_libraries(req: InstallLibsReq) -> dict[str, Any]:
        board = app_state.active_board()
        catalog = app_state.boards.libraries
        cli_names = [catalog[lid]["arduinoCliName"] if lid in catalog else lid for lid in req.libraries]
        res = app_state.arduino.install_libraries(
            cli_names,
            board,
            log_cb=lambda l: app_state.hub.emit("build_log", l),
        )
        res["progress"] = app_state.evaluate_progress()
        return res

    @app.post("/api/arduino/compile")
    def api_compile(req: CompileReq) -> dict[str, Any]:
        board = app_state.boards.get_board(req.boardId or app_state.active_board_id)
        path_cfg = app_state.active_path()
        runner = path_cfg.get("runner", "arduino_cli")
        proj_dir = app_state.projects.get_project_dir()
        meta = app_state.projects._read_meta(proj_dir)
        res = app_state.runner.verify(
            runner=runner,
            project_dir=proj_dir,
            project_name=app_state.projects.active_project,
            board_config=board,
            log_cb=lambda l: app_state.hub.emit("build_log", l),
        )
        if res["success"]:
            if app_state.projects.has_pending_step_markers(runner):
                res["hint"] = "Code compiled, but finish adding all commented [STEP] sections first to complete this lesson!"
                app_state.hub.emit("build_log", f"[INFO] {res['hint']}")
            elif meta.get("activeTemplate"):
                app_state.progress.record_event(
                    "compiledTemplates",
                    meta.get("activeTemplate"),
                    path_id=path_cfg["id"],
                )
        res["progress"] = app_state.evaluate_progress()
        return res

    @app.post("/api/arduino/upload")
    def api_upload(req: UploadReq) -> dict[str, Any]:
        board = app_state.boards.get_board(req.boardId or app_state.active_board_id)
        path_cfg = app_state.active_path()
        runner = path_cfg.get("runner", "arduino_cli")
        if runner in ("arduino_cli", "micropython") and not req.port:
            raise HTTPException(status_code=400, detail="Select a serial port first.")

        proj_dir = app_state.projects.get_project_dir()
        meta = app_state.projects._read_meta(proj_dir)

        if req.port:
            app_state.serial.pause_for_upload(req.port)
        try:
            res = app_state.runner.upload(
                runner=runner,
                project_dir=proj_dir,
                port=req.port,
                board_config=board,
                log_cb=lambda l: app_state.hub.emit("build_log", l),
            )
        finally:
            if req.port:
                app_state.serial.resume_after_upload()

        if res["success"]:
            if app_state.projects.has_pending_step_markers(runner):
                res["hint"] = "Uploaded, but finish adding all commented [STEP] sections to complete this lesson!"
                app_state.hub.emit("build_log", f"[INFO] {res['hint']}")
            elif meta.get("activeTemplate"):
                app_state.progress.record_event(
                    "uploadedTemplates",
                    meta.get("activeTemplate"),
                    path_id=path_cfg["id"],
                )
        res["progress"] = app_state.evaluate_progress()
        return res

    @app.post("/api/arduino/clear-board")
    def api_clear_board(req: ClearBoardReq) -> dict[str, Any]:
        board = app_state.boards.get_board(req.boardId or app_state.active_board_id)
        path_cfg = app_state.active_path()
        runner = path_cfg.get("runner", "arduino_cli")
        port = req.port or app_state.selected_port
        if runner in ("arduino_cli", "micropython") and not port:
            raise HTTPException(status_code=400, detail="Select a serial port first.")

        if port:
            app_state.serial.pause_for_upload(port)
        try:
            res = app_state.runner.clear_board(
                runner=runner,
                port=port,
                board_config=board,
                erase_flash=req.eraseFlash,
                log_cb=lambda l: app_state.hub.emit("build_log", l),
            )
        finally:
            if port and not req.eraseFlash:
                app_state.serial.resume_after_upload()
        return res
    def api_serial_connect(req: SerialConnectReq) -> dict[str, Any]:
        try:
            app_state.selected_port = req.port
            app_state.progress.record_event("portSelected", True, path_id=app_state.active_path()["id"])
            st = app_state.serial.connect(req.port, req.baud)
            return {"serial": st, "progress": app_state.evaluate_progress()}
        except Exception as exc:
            raise HTTPException(status_code=400, detail=f"Could not open {req.port}: {exc}") from exc

    @app.post("/api/serial/disconnect")
    def api_serial_disconnect() -> dict[str, Any]:
        return {"serial": app_state.serial.disconnect()}

    @app.post("/api/serial/send")
    def api_serial_send(req: SerialSendReq) -> dict[str, Any]:
        ok = app_state.serial.send(req.text)
        if not ok:
            raise HTTPException(status_code=400, detail="Serial Monitor is not connected.")
        return {"sent": True}

    @app.get("/api/projects")
    def api_projects() -> dict[str, Any]:
        return {
            "projects": app_state.projects.list_projects(),
            "activeProject": app_state.projects.get_project_tree(),
        }

    @app.post("/api/projects/select")
    def api_select_project(req: ProjectNameReq) -> dict[str, Any]:
        tree = app_state.projects.select_project(req.name)
        app_state.hub.emit("web_panel_reload", {"project": req.name})
        return {"projects": app_state.projects.list_projects(), "activeProject": tree}

    @app.post("/api/projects/create")
    def api_create_project(req: ProjectNameReq) -> dict[str, Any]:
        tree = app_state.projects.create_project(req.name, req.templateFolder)
        app_state.hub.emit("web_panel_reload", {"project": req.name})
        return {"projects": app_state.projects.list_projects(), "activeProject": tree}

    @app.get("/api/files/read")
    def api_read_file(path: str) -> dict[str, Any]:
        try:
            return {"path": path, "content": app_state.projects.read_file(path)}
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/files/write")
    def api_write_file(req: FileWriteReq) -> dict[str, Any]:
        try:
            info = app_state.projects.write_file(req.path, req.content)
            if info["isWebAsset"]:
                app_state.hub.emit("web_panel_reload", {"path": req.path})
            return info
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/templates/load")
    def api_load_template(req: LoadTemplateReq) -> dict[str, Any]:
        try:
            runner = app_state.active_path().get("runner", "arduino_cli")
            res = app_state.projects.load_template(req.templateFolder, runner=runner)
            if req.templateFolder == "web_panel":
                app_state.hub.emit("web_panel_reload", {"template": req.templateFolder})
            return res
        except FileNotFoundError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    @app.get("/api/progress")
    def api_progress() -> dict[str, Any]:
        return app_state.evaluate_progress()

    @app.post("/api/progress/task")
    def api_progress_task(req: TaskToggleReq) -> dict[str, Any]:
        if not app_state.progress.is_task_manual(req.taskId, app_state.active_lessons_path()):
            raise HTTPException(
                status_code=400,
                detail="This checklist item is verified automatically and cannot be checked manually.",
            )
        app_state.progress.set_task_completed(req.taskId, req.completed, path_id=app_state.active_path()["id"])
        return app_state.evaluate_progress()

    @app.post("/api/lessons/start")
    def api_lesson_start(req: LessonStartReq) -> dict[str, Any]:
        evaluated = app_state.evaluate_progress()
        target = next((l for l in evaluated["lessons"] if l["id"] == req.lessonId), None)
        if not target:
            raise HTTPException(status_code=404, detail=f"Lesson not found: {req.lessonId}")
        if not target.get("unlocked", True):
            raise HTTPException(
                status_code=400,
                detail="Complete all checklist items in the previous lesson before advancing.",
            )

        path_cfg = app_state.active_path()
        path_id = path_cfg["id"]
        runner = path_cfg.get("runner", "arduino_cli")
        app_state.progress.set_active_lesson(req.lessonId, path_id=path_id)

        opened_file = None
        tree = app_state.projects.get_project_tree()
        if target.get("explainer") and (req.forceReset or not target.get("initialized")):
            res = app_state.projects.write_lesson_scaffold(target, runner=runner)
            opened_file = res["openedFile"]
            tree = res["tree"]
            app_state.progress.mark_lesson_initialized(req.lessonId, path_id=path_id)
            if req.forceReset:
                app_state.progress._bucket(path_id).setdefault("completedSections", {})[req.lessonId] = []
                app_state.progress._save_state()
        elif target.get("templateFolder") == "web_panel":
            opened_file = "web/index.html"
            app_state.progress.mark_lesson_initialized(req.lessonId, path_id=path_id)

        return {
            "openedFile": opened_file,
            "tree": tree,
            "progress": app_state.evaluate_progress(),
        }

    @app.post("/api/lessons/section-complete")
    def api_lesson_section_complete(req: SectionCompleteReq) -> dict[str, Any]:
        app_state.progress.mark_section_completed(
            req.lessonId,
            req.sectionId,
            path_id=app_state.active_path()["id"],
        )
        return app_state.evaluate_progress()

    @app.post("/api/progress/lesson")
    def api_progress_lesson(req: LessonSelectReq) -> dict[str, Any]:
        evaluated = app_state.evaluate_progress()
        target = next((l for l in evaluated["lessons"] if l["id"] == req.lessonId), None)
        if target and not target.get("unlocked", True):
            raise HTTPException(
                status_code=400,
                detail="Complete all checklist items in the previous lesson before advancing.",
            )
        app_state.progress.set_active_lesson(req.lessonId, path_id=app_state.active_path()["id"])
        return app_state.evaluate_progress()

    @app.post("/api/progress/student")
    def api_progress_student(req: StudentNameReq) -> dict[str, Any]:
        app_state.progress.set_student_name(req.name)
        return app_state.evaluate_progress()

    @app.post("/api/progress/panel-connected")
    def api_progress_panel(req: PanelConnReq) -> dict[str, Any]:
        if req.connected:
            app_state.progress.record_event("panelConnected", True, path_id=app_state.active_path()["id"])
        return app_state.evaluate_progress()

    @app.post("/api/progress/reset")
    def api_progress_reset() -> dict[str, Any]:
        app_state.progress.reset_progress(path_id=app_state.active_path()["id"])
        return app_state.evaluate_progress()

    @app.get("/api/progress/export")
    def api_progress_export() -> PlainTextResponse:
        evaluated = app_state.evaluate_progress()
        md = app_state.progress.export_markdown_report(evaluated)
        return PlainTextResponse(md, media_type="text/markdown")

    @app.get("/api/mdns/resolve")
    def api_mdns_resolve(host: str = "mysatellite.local") -> dict[str, Any]:
        return app_state.mdns.resolve_host(host)

    # Decoupled App & Lesson Plans Update endpoints
    @app.get("/api/updates/status")
    def api_updates_status() -> dict[str, Any]:
        return app_state.updates.get_status()

    @app.get("/api/updates/check")
    def api_updates_check() -> dict[str, Any]:
        return {
            "status": app_state.updates.get_status(),
            "app": app_state.updates.check_app_update(),
            "lessons": app_state.updates.check_lessons_update(),
        }

    @app.post("/api/updates/config")
    def api_updates_config(req: UpdateConfigReq) -> dict[str, Any]:
        cfg = app_state.updates.save_config(req.model_dump(exclude_none=True))
        return {"config": cfg, "status": app_state.updates.get_status()}

    @app.post("/api/updates/lessons/install")
    def api_updates_lessons_install() -> dict[str, Any]:
        try:
            status = app_state.updates.install_lessons_update()
            app_state.progress.clear_curriculum_cache()
            return {"status": status, "progress": app_state.evaluate_progress()}
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Lesson update failed: {exc}") from exc

    @app.post("/api/updates/lessons/restore")
    def api_updates_lessons_restore() -> dict[str, Any]:
        status = app_state.updates.restore_bundled_lessons()
        app_state.progress.clear_curriculum_cache()
        return {"status": status, "progress": app_state.evaluate_progress()}

    @app.get("/api/github/status")
    def api_github_status() -> dict[str, Any]:
        return app_state.github.status()

    @app.post("/api/github/connect-token")
    def api_github_token(req: GitHubTokenReq) -> dict[str, Any]:
        try:
            return app_state.github.connect_with_token(req.token)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/github/device-start")
    def api_github_device_start(req: GitHubDeviceStartReq) -> dict[str, Any]:
        try:
            return app_state.github.start_device_flow(req.clientId)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/github/device-poll")
    def api_github_device_poll(req: GitHubDevicePollReq) -> dict[str, Any]:
        try:
            return app_state.github.poll_device_flow(req.deviceCode, req.clientId)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/github/disconnect")
    def api_github_disconnect() -> dict[str, Any]:
        return app_state.github.disconnect()

    @app.get("/api/github/repos")
    def api_github_repos() -> dict[str, Any]:
        return {"repos": app_state.github.list_repos()}

    @app.post("/api/github/create-repo")
    def api_github_create_repo(req: GitHubCreateRepoReq) -> dict[str, Any]:
        try:
            return app_state.github.create_repo(req.name, req.private)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/github/push")
    def api_github_push(req: GitHubPushReq) -> dict[str, Any]:
        try:
            evaluated = app_state.evaluate_progress()
            md = app_state.progress.export_markdown_report(evaluated)
            proj_dir = app_state.projects.get_project_dir()
            return app_state.github.push_project(req.repoFullName, proj_dir, md, req.commitMessage)
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.websocket("/ws/events")
    async def ws_events(ws: WebSocket) -> None:
        await app_state.hub.connect(ws)
        try:
            while True:
                await ws.receive_text()
        except WebSocketDisconnect:
            app_state.hub.disconnect(ws)

    @app.get("/web-panel/{asset_path:path}")
    def serve_web_panel(asset_path: str) -> FileResponse:
        rel = asset_path or "index.html"
        proj_dir = app_state.projects.get_project_dir().resolve()
        web_root = (proj_dir / "web").resolve()
        target = (web_root / rel).resolve()
        if target != web_root and web_root not in target.parents:
            raise HTTPException(status_code=400, detail="Invalid web panel path.")
        if not target.is_file():
            raise HTTPException(status_code=404, detail="Web panel asset not found.")
        media_type, _ = mimetypes.guess_type(str(target))
        return FileResponse(
            target,
            media_type=media_type or "application/octet-stream",
            headers={"Cache-Control": "no-store, max-age=0"},
        )

    frontend_dir = get_app_root() / "frontend"
    if frontend_dir.exists():
        app.mount("/", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    return app
