"""In-memory broker: file data travels between chat and the local Agent only."""
from __future__ import annotations

from collections import deque
from threading import Condition
from time import monotonic
import uuid
import json

from app.core.exceptions import AppError


class WorkspaceBroker:
    def __init__(self):
        self._condition = Condition()
        self._pending: dict[str, deque[dict]] = {}
        self._tasks: dict[str, dict] = {}

    def request_search(self, device_id: str, query: str, mode: str = "name") -> dict:
        return self._request(device_id, "search", {"query": query[:160], "mode": mode})

    def request_open(self, device_id: str, search_task_id: str, path: str, approved: bool) -> dict:
        if not approved:
            raise AppError(403, "APPROVAL_REQUIRED", "Confirm before opening a local item.")
        with self._condition:
            parent = self._tasks.get(search_task_id)
            allowed = {item.get("path") for item in (parent or {}).get("result", {}).get("items", []) if isinstance(item, dict)}
            if not parent or parent.get("deviceId") != device_id or parent.get("type") != "search" or parent.get("status") != "completed" or path not in allowed:
                raise AppError(404, "NOT_FOUND", "That item is not in the current search results.")
        return self._request(device_id, "open_item", {"path": path, "approved": True})

    def propose_action(self, device_id: str, action_type: str, payload: dict) -> dict:
        return self._request(device_id, "execute_action", {"actionType": action_type, "arguments": payload, "approved": False}, initial_status="awaiting_approval")

    def decide_action(self, device_id: str, task_id: str, approved: bool) -> dict:
        with self._condition:
            task = self._tasks.get(task_id)
            if not task or task["deviceId"] != device_id or task["taskType"] != "execute_action":
                raise AppError(404, "NOT_FOUND", "Action proposal not found.")
            if task["status"] != "awaiting_approval":
                raise AppError(409, "INVALID_STATE", "This action was already decided or expired.")
            if monotonic() - task["createdAt"] > 600:
                task["status"] = "expired"
                raise AppError(410, "ACTION_EXPIRED", "The action preview expired. Ask the assistant to prepare it again.")
            if not approved:
                task["status"] = "cancelled"
                self._condition.notify_all()
                return task
            task["payload"]["approved"] = True
            task["status"] = "queued"
            self._pending.setdefault(device_id, deque()).append(task)
            self._condition.notify_all()
            return task

    def _request(self, device_id: str, task_type: str, payload: dict, initial_status: str = "queued") -> dict:
        task_id = str(uuid.uuid4())
        task = {"taskId": task_id, "deviceId": device_id, "taskType": task_type, "type": task_type, "payload": payload, "status": initial_status, "result": None, "createdAt": monotonic()}
        with self._condition:
            cutoff = monotonic() - 600
            self._tasks = {key: value for key, value in self._tasks.items() if value["createdAt"] >= cutoff or value["status"] in {"queued", "issued"}}
            active = sum(1 for item in self._tasks.values() if item["deviceId"] == device_id and item["status"] in {"queued", "issued", "awaiting_approval"})
            if active >= 5:
                raise AppError(429, "TOO_MANY_PENDING_ACTIONS", "Finish or cancel the pending computer actions before requesting another.")
            self._tasks[task_id] = task
            if initial_status == "queued":
                self._pending.setdefault(device_id, deque()).append(task)
            self._condition.notify_all()
        return task

    def wait(self, task_id: str, timeout: float = 50.0) -> dict:
        deadline = monotonic() + timeout
        with self._condition:
            task = self._tasks.get(task_id)
            while task and task["status"] in {"queued", "issued"}:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    task["status"] = "timed_out"
                    break
                self._condition.wait(remaining)
            if not task:
                raise AppError(404, "NOT_FOUND", "Workspace task not found.")
            if task["status"] == "timed_out":
                raise AppError(504, "AGENT_TIMEOUT", "The computer agent did not respond in time. Make sure it is running and try again.")
            return task

    def pending(self, device_id: str) -> list[dict]:
        with self._condition:
            tasks = self._pending.pop(device_id, deque())
            output = []
            for task in tasks:
                if task["status"] != "queued":
                    continue
                task["status"] = "issued"
                output.append({"taskId": task["taskId"], "taskType": task["taskType"], "directoryPath": None, "payload": task["payload"]})
            return output

    def record(self, device_id: str, task_id: str, payload: dict) -> dict:
        with self._condition:
            task = self._tasks.get(task_id)
            if not task or task["deviceId"] != device_id:
                raise AppError(404, "NOT_FOUND", "Workspace task not found.")
            if task["status"] != "issued":
                raise AppError(409, "INVALID_STATE", "Workspace task is not active.")
            task["status"] = "failed" if payload.get("status") == "failed" else "completed"
            raw_result = payload.get("result") if isinstance(payload.get("result"), dict) else {}
            if task["taskType"] == "search":
                raw_items = raw_result.get("items", [])
                safe_items = []
                if isinstance(raw_items, list):
                    for item in raw_items[:30]:
                        if not isinstance(item, dict):
                            continue
                        name, path = item.get("name"), item.get("path")
                        if isinstance(name, str) and isinstance(path, str):
                            excerpt = item.get("excerpt")
                            safe_items.append({"name": name[:260], "path": path[:2048], "relativePath": str(item.get("relativePath", ""))[:1024], "kind": item.get("kind") if item.get("kind") in {"file", "folder"} else "file", "excerpt": excerpt[:500] if isinstance(excerpt, str) else None})
                task["result"] = {"items": safe_items, "scannedCount": min(max(int(raw_result.get("scannedCount", 0)), 0), 3000), "truncated": bool(raw_result.get("truncated"))}
                if task["status"] == "failed" and isinstance(raw_result.get("message"), str):
                    task["result"]["error"] = raw_result["message"][:500]
            else:
                message = raw_result.get("message")
                task["result"] = {"message": message[:1000]} if isinstance(message, str) else {}
                path = raw_result.get("path")
                if isinstance(path, str):
                    task["result"]["path"] = path[:2048]
                command = raw_result.get("command")
                if isinstance(command, list) and all(isinstance(part, str) for part in command[:8]):
                    task["result"]["command"] = [part[:300] for part in command[:8]]
                exit_code = raw_result.get("exitCode")
                if isinstance(exit_code, int):
                    task["result"]["exitCode"] = exit_code
                output = raw_result.get("output")
                if isinstance(output, str):
                    task["result"]["output"] = output[-12_000:]
            if len(json.dumps(task["result"], ensure_ascii=False)) > 100_000:
                task["status"] = "failed"
                task["result"] = {"items": [], "error": "The Agent response exceeded the safe result size."}
            self._condition.notify_all()
            return {"taskId": task_id, "recorded": True}


workspace_broker = WorkspaceBroker()
