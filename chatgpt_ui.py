"""Connect a tab to a ChatGPT account (through Codex CLI) and edit that tab's own prompt."""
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
    window.geometry("760x820")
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
    message = tk.StringVar(master=window)
    results = queue.Queue()
    store = app.host.ai_store

    label(body, "Tài khoản ChatGPT", 12, bold=True).pack(anchor="w", padx=10)
    ctk.CTkLabel(body, textvariable=status, text_color="#25333d", wraplength=640, justify="left",
                 anchor="w").pack(fill="x", padx=10, pady=(4, 6))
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

    label(body, f"Prompt riêng của tab: {app.tab_name}", 13, bold=True).pack(anchor="w", padx=10)
    label(body, "Chỉ tab này dùng prompt này; đổi ở đây không ảnh hưởng tab khác. Áp dụng cho mọi lượt tạo của tab "
                "(tự lưu khi bấm Kết nối hoặc Lưu prompt).", 11, MUTED, wraplength=640, justify="left").pack(anchor="w", padx=10, pady=(0, 4))
    instructions = ctk.CTkTextbox(body, height=190, fg_color="white", text_color="#25333d", wrap="word")
    instructions.pack(fill="x", padx=10, pady=(0, 8))
    conversation_id = app.host.own_conversation(app)
    if conversation_id:
        instructions.insert("1.0", store.get(conversation_id)["instructions"])

    def commit():
        """Save this tab's prompt, creating the tab's own conversation on first use."""
        text = instructions.get("1.0", "end-1c")
        current = app.host.own_conversation(app)
        if current:
            store.update(current, app.tab_name, text)
        else:
            app.ai_conversation_id.set(store.create(app.tab_name, text)["id"])
        return app.ai_conversation_id.get()

    def save_prompt():
        try:
            commit()
        except (OSError, ValueError, sqlite3.Error) as error:
            message.set(str(error))
            return False
        message.set("Đã lưu prompt riêng của tab này.")
        show_history()
        return True

    button(body, "Lưu prompt", save_prompt, symbol="check", width=140).pack(anchor="w", padx=10, pady=(0, 12))

    label(body, "Lịch sử tạo nội dung của tab", 13, bold=True).pack(anchor="w", padx=10)
    transcript = ctk.CTkTextbox(body, height=120, fg_color="white", text_color="#25333d", wrap="word")
    transcript.pack(fill="x", padx=10, pady=(4, 8))

    def show_history():
        current = app.ai_conversation_id.get()
        text = "Chưa có lượt tạo nào."
        try:
            turns = store.turns(current) if current else []
            if turns:
                text = f"Đã tạo {len(turns)} lượt nội dung."
                for turn in turns[-5:]:
                    text += f"\n\nBạn: {turn['prompt']}\nAI: {json.loads(turn['source']).get('title', 'Video')}"
        except (ValueError, sqlite3.Error):
            pass
        transcript.configure(state="normal")
        transcript.delete("1.0", "end")
        transcript.insert("1.0", text)
        transcript.configure(state="disabled")

    show_history()

    def latest():
        current = app.ai_conversation_id.get()
        turns = store.turns(current) if current else []
        if not turns or app.busy:
            message.set("Chưa có JSON đã tạo, hoặc tab đang có tác vụ. Hãy thử lại sau.")
            return
        app.apply_generated_json(turns[-1]["source"])
        window.destroy()

    button(body, "Nạp JSON gần nhất", latest, symbol="file-json").pack(anchor="w", padx=10, pady=(0, 10))
    label(body, "Prompt và lịch sử lưu riêng trong app, không xuất hiện trong chatgpt.com. Nhiều tab có thể tạo cùng lúc.",
          11, MUTED, wraplength=630, justify="left").pack(anchor="w", padx=10, pady=(0, 10))
    ctk.CTkLabel(actions, textvariable=message, text_color="#a46716", wraplength=650, justify="left", anchor="w").pack(fill="x", pady=(0, 10))
    buttons = box(actions)
    buttons.pack(fill="x")
    button(buttons, "Đóng", window.destroy, width=80).pack(side="left")
    state = {"pending": 0}
    pending = {}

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
        if not ok or app.busy:
            message.set(text if not ok else "Chờ tác vụ hiện tại hoàn tất rồi kết nối lại.")
            return
        previous = (app.ai_model.get(), app.ai_effort.get())
        try:
            commit()
        except (OSError, ValueError, sqlite3.Error) as error:
            message.set(f"Đã đăng nhập, nhưng không lưu được prompt: {error}")
            return
        app.ai_model.set(pending["model"])
        app.ai_effort.set(pending["effort"])
        if not app.save_user_settings():
            app.ai_model.set(previous[0])
            app.ai_effort.set(previous[1])
            message.set("Không lưu được cài đặt.")
            return
        app.status.configure(text="Đã kết nối ChatGPT. Nhập yêu cầu rồi bấm Tạo & điền JSON.")
        window.destroy()

    def connect():
        if app.busy:
            message.set("Tab đang xử lý tác vụ. Chờ tác vụ hoàn tất rồi kết nối lại.")
            return
        model_name = model.get().strip()
        if not model_name:
            message.set("Hãy nhập tên model.")
            return
        pending.update(model=model_name, effort=effort.get())
        connect_button.configure(state="disabled")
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
    window.instructions, window.connect_button = instructions, connect_button
    window.message_variable, window.status_variable = message, status
    window.save_prompt = save_prompt
    window.after(100, window.lift)
    start("status")
    return window
