import ctypes
import os
from ctypes import wintypes


TARGET = "AcFunUpload"
CRED_TYPE_GENERIC = 1
ERROR_NOT_FOUND = 1168


class _Credential(ctypes.Structure):
    _fields_ = [
        ("flags", wintypes.DWORD),
        ("type", wintypes.DWORD),
        ("target_name", wintypes.LPWSTR),
        ("comment", wintypes.LPWSTR),
        ("last_written", wintypes.FILETIME),
        ("blob_size", wintypes.DWORD),
        ("blob", ctypes.POINTER(ctypes.c_ubyte)),
        ("persist", wintypes.DWORD),
        ("attribute_count", wintypes.DWORD),
        ("attributes", ctypes.c_void_p),
        ("target_alias", wintypes.LPWSTR),
        ("username", wintypes.LPWSTR),
    ]


def read_account():
    if os.name != "nt":
        raise RuntimeError("本地凭据投稿命令需要 Windows")

    api = ctypes.WinDLL("Advapi32", use_last_error=True)
    credential_pointer = ctypes.POINTER(_Credential)
    api.CredReadW.argtypes = (
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
        ctypes.POINTER(credential_pointer),
    )
    api.CredReadW.restype = wintypes.BOOL
    api.CredFree.argtypes = (ctypes.c_void_p,)
    api.CredFree.restype = None

    entry = credential_pointer()
    if not api.CredReadW(TARGET, CRED_TYPE_GENERIC, 0, ctypes.byref(entry)):
        error = ctypes.get_last_error()
        if error == ERROR_NOT_FOUND:
            raise RuntimeError(f"请在 Windows 凭据管理器中添加普通凭据 {TARGET}")
        raise ctypes.WinError(error)

    try:
        credential = entry.contents
        username = credential.username
        if not username or not credential.blob_size or not credential.blob:
            raise RuntimeError(f"Windows 凭据 {TARGET} 缺少账号或密码")
        blob = ctypes.string_at(credential.blob, credential.blob_size)
        password = blob.decode("utf-16-le").rstrip("\0")
        if not password:
            raise RuntimeError(f"Windows 凭据 {TARGET} 缺少密码")
        return username, password
    except UnicodeDecodeError:
        raise RuntimeError(f"请在 Windows 凭据管理器中重新录入 {TARGET}") from None
    finally:
        api.CredFree(entry)
