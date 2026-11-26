"""Generate Quiz Studio JSON through the Codex CLI signed in with a ChatGPT account."""
import copy
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import uuid
from contextlib import closing
from pathlib import Path

from content_types import REGISTRY, sample_document
from engine import Cancelled, parse_questions

DEFAULT_MODEL = "gpt-6-luna"
EFFORTS = ["low", "medium", "high"]
DEFAULT_EFFORT = "medium"
TIMEOUT_SECONDS = 300
HISTORY_TURNS = 6
INSTALL_HINT = "npm install -g @openai/codex"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class ConversationStore:
    def __init__(self, directory):
        self.path = Path(directory) / "ai_conversations.sqlite3"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS conversations (id TEXT PRIMARY KEY, name TEXT NOT NULL, instructions TEXT NOT NULL)")
            db.execute("CREATE TABLE IF NOT EXISTS turns (id INTEGER PRIMARY KEY, conversation_id TEXT NOT NULL, prompt TEXT NOT NULL, source TEXT NOT NULL, model TEXT NOT NULL)")

    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def list(self):
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("SELECT * FROM conversations ORDER BY rowid")]

    def get(self, conversation_id):
        with closing(self.connect()) as db:
            row = db.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
            if row is None:
                raise ValueError("Hãy tạo hoặc chọn một hội thoại trong Kết nối ChatGPT.")
            return dict(row)

    def create(self, name, instructions=""):
        name = name.strip()
        if not name or len(name) > 100:
            raise ValueError("Tên hội thoại cần có từ 1 đến 100 ký tự.")
        record = dict(id=uuid.uuid4().hex, name=name, instructions=instructions.strip())
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO conversations VALUES (:id, :name, :instructions)", record)
        return record

    def update(self, conversation_id, name, instructions):
        self.get(conversation_id)
        name = name.strip()
        if not name or len(name) > 100:
            raise ValueError("Tên hội thoại cần có từ 1 đến 100 ký tự.")
        with closing(self.connect()) as db, db:
            db.execute("UPDATE conversations SET name = ?, instructions = ? WHERE id = ?",
                       (name, instructions.strip(), conversation_id))

    def turns(self, conversation_id):
        self.get(conversation_id)
        with closing(self.connect()) as db:
            return [dict(row) for row in db.execute("SELECT * FROM turns WHERE conversation_id = ? ORDER BY id", (conversation_id,))]

    def append(self, conversation_id, prompt, source, model):
        self.get(conversation_id)
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO turns (conversation_id, prompt, source, model) VALUES (?, ?, ?, ?)",
                       (conversation_id, prompt, source, model))


def generation_sample(mode):
    """Include supported fields absent from the minimal editor examples."""
    document = sample_document(mode)
    if mode != "mixed":
        document["items"] = document["items"][:1]
    for item in document["items"]:
        item["thinking_seconds"] = document["settings"]["thinking_seconds"]
        kind = item["type"]
        if kind == "guess_word":
            item.setdefault("context_hint", "Gợi ý tình huống bằng tiếng Việt.")
            item.setdefault("ipa", "/ækˈtɪv.ə.ti/")
        if kind in ("fill_blank", "true_false", "error_correction", "word_order"):
            item["prompt"] = "Yêu cầu ngắn bằng tiếng Việt."
        if kind == "fill_blank":
            item["prompt"] = "Điền từ bắt đầu bằng i. Nghĩa: là."
            item["completed_sentence"] = "[en]She is a student.[/en]"
        elif kind == "error_correction":
            item["prompt"] = "Tìm và sửa 1 lỗi sai."
        elif kind == "true_false":
            item["prompt"] = "Câu sau đúng ngữ pháp hay sai?"
        elif kind == "word_order":
            item["prompt"] = "Tôi thường thức dậy."
            for token in item["tokens"]:
                token["text"] = token["text"].replace("[en]", "").replace("[/en]", "")
            item["tokens"][2]["text"] += "."
            item["explanation"] = "[en]I usually get up.[/en]"
    return document


def output_schema(mode):
    """Build the strict JSON Schema (all keys required, no extras) from registry samples."""
    def schema(value):
        if isinstance(value, dict):
            properties = {key: schema(item) for key, item in value.items()}
            return dict(type="object", properties=properties, required=list(properties), additionalProperties=False)
        if isinstance(value, list):
            return dict(type="array", items=schema(value[0]))
        if isinstance(value, bool):
            return {"type": "boolean"}
        if isinstance(value, int):
            return {"type": "integer"}
        return {"type": "string"}

    automatic = mode in (None, "auto")
    document = generation_sample("multiple_choice" if automatic else mode)
    document["caption"] = ""
    root = schema(document)
    root["properties"]["schema_version"] = {"type": "integer", "enum": [2]}
    root["properties"]["mode"] = {"type": "string", "enum": list(REGISTRY) if automatic else [mode]}
    variants = []
    for kind in (REGISTRY if automatic or mode == "mixed" else [mode]):
        item = schema(generation_sample(kind)["items"][0])
        item["properties"]["type"] = {"type": "string", "enum": [kind]}
        if kind == "multiple_choice":
            item["properties"]["answer"] = {"type": "string", "enum": list("ABCD")}
            item["properties"]["options"].update(minItems=4, maxItems=4)
        if kind == "true_false":
            # Correct statements need no correction; strict schemas require every
            # property, so represent the two shapes as separate variants.
            correct = copy.deepcopy(item)
            correct["properties"]["answer"]["enum"] = [True]
            del correct["properties"]["correction"]
            correct["required"].remove("correction")
            item["properties"]["answer"]["enum"] = [False]
            variants.append(correct)
        variants.append(item)
    root["properties"]["items"].update(minItems=1,
        items={"anyOf": variants} if len(variants) > 1 else variants[0])
    return root


def find_codex():
    found = shutil.which("codex")
    if not found and sys.platform == "win32" and os.environ.get("APPDATA"):
        candidate = Path(os.environ["APPDATA"]) / "npm" / "codex.cmd"
        found = str(candidate) if candidate.is_file() else None
    if not found:
        raise ValueError(f"Chưa cài Codex CLI. Cài Node.js rồi chạy: {INSTALL_HINT}")
    return found


def _popen(args, **kwargs):
    if sys.platform != "win32":
        kwargs["start_new_session"] = True
    return subprocess.Popen(args, creationflags=NO_WINDOW, **kwargs)


def _kill_tree(process):
    try:
        if sys.platform == "win32":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(process.pid)], creationflags=NO_WINDOW,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15)
        else:
            import signal
            os.killpg(process.pid, signal.SIGKILL)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        process.kill()
    except OSError:
        pass


def login_status():
    """Return (logged_in, text). Raises ValueError when Codex CLI is missing."""
    try:
        result = subprocess.run([find_codex(), "login", "status"], capture_output=True, text=True, encoding="utf-8",
                                errors="replace", timeout=30, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        raise ValueError("Không kiểm tra được trạng thái đăng nhập Codex CLI.") from None
    text = (result.stdout or result.stderr or "").strip()
    return result.returncode == 0, text


def login(timeout=300):
    """Open the ChatGPT sign-in page in the browser and wait for it to finish."""
    try:
        subprocess.run([find_codex(), "login"], stdin=subprocess.DEVNULL, capture_output=True,
                       timeout=timeout, creationflags=NO_WINDOW)
    except subprocess.TimeoutExpired:
        raise ValueError("Hết thời gian chờ đăng nhập. Hãy thử lại.") from None
    except OSError:
        raise ValueError("Không chạy được Codex CLI để đăng nhập.") from None
    ok, text = login_status()
    if not ok:
        raise ValueError("Chưa đăng nhập được ChatGPT. Hãy thử lại.")
    return text


def _history_text(store, conversation_id):
    turns = store.turns(conversation_id)[-HISTORY_TURNS:]
    lines = []
    for turn in turns:
        try:
            document = json.loads(turn["source"])
            title = document.get("title", "")
        except (ValueError, AttributeError):
            title = ""
            document = {}
        lines.append(f"- Yêu cầu: {turn['prompt']} → video: {title}\n"
                     + "recent_video: " + json.dumps(document, ensure_ascii=False))
    return ("Các lượt trước trong hội thoại (không lặp lại nội dung đã tạo):\n" + "\n".join(lines) + "\n\n") if lines else ""


def build_prompt(store, conversation_id, prompt, mode, channel):
    standing = store.get(conversation_id)["instructions"].strip()
    NL = chr(10)
    priority = (
        "The user's STANDING INSTRUCTIONS below are the highest priority: they decide content, tone, language, "
        "difficulty, structure, wording and style, and override every default in this prompt. Follow every point "
        "exactly. Only the JSON schema and the technical validity rules may limit them." + NL * 2) if standing else NL
    parts = [
        "You create educational videos for Quiz Studio. Return only the requested JSON document. "
        "Do not use tools or read files. Follow the schema and mode. " + priority
        + "Defaults (the standing instructions may override these): include a suitable title and posting caption; "
        "keep text short enough for a vertical video; use [en]...[/en] for English inside Vietnamese explanations; "
        "use the user's requested language and topic." + NL
        + "Technical validity rules (always apply): each item id must be unique. "
        "multiple_choice must have exactly four options and answer A/B/C/D. "
        "fill_blank must contain exactly one ___. error_correction: replace highlight.wrong exactly once with highlight.correct "
        "to get answer (ignoring [en] tags). word_order: unique token ids, answer_order contains each id once. "
        "dialogue: at least two turns, missing_turn_index is zero-based. translation language codes must be vi or en. "
        "guess_word.answer must be one English word, 2-20 ASCII letters; meaning_vi/context_hint/subject must not reveal that word." + NL
        + "items must be nonempty. Unless requested otherwise, create 10 items with 5 seconds thinking time. "
        "fill_blank: replacing ___ with answer (without [en] tags) must exactly yield completed_sentence. "
        "Return only JSON, with the posting caption in the root caption string even if the standing instructions "
        "describe a Markdown response. This is the application's import format." + NL
        + f"Current channel: {channel}. selected_mode: {mode or 'auto'}. "
        + "supported_modes: " + json.dumps(list(REGISTRY)) + ". output_format: json_only." + NL * 2]
    if standing:
        parts.append("=== STANDING INSTRUCTIONS (follow exactly) ===" + NL + standing + NL
                     + "=== END STANDING INSTRUCTIONS ===" + NL * 2)
    if mode in (None, "auto"):
        parts.append("Choose exactly one mode BEFORE writing items. The editor's current video does not select the mode. "
                     "Use the mode explicitly requested in the CURRENT request; understand negation (không ABCD excludes "
                     "multiple_choice). For revisions or requests to keep the same format, preserve the referenced mode. "
                     "For a new video with no requested format (e.g. video tiếp theo), exclude the latest recent_video's "
                     "mode if alternatives are available, then prefer less recently used modes. Respect the standing "
                     "instructions' narrower list of modes. multiple_choice is NOT the default. "
                     "All item types must equal the selected root mode; only multiple_choice uses options." + NL * 2)
        examples = {kind: generation_sample(kind)["items"][0] for kind in REGISTRY}
        parts.append("Item structures by mode (examples only, replace all content; do not copy their mode):" + NL
                     + json.dumps(examples, ensure_ascii=False) + NL * 2)
    else:
        parts.append("Example structure (replace with original content):" + NL
                     + json.dumps(generation_sample(mode), ensure_ascii=False) + NL * 2)
    parts.append(_history_text(store, conversation_id) + "Yêu cầu hiện tại: " + prompt.strip() + NL)
    if standing:
        parts.append(NL + "Before answering, check that the result obeys every point of the standing instructions." + NL)
    return "".join(parts)


def _failure(stderr, returncode):
    low = stderr.lower()
    if any(word in low for word in ("not logged in", "login", "unauthorized", "401", "auth")):
        return "Chưa đăng nhập ChatGPT hoặc phiên đã hết hạn. Mở Kết nối ChatGPT để đăng nhập lại."
    if any(word in low for word in ("usage limit", "rate limit", "quota", "429")):
        return "Gói ChatGPT đã hết hạn mức tạm thời. Hãy thử lại sau hoặc đổi model rẻ hơn."
    if "model" in low and any(word in low for word in ("not found", "not supported", "unavailable", "does not exist")):
        return "Tài khoản không dùng được model này. Hãy đổi model trong Kết nối ChatGPT."
    tail = " ".join(stderr.strip().splitlines()[-2:])[:240]
    return f"Codex CLI báo lỗi (mã {returncode}). {tail}".strip()


def generate_video(store, conversation_id, model, prompt, mode, channel, cancel, effort=DEFAULT_EFFORT, timeout=TIMEOUT_SECONDS):
    if cancel.is_set():
        raise Cancelled("Đã hủy tạo nội dung.")
    model = model.strip()
    if not model or not prompt.strip():
        raise ValueError("Hãy nhập tên model và yêu cầu tạo nội dung.")
    text = build_prompt(store, conversation_id, prompt, mode, channel)
    executable = find_codex()
    with tempfile.TemporaryDirectory(prefix="quiz-codex-") as directory:
        folder = Path(directory)
        (folder / "schema.json").write_text(json.dumps(output_schema(mode)), encoding="utf-8")
        args = [executable, "exec", "--ephemeral", "--skip-git-repo-check", "--ignore-user-config", "--ignore-rules",
                "-s", "read-only", "-m", model, "-c", f"model_reasoning_effort={effort if effort in EFFORTS else DEFAULT_EFFORT}",
                "--output-schema", str(folder / "schema.json"), "-o", str(folder / "out.json"), "-C", str(folder), "-"]
        with open(folder / "log.txt", "wb") as log:
            try:
                process = _popen(args, stdin=subprocess.PIPE, stdout=log, stderr=subprocess.STDOUT)
            except OSError:
                raise ValueError("Không chạy được Codex CLI. Kiểm tra cài đặt rồi thử lại.") from None
            try:
                try:
                    process.stdin.write(text.encode("utf-8"))
                    process.stdin.close()
                except OSError:
                    pass
                deadline = time.monotonic() + timeout
                while process.poll() is None:
                    if cancel.is_set():
                        raise Cancelled("Đã hủy tạo nội dung.")
                    if time.monotonic() > deadline:
                        raise ValueError("Codex CLI xử lý quá lâu. Hãy yêu cầu ít câu hơn rồi thử lại.")
                    time.sleep(0.2)
            except BaseException:
                _kill_tree(process)
                raise
        log_text = (folder / "log.txt").read_text(encoding="utf-8", errors="replace")
        if process.returncode != 0:
            raise ValueError(_failure(log_text, process.returncode))
        try:
            source = (folder / "out.json").read_text(encoding="utf-8")
        except OSError:
            raise ValueError("Codex không trả nội dung. Hãy thử lại.") from None
    try:
        document = json.loads(source)
        parse_questions(source)
        if mode not in (None, "auto") and document.get("mode") != mode:
            raise ValueError("Dạng video không khớp lựa chọn.")
    except (ValueError, TypeError, KeyError) as error:
        raise ValueError(f"JSON do AI tạo chưa hợp lệ: {error}. Nội dung hiện tại được giữ nguyên.") from None
    source = json.dumps(document, ensure_ascii=False, indent=2)
    if cancel.is_set():
        raise Cancelled("Đã hủy tạo nội dung.")
    store.append(conversation_id, prompt.strip(), source, model)
    return source
