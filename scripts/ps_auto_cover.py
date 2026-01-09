"""
Photoshop 自动套模板工具
调用 PS JSX 脚本来自动替换图层并导出 JPG
"""

import json
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Optional


def find_photoshop_exe() -> Optional[Path]:
    """查找 Photoshop 可执行文件"""
    system = platform.system()
    
    if system == "Windows":
        # 1. 尝试从注册表读取（最可靠的方法）
        try:
            import winreg
            # Adobe Photoshop 在注册表中的位置
            reg_paths = [
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Adobe\Photoshop"),
                (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Wow6432Node\Adobe\Photoshop"),
                (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Adobe\Photoshop"),
            ]
            
            for hkey, reg_path in reg_paths:
                try:
                    key = winreg.OpenKey(hkey, reg_path)
                    # 枚举所有版本
                    i = 0
                    while True:
                        try:
                            version_key_name = winreg.EnumKey(key, i)
                            version_key = winreg.OpenKey(key, version_key_name)
                            try:
                                # 读取 ApplicationPath
                                app_path = winreg.QueryValueEx(version_key, "ApplicationPath")[0]
                                ps_exe = Path(app_path) / "Photoshop.exe"
                                if ps_exe.exists():
                                    winreg.CloseKey(version_key)
                                    winreg.CloseKey(key)
                                    return ps_exe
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
        except ImportError:
            pass  # winreg 不可用（非 Windows）
        except Exception:
            pass  # 注册表读取失败，继续尝试其他方法
        
        # 2. Windows 常见安装路径
        possible_paths = [
            Path("C:/Program Files/Adobe/Adobe Photoshop 2024/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2023/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2022/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2021/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop 2020/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop CC 2019/Photoshop.exe"),
            Path("C:/Program Files/Adobe/Adobe Photoshop CC 2018/Photoshop.exe"),
            # 32位路径
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2024/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2023/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2022/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2021/Photoshop.exe"),
            Path("C:/Program Files (x86)/Adobe/Adobe Photoshop 2020/Photoshop.exe"),
        ]
        
        for path in possible_paths:
            if path.exists():
                return path
        
        # 3. 尝试从 Program Files 目录搜索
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
                                if ps_exe.exists():
                                    return ps_exe
                except (PermissionError, OSError):
                    continue
    
    elif system == "Darwin":  # macOS
        possible_paths = [
            Path("/Applications/Adobe Photoshop 2024/Adobe Photoshop 2024.app/Contents/MacOS/Adobe Photoshop 2024"),
            Path("/Applications/Adobe Photoshop 2023/Adobe Photoshop 2023.app/Contents/MacOS/Adobe Photoshop 2023"),
            Path("/Applications/Adobe Photoshop 2022/Adobe Photoshop 2022.app/Contents/MacOS/Adobe Photoshop 2022"),
            Path("/Applications/Adobe Photoshop 2021/Adobe Photoshop 2021.app/Contents/MacOS/Adobe Photoshop 2021"),
            Path("/Applications/Adobe Photoshop CC 2019/Adobe Photoshop CC 2019.app/Contents/MacOS/Adobe Photoshop CC 2019"),
        ]
        
        for path in possible_paths:
            if path.exists():
                return path
    
    return None


def run_ps_script(
    template_psd: Path,
    icon_path: Path,
    cover_path: Path,
    output_jpg: Path,
    icon_layer_name: str = "icon",
    cover_layer_name: str = "cover",
    ps_exe: Optional[Path] = None,
    jsx_script: Path = None,
) -> tuple[bool, str]:
    """
    运行 Photoshop 脚本
    
    Args:
        template_psd: 模板 PSD 文件路径
        icon_path: icon 图片路径
        cover_path: 封面图路径
        output_jpg: 输出 JPG 路径
        icon_layer_name: icon 图层名称（默认 "icon"）
        cover_layer_name: 封面图层名称（默认 "cover"）
        ps_exe: Photoshop 可执行文件路径（如果不提供会自动查找）
        jsx_script: JSX 脚本路径（如果不提供使用默认路径）
    
    Returns:
        (success: bool, message: str)
    """
    # 检查文件是否存在
    if not template_psd.exists():
        return False, f"模板文件不存在: {template_psd}"
    
    if not icon_path.exists():
        return False, f"Icon 文件不存在: {icon_path}"
    
    if not cover_path.exists():
        return False, f"封面图文件不存在: {cover_path}"
    
    # 查找 Photoshop
    if not ps_exe:
        ps_exe = find_photoshop_exe()
        if not ps_exe:
            return False, "找不到 Photoshop，请手动指定路径或在 PATH 中添加"
    
    if not ps_exe.exists():
        return False, f"Photoshop 可执行文件不存在: {ps_exe}"
    
    # 使用默认 JSX 脚本路径
    if not jsx_script:
        # 假设脚本在 scripts 目录下
        script_dir = Path(__file__).parent
        jsx_script = script_dir / "ps_auto_cover.jsx"
    
    if not jsx_script.exists():
        return False, f"JSX 脚本不存在: {jsx_script}"
    
    # 创建临时参数文件
    temp_dir = Path(tempfile.gettempdir())
    args_file = temp_dir / "ps_script_args.json"
    result_file = temp_dir / "ps_script_result.json"
    
    # 写入参数
    args = {
        "template": str(template_psd.absolute()),
        "icon": str(icon_path.absolute()),
        "cover": str(cover_path.absolute()),
        "output": str(output_jpg.absolute()),
        "icon_layer": icon_layer_name,
        "cover_layer": cover_layer_name,
    }
    
    with open(args_file, "w", encoding="utf-8") as f:
        json.dump(args, f, ensure_ascii=False, indent=2)
    
    # 删除旧的结果文件
    if result_file.exists():
        result_file.unlink()
    
    # 运行 Photoshop 脚本
    system = platform.system()
    
    try:
        if system == "Windows":
            # Windows: 使用 -script 参数运行 JSX
            cmd = [
                str(ps_exe),
                "-script",
                str(jsx_script.absolute()),
            ]
        elif system == "Darwin":  # macOS
            # macOS: 需要完整路径
            cmd = [
                str(ps_exe),
                "-script",
                str(jsx_script.absolute()),
            ]
        else:
            return False, f"不支持的操作系统: {system}"
        
        print(f"[INFO] 正在调用 Photoshop 处理图片...")
        print(f"[INFO] 模板: {template_psd.name}")
        print(f"[INFO] Icon: {icon_path.name}")
        print(f"[INFO] 封面图: {cover_path.name}")
        print(f"[INFO] 输出: {output_jpg.name}")
        
        # 运行 Photoshop（非阻塞，因为 PS 会处理完成后返回）
        # 注意：使用 encoding='utf-8' 和 errors='replace' 来处理编码问题
        try:
            process = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding='utf-8',
                errors='replace',  # 遇到无法解码的字符时替换而不是报错
                timeout=300,  # 5分钟超时
            )
        except subprocess.TimeoutExpired:
            return False, "Photoshop 执行超时（超过5分钟）"
        
        # 等待一下，确保 JSX 脚本执行完成并生成结果文件
        import time
        max_wait = 30  # 最多等待30秒
        waited = 0
        while not result_file.exists() and waited < max_wait:
            time.sleep(0.5)
            waited += 0.5
        
        # 检查结果文件
        if result_file.exists():
            try:
                with open(result_file, "r", encoding="utf-8") as f:
                    result = json.load(f)
                
                if result.get("success"):
                    return True, f"成功生成封面图: {output_jpg}"
                else:
                    return False, f"Photoshop 处理失败: {result.get('error', '未知错误')}"
            except json.JSONDecodeError as e:
                return False, f"读取 Photoshop 结果文件失败: {e}"
        else:
            # 如果没有结果文件，可能是脚本执行失败
            error_msg = "Photoshop 执行完成，但未生成结果文件"
            if process.returncode != 0:
                error_msg = f"Photoshop 执行失败 (返回码: {process.returncode})"
                if process.stderr:
                    error_msg += f"\n错误输出: {process.stderr[:200]}"
            return False, error_msg
    
    except subprocess.TimeoutExpired:
        return False, "Photoshop 执行超时（超过5分钟）"
    except Exception as e:
        return False, f"执行 Photoshop 时出错: {e}"
    finally:
        # 清理临时文件
        if args_file.exists():
            args_file.unlink()
        # 保留结果文件，便于调试


if __name__ == "__main__":
    # 命令行测试
    if len(sys.argv) < 5:
        print("使用方法:")
        print(f"  python {sys.argv[0]} <模板PSD> <icon路径> <封面图路径> <输出JPG路径> [icon图层名] [cover图层名]")
        print()
        print("示例:")
        print(f"  python {sys.argv[0]} template.psd icon.png cover1.jpg output.jpg")
        print(f"  python {sys.argv[0]} template.psd icon.png cover1.jpg output.jpg icon 封面")
        sys.exit(1)
    
    template_psd = Path(sys.argv[1])
    icon_path = Path(sys.argv[2])
    cover_path = Path(sys.argv[3])
    output_jpg = Path(sys.argv[4])
    icon_layer = sys.argv[5] if len(sys.argv) > 5 else "icon"
    cover_layer = sys.argv[6] if len(sys.argv) > 6 else "cover"
    
    success, message = run_ps_script(
        template_psd=template_psd,
        icon_path=icon_path,
        cover_path=cover_path,
        output_jpg=output_jpg,
        icon_layer_name=icon_layer,
        cover_layer_name=cover_layer,
    )
    
    if success:
        print(f"[OK] {message}")
        sys.exit(0)
    else:
        print(f"[ERROR] {message}")
        sys.exit(1)
