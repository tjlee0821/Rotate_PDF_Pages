import os
import shutil
import tempfile
from datetime import datetime, timedelta
import tkinter as tk
from tkinter import filedialog, messagebox

from pypdf import PdfReader, PdfWriter

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    DND_AVAILABLE = True
except Exception:
    DND_AVAILABLE = False


def get_pdf_page_count(pdf_path):
    reader = PdfReader(pdf_path)
    return len(reader.pages)


def cleanup_old_backups(base_pdf, days=90):
    base_dir = os.path.dirname(base_pdf)
    base_stem = os.path.splitext(os.path.basename(base_pdf))[0]
    tmp_dir = os.path.join(base_dir, "tmp")
    os.makedirs(tmp_dir, exist_ok=True)

    cutoff = datetime.now() - timedelta(days=days)

    for name in os.listdir(tmp_dir):
        if name.startswith(f"{base_stem}_backup_") and name.lower().endswith(".pdf"):
            path = os.path.join(tmp_dir, name)
            if datetime.fromtimestamp(os.path.getmtime(path)) < cutoff:
                os.remove(path)


def make_backup(base_pdf):
    base_dir = os.path.dirname(base_pdf)
    base_stem = os.path.splitext(os.path.basename(base_pdf))[0]
    tmp_dir = os.path.join(base_dir, "tmp")
    os.makedirs(tmp_dir, exist_ok=True)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_path = os.path.join(tmp_dir, f"{base_stem}_backup_{ts}.pdf")
    shutil.copy2(base_pdf, backup_path)
    cleanup_old_backups(base_pdf)
    return backup_path


def parse_pages(text, page_count):
    """
    입력 예:
    1
    1,3,5
    1-4
    1,3-5,8
    """
    text = text.strip()
    if not text:
        return set()

    pages = set()

    for part in text.split(","):
        part = part.strip()
        if not part:
            continue

        if "-" in part:
            start, end = part.split("-", 1)
            start = int(start.strip())
            end = int(end.strip())

            if start > end:
                start, end = end, start

            for p in range(start, end + 1):
                if 1 <= p <= page_count:
                    pages.add(p - 1)
        else:
            p = int(part)
            if 1 <= p <= page_count:
                pages.add(p - 1)

    return pages


def rotate_pdf_pages(pdf_path, page_indexes, ccw_degrees):
    if not page_indexes:
        raise ValueError("회전할 페이지가 선택되지 않았습니다.")

    backup_path = make_backup(pdf_path)

    reader = PdfReader(pdf_path)
    writer = PdfWriter()

    # pypdf rotate()는 clockwise 기준
    # 사용자는 counter clockwise 기준으로 누르므로 반대로 변환
    clockwise_degrees = (360 - ccw_degrees) % 360

    for i, page in enumerate(reader.pages):
        if i in page_indexes:
            page.rotate(clockwise_degrees)
        writer.add_page(page)

    base_dir = os.path.dirname(pdf_path)

    fd, temp_path = tempfile.mkstemp(
        suffix=".pdf",
        prefix="_rotate_tmp_",
        dir=base_dir
    )
    os.close(fd)

    try:
        with open(temp_path, "wb") as f:
            writer.write(f)

        os.replace(temp_path, pdf_path)

    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise

    return backup_path


class RotatePDFApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Rotate PDF Pages")
        self.root.geometry("620x360")

        self.pdf_path = None
        self.page_count = 0

        self.file_label = tk.Label(
            root,
            text="PDF 파일을 드래그하거나 선택하세요",
            wraplength=560,
            fg="blue"
        )
        self.file_label.pack(pady=15)

        btn_frame = tk.Frame(root)
        btn_frame.pack()

        tk.Button(
            btn_frame,
            text="PDF 선택",
            width=18,
            command=self.select_pdf
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            btn_frame,
            text="새로고침",
            width=18,
            command=self.reload_pdf_info
        ).pack(side=tk.LEFT, padx=5)

        self.page_var = tk.IntVar(value=1)

        self.slider_label = tk.Label(root, text="페이지 번호: -")
        self.slider_label.pack(pady=(20, 0))

        self.page_slider = tk.Scale(
            root,
            from_=1,
            to=1,
            orient=tk.HORIZONTAL,
            length=520,
            variable=self.page_var,
            command=self.on_slider_change,
            state=tk.DISABLED
        )
        self.page_slider.pack()

        input_frame = tk.Frame(root)
        input_frame.pack(pady=10)

        tk.Label(input_frame, text="페이지 입력:").pack(side=tk.LEFT)

        self.page_entry = tk.Entry(input_frame, width=30)
        self.page_entry.pack(side=tk.LEFT, padx=8)

        self.all_var = tk.BooleanVar(value=False)
        self.all_check = tk.Checkbutton(
            input_frame,
            text="All",
            variable=self.all_var,
            command=self.on_all_toggle
        )
        self.all_check.pack(side=tk.LEFT)

        help_label = tk.Label(
            root,
            text="예: 1 또는 1,3,5 또는 1-4 또는 1,3-5,8",
            fg="gray"
        )
        help_label.pack()

        rotate_frame = tk.Frame(root)
        rotate_frame.pack(pady=25)

        tk.Label(
            rotate_frame,
            text="Counter Clock Wise 기준:"
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            rotate_frame,
            text="90",
            width=10,
            command=lambda: self.rotate_selected(90)
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            rotate_frame,
            text="180",
            width=10,
            command=lambda: self.rotate_selected(180)
        ).pack(side=tk.LEFT, padx=5)

        tk.Button(
            rotate_frame,
            text="270",
            width=10,
            command=lambda: self.rotate_selected(270)
        ).pack(side=tk.LEFT, padx=5)

        self.status_label = tk.Label(root, text="", fg="green")
        self.status_label.pack(pady=5)

        if DND_AVAILABLE:
            self.root.drop_target_register(DND_FILES)
            self.root.dnd_bind("<<Drop>>", self.on_drop)

    def select_pdf(self):
        path = filedialog.askopenfilename(
            title="PDF 선택",
            filetypes=[("PDF files", "*.pdf")]
        )
        if path:
            self.load_pdf(path)

    def on_drop(self, event):
        path = event.data.strip()

        if path.startswith("{") and path.endswith("}"):
            path = path[1:-1]

        if path.lower().endswith(".pdf"):
            self.load_pdf(path)
        else:
            messagebox.showerror("오류", "PDF 파일만 가능합니다.")

    def load_pdf(self, path):
        try:
            self.pdf_path = path
            self.page_count = get_pdf_page_count(path)

            self.file_label.config(text=path)
            self.page_slider.config(
                from_=1,
                to=max(1, self.page_count),
                state=tk.NORMAL
            )
            self.page_var.set(1)
            self.slider_label.config(
                text=f"페이지 번호: 1 / {self.page_count}"
            )
            self.status_label.config(
                text=f"PDF 로드 완료: 총 {self.page_count} 페이지"
            )

        except Exception as e:
            messagebox.showerror("PDF 로드 오류", str(e))

    def reload_pdf_info(self):
        if not self.pdf_path:
            return
        self.load_pdf(self.pdf_path)

    def on_slider_change(self, value):
        if self.page_count:
            self.slider_label.config(
                text=f"페이지 번호: {int(float(value))} / {self.page_count}"
            )

            if not self.all_var.get():
                self.page_entry.delete(0, tk.END)
                self.page_entry.insert(0, str(int(float(value))))

    def on_all_toggle(self):
        if self.all_var.get():
            self.page_entry.delete(0, tk.END)
            self.page_entry.insert(0, "All")
            self.page_entry.config(state=tk.DISABLED)
        else:
            self.page_entry.config(state=tk.NORMAL)
            self.page_entry.delete(0, tk.END)
            self.page_entry.insert(0, str(self.page_var.get()))

    def get_target_pages(self):
        if not self.pdf_path:
            raise ValueError("PDF 파일을 먼저 선택하세요.")

        if self.all_var.get():
            return set(range(self.page_count))

        text = self.page_entry.get().strip()

        if text.lower() == "all":
            return set(range(self.page_count))

        pages = parse_pages(text, self.page_count)

        if not pages:
            pages = {self.page_var.get() - 1}

        return pages

    def rotate_selected(self, ccw_degrees):
        try:
            pages = self.get_target_pages()

            backup_path = rotate_pdf_pages(
                self.pdf_path,
                pages,
                ccw_degrees
            )

            self.status_label.config(
                text=f"완료: {len(pages)} 페이지를 CCW {ccw_degrees}도 회전"
            )

            messagebox.showinfo(
                "완료",
                f"PDF 회전 완료\n\n"
                f"회전 페이지 수: {len(pages)}\n"
                f"백업 파일:\n{backup_path}"
            )

            self.reload_pdf_info()

        except Exception as e:
            messagebox.showerror("회전 오류", str(e))


def main():
    if DND_AVAILABLE:
        root = TkinterDnD.Tk()
    else:
        root = tk.Tk()

    app = RotatePDFApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()