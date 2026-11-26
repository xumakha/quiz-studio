"""Connect Quiz Studio to a ChatGPT account (through Codex CLI) and manage local conversations."""
import json
import queue
import sqlite3
import threading
import tkinter as tk
import customtkinter as ctk

import codex_video
from ui_components import BG, MUTED, box, label, button, entry, dropdown


def choose_conversation(app):
    existing = getattr(app, "chatgpt_window", None)
    if existing is not None and existing.winfo_exists():
        existing.lift()
        return existing
    window = ctk.CTkToplevel(app)
    app.chatgpt_window = window
    window.title("Kết nối ChatGPT")
    window.geometry("760x840")
    window.minsize(620, 640)
    window.configure(fg_color=BG)
    window.transient(app.winfo_toplevel())
    actions = box(window)
    actions.pack(side="bottom", fill="x", padx=24, pady=16)
    body = ctk.CTkScrollableFrame(window, fg_color=BG)
    body.pack(fill="both", expand=True, padx=14, pady=(14, 0))
    label(body, "Kết nối ChatGPT để tự tạo nội dung", 21, bold=True).pack(anchor="w", padx=10)
    label(body, "Nhập yêu cầu → ChatGPT tạo nội dung → tự điền JSON và xem trước. Dùng gói ChatGPT Plus/Pro của bạn, không cần API key.",
          12, MUTED, wraplength=650, justify="left").pack(anchor="w", padx=10, pady=(4, 14))
    model = tk.StringVar(master=window, value=app.ai_model.get())
    effort = tk.StringVar(master=window, value=app.ai_effort.get())
    status = tk.StringVar(master=window, value="Đang kiểm tra đăng nhập…")
    message, choice = tk.StringVar(master=window), tk.StringVar(master=window)
    results = queue.Queue()

    label(body, "Tài khoản ChatGPT", 12, bold=True).pack(anchor="w", padx=10)
    status_label = ctk.CTkLabel(body, textvariable=status, text_color="#25333d", wraplength=640, justify="left", anchor="w")
    status_label.pack(fill="x", padx=10, pady=(4, 6))
    login_row = box(body)
    login_row.pack(fill="x", padx=10, pady=(0, 6))
    login_button = button(login_row, "Đăng nhập ChatGPT", lambda: start("login"), symbol="settings", width=170)
    login_button.pack(side="left")
    button(login_row, "Kiểm tra lại", lambda: start("status"), symbol="check", width=120).pack(side="left", padx=(8, 0))
    label(body, f"Cần Codex CLI (một lần): {codex_video.INSTALL_HINT}. Đăng nhập mở trình duyệt; phiên đăng nhập được Codex lưu trên máy này.",
          11, MUTED, wraplength=640, justify="left").pack(anchor="w", padx=10, pady=(0, 10))

    label(body, "Model (rẻ & nhanh: gpt-6-luna · mạnh hơn: gpt-6.2-sol)", 12).pack(anchor="w", padx=10)
    entry(body, model).pack(fill="x", padx=10, pady=(4, 10))
    label(body, "Mức suy luận (thấp: rẻ & nhanh · cao: bám hướng dẫn tốt hơn, chậm và tốn hạn mức hơn)", 12).pack(anchor="w", padx=10)
    dropdown(body, effort, codex_video.EFFORTS).pack(fill="x", padx=10, pady=(4, 14))
    store = app.host.ai_store
    label(body, f"Hội thoại cố định cho tab: {app.tab_name}", 13, bold=True).pack(anchor="w", padx=10)
    selector = dropdown(body, choice, ["Chưa có hội thoại"])
    selector.pack(fill="x", padx=10, pady=(6, 8))
    choices = {}
    transcript = ctk.CTkTextbox(body, height=135, fg_color="white", text_color="#25333d", wrap="word")
    transcript.pack(fill="x", padx=10, pady=(0, 8))

    def display(*args):
        selected = choices.get(choice.get())
        if selected:  # the editor always shows the saved values of the selected conversation
            name.set(selected["name"])
            instructions.delete("1.0", "end")
            instructions.insert("1.0", selected["instructions"])
        text = "Chưa có hội thoại. Bấm Kết nối để tự tạo hội thoại cho tab này."
        if selected:
            turns = store.turns(selected["id"])
            text = "Hướng dẫn: " + (selected["instructions"] or "Chưa đặt hướng dẫn riêng.")
            text += f"\n\nĐã tạo {len(turns)} lượt nội dung."
            for turn in turns[-5:]:
                text += f"\n\nBạn: {turn['prompt']}\nAI: {json.loads(turn['source']).get('title', 'Video')}"
        transcript.configure(state="normal")
        transcript.delete("1.0", "end")
        transcript.insert("1.0", text)
        transcript.configure(state="disabled")

    def refresh(selected=None):
        choices.clear()
        choices.update({f"{index + 1}. {item['name']}": item for index, item in enumerate(store.list())})
        empty_choice = "Tự tạo hội thoại khi kết nối"
        selector.configure(values=list(choices) or [empty_choice])
        choice.set(next((name for name, item in choices.items() if item["id"] == selected), next(iter(choices), empty_choice)))

    label(body, "Tên và hướng dẫn của hội thoại", 13, bold=True).pack(anchor="w", padx=10, pady=(12, 5))
    name = tk.StringVar(master=window, value=app.tab_name)
    entry(body, name, placeholder_text="Tên hội thoại").pack(fill="x", padx=10, pady=(0, 8))
    label(body, "Hướng dẫn dùng cho mọi lượt tạo trong hội thoại này (tự lưu khi bấm Kết nối hoặc Lưu hướng dẫn)", 11,
          wraplength=640, justify="left").pack(anchor="w", padx=10)
    instructions = ctk.CTkTextbox(body, height=170, fg_color="white", text_color="#25333d", wrap="word")
    instructions.pack(fill="x", padx=10, pady=(4, 8))
    choice.trace_add("write", display)
    refresh(app.ai_conversation_id.get())

    def create():
        try:
            record = store.create(name.get(), instructions.get("1.0", "end-1c"))
            refresh(record["id"])
            message.set("Đã tạo hội thoại mới. Bấm Kết nối để dùng cho tab này.")
        except (OSError, ValueError, sqlite3.Error) as error:
            message.set(str(error))

    def save_instructions():
        selected = choices.get(choice.get())
        if selected is None:
            message.set("Chưa có hội thoại. Bấm Kết nối để tạo và lưu hướng dẫn.")
            return False
        try:
            store.update(selected["id"], name.get() or selected["name"], instructions.get("1.0", "end-1c"))
        except (OSError, ValueError, sqlite3.Error) as error:
            message.set(str(error))
            return False
        refresh(selected["id"])
        message.set("Đã lưu tên và hướng dẫn.")
        return True

    row = box(body)
    row.pack(anchor="w", padx=10, pady=(0, 10))
    button(row, "Lưu hướng dẫn", save_instructions, symbol="check", width=150).pack(side="left")
    button(row, "Tạo hội thoại mới", create, symbol="plus", width=170).pack(side="left", padx=(8, 0))

    def latest():
        selected = choices.get(choice.get())
        turns = store.turns(selected["id"]) if selected else []
        if not turns or app.busy:
            message.set("Chưa có JSON đã tạo, hoặc tab đang có tác vụ. Hãy thử lại sau.")
            return
        app.apply_generated_json(turns[-1]["source"])
        window.destroy()

    button(body, "Nạp JSON gần nhất", latest, symbol="file-json").pack(anchor="w", padx=10)
    label(body, "Hội thoại lưu riêng trong app, không xuất hiện trong lịch sử chatgpt.com. Nhiều tab có thể tạo cùng lúc, kể cả cùng hội thoại.",
          11, MUTED, wraplength=630, justify="left").pack(anchor="w", padx=10, pady=10)
    ctk.CTkLabel(actions, textvariable=message, text_color="#a46716", wraplength=650, justify="left", anchor="w").pack(fill="x", pady=(0, 10))
    buttons = box(actions)
    buttons.pack(fill="x")
    button(buttons, "Đóng", window.destroy, width=80).pack(side="left")
    state = {"logged_in": False, "pending": 0}

    def start(kind):
        if kind == "login" and str(login_button.cget("state")) == "disabled":
            return
        state["pending"] += 1
        if kind == "login":
            login_button.configure(state="disabled")
        status.set("Đang mở trình duyệt để đăng nhập ChatGPT… hoàn tất trên trình duyệt rồi quay lại đây." if kind == "login"
                   else "Đang kiểm tra đăng nhập…")

        def worker():
            try:
                if kind == "login":
                    text = codex_video.login()
                else:
                    ok, text = codex_video.login_status()
                    if not ok:
                        raise ValueError("Chưa đăng nhập ChatGPT. Bấm Đăng nhập ChatGPT.")
                results.put((kind, True, text))
            except Exception as error:
                results.put((kind, False, str(error)))

        threading.Thread(target=worker, daemon=True).start()
        app.after(100, poll)

    def poll():
        if not window.winfo_exists():
            return
        while True:
            try:
                kind, ok, text = results.get_nowait()
            except queue.Empty:
                break
            state["pending"] -= 1
            state["logged_in"] = ok
            if kind == "login":
                login_button.configure(state="normal")
            status.set(("Đã đăng nhập: " + text) if ok else text)
            if kind == "connect":
                finish(ok, text)
                if not window.winfo_exists():
                    return
        if state["pending"] > 0:
            app.after(100, poll)

    def finish(ok, text):
        connect_button.configure(state="normal")
        selector.configure(state="readonly")
        if not ok or app.busy:
            message.set(text if not ok else "Chờ tác vụ hiện tại hoàn tất rồi kết nối lại.")
            return
        try:
            selected_id = pending["id"]
            if selected_id is None:
                record = store.create(pending["name"], pending["instructions"])
                selected_id = record["id"]
            else:
                store.update(selected_id, pending["name"], pending["instructions"])
            refresh(selected_id)
        except (OSError, ValueError, sqlite3.Error) as error:
            message.set(f"Đã đăng nhập, nhưng không tạo được hội thoại: {error}")
            return
        previous = (app.ai_model.get(), app.ai_conversation_id.get(), app.ai_effort.get())
        app.ai_model.set(pending["model"])
        app.ai_effort.set(pending["effort"])
        app.ai_conversation_id.set(selected_id)
        if not app.save_user_settings():
            app.ai_model.set(previous[0])
            app.ai_conversation_id.set(previous[1])
            app.ai_effort.set(previous[2])
            message.set("Không lưu được lựa chọn hội thoại.")
            return
        app.status.configure(text="Đã kết nối ChatGPT. Nhập yêu cầu rồi bấm Tạo & điền JSON.")
        window.destroy()

    pending = {}

    def connect():
        selected = choices.get(choice.get())
        if app.busy:
            message.set("Tab đang xử lý tác vụ. Chờ tác vụ hoàn tất rồi kết nối lại.")
            return
        model_name = model.get().strip()
        if not model_name:
            message.set("Hãy nhập tên model.")
            return
        new_name = name.get().strip() or app.tab_name
        if selected is None and len(new_name) > 100:
            message.set("Tên hội thoại cần có từ 1 đến 100 ký tự.")
            return
        pending.update(id=selected["id"] if selected else None, name=new_name, effort=effort.get(),
                       instructions=instructions.get("1.0", "end-1c"), model=model_name)
        connect_button.configure(state="disabled")
        selector.configure(state="disabled")
        message.set("")
        state["pending"] += 1
        status.set("Đang kiểm tra đăng nhập…")

        def worker():
            try:
                ok, text = codex_video.login_status()
                results.put(("connect", ok, text if ok else "Chưa đăng nhập ChatGPT. Bấm Đăng nhập ChatGPT."))
            except Exception as error:
                results.put(("connect", False, str(error)))

        threading.Thread(target=worker, daemon=True).start()
        app.after(100, poll)

    connect_button = button(buttons, "Kết nối", connect, primary=True, symbol="check")
    connect_button.pack(side="right")
    window.model_variable, window.effort_variable = model, effort
    window.conversation_name, window.instructions = name, instructions
    window.create_conversation, window.connect_button = create, connect_button
    window.message_variable, window.status_variable = message, status
    window.after(100, window.lift)
    start("status")
    return window
