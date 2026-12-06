"""Poll and durably submit approved diagnostic Agent tasks."""

from concurrent.futures import ThreadPoolExecutor
import time

from storage.local_queue import LocalQueue
from sync.client import SyncAuthError, SyncClient, SyncRejectedError, SyncTransientError
from tasks.diagnostics_runner import run_task
from tasks.repair_executor import execute_task
from tasks.workspace_runner import run_workspace_task


class DiagnosticTaskReceiver:
    def __init__(self, sync: SyncClient, queue: LocalQueue) -> None:
        self.sync = sync
        self.queue = queue
        self._workspace_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="workspace-task")

    def _run_workspace_task(self, task_id: str, task: dict) -> None:
        result = run_workspace_task(task)
        for attempt, delay in enumerate((0, 2, 5, 10)):
            if delay:
                time.sleep(delay)
            try:
                self.sync.submit_workspace_result(task_id, result)
                return
            except SyncTransientError as exc:
                self.sync.logger.warning("workspace result %s report attempt %s failed: %s", task_id, attempt + 1, exc)
            except (SyncAuthError, SyncRejectedError) as exc:
                self.sync.logger.warning("workspace result %s was rejected: %s", task_id, exc)
                return

    def run_once(self) -> int:
        """Flush saved results, poll tasks, and persist each result before POST."""
        completed = 0
        try:
            for execution_id, payload in self.queue.pending_repair_results():
                self.sync.submit_repair_result(execution_id, payload)
                self.queue.confirm_repair_result(execution_id)
                completed += 1
            for task_id, payload in self.queue.pending_diagnostic_results():
                self.sync.submit_diagnostic_result(task_id, payload)
                self.queue.confirm_diagnostic_result(task_id)
                completed += 1
            pending = self.sync.pending_tasks()
        except (SyncAuthError, SyncTransientError, SyncRejectedError):
            return completed

        for task in pending["diagnosticTasks"]:
            task_id = task.get("taskId")
            if not isinstance(task_id, str) or not task_id:
                continue
            result = run_task(task)
            self.queue.save_diagnostic_result(task_id, result)
            try:
                self.sync.submit_diagnostic_result(task_id, result)
            except (SyncAuthError, SyncTransientError, SyncRejectedError):
                break
            self.queue.confirm_diagnostic_result(task_id)
            completed += 1
        # Repair tasks are intentionally ignored until the separate, approved
        # repair catalog and safety gate are implemented.
        if pending["repairTasks"]:
            for task in pending["repairTasks"]:
                execution_id = task.get("executionId")
                if not isinstance(execution_id, str) or not execution_id:
                    continue
                if not self.queue.claim_repair_execution(execution_id):
                    self.sync.logger.error("Repair execution was already claimed locally; refusing to run it again.")
                    continue
                result = execute_task(task)
                if result is None:
                    self.sync.logger.warning("Repair task rejected locally; no action executed.")
                    continue
                self.queue.save_repair_result(execution_id, result)
                try:
                    self.sync.submit_repair_result(execution_id, result)
                except (SyncAuthError, SyncTransientError, SyncRejectedError):
                    break
                self.queue.confirm_repair_result(execution_id)
                completed += 1
        return completed

    def run_workspace_once(self) -> None:
        """Poll only the volatile chat-to-Agent workspace broker."""
        try:
            for task in self.sync.workspace_tasks():
                task_id = task.get("taskId")
                if isinstance(task_id, str) and task_id:
                    self._workspace_workers.submit(self._run_workspace_task, task_id, task)
        except (SyncAuthError, SyncTransientError, SyncRejectedError):
            return
