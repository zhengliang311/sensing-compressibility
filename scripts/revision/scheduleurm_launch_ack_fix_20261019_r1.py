"""Exact source edits for the observed launch-ACK timeout duplicate dispatch.

This module does not install or reload anything. The root operator applies the
four reviewed modules after preserving the original installed sources.
"""

EDITS = {
    "scheduler_backend/local_launch.py": [
        (
            '    def release_and_fail(message: str) -> tuple[bool, str]:\n'
            '        if claim_record:\n'
            '            try:\n'
            '                deps.release_task_claims_and_intents(task)\n'
            '            except Exception:\n'
            '                pass\n'
            '        return False, message\n',
            '    def launch_uncertain(message: str) -> tuple[bool, str]:\n'
            '        # Once the launch request is sent, a missing acknowledgement\n'
            '        # cannot prove that the remote child did not start. Keep its\n'
            '        # original lease and resource claim for read-only recovery.\n'
            '        return False, f"LAUNCH_UNCERTAIN: {message}"\n',
        ),
        ('return release_and_fail(', 'return launch_uncertain('),
        (
            '    env_prefix = _env_prefix(task, deps, launch_token=status_token)\n',
            '    task["exit_status_path"] = status_path\n'
            '    task["exit_status_token"] = status_token\n'
            '    task["log_path"] = log_path\n'
            '    env_prefix = _env_prefix(task, deps, launch_token=status_token)\n',
        ),
    ],
    "scheduler_launch/result.py": [
        (
            '    if not ok:\n        if transport_waiting(msg):',
            '    if not ok:\n'
            '        if isinstance(msg, str) and msg.startswith("LAUNCH_UNCERTAIN:"):\n'
            '            task["status"] = "launching"\n'
            '            task["launch_ack_uncertain"] = True\n'
            '            task["last_block_reason"] = msg\n'
            '            events.append({"type": "launch_ack_uncertain",\n'
            '                           "task_id": task["id"], "task": task,\n'
            '                           "reason": msg})\n'
            '            return False\n'
            '        if transport_waiting(msg):',
        ),
        (
            '    task.pop("launch_fail_count", None)\n',
            '    task.pop("launch_ack_uncertain", None)\n'
            '    task.pop("launch_fail_count", None)\n',
        ),
    ],
    "scheduler_launch/recovery.py": [
        (
            '    task["orphan_recovered_from_status"] = "launching_exit_sentinel"\n',
            '    task["orphan_recovered_from_status"] = "launching_exit_sentinel"\n'
            '    task.pop("launch_ack_uncertain", None)\n',
        ),
        (
            '                if deps.adopt_live_pid_rows(task, node, rows, "launching"):\n',
            '                if deps.adopt_live_pid_rows(task, node, rows, "launching"):\n'
            '                    task.pop("launch_ack_uncertain", None)\n',
        ),
        (
            '            if deps.try_recover_orphan_local_task(task, node):\n                continue\n',
            '            if deps.try_recover_orphan_local_task(task, node):\n'
            '                task.pop("launch_ack_uncertain", None)\n'
            '                continue\n',
        ),
        (
            '            if deps.try_finalize_terminal_local_task(task, node, state):\n                continue\n',
            '            if deps.try_finalize_terminal_local_task(task, node, state):\n'
            '                task.pop("launch_ack_uncertain", None)\n'
            '                continue\n',
        ),
        (
            '            age = commit_now - (task.get("launching_started_at") or commit_now)\n',
            '            if task.get("launch_ack_uncertain"):\n'
            '                task["last_block_reason"] = (\n'
            '                    "Launch acknowledgement uncertain; original node/token "\n'
            '                    "retained. No matching live process or exit sentinel "\n'
            '                    "was observed; manual reconciliation required"\n'
            '                )\n'
            '                deferred += 1\n'
            '                changed += 1\n'
            '                continue\n\n'
            '            age = commit_now - (task.get("launching_started_at") or commit_now)\n',
        ),
        (
            '        if node and deps.claim_enabled_for(node):\n',
            '        if task.get("launch_ack_uncertain"):\n'
            '            # The legacy probe returns False for missing evidence as\n'
            '            # well as failed transport; neither permits a fresh launch.\n'
            '            continue\n\n'
            '        if node and deps.claim_enabled_for(node):\n',
        ),
    ],
    "scheduler_launch/commit.py": [
        (
            'def _record_post_launch_snapshot(task: dict, tid: str, intent: dict, commit_events: list) -> None:\n',
            'def _retain_uncertain_launch_metadata(task: dict, launched_task: dict, msg: str) -> None:\n'
            '    if str(msg).startswith("LAUNCH_UNCERTAIN:"):\n'
            '        for key in ("exit_status_path", "exit_status_token", "log_path"):\n'
            '            if key in launched_task:\n'
            '                task[key] = launched_task[key]\n\n\n'
            'def _record_post_launch_snapshot(task: dict, tid: str, intent: dict, commit_events: list) -> None:\n',
        ),
        (
            '        else:\n            deps.apply_launch_result_to_task(task, False, msg, commit_events)\n',
            '        else:\n'
            '            _retain_uncertain_launch_metadata(task, launched_task, msg)\n'
            '            deps.apply_launch_result_to_task(task, False, msg, commit_events)\n',
        ),
        (
            '            else:\n                deps.apply_launch_result_to_task(task, False, msg, commit_events)\n',
            '            else:\n'
            '                _retain_uncertain_launch_metadata(task, launched_task, msg)\n'
            '                deps.apply_launch_result_to_task(task, False, msg, commit_events)\n',
        ),
    ],
}


def patched_source(relative_path: str, source: str) -> str:
    for before, after in EDITS[relative_path]:
        expected = 3 if before == "return release_and_fail(" else 1
        if source.count(before) != expected:
            raise ValueError(f"Source changed: {relative_path}: expected {expected} occurrences")
        source = source.replace(before, after)
    return source
