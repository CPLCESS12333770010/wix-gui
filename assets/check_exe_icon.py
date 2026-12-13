# 从 exe 里抽出资源图标，验证图标真的写进可执行文件了
import ctypes
import struct
from pathlib import Path

from PIL import Image

exe = Path(r"E:\tc\wix-gui\dist\wix-gui\wix-gui.exe")
data = exe.read_bytes()
print("exe 大小:", f"{len(data):,} 字节")

RT_GROUP_ICON = 14
RT_ICON = 3
LOAD_LIBRARY_AS_DATAFILE = 0x00000002
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
kernel32.LoadLibraryExW.restype = ctypes.c_void_p

hmod = kernel32.LoadLibraryExW(str(exe), None, LOAD_LIBRARY_AS_DATAFILE)
print("LoadLibraryEx 句柄:", hmod)

found = []

EnumResourceNames = kernel32.EnumResourceNamesW
EnumResourceNames.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p,
                              ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                                                ctypes.c_void_p, ctypes.c_void_p,
                                                ctypes.c_void_p),
                              ctypes.c_void_p]

callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p,
                                   ctypes.c_void_p, ctypes.c_void_p)


def collect(h, typ, name, param):
    found.append(name if name and int(name) < 0x10000 else int(name or 0))
    return True


EnumResourceNames(hmod, ctypes.c_wchar_p(RT_GROUP_ICON), callback_type(collect), None)
print("Icon Group 数量:", len(found))
print("Icon Group 名称/ID:", found)
