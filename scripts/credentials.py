"""Keep API keys in Windows Credential Manager, with environment fallback."""

import ctypes
from ctypes import wintypes
from hashlib import sha256
import os

from model_config import BUILTINS


class Credential(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD), ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME), ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(wintypes.BYTE)), ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD), ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR),
    ]


CredentialPointer = ctypes.POINTER(Credential)


def credential_api():
    api = ctypes.WinDLL("Advapi32", use_last_error=True)
    api.CredReadW.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD,
                             ctypes.POINTER(CredentialPointer))
    api.CredReadW.restype = wintypes.BOOL
    api.CredWriteW.argtypes = (CredentialPointer, wintypes.DWORD)
    api.CredWriteW.restype = wintypes.BOOL
    api.CredFree.argtypes = (ctypes.c_void_p,)
    api.CredFree.restype = None
    return api


def default_credential(provider, profile):
    builtin = BUILTINS.get(provider)
    return bool(builtin and (profile["base_url"], profile["protocol"]) == builtin[1:3])


def credential_name(provider, profile):
    if default_credential(provider, profile):
        return f"Codex/llm-council/{provider}"
    address = profile["base_url"]
    protocol = profile["protocol"]
    if provider == "ark" and protocol == "openai":
        fingerprint = sha256(address.encode("utf-8")).hexdigest()
        return f"Codex/llm-council/ark-gateway/{fingerprint}"
    fingerprint = sha256(f"{protocol}\n{address}".encode("utf-8")).hexdigest()
    return f"Codex/llm-council/providers/{provider}/{fingerprint}"


def api_key(provider, profile):
    if os.name == "nt":
        api = credential_api()
        result = CredentialPointer()
        if api.CredReadW(credential_name(provider, profile), 1, 0, ctypes.byref(result)):
            try:
                value = result.contents
                return ctypes.string_at(value.CredentialBlob, value.CredentialBlobSize).decode("utf-8")
            finally:
                api.CredFree(result)
        code = ctypes.get_last_error()
        if code != 1168:  # ERROR_NOT_FOUND
            raise ctypes.WinError(code)
    if default_credential(provider, profile):
        return os.getenv(BUILTINS[provider][3], "").strip()
    return ""


def save_key(provider, profile, value):
    data = value.encode("utf-8")
    if not value or len(data) > 2560 or any(character.isspace() for character in value):
        raise ValueError("请输入有效的 API Key。")
    blob = (wintypes.BYTE * len(data)).from_buffer_copy(data)
    credential = Credential(Type=1, TargetName=credential_name(provider, profile),
                            CredentialBlobSize=len(data), CredentialBlob=blob, Persist=2)
    if not credential_api().CredWriteW(ctypes.byref(credential), 0):
        raise ctypes.WinError(ctypes.get_last_error())
