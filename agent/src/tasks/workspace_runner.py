"""Bounded local file discovery and explicit, allow-listed open actions."""
from __future__ import annotations

import os
import ctypes
from ctypes import wintypes
from pathlib import Path
import re
import shutil
import subprocess
import sys
from typing import Any

EXCLUDED_DIRS = {".git", ".hg", ".svn", "node_modules", "venv", ".venv", "__pycache__", "dist", "build", "target", ".next", "appdata"}
SENSITIVE_DIRS = {".ssh", ".aws", ".codex", ".config", "credentials", "secrets"}
SENSITIVE_NAMES = {".env", ".env.local", ".env.production", "id_rsa", "id_ed25519", "credentials", "secrets.json", "secrets.yaml", "secrets.yml"}
SENSITIVE_EXTENSIONS = {".pem", ".key", ".p12", ".pfx", ".db", ".sqlite"}
TEXT_EXTENSIONS = {".py", ".js", ".jsx", ".ts", ".tsx", ".json", ".toml", ".yaml", ".yml", ".md", ".txt", ".html", ".css", ".sql", ".dart", ".xml", ".ini", ".cfg", ".cs", ".java", ".go", ".rs"}
PROJECT_MARKERS = {"pyproject.toml", "requirements.txt", "package.json", "pnpm-lock.yaml", "yarn.lock", "cargo.toml", "pubspec.yaml", "go.mod", "*.sln"}
SECRET_LINE = re.compile(r"(?i)(api[_-]?key|secret|password|token|private[_-]?key)\s*[:=]\s*[^\s,;]+")
BEARER_VALUE = re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]{10,}")
AWS_ACCESS_KEY = re.compile(r"\bAKIA[0-9A-Z]{16}\b")


def _safe_path(root: str, candidate: str | None = None) -> Path:
    raw_base = Path(root)
    raw_target = Path(candidate) if candidate else raw_base
    if raw_base.is_symlink() or raw_target.is_symlink():
        raise ValueError("Symbolic links are not accessed.")
    raw_cursor = raw_target.parent
    while raw_cursor != raw_cursor.parent:
        if raw_cursor.is_symlink():
            raise ValueError("Symbolic links are not accessed.")
        if raw_cursor == raw_base:
            break
        raw_cursor = raw_cursor.parent
    base = raw_base.resolve(strict=True)
    target = raw_target.resolve(strict=True) if candidate else base
    if not target.is_relative_to(base):
        raise ValueError("Requested path is outside the authorized folder.")
    if target.is_symlink():
        raise ValueError("Symbolic links are not opened.")
    return target


def _files(root: Path):
    count = 0
    priority = {"desktop": 0, "documents": 1, "downloads": 2, "onedrive": 3, "projects": 4, "source": 5, "repos": 6, "workspace": 7}
    for current, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = [d for d in dirs if d.casefold() not in EXCLUDED_DIRS and not (Path(current) / d).is_symlink()]
        # Visit common user project locations before miscellaneous profile data,
        # so the bounded scan is useful even when the profile contains many files.
        dirs.sort(key=lambda name: (priority.get(name.casefold(), 20), name.casefold()))
        for name in dirs:
            count += 1
            if count > 3000:
                return
            yield Path(current) / name
        for name in files:
            path = Path(current) / name
            if path.is_symlink():
                continue
            count += 1
            if count > 3000:
                return
            yield path


def search_files(root_path: str, query: str, mode: str) -> dict[str, Any]:
    root = _safe_path(root_path)
    needle = query.casefold()
    items = []
    project_markers = []
    scanned = 0
    if mode == "project":
        keywords = {
            "python": {"pyproject.toml", "requirements.txt"}, "react": {"package.json"},
            "javascript": {"package.json"}, "typescript": {"package.json"}, "node": {"package.json"},
            "flutter": {"pubspec.yaml"}, "dart": {"pubspec.yaml"}, "rust": {"cargo.toml"},
            "go": {"go.mod"}, ".net": {"*.sln"}, "dotnet": {"*.sln"},
        }
        selected_markers = keywords.get(needle, PROJECT_MARKERS)
    else:
        selected_markers = PROJECT_MARKERS
    content_bytes = 0
    content_files = 0
    for path in _files(root):
        scanned += 1
        rel = path.relative_to(root).as_posix()
        if path.name.casefold() in PROJECT_MARKERS or ("*.sln" in PROJECT_MARKERS and path.suffix.casefold() == ".sln"):
            project_markers.append(rel)
        matched = mode == "project" and (path.name.casefold() in selected_markers or ("*.sln" in selected_markers and path.suffix.casefold() == ".sln"))
        if mode == "name" and needle in path.name.casefold():
            matched = True
        excerpt = None
        content_allowed = path.name.casefold() not in SENSITIVE_NAMES and path.suffix.casefold() not in SENSITIVE_EXTENSIONS and not any(part.casefold() in SENSITIVE_DIRS for part in path.parts)
        if mode == "content" and content_allowed and path.is_file() and path.suffix.casefold() in TEXT_EXTENSIONS:
            try:
                file_size = path.stat().st_size
                if file_size <= 256_000 and content_files < 400 and content_bytes + file_size <= 20_000_000:
                    text = path.read_text(encoding="utf-8", errors="replace")
                    content_files += 1
                    content_bytes += file_size
                    index = text.casefold().find(needle)
                    if index >= 0:
                        excerpt = text[max(0,index-160):index+320].replace("\x00", "")
                        excerpt = SECRET_LINE.sub(r"\1=[redacted]", excerpt)
                        excerpt = BEARER_VALUE.sub("Bearer [redacted]", excerpt)
                        excerpt = AWS_ACCESS_KEY.sub("[redacted AWS key]", excerpt)
                        matched = True
            except (OSError, UnicodeError):
                continue
        if matched:
            try:
                if mode == "name" and needle in path.name.casefold():
                    items.append({"name":path.name,"path":str(path),"relativePath":rel,"kind":"folder" if path.is_dir() else "file","sizeBytes":path.stat().st_size if path.is_file() else None,"excerpt":excerpt})
                elif matched:
                    items.append({"name":path.name,"path":str(path),"relativePath":rel,"kind":"folder" if path.is_dir() else "file","sizeBytes":path.stat().st_size if path.is_file() else None,"excerpt":excerpt})
            except OSError:
                continue
            if len(items) >= 30:
                break
    if mode == "project":
        items = [{"name":Path(p).name,"path":str(root / p),"relativePath":p,"kind":"file","excerpt":None} for p in project_markers if Path(p).name.casefold() in selected_markers or ("*.sln" in selected_markers and Path(p).suffix.casefold()==".sln")][:30]
    return {"items":items,"scannedCount":scanned,"truncated":scanned>=3000,"projectMarkers":project_markers[:50] if mode=="project" else []}


def run_workspace_task(task: dict[str, Any]) -> dict[str, Any]:
    kind = task.get("taskType")
    try:
        search_root = task.get("directoryPath") or os.environ.get("USERPROFILE")
        if not search_root:
            raise RuntimeError("The current Windows user profile is unavailable.")
        if kind == "search":
            payload = task.get("payload") or {}
            result = search_files(search_root, payload["query"], payload["mode"])
            return {"status":"completed","result":result}
        if kind == "open_item":
            payload = task.get("payload") or {}
            path = _safe_path(search_root, payload.get("path"))
            if not payload.get("approved"):
                raise ValueError("Explicit user approval is required.")
            if not hasattr(os, "startfile"):
                raise RuntimeError("Opening local files is supported only on Windows.")
            os.startfile(str(path))  # type: ignore[attr-defined]
            return {"status":"completed","result":{"openedPath":str(path),"message":"Windows accepted the open request."}}
        if kind == "execute_action":
            return run_computer_action(task, search_root)
        if kind == "create_folder":
            payload = task.get("payload") or {}
            name = payload.get("name")
            reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1,10)), *(f"LPT{i}" for i in range(1,10))}
            if not payload.get("approved") or not isinstance(name, str) or not re.fullmatch(r"[A-Za-z0-9 _().-]{1,80}", name) or name.split(".")[0].upper() in reserved or name.endswith((".", " ")):
                raise ValueError("The approved folder name is invalid.")
            root = _safe_path(task["directoryPath"])
            created = root / name
            created.mkdir(exist_ok=False)
            return {"status":"completed","result":{"createdPath":str(created),"message":"Folder created successfully."}}
        raise ValueError("Task is not in the local allow-list.")
    except Exception as exc:  # noqa: BLE001
        return {"status":"failed","result":{"message":str(exc)[:500]}}


def _action_path(root: str, raw: str, *, must_exist: bool = True) -> Path:
    profile = Path(root).resolve(strict=True)
    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        aliases = {"desktop": "Desktop", "documents": "Documents", "downloads": "Downloads"}
        first = candidate.parts[0].casefold() if candidate.parts else ""
        base = profile / aliases[first] if first in aliases else profile
        candidate = base.joinpath(*candidate.parts[1:]) if first in aliases else base / candidate
    cursor = candidate
    while True:
        if cursor.exists() and cursor.is_symlink():
            raise ValueError("Symbolic links are not valid targets for computer actions.")
        if cursor == profile or cursor.parent == cursor:
            break
        cursor = cursor.parent
    resolved = candidate.resolve(strict=must_exist)
    if not resolved.is_relative_to(profile):
        raise ValueError("Actions are restricted to the signed-in user's profile.")
    return resolved


def _valid_leaf_name(name: Any) -> str:
    reserved = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
    if not isinstance(name, str) or not 1 <= len(name) <= 100 or any(not (char.isalnum() or char in " _().-") for char in name) or name.split(".")[0].upper() in reserved or name.endswith((".", " ")):
        raise ValueError("The requested file or folder name is invalid.")
    return name


def _redact_output(value: str) -> str:
    value = SECRET_LINE.sub(r"\1=[redacted]", value)
    value = BEARER_VALUE.sub("Bearer [redacted]", value)
    return AWS_ACCESS_KEY.sub("[redacted AWS key]", value)


def _move_to_recycle_bin(path: Path) -> None:
    if os.name != "nt":
        raise RuntimeError("Moving items to the Recycle Bin is supported only on Windows.")
    if path.is_dir() and any(path.iterdir()):
        raise ValueError("This action only deletes empty folders. The selected folder contains items.")

    class SHFILEOPSTRUCTW(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("wFunc", wintypes.UINT),
            ("pFrom", ctypes.c_wchar_p),
            ("pTo", ctypes.c_wchar_p),
            ("fFlags", wintypes.WORD),
            ("fAnyOperationsAborted", wintypes.BOOL),
            ("hNameMappings", ctypes.c_void_p),
            ("lpszProgressTitle", ctypes.c_wchar_p),
        ]

    source_buffer = ctypes.create_unicode_buffer(str(path) + "\0\0")
    operation = SHFILEOPSTRUCTW()
    operation.hwnd = None
    operation.wFunc = 3  # FO_DELETE
    operation.pFrom = ctypes.cast(source_buffer, ctypes.c_wchar_p)
    operation.pTo = None
    operation.fFlags = 0x0040 | 0x0010 | 0x0400 | 0x0004  # allow undo, no prompts, quiet errors/progress
    operation.fAnyOperationsAborted = False
    operation.hNameMappings = None
    operation.lpszProgressTitle = None
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    result = shell32.SHFileOperationW(ctypes.byref(operation))
    if result != 0 or operation.fAnyOperationsAborted or path.exists():
        raise OSError(result or "The operation was cancelled or the item remains in place.", "Windows could not move the item to the Recycle Bin.")


def run_computer_action(task: dict[str, Any], profile: str) -> dict[str, Any]:
    """Execute one exactly approved operation from the local allow-list."""
    if not (task.get("payload") or {}).get("approved"):
        return {"status": "failed", "result": {"message": "The action did not include explicit user approval."}}
    payload = task.get("payload") or {}
    args = payload.get("arguments") or {}
    action = payload.get("actionType")
    try:
        if action == "create_folder":
            parent = _action_path(profile, args.get("targetPath", ""))
            if not parent.is_dir():
                raise ValueError("The selected parent is not a folder.")
            created = parent / _valid_leaf_name(args.get("name"))
            created.mkdir(exist_ok=False)
            return {"status": "completed", "result": {"message": "Folder created.", "path": str(created)}}

        if action == "rename_item":
            source = _action_path(profile, args.get("targetPath", ""))
            renamed = source.with_name(_valid_leaf_name(args.get("name")))
            if renamed.exists():
                raise FileExistsError("An item with the new name already exists.")
            source.rename(renamed)
            return {"status": "completed", "result": {"message": "Item renamed.", "path": str(renamed)}}

        if action == "delete_item":
            target = _action_path(profile, args.get("targetPath", ""))
            if target == Path(profile).resolve(strict=True):
                raise ValueError("The user profile root cannot be deleted.")
            _move_to_recycle_bin(target)
            return {"status": "completed", "result": {"message": "Moved to the Recycle Bin. You can restore it from there.", "path": str(target)}}

        if action in {"copy_item", "move_item"}:
            source = _action_path(profile, args.get("targetPath", ""))
            destination = _action_path(profile, args.get("destinationPath", ""))
            if not source.is_file() or not destination.is_dir():
                raise ValueError("Copy and move currently require a source file and an existing destination folder.")
            target = destination / source.name
            if target.exists():
                raise FileExistsError("The destination already contains an item with that name.")
            if action == "copy_item":
                created = False
                try:
                    with source.open("rb") as source_stream, target.open("xb") as target_stream:
                        created = True
                        shutil.copyfileobj(source_stream, target_stream)
                    shutil.copystat(source, target)
                except Exception:
                    if created:
                        target.unlink(missing_ok=True)
                    raise
                message = "File copied."
            else:
                source.rename(target)
                message = "File moved."
            return {"status": "completed", "result": {"message": message, "path": str(target)}}

        if action in {"launch_application", "open_project"}:
            app = "vscode" if action == "open_project" else args.get("name")
            path = _action_path(profile, args["targetPath"]) if args.get("targetPath") else None
            windows = Path(os.environ.get("WINDIR", r"C:\Windows"))
            app_paths = {
                "explorer": windows / "explorer.exe",
                "notepad": windows / "system32" / "notepad.exe",
                "calculator": windows / "system32" / "calc.exe",
                "vscode": Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Microsoft VS Code" / "Code.exe",
            }
            executable = app_paths.get(app)
            if app == "vscode" and (executable is None or not executable.is_file()):
                found = shutil.which("code")
                executable = Path(found) if found and Path(found).is_file() else executable
            if executable is None or not executable.is_file():
                raise FileNotFoundError(f"The approved application is not installed: {app}.")
            command = [str(executable)] + ([str(path)] if path else [])
            subprocess.Popen(command, shell=False, close_fds=True)
            return {"status": "completed", "result": {"message": f"Launched {app}.", "path": str(path) if path else None}}

        if action in {"run_project_command", "run_tests"}:
            project = _action_path(profile, args.get("targetPath", ""))
            if not project.is_dir():
                raise ValueError("The selected project path is not a folder.")
            commands = {
                "pytest": [sys.executable, "-m", "pytest"],
                "dotnet_test": ["dotnet", "test"],
                "cargo_test": ["cargo", "test"],
                "go_test": ["go", "test", "./..."],
            }
            command = commands.get(args.get("commandKey"))
            if command is None:
                raise ValueError("That project command is not in the approved command list.")
            completed = subprocess.run(command, cwd=project, shell=False, capture_output=True, text=True, timeout=180, check=False)
            output = _redact_output(((completed.stdout or "") + "\n" + (completed.stderr or "")).strip())[-12000:]
            return {"status": "completed" if completed.returncode == 0 else "failed", "result": {"message": f"Command exited with code {completed.returncode}.", "command": command, "exitCode": completed.returncode, "output": output}}

        raise ValueError("This operation is not in the local approved action catalog.")
    except subprocess.TimeoutExpired as exc:
        output = _redact_output("\n".join(value for value in (exc.stdout, exc.stderr) if isinstance(value, str)))[-12000:]
        return {"status": "failed", "result": {"message": "The approved command exceeded its 180-second limit.", "output": output}}
    except Exception as exc:  # noqa: BLE001
        return {"status": "failed", "result": {"message": f"{type(exc).__name__}: {exc}"[:1000]}}
