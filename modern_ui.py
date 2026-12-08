"""Rounded desktop workspace following the supplied Lovable visual design."""
import tkinter as tk
from tkinter import ttk
import customtkinter as ctk
from engine import VOICES
from video_themes import TEMPLATES
from icons import icon, IconTabs
from preferences import USER_DEFAULTS

from ui_components import BG, INK, MUTED, LINE, box, label, button as standard_button, dropdown


def build_ui(app, saved):
    ACCENT = "#4471FD" if app.profile_id == "dmv-prep" else "#218c7c"
    def button(parent, text, command, **kwargs):
        control = standard_button(parent, text, command, **kwargs)
        if kwargs.get("primary") and app.profile_id == "dmv-prep":
            control.configure(fg_color=ACCENT, hover_color="#315CDE")
        return control
    ctk.set_appearance_mode("light")
    ctk.set_widget_scaling(1)
    app.configure(bg=BG)
    style = ttk.Style(app)
    style.theme_use("clam")
    progress_style = "DMV.Horizontal.TProgressbar" if app.profile_id == "dmv-prep" else "Horizontal.TProgressbar"
    style.configure("TLabel", background="white", foreground=INK, font=("Segoe UI", 9))
    style.configure(progress_style, background=ACCENT, troughcolor="#edf2f4", borderwidth=0, thickness=5)
    style.configure("Treeview", background="white", fieldbackground="white", foreground=INK, rowheight=38, font=("Segoe UI", 10), borderwidth=0)
    style.configure("Treeview.Heading", background=BG, foreground=MUTED, font=("Segoe UI", 9, "bold"), relief="flat")
    style.map("Treeview", background=[("selected", "#e7f5f1")], foreground=[("selected", "#218c7c")])

    def divider(parent):
        box(parent, LINE, height=1, corner_radius=0).pack(fill="x", pady=10)

    def section(parent, text):
        label(parent, text.upper(), 10, MUTED, True).pack(anchor="w", pady=(14, 6))

    def combo(parent, text, variable, values):
        label(parent, text, 12).pack(anchor="w", pady=(9, 6))
        dropdown(parent, variable, values).pack(fill="x")

    def slider(parent, text, variable, low, high, suffix=""):
        label(parent, text, 12).pack(anchor="w", pady=(14, 5))
        row = box(parent)
        row.pack(fill="x", pady=(0, 6))
        control = ctk.CTkSlider(row, from_=low, to=high, number_of_steps=high-low, variable=variable,
            height=18, fg_color="#e7edef", progress_color=ACCENT, button_color=ACCENT, button_hover_color="#166c60")
        control.pack(side="left", fill="x", expand=True, padx=(0, 10))
        value = label(row, f"{variable.get()}{suffix}", 11, MUTED, width=48, fg_color=BG, corner_radius=5)
        value.pack(side="right")
        variable.trace_add("write", lambda *args: value.configure(text=f"{variable.get()}{suffix}"))

    def toggle(parent, text, variable, command=None):
        ctk.CTkSwitch(parent, text=text, variable=variable, command=command, font=("Segoe UI", 11),
            text_color=INK, progress_color=ACCENT, fg_color="#dfe5e9", button_color="white",
            button_hover_color="#f7fbfa", switch_width=32, switch_height=18).pack(anchor="w", pady=9)

    app.voice = tk.StringVar(master=app, value="Việt • Google (HTTP)")
    app.en_voice = tk.StringVar(master=app, value="English • Google (HTTP)")
    app.dialogue_voice_a = tk.StringVar(master=app)
    app.dialogue_voice_b = tk.StringVar(master=app)
    app.rate, app.pitch, app.countdown = tk.IntVar(master=app, value=0), tk.IntVar(master=app, value=0), tk.IntVar(master=app, value=5)
    app.resolution = tk.StringVar(master=app, value="1080 × 1920")
    app.video_template = tk.StringVar(master=app, value="Tự động theo môn học")
    app.brand = tk.StringVar(master=app, value="QUIZ STUDIO")
    app.ending_text = tk.StringVar(master=app)
    app.export_folder = tk.StringVar(master=app)
    app.ai_model = tk.StringVar(master=app)
    app.ai_effort = tk.StringVar(master=app)
    app.ai_conversation_id = tk.StringVar(master=app)
    app.ai_prompt = tk.StringVar(master=app)
    app.watermark_enabled = tk.BooleanVar(master=app, value=True)
    app.logo_watermark_enabled = tk.BooleanVar(master=app, value=True)
    app.left_logo_enabled = tk.BooleanVar(master=app, value=True)
    app.right_chibi_enabled = tk.BooleanVar(master=app, value=True)
    app.read_options, app.speech = tk.BooleanVar(master=app, value=True), tk.BooleanVar(master=app, value=True)
    app.read_explanation = tk.BooleanVar(master=app, value=True)
    app.music_volume = tk.IntVar(master=app, value=12)
    app.background_dim = tk.IntVar(master=app, value=saved["background_dim"])
    app.selected, app.reveal = tk.IntVar(master=app, value=1), tk.BooleanVar(master=app, value=False)
    for name, default in USER_DEFAULTS.items():
        getattr(app, name).set(saved.get(name, default))

    header = box(app, "white", corner_radius=0, height=76)
    header.pack(fill="x")
    header.pack_propagate(False)
    ctk.CTkLabel(header,text="",image=icon("audio","white",24),width=40,height=40,fg_color=ACCENT,corner_radius=10).pack(side="left",padx=(28,12))
    identity = box(header)
    identity.pack(side="left")
    label(identity, app.tab_name, 20, bold=True).pack(anchor="w")
    workspace_caption = label(identity, "", 10, MUTED)
    workspace_caption.pack(anchor="w")
    def update_workspace_caption(*args):
        theme = TEMPLATES[app.video_template.get()]
        workspace_caption.configure(text={"exam": "Exam & certification practice · Test your knowledge",
            "dmv": "DMV practice · Road signs & rules of the road",
            "military": "ASVAB & military preparation · Train for test day",
            "tech": "Computing & technology · Certification practice",
            "english": "Một chút English · Học ngôn ngữ mỗi ngày"}.get(theme, "Không gian sáng tạo video trắc nghiệm"))
    app.video_template.trace_add("write", update_workspace_caption)
    update_workspace_caption()
    label(header, "DESKTOP", 9, MUTED, fg_color=BG, corner_radius=4, width=68, height=22).pack(side="left", padx=16)
    breadcrumb = box(header)
    breadcrumb.pack(side="left", padx=20)
    ctk.CTkLabel(breadcrumb,text="Dự án của tôi",image=icon("folder",MUTED,15),compound="left",font=("Segoe UI",11),text_color=MUTED).pack(side="left")
    ctk.CTkLabel(breadcrumb,text="",image=icon("right",MUTED,13),width=25).pack(side="left")
    label(breadcrumb,"Trình biên tập",11,MUTED).pack(side="left")
    app.export_button = button(header, "Xuất video", app.export, primary=True, symbol="film", width=138)
    app.export_button.pack(side="right", padx=(10, 28))
    button(header, "Lưu JSON", app.save_json, symbol="save", width=110).pack(side="right")

    export_location = box(app, "white", corner_radius=8, border_width=1, border_color=LINE)
    export_location.pack(fill="x", padx=28, pady=(12, 0))
    location_row = box(export_location)
    location_row.pack(fill="x", padx=14, pady=(10, 4))
    label(location_row, "Thư mục xuất của tab", 12, bold=True).pack(side="left", padx=(0, 12))
    app.choose_export_folder_button = button(location_row, "Chọn thư mục", app.choose_export_folder,
                                             symbol="folder", width=140)
    app.choose_export_folder_button.pack(side="right", padx=(12, 0))
    app.export_folder_entry = ctk.CTkEntry(location_row, textvariable=app.export_folder, state="readonly",
        height=36, corner_radius=6, fg_color=BG, border_color=LINE, text_color=INK, font=("Segoe UI", 11))
    app.export_folder_entry.pack(fill="x", expand=True)
    folder_hint = label(export_location, "", 10, MUTED)
    folder_hint.pack(anchor="w", padx=14, pady=(0, 8))
    def update_folder_hint(*args):
        folder_hint.configure(text="Tự lưu vào thư mục con ngày-tháng, ví dụ 8-12. Thư mục đã có sẽ được dùng tiếp."
            if app.export_folder.get() else "Chưa chọn thư mục. Chọn một lần để những lần xuất sau tự lưu theo ngày.")
    app.export_folder.trace_add("write", update_folder_hint)
    update_folder_hint()

    footer = box(app, "white", corner_radius=0)
    footer.pack(side="bottom", fill="x")
    foot = box(footer)
    foot.pack(fill="x", padx=28, pady=12)
    app.folder_button = button(foot, "Mở trong thư mục", app.open_output_folder, symbol="folder", width=166, state="disabled")
    app.folder_button.pack(side="right", padx=(12, 0))
    button(foot, "Hủy tác vụ", app.cancel_job, symbol="x", width=112).pack(side="right", padx=(12, 0))
    app.progress_label = ttk.Label(foot, text="0%", width=6)
    app.progress_label.pack(side="right", padx=12)
    area = box(foot)
    area.pack(fill="both", expand=True)
    app.status = ttk.Label(area, text="Sẵn sàng tạo video", foreground=MUTED, wraplength=770)
    app.status.pack(anchor="w", pady=(0, 7))
    app.progress = ttk.Progressbar(area, mode="determinate", maximum=100, style=progress_style)
    app.progress.pack(fill="x")

    workspace = box(app)
    workspace.pack(fill="both", expand=True, padx=28, pady=(12, 22))
    workspace.columnconfigure(0, minsize=282)
    workspace.columnconfigure(1, weight=1, minsize=380)
    workspace.columnconfigure(2, minsize=290)
    workspace.rowconfigure(0, weight=1)

    def panel(column, title, symbol, caption=""):
        card = box(workspace, "white", corner_radius=10, border_width=1, border_color=LINE)
        card.grid(row=0, column=column, sticky="nsew", padx=(0 if column==0 else 18, 0))
        heading = box(card)
        card.heading = heading
        heading.pack(fill="x", padx=18, pady=(15, 12))
        ctk.CTkLabel(heading,text="",image=icon(symbol,MUTED,18),width=18,height=20).pack(side="left",padx=(0,9))
        label(heading, title, 14, bold=True).pack(side="left")
        if caption:
            label(heading, caption, 10, MUTED, fg_color=BG, corner_radius=4, width=45).pack(side="right")
        box(card, LINE, height=1, corner_radius=0).pack(fill="x", padx=1)
        return card

    left = panel(0, "Tùy chỉnh video", "settings")
    tabs = IconTabs(left, fg_color="white", corner_radius=8, height=100,
        segmented_button_fg_color=BG, segmented_button_selected_color="#e7f5f1",
        segmented_button_selected_hover_color="#dcefe9", segmented_button_unselected_color=BG,
        segmented_button_unselected_hover_color="#edf2f4", text_color=ACCENT)
    tabs.pack(fill="both", expand=True, padx=12, pady=(5, 12))
    def tab(name):
        parent = tabs.add(name)
        inner = ctk.CTkScrollableFrame(parent, fg_color="white", corner_radius=0, width=232,
            scrollbar_button_color="#dbe3e7", scrollbar_button_hover_color="#b8ccc8")
        inner.pack(fill="both", expand=True)
        return inner
    voice, background, video = tab("Giọng đọc"), tab("Nền"), tab("Video")
    section(voice, "Giọng đọc & ngôn ngữ")
    button(voice, "VoiceStudio…", app.open_voice_studio, symbol="settings", primary=True).pack(fill="x", pady=(4, 8))
    app.voice_studio_summary = label(voice, (
        f"Đang dùng VoiceStudio · {app.voice_studio_config['engine']}" if app.voice_studio_config["enabled"]
        else "Đang dùng giọng Google / Edge"), 10, MUTED, wraplength=220)
    app.voice_studio_summary.pack(anchor="w", pady=(0, 6))
    combo(voice, "Giọng đọc chính", app.voice, list(VOICES))
    combo(voice, "Giọng cho đoạn tiếng Anh", app.en_voice, [k for k,v in VOICES.items() if v.startswith("en") or v=="google:en"])
    english_voices = [k for k, v in VOICES.items() if v.startswith("en") or v == "google:en"]
    dialogue_voices = box(voice, BG, corner_radius=8, border_width=1, border_color=LINE)
    dialogue_voices.pack(fill="x", pady=(16, 4))
    label(dialogue_voices, "GIỌNG HỘI THOẠI", 10, MUTED, True).pack(anchor="w", padx=12, pady=(12, 2))
    for character, variable in (("A", app.dialogue_voice_a), ("B", app.dialogue_voice_b)):
        speaker = box(dialogue_voices)
        speaker.pack(fill="x", padx=12, pady=(10, 6))
        label(speaker, character, 11, ACCENT, True, fg_color="#e7f5f1", corner_radius=5, width=24, height=24, anchor="center").pack(side="left", padx=(0, 8))
        label(speaker, f"Nhân vật {character}", 12).pack(side="left")
        dropdown(dialogue_voices, variable, english_voices).pack(fill="x", padx=12)
    label(dialogue_voices, "Chọn hai giọng khác nhau cho A và B.", 10, MUTED, wraplength=205, justify="left").pack(anchor="w", padx=12, pady=(8, 12))
    slider(voice, "Tốc độ giọng đọc", app.rate, -50, 100, "%")
    slider(voice, "Cao độ", app.pitch, -50, 50)
    button(voice, "Nghe thử giọng đọc", app.voice_preview, symbol="speaker").pack(fill="x", pady=14)
    divider(voice)
    section(voice, "Cách đọc nội dung")
    toggle(voice, "Đọc các lựa chọn A, B, C…", app.read_options)
    toggle(voice, "Đọc giải thích đáp án", app.read_explanation)
    toggle(voice, "Tạo giọng đọc cho video", app.speech)
    label(voice, "Giọng online cần kết nối Internet.", 10, MUTED).pack(anchor="w", pady=5)
    divider(voice)
    section(voice, "Thời gian câu hỏi")
    slider(voice, "Thời gian suy nghĩ", app.countdown, 1, 30, "s")
    label(voice, "Nếu JSON có thinking_seconds, thời gian trong JSON được ưu tiên (từng câu → toàn bài → thanh này).", 10, MUTED, wraplength=220, justify="left").pack(anchor="w", pady=5)
    section(background, "Ảnh / video nền")
    upload = box(background, BG, border_width=1, border_color=LINE, corner_radius=8)
    upload.pack(fill="x", pady=10)
    ctk.CTkLabel(upload,text="",image=icon("image",MUTED,32),height=40).pack(pady=(16,4))
    label(upload, "Ảnh hoặc video của bạn", 12, MUTED).pack()
    button(upload, "Chọn ảnh / video nền", lambda: app.choose_media("background"),symbol="image").pack(fill="x", padx=16, pady=16)
    label(background, "Nền được tự lưu. Video tự lặp, tắt tiếng gốc và chạy ngay trong khung xem trước.", 10, MUTED, wraplength=220).pack(anchor="w", pady=5)
    section(background, "Thư viện nền đã tải lên")
    app.background_library_boxes = {}
    for kind, caption in (("images", "Ảnh nền đã lưu"), ("videos", "Video nền đã lưu")):
        label(background, caption, 11, MUTED).pack(anchor="w", pady=(8, 4))
        picker = ttk.Combobox(background, state="readonly", width=24)
        picker.pack(fill="x")
        app.background_library_boxes[kind] = picker
        button(background, "Dùng ảnh này" if kind == "images" else "Dùng video này",
               lambda selected_kind=kind: app.choose_saved_background(selected_kind)).pack(fill="x", pady=5)
        button(background, "Mở thư mục ảnh" if kind == "images" else "Mở thư mục video",
               lambda selected_kind=kind: app.open_background_library_folder(selected_kind), symbol="folder").pack(fill="x", pady=(0, 5))
    button(background, "Làm mới thư viện", app.refresh_background_library).pack(fill="x", pady=5)
    label(background, "Bỏ nền chỉ bỏ lựa chọn hiện tại; các nền đã tải lên vẫn được giữ trong thư viện.",
          10, MUTED, wraplength=220).pack(anchor="w", pady=5)
    app.refresh_background_library()
    slider(background, "Làm tối nền", app.background_dim, 0, 70, "%")
    divider(background)
    section(background, "Nhạc nền")
    button(background, "Chọn nhạc nền", lambda: app.choose_media("music"),symbol="music").pack(fill="x", pady=10)
    label(background, "Nhạc được sao chép và tự lưu cho lần mở sau.", 10, MUTED, wraplength=220).pack(anchor="w", pady=5)
    slider(background, "Âm lượng nhạc", app.music_volume, 0, 100, "%")
    app.media_label = ttk.Label(background, wraplength=220, foreground=MUTED)
    app.media_label.pack(anchor="w", pady=12)
    app.update_media_label()
    button(background, "Bỏ nền / nhạc nền", app.clear_media,symbol="x").pack(fill="x", pady=10)
    section(video, "Thông tin video")
    combo(video, "Giao diện cho toàn bộ video", app.video_template, list(TEMPLATES))
    label(video, "Mỗi video chỉ dùng một giao diện.\nTự động chọn theo môn của câu đầu tiên; bạn có thể đổi mẫu tại đây.", 10, MUTED, wraplength=220).pack(anchor="w", pady=8)
    toggle(video, "Hiện watermark ở đáy video", app.watermark_enabled, app.update_watermark)
    label(video, "Chữ watermark", 12).pack(anchor="w", pady=(12, 6))
    app.watermark_entry = ctk.CTkEntry(video, textvariable=app.brand, height=36, corner_radius=6,
        fg_color="white", text_color=INK, border_color=LINE, font=("Segoe UI", 12))
    app.watermark_entry.pack(fill="x")
    label(video, "Tắt để ẩn chữ watermark và logo nhỏ bên dưới.", 10, MUTED, wraplength=220).pack(anchor="w", pady=10)
    divider(video)
    app.branding_labels = {}
    app.branding_library_boxes = {}
    for kind, caption, choose_text in (
        ("logo_image", "Logo chìm", "Chọn ảnh logo"),
        ("left_logo_image", "Logo góc trái", "Chọn logo góc trái"),
        ("right_chibi_image", "Ảnh chibi góc phải", "Chọn ảnh chibi góc phải"),
        ("ending_image", "Ảnh cuối video", "Chọn ảnh cuối video"),
    ):
        section(video, caption)
        if kind == "logo_image":
            toggle(video, "Hiện logo chìm", app.logo_watermark_enabled, app.show_preview)
        if kind in ("left_logo_image", "right_chibi_image"):
            variable = app.left_logo_enabled if kind == "left_logo_image" else app.right_chibi_enabled
            toggle(video, "Hiện " + caption.lower(), variable, app.show_preview)
        current = label(video, getattr(app, kind + "_name") or "Đang dùng ảnh mặc định",
                        11, MUTED, wraplength=220, justify="left")
        current.pack(anchor="w", pady=(4, 8))
        app.branding_labels[kind] = current
        button(video, choose_text, lambda selected_kind=kind: app.choose_branding(selected_kind),
               symbol="image").pack(fill="x", pady=(0, 6))
        label(video, "Ảnh đã tải lên", 10, MUTED).pack(anchor="w", pady=(6, 4))
        picker = ttk.Combobox(video, state="readonly", width=24)
        picker.pack(fill="x", pady=(0, 6))
        app.branding_library_boxes[kind] = picker
        button(video, "Dùng ảnh đã chọn", lambda selected_kind=kind: app.choose_saved_branding(selected_kind)).pack(fill="x", pady=(0, 6))
        button(video, "Dùng ảnh mặc định", lambda selected_kind=kind: app.reset_branding(selected_kind)).pack(fill="x", pady=(0, 6))
        if kind == "logo_image":
            label(video, "Logo mờ phía sau nội dung. Hai ảnh ở đầu video có tùy chọn riêng bên dưới.",
                  10, MUTED, wraplength=220, justify="left").pack(anchor="w", pady=(0, 6))
        elif kind == "ending_image":
            button(video, "Xem trước ảnh kết thúc", app.show_ending_preview, symbol="play").pack(fill="x", pady=(0, 6))
    label(video, "Ảnh được sao chép và tự lưu cho lần mở sau. Mỗi tab có lựa chọn riêng.",
          10, MUTED, wraplength=220, justify="left").pack(anchor="w", pady=(4, 10))
    button(video, "Làm mới thư viện ảnh", app.refresh_branding_library).pack(fill="x", pady=(0, 6))
    button(video, "Mở thư mục ảnh đã tải", app.open_branding_library_folder, symbol="folder").pack(fill="x", pady=(0, 6))
    app.refresh_branding_library()
    divider(video)
    section(video, "Câu kết cuối video")
    app.ending_text_entry = ctk.CTkEntry(video, textvariable=app.ending_text, height=36,
        corner_radius=6, fg_color="white", text_color=INK, border_color=LINE, font=("Segoe UI", 12))
    app.ending_text_entry.pack(fill="x", pady=(4, 8))
    label(video, "Nhập lời đọc khi hiện ảnh kết thúc. Để trống để không đọc câu kết. Cần bật Tạo giọng đọc. Dùng [en]…[/en] cho đoạn tiếng Anh.",
          10, MUTED, wraplength=220, justify="left").pack(anchor="w", pady=(0, 8))
    button(video, "Nghe thử câu kết", lambda: app.play_preview(ending_only=True), symbol="speaker").pack(fill="x", pady=(0, 6))
    button(video, "Dùng câu kết mặc định", lambda: app.ending_text.set(USER_DEFAULTS["ending_text"])).pack(fill="x", pady=(0, 6))
    app.ending_text.trace_add("write", lambda *args: app.stop_preview())
    divider(video)
    combo(video, "Độ phân giải", app.resolution, ["1080 × 1920", "720 × 1280"])
    format_card = box(video, BG, corner_radius=7)
    format_card.pack(fill="x", pady=18)
    ctk.CTkLabel(format_card,text="Video dọc · 9:16",image=icon("phone",ACCENT,18),compound="left",text_color=INK,font=("Segoe UI",12,"bold")).pack(anchor="w",padx=12,pady=(12,2))
    label(format_card, "30 fps · MP4 · Shorts / TikTok / Reels", 10, MUTED).pack(anchor="w", padx=12, pady=(0, 12))

    center = panel(1, "Nội dung video", "file-json")
    app.ai_panel = chatgpt = box(center, BG, corner_radius=8)
    chatgpt.pack(fill="x", padx=18, pady=(0, 8))
    chatgpt_heading = box(chatgpt)
    chatgpt_heading.pack(fill="x", padx=10, pady=(8, 4))
    app.ai_summary = label(chatgpt_heading, "ChatGPT · Chưa kết nối", 11, bold=True)
    app.ai_summary.pack(side="left")
    button(chatgpt_heading, "Prompt của tab", app.choose_chatgpt_conversation, symbol="edit", height=26, width=124).pack(side="right")
    app.ai_prompt_entry = ctk.CTkEntry(chatgpt, textvariable=app.ai_prompt,
        placeholder_text="Ví dụ: Tạo 5 câu về thì hiện tại đơn, có giải thích và caption", height=34,
        fg_color="white", border_color=LINE, text_color=INK)
    app.ai_prompt_entry.pack(fill="x", padx=10)
    app.ai_prompt_entry.bind("<Return>", lambda event: app.generate_ai_json())
    chatgpt_actions = box(chatgpt)
    chatgpt_actions.pack(fill="x", padx=10, pady=8)
    app.chatgpt_button = button(chatgpt_actions, "Kết nối ChatGPT", app.open_chatgpt, symbol="settings", width=145, height=32)
    app.chatgpt_button.pack(side="left")
    app.fill_json_button = button(chatgpt_actions, "Tạo & điền JSON", app.generate_ai_json, primary=True, symbol="file-json", width=150, height=32)
    app.fill_json_button.pack(side="left", padx=(8, 0))
    label(chatgpt, "Dùng dạng video đang chọn · Tự giữ ngữ cảnh hội thoại", 10, MUTED).pack(anchor="w", padx=10, pady=(0, 8))
    from content_editor import ContentEditor
    app.content_editor = ContentEditor(app, center)
    app.question_count = ttk.Label(center.heading, foreground=MUTED)
    app.question_count.pack(side="right")
    bottom = box(center)
    bottom.pack(side="bottom", fill="x", padx=18, pady=10)
    button(bottom, "Kiểm tra & xem trước", app.validate,symbol="check", width=185).pack(side="right")
    label(bottom, "A–F · [en]…[/en]", 10, MUTED).pack(side="left")
    app.validation = ttk.Label(center, text="", wraplength=480)
    app.validation.pack(side="bottom", anchor="w", padx=20, pady=8)
    content = IconTabs(center, fg_color="white", corner_radius=8, command=lambda: app.validate() if content.get()=="Danh sách" else None,
        segmented_button_fg_color=BG, segmented_button_selected_color="#e7f5f1", segmented_button_selected_hover_color="#dcefe9",
        segmented_button_unselected_color=BG, segmented_button_unselected_hover_color="#edf2f4", text_color=ACCENT)
    content.pack(fill="both", expand=True, padx=12)
    editor, listing = content.add("JSON"), content.add("Danh sách")
    surface = box(editor, "#192430", corner_radius=8)
    surface.pack(fill="both", expand=True)
    app.text = tk.Text(surface, bg="#192430", fg="#e3ebef", insertbackground="#72d4ba", font=("Consolas", 10), wrap="none", undo=True,
        relief="flat", highlightthickness=0, padx=12, pady=12, spacing1=2, spacing3=2)
    vertical = ctk.CTkScrollbar(surface, command=app.text.yview, fg_color="#192430", button_color="#455565", button_hover_color="#718b97")
    horizontal = ctk.CTkScrollbar(surface, orientation="horizontal", command=app.text.xview, fg_color="#192430", button_color="#455565", button_hover_color="#718b97")
    app.text.configure(yscrollcommand=vertical.set, xscrollcommand=horizontal.set)
    vertical.pack(side="right", fill="y", pady=8)
    horizontal.pack(side="bottom", fill="x", padx=8)
    app.text.pack(fill="both", expand=True, padx=(6, 0), pady=(6, 0))
    app.text.tag_configure("json_key", foreground="#97c8ec")
    app.text.tag_configure("json_string", foreground="#a6d3ad")
    app.text.bind("<<Modified>>", app.json_changed)
    app.question_list = ttk.Treeview(listing, columns=("question", "answer"), show="headings", selectmode="browse")
    for key, text in [("question", "Nội dung"), ("answer", "Dạng video")]:
        app.question_list.heading(key, text=text)
    app.question_list.column("question", width=300, stretch=True)
    app.question_list.column("answer", width=140, stretch=False)
    scroller = ctk.CTkScrollbar(listing, command=app.question_list.yview)
    app.question_list.configure(yscrollcommand=scroller.set)
    scroller.pack(side="right", fill="y")
    app.question_list.pack(fill="both", expand=True)
    app.question_list.bind("<<TreeviewSelect>>", app.select_list_question)

    right_card = panel(2, "Xem trước", "play", "9:16")
    right = ctk.CTkScrollableFrame(right_card, fg_color="white", corner_radius=0, width=244,
                                   scrollbar_button_color="#dbe3e7", scrollbar_button_hover_color="#b8ccc8")
    right.pack(fill="both", expand=True, padx=3, pady=(0, 8))
    app.template_label = label(right, "TỰ ĐỘNG THEO MÔN HỌC", 10, ACCENT, True)
    app.template_label.pack(pady=(16, 8))
    stage = box(right, BG, corner_radius=8)
    stage.pack(fill="x", padx=10, pady=8)
    app.preview = ttk.Label(stage, background=BG)
    app.preview.pack(padx=10, pady=10)
    label(right, "Nội dung đang xem", 11, MUTED).pack(anchor="w", padx=20, pady=(8, 7))
    controls = box(right)
    controls.pack(fill="x", padx=10)
    button(controls, "", lambda: app.move_question(-1),symbol="left", width=36).pack(side="left")
    question_entry = ctk.CTkEntry(controls, textvariable=app.selected, width=100, height=36, corner_radius=6,
        border_color=LINE, fg_color="white", text_color=INK, justify="center")
    question_entry.pack(side="left", fill="x", expand=True, padx=8)
    question_entry.bind("<Return>", lambda e: app.show_preview())
    question_entry.bind("<FocusOut>", lambda e: app.show_preview())
    button(controls, "", lambda: app.move_question(1),symbol="right", width=36).pack(side="right")
    reveal_area = box(right)
    reveal_area.pack(fill="x", padx=10, pady=4)
    toggle(reveal_area, "Hiện đáp án & giải thích", app.reveal, app.show_preview)
    playback = box(right, BG, corner_radius=8, border_width=1, border_color=LINE)
    playback.pack(fill="x", padx=10, pady=(4, 12))
    play_actions = box(playback)
    play_actions.pack(fill="x", padx=10, pady=(10, 8))
    play_actions.columnconfigure((0, 1), weight=1)
    button(play_actions, "Câu này", lambda: app.play_preview(False), symbol="play", width=90).grid(row=0, column=0, sticky="ew", padx=(0, 4))
    button(play_actions, "Toàn video", lambda: app.play_preview(True), primary=True, width=90).grid(row=0, column=1, sticky="ew", padx=(4, 0))
    play_status = box(playback)
    play_status.pack(fill="x", padx=10, pady=(0, 10))
    button(play_status, "Dừng", app.stop_preview, symbol="stop", width=70, height=30).pack(side="right", padx=(8, 0))
    app.duration_label = label(play_status, "Thời lượng dự kiến", 10, MUTED, wraplength=140, justify="left")
    app.duration_label.pack(side="left", fill="x", expand=True)
    app.preview_seek = ctk.CTkSlider(playback, from_=0, to=1, command=lambda value: getattr(app, "seek_preview", lambda value: None)(value))
    app.preview_seek.set(0)
    app.preview_seek.pack(fill="x", padx=12, pady=(0, 10))
    app.background_dim.trace_add("write", app.background_dim_changed)
    app.brand.trace_add("write", lambda *args: app.show_preview())
    app.video_template.trace_add("write", lambda *args: app.show_preview())
    app.countdown.trace_add("write", lambda *args: app.show_preview())
    app.update_watermark()
