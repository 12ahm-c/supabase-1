"""Fail-closed Agent task execution and durable result retry tests."""

from storage.local_queue import LocalQueue
from sync.client import SyncTransientError
from tasks.diagnostics_runner import run_task
from tasks.receiver import DiagnosticTaskReceiver


def test_unknown_check_never_runs_or_calls_a_shell():
    result = run_task({"taskId": "task-1", "sessionId": "session-1", "checkKey": "unapproved-key", "parameters": {"command": "whoami"}})
    assert result["status"] == "unavailable"
    assert result["rawFindings"] == {}
    assert "approved local catalog" in result["errorMessage"]


def test_task_result_is_persisted_until_acknowledged():
    queue = LocalQueue(":memory:")
    task = {"taskId": "task-1", "sessionId": "session-1", "checkKey": "unknown", "parameters": {}}

    class FakeSync:
        submitted = []
        def pending_tasks(self):
            return {"diagnosticTasks": [task], "repairTasks": []}
        def submit_diagnostic_result(self, task_id, payload):
            self.submitted.append((task_id, payload))
            return {"recorded": True}

    sync = FakeSync()
    receiver = DiagnosticTaskReceiver(sync, queue)
    assert receiver.run_once() == 1
    assert sync.submitted[0][1]["status"] == "unavailable"
    assert queue.pending_diagnostic_results() == []


def test_failed_submission_remains_queued_for_retry():
    queue = LocalQueue(":memory:")
    task = {"taskId": "task-2", "sessionId": "session-2", "checkKey": "unknown", "parameters": {}}

    class FakeSync:
        def pending_tasks(self):
            return {"diagnosticTasks": [task], "repairTasks": []}
        def submit_diagnostic_result(self, _task_id, _payload):
            raise SyncTransientError("temporary transport failure")

    receiver = DiagnosticTaskReceiver(FakeSync(), queue)
    assert receiver.run_once() == 0
    assert queue.pending_diagnostic_results()[0][0] == "task-2"


def test_runner_executes_only_an_explicitly_registered_callable(monkeypatch):
    from tasks import diagnostics_runner
    monkeypatch.setitem(diagnostics_runner.APPROVED_DIAGNOSTIC_CHECKS, "fixture-approved", lambda params: {"observed": params["value"]})
    result = run_task({"sessionId": "session-3", "checkKey": "fixture-approved", "parameters": {"value": "fixture"}})
    assert result["status"] == "completed"
    assert result["rawFindings"] == {"observed": "fixture"}


def test_repair_tasks_are_never_executed_before_safety_gate():
    import logging
    queue = LocalQueue(":memory:")
    class FakeSync:
        logger = logging.getLogger("test-agent")
        def pending_tasks(self):
            return {"diagnosticTasks": [], "repairTasks": [{"executionId": "execution-1", "actionKey": "unapproved"}]}
        def submit_diagnostic_result(self, *_args):
            raise AssertionError("repair tasks must not be submitted to an executor")
    assert DiagnosticTaskReceiver(FakeSync(), queue).run_once() == 0


def test_repair_executor_requires_catalog_approval_tuple_and_verifier(monkeypatch):
    from tasks import repair_executor, verifier

    calls = []
    action = {
        "enabled": True,
        "verificationCheckKey": "fixture-verifier",
        "captureState": lambda: {"value": len(calls)},
        "execute": lambda: calls.append("ran"),
    }
    monkeypatch.setitem(verifier.APPROVED_VERIFICATION_CHECKS, "fixture-verifier", lambda before, after: "improved")
    task = {"executionId": "exec-1", "proposalId": "proposal-1", "approvalId": "approval-1", "actionKey": "fixture-action", "verificationCheckKey": "fixture-verifier"}

    assert repair_executor.execute_task(task, catalog_lookup=lambda _key: None) is None
    assert calls == []
    assert repair_executor.execute_task({**task, "verificationCheckKey": "wrong"}, catalog_lookup=lambda _key: action) is None
    assert calls == []

    result = repair_executor.execute_task(task, catalog_lookup=lambda _key: action)
    assert result["approvalId"] == "approval-1"
    assert result["executionStatus"] == "succeeded"
    assert result["verification"]["status"] == "improved"
    assert calls == ["ran"]


def test_repair_execution_claim_is_durable_and_unique():
    queue = LocalQueue(":memory:")
    assert queue.claim_repair_execution("execution-1") is True
    assert queue.claim_repair_execution("execution-1") is False
