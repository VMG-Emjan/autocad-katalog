"""AutoCAD'in pano kaydını yazar: kişi Ctrl+V ile projesinde istediği yere yapıştırır.

Kayıt AutoCAD 2022'nin COPYBASE çıktısından okundu (1120 bayt): geçici DWG yolu, kaynak yolu, imza "R15", bayrak, taban noktası.
Biçim adı sürüme bağlı; 2022'de "AutoCAD.r22". Diğer sürümler denenmedi: aynı kayıt komşu adlarla da yazılır, tutmazsa "DWG indir" kalır.
Program açık çizime bağlanmaz; yapıştırmayı kişi yapar.
"""
import ctypes
import struct
import time

BICIMLER = [f"AutoCAD.r{n}" for n in range(19, 27)]
BOY = 1120

_u = ctypes.WinDLL("user32", use_last_error=True)
_k = ctypes.WinDLL("kernel32", use_last_error=True)
_k.GlobalAlloc.restype = ctypes.c_void_p
_k.GlobalAlloc.argtypes = [ctypes.c_uint, ctypes.c_size_t]
_k.GlobalLock.restype = ctypes.c_void_p
_k.GlobalLock.argtypes = [ctypes.c_void_p]
_k.GlobalUnlock.argtypes = [ctypes.c_void_p]
_u.OpenClipboard.argtypes = [ctypes.c_void_p]
_u.SetClipboardData.restype = ctypes.c_void_p
_u.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
_u.RegisterClipboardFormatW.argtypes = [ctypes.c_wchar_p]


def kayit(dwg, taban=(0.0, 0.0, 0.0)):
    yol = str(dwg).encode("utf-16-le")
    if len(yol) >= 520:
        raise ValueError("Geçici dosya yolu çok uzun")
    v = bytearray(BOY)
    v[0:len(yol)] = yol
    v[1040:1048] = "R15\0".encode("utf-16-le")
    v[1056:1080] = struct.pack("<3d", *taban)
    return bytes(v)


def _ac():
    for _ in range(50):
        if _u.OpenClipboard(None):
            return
        time.sleep(0.1)
    raise OSError("Pano başka bir program tarafından kullanılıyor, yeniden dene.")


def sayac():
    """Windows'un pano değişim sayacı: içerik okunmadan, panonun başka bir kopyalamayla ezilip ezilmediğini söyler."""
    return _u.GetClipboardSequenceNumber()


def kopyala(dwg, taban=(0.0, 0.0, 0.0)):
    """Döndürür: yazımdan sonraki değişim sayacı."""
    v = kayit(dwg, taban)
    _ac()
    try:
        if not _u.EmptyClipboard():
            raise OSError("Pano boşaltılamadı")
        for ad in BICIMLER:
            h = _k.GlobalAlloc(0x0002, len(v))  # GMEM_MOVEABLE; başarılı yazımdan sonra pano sahiplenir
            p = _k.GlobalLock(h)
            ctypes.memmove(p, v, len(v))
            _k.GlobalUnlock(h)
            if not _u.SetClipboardData(_u.RegisterClipboardFormatW(ad), h):
                raise OSError("Panoya yazılamadı")
    finally:
        _u.CloseClipboard()
    return sayac()
