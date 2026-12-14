# encoding: utf-8
"""Cross-process lock for the GTX 1660 6GB portable GPU workload."""

from contextlib import contextmanager
import ctypes
import os


GPU_WORK_MUTEX = r"Global\PortableGpu1660-6GB"
WAIT_TIMEOUT = 258


@contextmanager
def exclusive_gpu_work(label: str):
    if os.name != "nt":
        yield
        return

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.CreateMutexW(None, False, GPU_WORK_MUTEX)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    acquired = False
    try:
        result = kernel32.WaitForSingleObject(handle, 0)
        if result == WAIT_TIMEOUT:
            raise RuntimeError(
                f"{label}을 시작할 수 없습니다. "
                "채팅 모델 또는 다른 Whisper 작업이 GTX 1660 GPU를 사용 중입니다. "
                "실행 중인 작업을 종료한 뒤 다시 시도하세요."
            )
        if result not in (0, 128):
            raise ctypes.WinError(ctypes.get_last_error())
        acquired = True
        yield
    finally:
        if acquired:
            kernel32.ReleaseMutex(handle)
        kernel32.CloseHandle(handle)
