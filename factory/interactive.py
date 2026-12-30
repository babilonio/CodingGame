"""Deadline-bound line protocols over POSIX pipes, for trusted local programs."""
from dataclasses import dataclass
import os
from selectors import DefaultSelector, EVENT_READ, EVENT_WRITE
import signal
import subprocess
from time import monotonic


class InteractionError(RuntimeError):
    """The program failed to complete the current exchange."""


@dataclass
class Reply:
    lines: list[str]
    elapsed_ms: float


def _positive_line_count(value, message="Expected positive line count and timeouts"):
    if type(value) is not int or value < 1:
        raise ValueError(message)
    return value


def interact(command, requests, *, lines, first_timeout, turn_timeout,
             shutdown_timeout=1.0, output_limit=4096, stderr_limit=1 << 20):
    """Send one UTF-8 request at a time. Return only complete, flushed replies.

    ``lines`` may be a positive integer or a callable ``(turn_index, request) -> int``.
    Durations are seconds. The first clock includes process launch. Each exchange
    includes pipe writes and reads. Bound stdout per reply and stderr per session.
    Close stdin after the last reply and check for a clean exit with no extra data.
    """
    if min(first_timeout, turn_timeout, shutdown_timeout) <= 0:
        raise ValueError("Expected positive line count and timeouts")
    line_fn = lines if callable(lines) else None
    if line_fn is None:
        _positive_line_count(lines)
    launch = monotonic()
    with DefaultSelector() as selector, subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        bufsize=0, start_new_session=True,
    ) as process:
        try:
            for stream in (process.stdin, process.stdout, process.stderr):
                os.set_blocking(stream.fileno(), False)
            selector.register(process.stdout, EVENT_READ)
            selector.register(process.stderr, EVENT_READ)
            replies = []
            for index, request in enumerate(requests):
                expected = (
                    _positive_line_count(
                        line_fn(index, request),
                        f"turn {index}: expected positive line count",
                    )
                    if line_fn is not None
                    else lines
                )
                payload = request.encode()
                if not payload:
                    raise ValueError("Empty request")
                start = launch if index == 0 else monotonic()
                timeout = first_timeout if index == 0 else turn_timeout
                if process.stdout.closed:
                    raise InteractionError(f"turn {index}: program exited before request")
                selector.register(process.stdin, EVENT_WRITE)
                try:
                    output, stderr_limit = _exchange(
                        selector, process, payload, expected, start + timeout,
                        output_limit, stderr_limit)
                    elapsed = (monotonic() - start) * 1000
                    decoded = [line.removesuffix(b'\r').decode() for line in output.split(b'\n')[:-1]]
                except UnicodeDecodeError as exc:
                    raise InteractionError(f"turn {index}: invalid UTF-8") from exc
                except InteractionError as exc:
                    raise InteractionError(f"turn {index}: {exc}") from exc
                replies.append(Reply(decoded, elapsed))
            process.stdin.close()
            deadline = monotonic() + shutdown_timeout
            _exchange(selector, process, b'', 0, deadline, output_limit, stderr_limit)
            try:
                status = process.wait(timeout=max(0, deadline - monotonic()))
            except subprocess.TimeoutExpired as exc:
                raise InteractionError("Shutdown deadline exceeded") from exc
            if status:
                raise InteractionError(f"Program exited with status {status}")
            return replies
        finally:
            # Descendants may keep a pipe open even after the program exits.
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass


def _exchange(selector, process, payload, lines, deadline, limit, stderr_left):
    """Pump all pipes concurrently. Zero lines means drain until EOF."""
    pending = memoryview(payload)
    output = bytearray()
    while selector.get_map():
        remaining = deadline - monotonic()
        if remaining <= 0:
            raise InteractionError("Response deadline exceeded" if lines else "Shutdown deadline exceeded")
        for key, _ in selector.select(remaining):
            stream = key.fileobj
            if stream is process.stdin:
                try:
                    written = stream.write(pending)
                except BrokenPipeError as exc:
                    raise InteractionError("Program exited during input") from exc
                if written:
                    pending = pending[written:]
                if not pending:
                    selector.unregister(stream)
                continue

            chunk = stream.read(65536)
            if chunk is None:
                continue
            if not chunk:
                selector.unregister(stream)
                stream.close()
                if stream is process.stdout and lines:
                    raise InteractionError("Program exited with incomplete response")
            elif stream is process.stderr:
                stderr_left -= len(chunk)
                if stderr_left < 0:
                    raise InteractionError("Program exceeded stderr limit")
            else:
                output.extend(chunk)
                if len(output) > limit:
                    raise InteractionError("Program exceeded output limit")
                received = output.count(b'\n')
                if received < lines:
                    continue
                if not lines or received > lines or not output.endswith(b'\n'):
                    raise InteractionError("Program sent extra output")
                if pending:
                    raise InteractionError("Program replied before request was sent")
                if monotonic() > deadline:
                    raise InteractionError("Response deadline exceeded")
                return output, stderr_left
    return output, stderr_left
