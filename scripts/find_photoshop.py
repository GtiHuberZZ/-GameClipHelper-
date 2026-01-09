"""
查找 Photoshop 安装路径的辅助工具
"""

import platform
from pathlib import Path
from typing import Optional

if platform.system() == "Windows":
    try:
        import winreg
    except ImportError:
        winreg = None
else:
    winreg = None


def find_photoshop_exe() -> Optional[Path]:
    """查找 Photoshop 可执行文件"""
    system = platform.system()
    
    if system == "Windows":
        found_paths = []
        
        # 1. 从注册表读取
        if winreg:
            reg_paths = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Adobe\Photoshop"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Wow6432Node\Adobe\Photoshop"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Adobe\Photoshop"),
            ]
            
            for hkey, reg_path in reg_paths:
                try:
                    key = winreg.OpenKey(hkey, reg_path)
                    i = 0
                    while True:
                        try:
                            version_key_name = winreg.EnumKey(key, i)
                            version_key = winreg.OpenKey(key, version_key_name)
                            try:
                                app_path = winreg.QueryValueEx(version_key, "ApplicationPath")[0]
                                ps_exe = Path(app_path) / "Photoshop.exe"
                                if ps_exe.exists():
                                    found_paths.append(ps_exe)
                            except (FileNotFoundError, OSError):
                                pass
                            finally:
                                try:
                                    winreg.CloseKey(version_key)
                                except:
                                    pass
                            i += 1
                        except OSError:
                            break
                    winreg.CloseKey(key)
                except (FileNotFoundError, OSError):
                    continue
        
        # 2. 常见安装路径
        common_paths = [
            Path("C:/Program Files/Adobe/Adobe Photoshop 2024/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2023/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2022/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2021/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2020/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop CC 2019/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop CC 2018/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2024/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2023/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2022/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2021/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2020/Photoshop.exe"),
        ]
        
        for path in common_paths:
            if path.exists() and path not in found_paths:
                found_paths.append(path)
        
        # 3. 搜索 Program Files
        program_files = [
            Path("C:/Program Files"),
            Path("C:/Program Files (x86)"),
        ]
        for pf in program_files:
            if pf.exists():
                try:
                    adobe_dir = pf / "Adobe"
                    if adobe_dir.exists():
                        for item in adobe_dir.iterdir():
                            if "Photoshop" in item.name and item.is_dir():
                                ps_exe = item / "Photoshop.exe"
                                if ps_exe.exists() and ps_exe not in found_paths:
                                    found_paths.append(ps_exe)
                except (PermissionError, OSError):
                    continue
        
        return found_paths
    
    return []


if __name__ == "__main__":
    print("正在查找 Photoshop 安装路径...")
    print("=" * 60)
    
    paths = find_photoshop_exe()
    
    if paths:
        print(f"\n找到 {len(paths)} 个 Photoshop 安装：\n")
        for i, path in enumerate(paths, 1):
            print(f"{i}. {path}")
        
        print(f"\n推荐使用第一个路径，在 run.bat 中添加：")
        print(f'--ps-exe "{paths[0]}"')
        print(f"\n或者在命令行中直接指定：")
        print(f'python scripts\\generate_copy.py --ps-template "template.psd" --ps-exe "{paths[0]}"')
    else:
        print("\n未找到 Photoshop 安装路径。")
        print("\n请手动查找 Photoshop.exe 的位置：")
        print("1. 通常在：C:\\Program Files\\Adobe\\Adobe Photoshop XXXX\\Photoshop.exe")
        print("2. 或者在：C:\\Program Files (x86)\\Adobe\\Adobe Photoshop XXXX\\Photoshop.exe")
        print("\n找到后，使用 --ps-exe 参数指定路径：")
        print('python scripts\\generate_copy.py --ps-template "template.psd" --ps-exe "C:\\Program Files\\Adobe\\Adobe Photoshop 2024\\Photoshop.exe"')
