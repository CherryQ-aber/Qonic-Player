"""DPAPI protection bound to the current Windows user, without an interactive prompt."""


def user_data(value, protect):
    import ctypes as ct
    from ctypes import wintypes

    class Blob(ct.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ct.c_void_p)]

    source = ct.create_string_buffer(value)
    data = Blob(len(value), ct.addressof(source))
    result = Blob()
    crypt = ct.WinDLL("crypt32", use_last_error=True)
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    fn.argtypes = [ct.POINTER(Blob), ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_void_p,
                   wintypes.DWORD, ct.POINTER(Blob)]
    fn.restype = wintypes.BOOL
    # Current Windows user. Forbid interactive prompts and never use machine scope.
    try:
        if not fn(ct.byref(data), None, None, None, None, 1, ct.byref(result)):
            raise OSError("Windows session protection unavailable")
        return ct.string_at(result.data, result.size)
    finally:
        ct.memset(source, 0, len(value))
        if result.data:
            ct.memset(result.data, 0, result.size)
            ct.windll.kernel32.LocalFree(ct.c_void_p(result.data))
