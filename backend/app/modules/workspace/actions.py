"""Validated computer action vocabulary shared by chat and the local Agent."""
from __future__ import annotations

import re

from app.core.exceptions import AppError

ACTION_TYPES = {
    "create_folder", "rename_item", "copy_item", "move_item", "delete_item",
    "launch_application", "open_project", "run_project_command", "run_tests",
}
APPLICATIONS = {"vscode", "explorer", "notepad", "calculator"}
COMMANDS = {"pytest", "dotnet_test", "cargo_test", "go_test"}


def parse_explicit_desktop_folder_request(user_request: str) -> dict | None:
    """Recover one unambiguous, explicitly requested Desktop folder action if AI under-classifies it."""
    text = user_request.strip()[:2000]
    arabic = re.search(
        r"(?:أنشئ|انشئ|قم\s+بإنشاء|قم\s+بانشاء)\s+مجلد(?:اً|ا|ًا)?\s+(?:باسم|اسمه)\s*[\"'«“]?([^\"'»”]+?)[\"'»”]?\s+(?:على|في)\s+(?:سطح\s+المكتب|الديسكتوب)",
        text,
        re.IGNORECASE,
    )
    english = re.search(
        r"\bcreate\s+(?:a\s+)?folder\s+(?:named|called)\s*[\"']?([^\"']+?)[\"']?\s+on\s+(?:the\s+)?desktop\b",
        text,
        re.IGNORECASE,
    )
    match = arabic or english
    if not match:
        return None
    name = match.group(1).strip().rstrip(" .،,")
    if not name:
        return None
    return {
        "intent": "computer_action",
        "actionType": "create_folder",
        "actionTarget": "Desktop",
        "actionDestination": "",
        "actionName": name,
        "actionCommand": "none",
        "actionReason": "The request clearly names a new folder and the Desktop location.",
        "needsClarification": False,
    }


def parse_explicit_desktop_delete_request(user_request: str) -> dict | None:
    """Recognize a direct request to delete one named Desktop item; UI approval remains mandatory."""
    text = user_request.strip()[:2000]
    arabic = re.search(
        r"(?:احذف|إحذف|قم\s+بحذف|امسح)\s+(?:المجلد\s+)?[\"'«“]?([^\"'»”]+?)[\"'»”]?\s+(?:من|عن)\s+(?:سطح\s+المكتب|الديسكتوب)",
        text,
        re.IGNORECASE,
    )
    english = re.search(
        r"\bdelete\s+(?:the\s+)?[\"']?([^\"']+?)[\"']?\s+from\s+(?:the\s+)?desk(?:t)?op\b",
        text,
        re.IGNORECASE,
    )
    match = arabic or english
    if not match:
        return None
    name = match.group(1).strip().rstrip(" .،,")
    if not name or "/" in name or "\\" in name:
        return None
    return {
        "intent": "computer_action",
        "actionType": "delete_item",
        "actionTarget": f"Desktop/{name}",
        "actionDestination": "",
        "actionName": "",
        "actionCommand": "none",
        "actionReason": "The request clearly names one Desktop item to move to the Recycle Bin.",
        "needsClarification": False,
    }


def can_infer_folder_parent(action_type: str, target: str, destination: str, name: str, user_request: str) -> bool:
    if action_type != "create_folder" or not name.strip():
        return False
    if target.strip() and target.strip().casefold() != name.strip().casefold():
        return True
    if destination.strip():
        return True
    return bool(re.search(r"سطح\s+المكتب|\bdesktop\b", user_request, re.IGNORECASE))


def prepare_action(action_type: str, target: str, destination: str, name: str, command: str, user_request: str = "") -> tuple[dict, str]:
    if action_type not in ACTION_TYPES:
        raise AppError(422, "UNSUPPORTED_ACTION", "This computer action is not supported yet.")
    target, destination, name, command = (value.strip()[:2048] for value in (target, destination, name, command))
    if command == "none":
        command = ""
    if action_type == "create_folder":
        desktop_requested = bool(re.search(r"سطح\s+المكتب|\bdesktop\b", user_request, re.IGNORECASE))
        if target.casefold() == name.casefold() and desktop_requested:
            target = "Desktop"
        if not target and destination:
            target = destination
        if not target and desktop_requested:
            target = "Desktop"
        destination = ""
        normalized_target = target.rstrip("/\\")
        suffix = f"/{name}" if "/" in normalized_target else f"\\{name}"
        if name and normalized_target.casefold().endswith(suffix.casefold()):
            target = normalized_target[:-len(suffix)]
    payload = {"targetPath": target, "destinationPath": destination, "name": name, "commandKey": command}
    labels = {
        "create_folder": "Create folder",
        "rename_item": "Rename item",
        "copy_item": "Copy file",
        "move_item": "Move file",
        "delete_item": "Move to Recycle Bin",
        "launch_application": "Launch application",
        "open_project": "Open project in VS Code",
        "run_project_command": "Run approved project command",
        "run_tests": "Run project tests",
    }
    if action_type == "create_folder" and (not target or not name):
        raise AppError(422, "ACTION_NEEDS_DETAILS", "Specify the parent folder and new folder name before proceeding.")
    if action_type == "rename_item" and (not target or not name):
        raise AppError(422, "ACTION_NEEDS_DETAILS", "Specify the exact item and its new name before proceeding.")
    if action_type == "delete_item" and not target:
        raise AppError(422, "ACTION_NEEDS_DETAILS", "Specify the exact file or empty folder to move to the Recycle Bin.")
    if action_type in {"copy_item", "move_item"} and (not target or not destination):
        raise AppError(422, "ACTION_NEEDS_DETAILS", "Specify the source file and destination folder before proceeding.")
    if action_type == "launch_application" and name not in APPLICATIONS:
        raise AppError(422, "UNSUPPORTED_APPLICATION", "Choose VS Code, File Explorer, Notepad, or Calculator.")
    if action_type == "open_project" and not target:
        raise AppError(422, "ACTION_NEEDS_DETAILS", "Specify which project folder to open.")
    if action_type in {"run_project_command", "run_tests"} and (not target or command not in COMMANDS):
        raise AppError(422, "ACTION_NEEDS_DETAILS", "Specify the project folder and one supported test command.")
    details = {"actionType": action_type, **payload, "label": labels[action_type]}
    return payload, labels[action_type]
