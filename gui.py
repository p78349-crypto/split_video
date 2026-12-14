# encoding: utf-8
"""
비디오 분할 GUI
===============
비디오를 지정한 시간 단위로 자동 분할 (루트 실행용)
"""
from pathlib import Path
import logging
import sys

# tools/pipeline/lib 경로 추가
sys.path.insert(0, str(Path(__file__).parent / "tools" / "pipeline"))

import threading
from tkinter import (
    BOTH, Button, DISABLED, END,
    Entry, Frame, GROOVE, IntVar,
    LEFT, Label, NORMAL, S, StringVar, Tk, W,
    X,
)
from tkinter import ttk, filedialog, messagebox
from tkinter.scrolledtext import ScrolledText

from error_log import ErrorLog


class SplitVideoGUI:
    def __init__(self, root):
        self.root = root
        root.title("비디오 분할 프로그램")
        root.geometry("700x600")

        # 헤더
        Frame(root, bg="#34495e", height=50).pack(fill=X)

        # 메인 프레임
        main = Frame(root, bg="#ecf0f1")
        main.pack(fill=BOTH, expand=True, padx=20, pady=20)

        # 파일 선택
        self.drop = Label(
            main,
            text="📹 비디오 파일을 선택하세요",
            bg="white",
            height=3,
            cursor="hand2",
            font=("맑은 고딕", 10)
        )
        self.drop.pack(fill=X, pady=(0, 10))
        self.drop.bind("<Button-1>", lambda e: self.select())

        Button(
            main,
            text="📂 파일 선택",
            command=self.select,
            bg="#3498db",
            fg="white",
            font=("맑은 고딕", 10)
        ).pack(pady=5)

        # 분할 옵션
        opts = Frame(main, bg="white", bd=1, relief=GROOVE)
        opts.pack(fill=X, pady=10)
        Label(
            opts,
            text="⚙ 분할 옵션",
            bg="white",
            font=("맑은 고딕", 10, "bold")
        ).pack(anchor=W, padx=10, pady=8)

        # 분할 시간
        f1 = Frame(opts, bg="white")
        f1.pack(fill=X, padx=10, pady=8)
        Label(
            f1,
            text="분할 시간:",
            bg="white",
            width=12,
            anchor=W,
            font=("맑은 고딕", 10)
        ).pack(side=LEFT)

        self.duration = IntVar(value=3)
        durations = Frame(f1, bg="white")
        durations.pack(side=LEFT)

        ttk.Radiobutton(
            durations,
            text="1분",
            variable=self.duration,
            value=1
        ).pack(side=LEFT, padx=5)
        ttk.Radiobutton(
            durations,
            text="3분 (권장)",
            variable=self.duration,
            value=3
        ).pack(side=LEFT, padx=5)
        ttk.Radiobutton(
            durations,
            text="5분",
            variable=self.duration,
            value=5
        ).pack(side=LEFT, padx=5)
        ttk.Radiobutton(
            durations,
            text="10분",
            variable=self.duration,
            value=10
        ).pack(side=LEFT, padx=5)

        # 사용자 정의
        f2 = Frame(opts, bg="white")
        f2.pack(fill=X, padx=10, pady=(0, 10))
        Label(
            f2,
            text="사용자 정의:",
            bg="white",
            width=12,
            anchor=W,
            font=("맑은 고딕", 10)
        ).pack(side=LEFT)

        self.custom_duration = StringVar()
        Entry(
            f2,
            textvariable=self.custom_duration,
            width=10,
            font=("맑은 고딕", 10)
        ).pack(side=LEFT, padx=5)
        Label(
            f2,
            text="분",
            bg="white",
            font=("맑은 고딕", 10)
        ).pack(side=LEFT)

        # 시작 버튼
        self.btn_run = Button(
            main,
            text="✂ 분할 시작",
            command=self.run,
            bg="#27ae60",
            fg="white",
            font=("맑은 고딕", 11, "bold"),
            padx=30,
            pady=10,
            state=DISABLED
        )
        self.btn_run.pack(pady=10)

        # 진행 표시
        self.prog = ttk.Progressbar(main, mode="indeterminate")
        self.prog.pack(fill=X, pady=5)

        # 로그
        Label(
            main,
            text="처리 로그:",
            bg="#ecf0f1",
            font=("맑은 고딕", 10)
        ).pack(anchor=W, pady=(10, 5))
        self.log = ScrolledText(
            main,
            height=12,
            bg="#2c3e50",
            fg="white",
            font=("Consolas", 9)
        )
        self.log.pack(fill=BOTH, expand=True)
        self.log.config(state=DISABLED)

        self.video = None

    def add_log(self, msg):
        """로그 추가"""
        self.log.config(state=NORMAL)
        self.log.insert(END, msg + "\n")
        self.log.see(END)
        self.log.config(state=DISABLED)

    def select(self):
        """파일 선택"""
        f = filedialog.askopenfilename(
            title="비디오 파일 선택",
            filetypes=[
                ("Video", "*.mp4 *.avi *.mkv *.mov *.wmv *.flv"),
                ("All", "*.*")
            ]
        )
        if f:
            self.video = Path(f)
            self.drop.config(
                text="✓ " + self.video.name,
                fg="green"
            )
            self.btn_run.config(state=NORMAL)
            self.add_log("[파일 선택] " + str(self.video))

    def run(self):
        """분할 시작"""
        if not self.video:
            return

        # 분할 시간 결정
        if self.custom_duration.get().strip():
            try:
                duration = int(self.custom_duration.get())
                if duration <= 0:
                    self.add_log(
                        "❌ 분할 시간은 1분 이상이어야 합니다!"
                    )
                    return
            except ValueError:
                self.add_log("❌ 올바른 숫자를 입력하세요!")
                return
        else:
            duration = self.duration.get()

        self.btn_run.config(state=DISABLED)
        self.prog.start(10)
        self.add_log("\n" + "=" * 60)
        self.add_log("비디오 분할 시작")
        self.add_log("=" * 60)
        self.add_log("입력: " + str(self.video))
        self.add_log("분할 시간: " + str(duration) + "분")

        threading.Thread(
            target=self.process,
            args=(duration,),
            daemon=True
        ).start()

    def process(self, duration):
        """분할 처리"""
        try:
            from lib.split_video_standalone import split_video

            exit_code = split_video(str(self.video), duration)

            if exit_code == 0:
                output_dir = (
                    self.video.parent / (self.video.stem + "_split")
                )
                segments = (
                    sorted(output_dir.glob("*.mp4")) +
                    sorted(output_dir.glob("*.avi")) +
                    sorted(output_dir.glob("*.mkv"))
                )

                self.add_log("\n✅ 분할 완료!")
                self.add_log(
                    "생성된 파일: " + str(len(segments)) + "개"
                )
                for seg in segments:
                    self.add_log("  - " + seg.name)
                self.add_log("\n출력 폴더: " + str(output_dir))
                self.add_log("=" * 60)

                self.root.after(
                    0, lambda: self.show_open_button(output_dir)
                )
            else:
                self.add_log(
                    f"\n❌ 분할 실패! (오류 코드: {exit_code})"
                )

            self.root.after(
                0,
                lambda: [self.prog.stop(), self.btn_run.config(state=NORMAL)],
            )

        except Exception:
            import traceback
            logging.getLogger(__name__).exception("비디오 분할 실패")
            self.add_log("\n❌ 오류:\n" + traceback.format_exc())
            self.root.after(
                0,
                lambda: [self.prog.stop(), self.btn_run.config(state=NORMAL)],
            )

    def show_open_button(self, output_dir):
        """출력 폴더 열기 버튼 표시"""
        import subprocess

        btn = Button(
            self.root,
            text="📁 출력 폴더 열기",
            bg="#e67e22",
            fg="white",
            font=("맑은 고딕", 10, "bold"),
            padx=20,
            pady=8,
            command=lambda: subprocess.Popen(
                'explorer "' + str(output_dir) + '"'
            )
        )
        btn.place(relx=0.5, rely=0.95, anchor=S)


def main():
    log_dir = Path(__file__).resolve().parent / "logs"
    log = None
    try:
        log = ErrorLog(
            log_dir,
            on_write_failure=lambda path: messagebox.showerror(
                "오류 로그 저장 실패", str(path)
            ),
        )
    except OSError:
        logging.getLogger(__name__).exception("오류 로그 초기화 실패")
        messagebox.showerror("오류 로그 저장 실패", str(log_dir))
    try:
        root = Tk()
        if log is not None:
            log.close()
            log = None
            try:
                log = ErrorLog(log_dir, root=root)
            except OSError:
                logging.getLogger(__name__).exception("GUI 오류 로그 초기화 실패")
                messagebox.showerror("오류 로그 저장 실패", str(log_dir), parent=root)
        SplitVideoGUI(root)
        root.mainloop()
    except Exception:
        logging.getLogger(__name__).exception("비디오 분할 GUI 실행 실패")
        raise
    finally:
        if log is not None:
            log.close()


if __name__ == "__main__":
    main()
