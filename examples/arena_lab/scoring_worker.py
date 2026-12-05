"""Sequential client for an isolated evaluator; only its Python imports are reused."""
import json
from queue import Empty, Queue
import subprocess
from threading import Thread


class ScoringWorker:
    def __init__(self):
        self.process = None

    def start(self, python, lab, env):
        if self.process is not None and self.process.poll() is None:
            return
        self.close()
        self.process = subprocess.Popen([python, lab / "score.py", "--serve"], env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                        text=True, encoding="utf8")
        self.replies = Queue()
        def read_replies(stream, replies):
            for line in stream:
                replies.put(line)
            replies.put(None)
        Thread(target=read_replies, args=(self.process.stdout, self.replies), daemon=True).start()

    def grade(self, folder):
        try:
            self.process.stdin.write(json.dumps(str(folder.resolve())) + "\n")
            self.process.stdin.flush()
            line = self.replies.get(timeout=180)
            if not line:
                raise RuntimeError("Scorer exited before replying")
            reply = json.loads(line)
            if reply.get("id") != folder.name or not reply.get("ok"):
                raise RuntimeError(f"Independent scoring failed; see {folder / 'scoring.log'}")
        except Empty as exc:
            self.close()
            raise TimeoutError("Independent scorer timed out") from exc
        except Exception:
            self.close()
            raise

    def close(self):
        if self.process is not None:
            self.process.kill()
            self.process.wait()
            self.process.stdin.close()
            self.process.stdout.close()
            self.process = None
