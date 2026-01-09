"""
手游文案抓取与清洗工具
支持数据源：TapTap（国内）、Google Play（海外）
功能：抓取游戏简介/标签 → 清洗 → 生成 2–4 句短视频口播文案（爽点/机制/剧情）→ 下载 icon
"""

import argparse
import datetime as dt
import json
import os
import platform
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urljoin

import requests
from bs4 import BeautifulSoup

# Windows 系统代理检测
if platform.system() == "Windows":
    try:
        import winreg
    except ImportError:
        winreg = None
else:
    winreg = None

# 检测系统代理设置（用于访问 Google Play）
def get_proxy_config():
    """检测系统代理配置，返回代理字典"""
    proxies = {}
    
    # 1. 优先检测环境变量中的代理设置（VPN 通常会设置这些）
    http_proxy = os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy")
    https_proxy = os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
    all_proxy = os.environ.get("ALL_PROXY") or os.environ.get("all_proxy")
    socks_proxy = os.environ.get("SOCKS_PROXY") or os.environ.get("socks_proxy") or os.environ.get("SOCKS5_PROXY") or os.environ.get("socks5_proxy")
    
    if http_proxy:
        proxies["http"] = http_proxy
    if https_proxy:
        proxies["https"] = https_proxy
    if socks_proxy:
        # SOCKS5 代理可以同时用于 http 和 https（需要安装 requests[socks]）
        # 格式：socks5://host:port 或 socks5h://host:port（DNS 解析通过代理）
        if not socks_proxy.startswith(("socks5://", "socks5h://", "socks4://", "socks4a://")):
            socks_proxy = f"socks5h://{socks_proxy}"
        proxies["http"] = socks_proxy
        proxies["https"] = socks_proxy
    elif all_proxy and not proxies:
        proxies["http"] = all_proxy
        proxies["https"] = all_proxy
    
    # 2. 如果环境变量中没有，尝试从 Windows 注册表读取系统代理设置
    if not proxies and platform.system() == "Windows" and winreg:
        try:
            # 读取 Internet 设置中的代理配置
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"
            )
            try:
                proxy_enable = winreg.QueryValueEx(key, "ProxyEnable")[0]
                if proxy_enable:
                    proxy_server = winreg.QueryValueEx(key, "ProxyServer")[0]
                    if proxy_server:
                        # 格式通常是 "host:port" 或 "http=host:port;https=host:port"
                        if "=" in proxy_server:
                            # 解析多协议代理
                            for part in proxy_server.split(";"):
                                if "=" in part:
                                    proto, addr = part.split("=", 1)
                                    if proto.lower() in ["http", "https"]:
                                        proxies[proto.lower()] = f"http://{addr}"
                        else:
                            # 单一代理服务器
                            proxies["http"] = f"http://{proxy_server}"
                            proxies["https"] = f"http://{proxy_server}"
            finally:
                winreg.CloseKey(key)
        except Exception:
            pass  # 如果读取失败，忽略
    
    # 3. 返回配置
    if proxies:
        print(f"[INFO] 检测到代理设置，将使用代理访问 Google Play: {list(proxies.keys())}")
        return {"proxies": proxies, "verify": True}
    else:
        # 没有检测到代理，但不强制禁用（让 requests 尝试自动检测）
        print(f"[INFO] 未检测到代理设置，将直接访问 Google Play（可能需要 VPN）")
        return {"verify": True}  # 不设置 proxies，让 requests 使用系统默认

# 统一的请求配置
# 国内网站：禁用代理
NO_PROXY_CONFIG = {"proxies": {"http": None, "https": None}, "verify": True}
# Google Play：使用系统代理（如果存在）
PROXY_CONFIG = get_proxy_config()

# ============================================================
# 通用工具函数
# ============================================================

DISCLAIMER_PATTERNS: List[re.Pattern] = [
    re.compile(r"(?i)requires\s+.*account"),
    re.compile(r"(?i)internet\s+connection\s+required"),
    re.compile(r"(?i)in-app\s+purchases?"),
    re.compile(r"(?i)may\s+contain\s+content\s+not\s+appropriate"),
    re.compile(r"(?i)nudity|sexual\s+content|gore|violence"),
    re.compile(r"(?i)online\s+interactions\s+not\s+rated"),
    re.compile(r"(?i)third[-\s]?party\s+eula"),
    re.compile(r"本游戏.*适合.*岁.*用户"),
    re.compile(r"游戏.*实名认证"),
    re.compile(r"抵制不良游戏.*拒绝盗版游戏"),
    re.compile(r"注意自我保护.*谨防受骗上当"),
    re.compile(r"适度游戏益脑.*沉迷游戏伤身"),
    re.compile(r"健康游戏忠告"),
    re.compile(r"本游戏.*版号"),
    re.compile(r"出版单位|运营单位|批准文号"),
]


def remove_emoji(text: str) -> str:
    emoji_re = re.compile(
        "["
        "\U0001F300-\U0001F5FF"
        "\U0001F600-\U0001F64F"
        "\U0001F680-\U0001F6FF"
        "\U0001F700-\U0001F77F"
        "\U0001F780-\U0001F7FF"
        "\U0001F800-\U0001F8FF"
        "\U0001F900-\U0001F9FF"
        "\U0001FA00-\U0001FA6F"
        "\U0001FA70-\U0001FAFF"
        "\u2600-\u26FF"
        "\u2700-\u27BF"
        "]+",
        flags=re.UNICODE,
    )
    return emoji_re.sub("", text)


def strip_html(html: str) -> str:
    if not html:
        return ""
    soup = BeautifulSoup(html, "html.parser")
    for br in soup.find_all(["br", "p", "li"]):
        br.append("\n")
    text = soup.get_text(separator=" ", strip=True)
    return text


def clean_text(text: str) -> str:
    if not text:
        return ""
    text = strip_html(text)
    text = remove_emoji(text)

    for pat in DISCLAIMER_PATTERNS:
        text = pat.sub("", text)

    text = re.sub(r"https?://\S+", "", text, flags=re.IGNORECASE)
    text = text.replace("\u00a0", " ")
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    text = re.sub(r"\s+\n", "\n", text)
    text = re.sub(r"\n\s+", "\n", text)
    text = text.strip(" -\n\t")
    return text.strip()


def split_sentences_zh(text: str) -> List[str]:
    if not text:
        return []
    parts = re.split(r"(?<=[。！？；…\.\!\?\;])\s*", text)
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(p) < 6:
            continue
        out.append(p)
    return out


def pick_top_sentences(text: str, k: int = 2) -> List[str]:
    sents = split_sentences_zh(text)
    if not sents:
        return []
    ranked = sorted(
        enumerate(sents),
        key=lambda it: (-(1 if it[0] < 2 else 0), -len(it[1])),
    )
    chosen = []
    seen = set()
    for _, s in ranked:
        if s in seen:
            continue
        chosen.append(s)
        seen.add(s)
        if len(chosen) >= k:
            break
    return chosen


def join_to_2_4_sentences(base: List[str], extra: List[str]) -> str:
    sents: List[str] = []
    for s in base + extra:
        s = s.strip()
        if not s:
            continue
        sents.append(s)
        if len(sents) >= 4:
            break
    if len(sents) == 1 and extra:
        sents.append(extra[0])
    return "".join(sents[:4])


def safe_filename(name: str) -> str:
    name = re.sub(r'[<>:"/\\|?*]+', "_", name)
    name = re.sub(r"\s+", " ", name).strip()
    return name[:120] if len(name) > 120 else name


def _call_ps_auto_cover(
    template_psd: Path,
    icon_path: Path,
    cover_path: Path,
    output_dir: Path,
    icon_layer_name: str = "icon",
    cover_layer_name: str = "cover",
    ps_exe: Optional[Path] = None,
) -> None:
    """调用 PS 自动套模板脚本"""
    try:
        # 导入 PS 脚本模块
        script_dir = Path(__file__).parent
        ps_script = script_dir / "ps_auto_cover.py"
        
        if not ps_script.exists():
            print(f"[WARN] PS 脚本不存在: {ps_script}，跳过 PS 处理")
            return
        
        # 生成输出文件名
        output_jpg = output_dir / "cover_final.jpg"
        
        # 导入 ps_auto_cover 模块的函数
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location("ps_auto_cover", ps_script)
            ps_module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(ps_module)
            
            # 调用 run_ps_script
            print(f"\n[INFO] 正在调用 Photoshop 自动套模板...")
            success, message = ps_module.run_ps_script(
                template_psd=template_psd,
                icon_path=icon_path,
                cover_path=cover_path,
                output_jpg=output_jpg,
                icon_layer_name=icon_layer_name,
                cover_layer_name=cover_layer_name,
                ps_exe=ps_exe,
            )
            
            if success:
                print(f"[OK] {message}")
            else:
                print(f"[WARN] {message}")
        except Exception as e:
            print(f"[WARN] 调用 PS 脚本时出错: {e}")
    
    except subprocess.TimeoutExpired:
        print(f"[WARN] PS 处理超时（超过5分钟）")
    except Exception as e:
        print(f"[WARN] 调用 PS 脚本时出错: {e}")


# 统一的请求配置：禁用代理
NO_PROXY_CONFIG = {"proxies": {"http": None, "https": None}, "verify": True}

def download_image(url: str, save_path: Path, timeout: int = 30) -> bool:
    """下载图片到指定路径，成功返回 True"""
    if not url:
        return False
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
        }
        r = requests.get(url, headers=headers, timeout=timeout, stream=True, **NO_PROXY_CONFIG)
        r.raise_for_status()
        save_path.parent.mkdir(parents=True, exist_ok=True)
        with open(save_path, "wb") as f:
            for chunk in r.iter_content(chunk_size=8192):
                f.write(chunk)
        return True
    except Exception as e:
        print(f"[WARN] 下载图片失败: {url} -> {e}")
        return False


def get_image_size(image_path: Path) -> Optional[Tuple[int, int]]:
    """获取图片尺寸，返回 (width, height)"""
    try:
        from PIL import Image
        with Image.open(image_path) as img:
            return img.size
    except ImportError:
        # 如果 PIL 未安装，返回 None（不影响下载）
        return None
    except Exception:
        return None


def filter_high_resolution_images(image_urls: List[str], min_width: int = 800, min_height: int = 600) -> List[str]:
    """筛选高分辨率图片（通过 URL 中的尺寸参数判断）"""
    filtered = []
    for url in image_urls:
        # 从 URL 中提取尺寸（很多 CDN 会在 URL 中包含尺寸信息）
        # 例如：https://example.com/image.jpg?w=1920&h=1080
        # 或者：https://example.com/image_1920x1080.jpg
        width = None
        height = None
        
        # 尝试从 URL 参数提取
        if "w=" in url or "width=" in url:
            width_match = re.search(r"[wW](?:idth)?=(\d+)", url)
            height_match = re.search(r"[hH](?:eight)?=(\d+)", url)
            if width_match:
                width = int(width_match.group(1))
            if height_match:
                height = int(height_match.group(1))
        
        # 尝试从文件名提取（如 image_1920x1080.jpg）
        if not width or not height:
            size_match = re.search(r"(\d+)x(\d+)", url)
            if size_match:
                width = int(size_match.group(1))
                height = int(size_match.group(2))
        
        # 如果提取到尺寸，检查是否符合要求
        if width and height:
            if width >= min_width and height >= min_height:
                filtered.append(url)
        else:
            # 如果无法从 URL 判断，保留（后续下载后检查实际尺寸）
            filtered.append(url)
    
    return filtered


# ============================================================
# TapTap 数据源（国内手游）
# ============================================================

TAPTAP_SEARCH_URL = "https://www.taptap.cn/search/{keyword}"
TAPTAP_DETAIL_URL = "https://www.taptap.cn/app/{app_id}"
TAPTAP_API_DETAIL = "https://www.taptap.cn/webapiv2/app/v4/detail"


def taptap_search(term: str, limit: int = 5) -> List[Dict[str, Any]]:
    """TapTap 搜索游戏，返回候选列表"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    
    # TapTap 的搜索 API
    search_api = "https://www.taptap.cn/webapiv2/search/v2/app"
    params = {
        "kw": term,
        "from": 0,
        "limit": limit,
        "X-UA": "V=1&PN=WebApp&LANG=zh_CN&VN_CODE=102&LOC=CN&PLT=PC&DS=Android&UID=&VID=&DT=PC&OS=Windows&OSV=10",
    }
    
    try:
        r = requests.get(search_api, params=params, headers=headers, timeout=20, **NO_PROXY_CONFIG)
        r.raise_for_status()
        data = r.json()
        
        results = []
        items = data.get("data", {}).get("list", [])
        for item in items[:limit]:
            app_info = item.get("app", {})
            if app_info:
                results.append({
                    "id": app_info.get("id"),
                    "name": app_info.get("title"),
                    "icon": app_info.get("icon", {}).get("original_url") or app_info.get("icon", {}).get("url"),
                    "score": app_info.get("stat", {}).get("rating", {}).get("score"),
                })
        return results
    except Exception as e:
        print(f"[WARN] TapTap 搜索失败: {e}")
        return []


def taptap_detail(app_id: int) -> Dict[str, Any]:
    """获取 TapTap 游戏详情"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept": "application/json",
        "Accept-Language": "zh-CN,zh;q=0.9",
    }
    
    params = {
        "id": app_id,
        "X-UA": "V=1&PN=WebApp&LANG=zh_CN&VN_CODE=102&LOC=CN&PLT=PC&DS=Android&UID=&VID=&DT=PC&OS=Windows&OSV=10",
    }
    
    r = requests.get(TAPTAP_API_DETAIL, params=params, headers=headers, timeout=20, **NO_PROXY_CONFIG)
    r.raise_for_status()
    data = r.json()
    
    app_data = data.get("data", {})
    
    # 提取标签
    tags = []
    for tag in app_data.get("tags", []):
        if tag.get("value"):
            tags.append(tag.get("value"))
    
    # 提取 icon
    icon_info = app_data.get("icon", {})
    icon_url = icon_info.get("original_url") or icon_info.get("url", "")
    
    # 提取截图（获取更多截图，用于封面图）
    screenshots = []
    all_screenshots = app_data.get("screenshots", [])
    for ss in all_screenshots:
        url = ss.get("original_url") or ss.get("url")
        if url:
            screenshots.append(url)
    
    return {
        "id": app_data.get("id"),
        "name": app_data.get("title", ""),
        "description": app_data.get("description", {}).get("text", ""),
        "summary": app_data.get("summary", {}).get("text", ""),
        "tags": tags,
        "icon_url": icon_url,
        "screenshots": screenshots,  # 获取所有截图，不限制数量
        "score": app_data.get("stat", {}).get("rating", {}).get("score"),
        "url": f"https://www.taptap.cn/app/{app_id}",
    }


# ============================================================
# Google Play 数据源（海外手游）
# ============================================================

GPLAY_DETAIL_URL = "https://play.google.com/store/apps/details"


def gplay_search(term: str, lang: str = "zh-CN", limit: int = 5) -> List[Dict[str, Any]]:
    """Google Play 搜索游戏"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": lang,
    }
    
    search_url = f"https://play.google.com/store/search?q={quote(term)}&c=apps&hl={lang}"
    
    try:
        # Google Play 使用系统代理配置
        r = requests.get(search_url, headers=headers, timeout=20, **PROXY_CONFIG)
        r.raise_for_status()
        soup = BeautifulSoup(r.text, "html.parser")
        
        results = []
        # 查找应用卡片
        for link in soup.select('a[href*="/store/apps/details?id="]'):
            href = link.get("href", "")
            if "id=" in href:
                pkg_id = href.split("id=")[1].split("&")[0]
                # 找名字
                name_elem = link.select_one('span[class*="DdYX5"]') or link.select_one('div[class*="vWM94c"]')
                name = name_elem.get_text(strip=True) if name_elem else pkg_id
                
                if pkg_id and not any(r["id"] == pkg_id for r in results):
                    results.append({
                        "id": pkg_id,
                        "name": name,
                    })
                    if len(results) >= limit:
                        break
        
        return results
    except Exception as e:
        print(f"[WARN] Google Play 搜索失败: {e}")
        return []


def gplay_detail(package_id: str, lang: str = "zh-CN") -> Dict[str, Any]:
    """获取 Google Play 应用详情"""
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": lang,
    }
    
    url = f"{GPLAY_DETAIL_URL}?id={package_id}&hl={lang}"
    # Google Play 使用系统代理配置
    r = requests.get(url, headers=headers, timeout=20, **PROXY_CONFIG)
    r.raise_for_status()
    soup = BeautifulSoup(r.text, "html.parser")
    
    # 提取名称
    name = ""
    name_elem = soup.select_one('h1[itemprop="name"]') or soup.select_one('h1')
    if name_elem:
        name = name_elem.get_text(strip=True)
    
    # 提取描述
    description = ""
    desc_elem = soup.select_one('div[data-g-id="description"]') or soup.select_one('meta[name="description"]')
    if desc_elem:
        if desc_elem.name == "meta":
            description = desc_elem.get("content", "")
        else:
            description = desc_elem.get_text(separator="\n", strip=True)
    
    # 提取 icon
    icon_url = ""
    icon_elem = soup.select_one('img[itemprop="image"]') or soup.select_one('img[alt*="图标"]') or soup.select_one('img[alt*="icon"]')
    if icon_elem:
        icon_url = icon_elem.get("src", "")
        # 获取高清版本
        if "=w" in icon_url:
            icon_url = icon_url.split("=w")[0] + "=w512-h512"
    
    # 提取标签/类型
    tags = []
    for tag_elem in soup.select('a[itemprop="genre"]'):
        tag = tag_elem.get_text(strip=True)
        if tag:
            tags.append(tag)
    
    # 提取截图（获取更多截图，用于封面图）
    screenshots = []
    for img in soup.select('img[data-screenshot-item-index]'):
        src = img.get("src") or img.get("data-src")
        if src:
            screenshots.append(src)
    
    return {
        "id": package_id,
        "name": name or package_id,
        "description": description,
        "summary": "",
        "tags": tags,
        "icon_url": icon_url,
        "screenshots": screenshots,  # 获取所有截图
        "score": None,
        "url": url,
    }


# ============================================================
# 文案生成
# ============================================================

def extract_game_details(text: str, tags: List[str]) -> Tuple[str, str, List[str], List[str], str]:
    """提取：玩家身份、目标/目的、具体动作链、游戏特色元素、世界观描述"""
    role = ""
    purpose = ""
    actions = []
    game_features = []  # 游戏特色元素（如"冰箱搬运工"、"食物投掷器"等）
    world_setting = ""  # 世界观描述
    
    all_text = text[:1200]  # 扩大范围以获取更多细节
    
    # 提取玩家身份：寻找"扮演一名XX"、"扮演一个XX"、"成为XX"等
    role_patterns = [
        re.compile(r"(扮演|成为|作为|是)(一名|一个|一位|一名|)(.{1,20}?)(，|。|！|$|的)"),
        re.compile(r"(.{1,20}?)(之子|之子|之子|背包客|冒险者|勇者|指挥官|主人|管理者|玩家)(，|。|！|$)"),
        re.compile(r"玩家(将)?(扮演|成为|作为)(.{1,20}?)(，|。|！|$)"),
    ]
    
    for pattern in role_patterns:
        matches = pattern.findall(all_text)
        if matches:
            for match in matches[:2]:
                if isinstance(match, tuple):
                    parts = [m.strip() for m in match if m and m.strip()]
                    extracted = "".join(parts)
                else:
                    extracted = match.strip()
                
                # 清理
                extracted = re.sub(r"^(扮演|成为|作为|是|玩家(将)?)", "", extracted)
                extracted = extracted.strip("，。！.!的")
                
                # 提取具体的角色名
                if "一名" in extracted or "一个" in extracted or "一位" in extracted:
                    role_match = re.search(r"(一名|一个|一位)(.{1,15}?)(，|。|！|$|的)", extracted)
                    if role_match:
                        role = role_match.group(2).strip()
                    else:
                        role = extracted.replace("一名", "").replace("一个", "").replace("一位", "").strip()
                elif any(word in extracted for word in ["之子", "背包客", "冒险者", "勇者", "指挥官"]):
                    role = extracted
                
                if role and len(role) > 1 and len(role) < 20:
                    break
            if role:
                break
    
    # 如果没找到，尝试从描述中提取角色关键词
    if not role:
        role_keywords = ["冥王之子", "背包客", "冒险者", "勇者", "战士", "英雄", "指挥官", "主人"]
        for keyword in role_keywords:
            if keyword in all_text:
                role = keyword
                break
    
    # 如果还是没找到，从标签推断
    if not role:
        tag_to_role = {
            "角色扮演": "冒险者",
            "策略": "指挥官",
            "动作": "战士",
            "RPG": "勇者",
            "经营": "经营者",
            "模拟": "管理者",
        }
        for tag in tags[:5]:
            if tag in tag_to_role:
                role = tag_to_role[tag]
                break
    
    if not role:
        role = "冒险者"  # 默认
    
    # 提取目标/目的：寻找"为了XX"、"逃离XX"、"探索XX"等
    purpose_patterns = [
        re.compile(r"(为了|为了|逃离|探索|寻找|拯救|征服|重建|保护)(.{1,25}?)(，|。|！|$|你)"),
        re.compile(r"(.{1,20}?)(的目标|的目的|的任务)(.{1,20}?)(，|。|！|$)"),
    ]
    
    for pattern in purpose_patterns:
        matches = pattern.findall(all_text)
        if matches:
            for match in matches[:2]:
                if isinstance(match, tuple):
                    parts = [m.strip() for m in match if m and m.strip()]
                    extracted = "".join(parts)
                else:
                    extracted = match.strip()
                
                extracted = extracted.strip("，。！.!")
                if len(extracted) > 3 and len(extracted) < 30:
                    purpose = extracted
                    break
            if purpose:
                break
    
    # 如果没找到明确的目标，尝试从描述第一句推断
    if not purpose:
        first_sent = pick_top_sentences(all_text, k=1)
        if first_sent:
            first = first_sent[0]
            if "逃离" in first:
                purpose_match = re.search(r"逃离(.{1,20}?)(，|。|！|$)", first)
                if purpose_match:
                    purpose = "逃离" + purpose_match.group(1)
            elif "探索" in first:
                purpose_match = re.search(r"探索(.{1,20}?)(，|。|！|$)", first)
                if purpose_match:
                    purpose = "探索" + purpose_match.group(1)
    
    # 提取世界观和场景设置
    setting_patterns = [
        re.compile(r"(.{1,40}?)(迷宫|地牢|地下城|世界|大陆|王国|城市|末世|后末世|奇异|神秘)(.{1,30}?)(，|。|！|$)"),
        re.compile(r"在(.{1,30}?)(中|里)(.{1,30}?)(，|。|！|$)"),
    ]
    
    for pattern in setting_patterns:
        matches = pattern.findall(all_text[:600])
        if matches:
            for match in matches[:1]:
                if isinstance(match, tuple):
                    parts = [m.strip() for m in match if m and m.strip()]
                    extracted = "".join(parts)
                else:
                    extracted = match.strip()
                extracted = extracted.strip("，。！.!")
                if len(extracted) > 5 and len(extracted) < 60:
                    world_setting = extracted
                    break
            if world_setting:
                break
    
    # 提取具体动作链（包含对象，更详细）
    action_patterns = [
        re.compile(r"(选择|收集|组建|招募|培养|升级|强化)(.{1,25}?)(，|。|！|$|和|、)"),
        re.compile(r"(探索|进入|挑战|对抗|击败|战斗|展开|发起)(.{1,25}?)(，|。|！|$|和|、)"),
        re.compile(r"(经营|管理|建造|制造|合成|打造|强化)(.{1,25}?)(，|。|！|$|和|、)"),
    ]
    
    for pattern in action_patterns:
        matches = pattern.findall(all_text[:800])
        if matches:
            for match in matches[:5]:
                if isinstance(match, tuple):
                    parts = [m.strip() for m in match if m and m.strip()]
                    extracted = "".join(parts)
                else:
                    extracted = match.strip()
                extracted = extracted.strip("，。！.!和、")
                # 确保动作有意义且不重复
                if len(extracted) > 3 and len(extracted) < 35:
                    if extracted not in actions and extracted not in ["你的", "他们", "这些", "那些"]:
                        actions.append(extracted)
                        if len(actions) >= 6:
                            break
            if len(actions) >= 6:
                break
    
    # 提取游戏特色元素（具体道具、角色、机制）
    feature_patterns = [
        re.compile(r"(.{1,25}?)(冰箱|投掷器|召唤师|搬运工|忍者|巫师|异教徒|英雄|角色|职业|技能|饼干|武器|装备|道具)(.{0,20}?)(，|。|！|$|和|、)"),
        re.compile(r"(用|拿|使用|操控|指挥|化身)(.{1,30}?)(，|。|！|$|和|、)"),
        re.compile(r"(.{1,30}?)(搬|投|召唤|变身|组合|搭配)(.{0,25}?)(，|。|！|$|和|、)"),
    ]
    
    for pattern in feature_patterns:
        matches = pattern.findall(all_text[:1000])
        if matches:
            for match in matches[:6]:
                if isinstance(match, tuple):
                    parts = [m.strip() for m in match if m and m.strip()]
                    extracted = "".join(parts)
                else:
                    extracted = match.strip()
                extracted = extracted.strip("，。！.!和、用拿使用操控指挥化身")
                # 过滤掉无意义的内容
                if len(extracted) > 3 and len(extracted) < 35:
                    # 确保包含有意义的词汇
                    if any(word in extracted for word in ["冰箱", "投掷", "召唤", "忍者", "巫师", "搬运", "英雄", "职业", "技能", "装备", "道具", "武器"]):
                        if extracted not in game_features and not any(f in extracted for f in game_features):
                            game_features.append(extracted)
                            if len(game_features) >= 5:
                                break
            if len(game_features) >= 5:
                break
    
    # 如果没有提取到特色，尝试从描述中找具体的职业/角色名
    if len(game_features) < 2:
        role_pattern = re.compile(r"(.{1,20}?)(巫师|异教徒|忍者|召唤师|搬运工|英雄|战士|法师|射手|刺客)(.{0,15}?)(，|。|！|$|和|、)")
        role_matches = role_pattern.findall(all_text[:600])
        for match in role_matches[:3]:
            if isinstance(match, tuple):
                parts = [m.strip() for m in match if m and m.strip()]
                extracted = "".join(parts).strip("，。！.!和、")
                if len(extracted) > 2 and len(extracted) < 25:
                    if extracted not in game_features:
                        game_features.append(extracted)
                        if len(game_features) >= 3:
                            break
    
    # 如果没有提取到足够的动作，从描述中提取关键句子
    if len(actions) < 3:
        key_sentences = pick_top_sentences(all_text, k=5)
        for sent in key_sentences:
            # 提取包含动作的短语
            action_match = re.search(r"(.{1,30}?)(选择|收集|组建|探索|挑战|战斗|经营|管理)(.{1,20}?)(，|。|！|$)", sent)
            if action_match:
                action_phrase = "".join(action_match.groups()[:3]).strip("，。！")
                if action_phrase and action_phrase not in actions and len(action_phrase) < 35:
                    actions.append(action_phrase)
                    if len(actions) >= 5:
                        break
    
    # 如果还是没有，使用默认但更具体的动作
    if not actions:
        if "策略" in tags or "策略" in all_text:
            actions = ["选择战利品组建队伍", "指挥小人投入战斗", "与其他玩家展开对决"]
        elif "RPG" in tags or "角色扮演" in tags:
            actions = ["探索奇异世界", "收集装备道具", "升级角色能力", "与强大敌人战斗"]
        elif "动作" in tags:
            actions = ["探索未知领域", "收集各种道具", "解决复杂谜题", "与敌人激烈战斗"]
        else:
            actions = ["探索游戏世界", "收集有用物品", "解决各种难题", "与敌人展开战斗"]
    
    return role, purpose, actions, game_features, world_setting


def make_variants(
    name: str,
    summary: str,
    description: str,
    tags: List[str],
) -> Dict[str, str]:
    """生成三种风格的短视频文案（动作链风格，更详细）"""
    # 合并所有文本用于分析
    full_text = (summary + " " + description).strip()
    
    # 提取：玩家身份、目标/目的、动作链、游戏特色、世界观
    role, purpose, actions, game_features, world_setting = extract_game_details(full_text, tags)
    
    # 确定角色前的量词
    role_prefix = "一名" if len(role) < 6 else "一个"
    if any(word in role for word in ["之子", "背包客", "冒险者", "勇者"]):
        role_prefix = "一名"
    
    # 构建动作链文本
    def build_action_chain(action_list: List[str], max_actions: int = 4) -> str:
        """构建动作链：探索XX，收集XX，解决XX，与XX战斗"""
        if not action_list:
            return ""
        # 取前N个动作
        selected = action_list[:max_actions]
        # 格式化：最后一个用"与XX战斗"，前面的用逗号分隔
        if len(selected) == 1:
            return selected[0]
        elif len(selected) == 2:
            return f"{selected[0]}，{selected[1]}"
        else:
            # 最后一个单独处理
            last = selected[-1]
            rest = "，".join(selected[:-1])
            if "战斗" in last or "对抗" in last:
                return f"{rest}，与{last.replace('战斗', '').replace('对抗', '').strip()}战斗"
            else:
                return f"{rest}，{last}"
    
    # 从描述中提取更多具体细节
    desc_sents = pick_top_sentences(description, k=4)
    summary_sents = pick_top_sentences(summary, k=2)
    all_details = desc_sents + summary_sents
    
    action_chain = build_action_chain(actions, max_actions=4)
    
    # 构建更详细的文案
    
    # 爽点版："在这里玩家将扮演一名XX，在XX中，为了XX，你将XX，XX，体验XX。"
    fun_parts = []
    fun_parts.append(f"在这里玩家将扮演{role_prefix}{role}，")
    
    # 添加世界观/场景
    if world_setting:
        fun_parts.append(f"在{world_setting}中，")
    elif all_details:
        # 从第一句提取场景
        first_sent = all_details[0]
        setting_match = re.search(r"(.{1,30}?)(迷宫|地牢|地下城|世界|大陆|中|里)(.{0,20}?)(，|。|！|$)", first_sent)
        if setting_match:
            scene = "".join(setting_match.groups()[:3]).strip("，。！")
            if scene:
                fun_parts.append(f"在{scene}中，")
    
    # 添加目标和动作
    if purpose:
        fun_parts.append(f"为了{purpose}，")
    
    # 添加具体动作链（2-3个动作）
    if len(actions) >= 2:
        fun_parts.append(f"你将{actions[0]}，{actions[1]}，")
        if len(actions) >= 3:
            fun_parts.append(f"{actions[2]}。")
        elif game_features:
            # 如果有特色元素，更详细地描述
            if len(game_features) >= 2:
                fun_parts.append(f"用{game_features[0]}、{game_features[1]}等特色元素，")
            else:
                fun_parts.append(f"用{game_features[0]}等特色元素，")
            fun_parts.append("体验精彩的游戏玩法。")
        else:
            fun_parts.append("体验精彩的游戏内容。")
    elif len(actions) >= 1:
        fun_parts.append(f"你将{actions[0]}，")
        if game_features:
            if len(game_features) >= 2:
                fun_parts.append(f"使用{game_features[0]}、{game_features[1]}等特色机制，")
            else:
                fun_parts.append(f"使用{game_features[0]}等特色机制，")
        fun_parts.append("体验独特的游戏乐趣。")
    else:
        fun_parts.append("体验精彩的游戏内容。")
    
    fun = "".join(fun_parts)
    
    # 机制版："玩家将扮演一个XX，选择XX，组建XX，用XX等方式，在XX中展开冒险。"
    mech_parts = []
    mech_parts.append(f"玩家将扮演{role_prefix}{role}，")
    
    # 添加具体玩法机制
    if len(actions) >= 3:
        mech_parts.append(f"{actions[0]}，{actions[1]}，{actions[2]}，")
    elif len(actions) >= 2:
        mech_parts.append(f"{actions[0]}，{actions[1]}，")
    elif len(actions) >= 1:
        mech_parts.append(f"{actions[0]}，")
    
    # 添加游戏特色元素（更详细）
    if game_features:
        if len(game_features) >= 3:
            features_str = "、".join(game_features[:3])
            mech_parts.append(f"用{features_str}等丰富元素，")
        elif len(game_features) >= 2:
            features_str = "、".join(game_features[:2])
            mech_parts.append(f"用{features_str}等方式，")
        else:
            mech_parts.append(f"用{game_features[0]}等特色机制，")
    
    # 添加场景或补充描述
    if world_setting:
        mech_parts.append(f"在{world_setting}中展开冒险。")
    elif all_details:
        # 找一个包含机制的句子
        for sent in all_details[:3]:
            if any(word in sent for word in ["战斗", "策略", "组建", "选择", "技能", "机制"]):
                mech_parts.append(sent[:55] + "。")
                break
        else:
            mech_parts.append(all_details[0][:55] + "。")
    else:
        mech_parts.append("体验丰富的游戏机制。")
    
    mech = "".join(mech_parts)
    
    # 剧情版：更详细的世界观和故事
    story_parts = []
    story_parts.append(f"玩家将扮演{role_prefix}{role}，")
    
    # 添加世界观
    if world_setting:
        story_parts.append(f"在{world_setting}，")
    elif all_details:
        # 提取第一句作为场景设置
        first_sent = all_details[0]
        if len(first_sent) > 10 and len(first_sent) < 80:
            story_parts.append(f"{first_sent[:60]}，")
    
    # 添加目标和动作
    if purpose:
        story_parts.append(f"为了{purpose}，")
    
    # 添加动作和特色
    if len(actions) >= 2:
        story_parts.append(f"你将{actions[0]}，{actions[1]}，")
    elif len(actions) >= 1:
        story_parts.append(f"你将{actions[0]}，")
    
    # 添加游戏特色或世界观细节（更详细）
    if game_features:
        if len(game_features) >= 2:
            story_parts.append(f"通过{game_features[0]}、{game_features[1]}等特色玩法，")
        else:
            story_parts.append(f"通过{game_features[0]}等特色玩法，")
    
    # 补充世界观描述
    for sent in all_details[1:]:
        if any(word in sent for word in ["世界", "故事", "冒险", "传说", "神话", "背景"]):
            story_parts.append(sent[:50] + "。")
            break
    else:
        if all_details and len(all_details) > 1:
            story_parts.append(all_details[1][:50] + "。")
        else:
            story_parts.append("在这个充满未知的世界中展开冒险。")
    
    story = "".join(story_parts)
    
    # 确保每版文案在合理长度内（2-4句，总长度不超过250字，更详细）
    def limit_length(text: str, max_chars: int = 250) -> str:
        if len(text) <= max_chars:
            return text
        # 在句号处截断
        truncated = text[:max_chars]
        last_period = max(
            truncated.rfind("。"),
            truncated.rfind("！"),
            truncated.rfind("？"),
        )
        if last_period > max_chars * 0.5:  # 如果找到的句号不太靠前
            return truncated[:last_period + 1]
        # 如果找不到句号，在最后一个逗号处截断
        last_comma = truncated.rfind("，")
        if last_comma > max_chars * 0.6:
            return truncated[:last_comma + 1]
        return truncated + "..."
    
    # 只返回机制版（改名为"文案"）
    mech = limit_length(mech)
    
    return {"文案": mech}


def generate_game_intro(name: str, description: str, tags: List[str], summary: str = "") -> str:
    """生成游戏简介：《XXX》是一款XXX的手游"""
    # 游戏类型关键词（按优先级排序，优先级高的类型在前）
    # 注意：避免误判，比如"地牢冒险"优先级应该高于"模拟经营"
    type_keywords = {
        # 高优先级：核心玩法类型
        "地牢": "地牢",
        "Roguelike": "Roguelike",
        "Rogue-like": "Roguelike",
        "roguelike": "Roguelike",
        "角色扮演": "角色扮演",
        "RPG": "RPG",
        "动作": "动作",
        "策略": "策略",
        "冒险": "冒险",
        "卡牌": "卡牌",
        "塔防": "塔防",
        "回合制": "回合制",
        # 低优先级：辅助类型（可能被误判）
        "模拟": "模拟",
        "经营": "经营",
        "放置": "放置",
        "消除": "消除",
    }
    
    # 核心类型（这些优先级最高，不会被其他类型覆盖）
    core_types = ["地牢", "Roguelike", "Rogue-like", "roguelike", "角色扮演", "RPG", "动作", "策略", "冒险", "卡牌", "塔防", "回合制"]
    
    # 需要排除的组合（如果出现核心类型，排除这些次要类型）
    exclude_combos = {
        "地牢": ["模拟", "经营"],
        "Roguelike": ["模拟", "经营"],
        "冒险": ["模拟", "经营"],
    }
    
    # 玩法特色关键词
    feature_keywords = [
        "探险", "探索", "收集", "战斗", "升级", "建造", "经营",
        "回合制", "即时", "放置", "自动", "手动", "策略", "冒险",
        "地牢", "迷宫", "地下城", "爬塔", "生存", "竞技"
    ]
    
    game_types = []
    features = []
    core_type_found = False
    minor_types = []  # 次要类型（如"模拟"、"经营"）
    
    # 先从标签中提取核心类型
    for tag in tags:
        # 检查是否是核心游戏类型
        if tag in type_keywords:
            type_value = type_keywords[tag]
            # 如果是核心类型
            if any(ct.lower() in tag.lower() for ct in core_types):
                if type_value not in game_types:
                    game_types.insert(0, type_value)  # 核心类型放在前面
                    core_type_found = True
            # 如果是次要类型，单独记录
            elif type_value in ["模拟", "经营", "放置", "消除"]:
                if type_value not in minor_types:
                    minor_types.append(type_value)
            # 其他类型
            elif type_value not in game_types:
                game_types.append(type_value)
        # 检查是否是玩法特色（排除"模拟经营"这样的组合标签）
        elif any(keyword in tag for keyword in feature_keywords):
            # 如果标签是"模拟经营"，跳过（这是次要类型）
            if tag not in ["模拟经营", "模拟", "经营"]:
                if tag not in features:
                    features.append(tag)
    
    # 如果找到了核心类型，排除冲突的次要类型
    if core_type_found:
        excluded_types = []
        for core_type in game_types:
            if core_type in exclude_combos:
                excluded_types.extend(exclude_combos[core_type])
        # 排除所有次要类型
        excluded_types.extend(["模拟", "经营", "模拟经营"])
        game_types = [gt for gt in game_types if gt not in excluded_types]
        minor_types = []  # 清空次要类型，不添加到最终结果
    
    # 合并描述文本（包括 summary 和 description）
    all_desc_text = (summary + " " + description).strip()
    
    # 优先从描述的第一句提取类型信息（通常最准确）
    # 例如："《贪婪洞窟》是一款地牢探险Roguelike手游"
    first_sentences = pick_top_sentences(all_desc_text, k=2)
    if first_sentences:
        first_sent = first_sentences[0]
        # 尝试提取"是一款XXX手游"中的类型
        intro_match = re.search(r"是(一款|一个)?(.{2,40}?)(手游|游戏)", first_sent)
        if intro_match:
            intro_type_text = intro_match.group(2)
            # 从提取的文本中提取类型关键词（优先核心类型）
            # 先提取核心类型
            for keyword in core_types:
                if keyword.lower() in intro_type_text.lower():
                    type_name = type_keywords.get(keyword, keyword)
                    if type_name not in game_types:
                        game_types.insert(0, type_name)
                        core_type_found = True
            # 再提取其他类型关键词
            for keyword, type_name in type_keywords.items():
                if keyword.lower() in intro_type_text.lower() and type_name not in game_types:
                    # 如果是核心类型（已经在上面处理了），跳过
                    if any(ct.lower() in keyword.lower() for ct in core_types):
                        continue
                    # 如果是次要类型，且已有核心类型，跳过
                    if core_type_found and type_name in ["模拟", "经营", "放置"]:
                        continue
                    game_types.append(type_name)
            # 提取特色词（如"地牢探险"、"Roguelike"）
            for keyword in feature_keywords:
                if keyword in intro_type_text and keyword not in features:
                    features.append(keyword)
            # 如果有"地牢"和"探险"，组合成"地牢探险"
            if "地牢" in intro_type_text and "探险" in intro_type_text and "地牢探险" not in features:
                features.insert(0, "地牢探险")
    
    # 从描述中提取（如果标签中没有足够的信息或需要补充）
    if len(game_types) < 2 or len(features) < 1:
        desc_text = all_desc_text[:1200].lower()  # 扩大范围
        
        # 从描述中提取游戏类型（优先提取核心类型）
        # 先提取核心类型
        for keyword in core_types:
            if keyword.lower() in desc_text:
                type_name = type_keywords.get(keyword, keyword)
                if type_name not in game_types:
                    game_types.insert(0, type_name)
                    core_type_found = True
        
        # 再提取其他类型（如果没有核心类型或需要补充）
        if not core_type_found or len(game_types) < 2:
            for keyword, type_name in type_keywords.items():
                if keyword.lower() in desc_text and type_name not in game_types:
                    # 如果已有核心类型，跳过冲突的次要类型
                    if core_type_found and type_name in ["模拟", "经营", "放置"]:
                        # 如果已经识别到地牢、Roguelike、冒险等核心类型，跳过次要类型
                        has_conflict = any(ct in str(game_types) for ct in ["地牢", "Roguelike", "冒险", "RPG", "动作"])
                        if has_conflict:
                            continue
                    # 如果是次要类型，单独记录
                    if type_name in ["模拟", "经营", "放置", "消除"]:
                        if type_name not in minor_types:
                            minor_types.append(type_name)
                    else:
                        game_types.append(type_name)
                    if len(game_types) >= 3:  # 最多3个类型
                        break
        
        # 如果找到了核心类型，再次排除冲突的次要类型
        if core_type_found:
            excluded_types = []
            for core_type in game_types:
                if core_type in exclude_combos:
                    excluded_types.extend(exclude_combos[core_type])
            game_types = [gt for gt in game_types if gt not in excluded_types]
        
        # 从描述中提取玩法特色
        for keyword in feature_keywords:
            if keyword in desc_text:
                # 提取包含关键词的短语（如"地牢探险"）
                pattern = re.compile(rf"(.{{0,10}}?{keyword}.{{0,10}}?)(，|。|！|$|的|类)")
                matches = pattern.findall(desc_text)
                if matches:
                    for match in matches[:2]:
                        extracted = match[0].strip()
                        # 清理
                        extracted = extracted.strip("的类，。！")
                        if len(extracted) > 1 and len(extracted) < 12:
                            if extracted not in features:
                                features.append(extracted)
                            if len(features) >= 3:
                                break
                elif keyword not in [f.lower() for f in features]:
                    if keyword not in features:
                        features.append(keyword)
                if len(features) >= 3:
                    break
    
    # 如果还是没有，使用标签的前几个（但排除次要类型）
    if not game_types and tags:
        for tag in tags[:3]:
            # 跳过次要类型标签
            if tag not in ["模拟", "经营", "模拟经营", "放置", "竖屏", "单机"]:
                if tag in type_keywords:
                    game_types.append(type_keywords[tag])
                elif tag not in game_types:
                    game_types.append(tag)
                if len(game_types) >= 2:
                    break
    
    # 确保排除所有次要类型（在最终生成前再次检查）
    final_game_types = []
    for gt in game_types:
        # 如果已经有核心类型，跳过所有次要类型
        if core_type_found and gt in ["模拟", "经营", "放置", "消除"]:
            continue
        final_game_types.append(gt)
    
    # 如果没有核心类型，使用次要类型（但这种情况应该很少）
    if not final_game_types:
        final_game_types = game_types[:2] if game_types else ["休闲"]
    
    # 构建简介
    intro_parts = [f"《{name}》是一款"]
    
    # 添加玩法特色（优先使用描述中的特色词）
    # 严格过滤掉"模拟"、"经营"等次要特色
    filtered_features = []
    exclude_features = ["模拟", "经营", "模拟经营", "放置", "竖屏", "单机"]
    for f in features:
        # 跳过包含排除词的特征
        if not any(ex_word in f for ex_word in exclude_features):
            filtered_features.append(f)
    
    if filtered_features:
        # 优先选择更具体的特色（长度较长的）
        selected_features = sorted(filtered_features, key=len, reverse=True)[:2]
        if selected_features:
            # 组合特色
            if len(selected_features) == 2 and any(keyword in selected_features[0] for keyword in ["地牢", "迷宫"]) and "探险" in selected_features[1]:
                intro_parts.append(selected_features[0] + selected_features[1].replace("探险", "") + "的")
            elif len(selected_features) >= 1:
                # 如果是"地牢"，添加"探险"
                if "地牢" in selected_features[0] and "探险" not in selected_features[0]:
                    intro_parts.append(selected_features[0] + "探险的")
                else:
                    intro_parts.append("".join(selected_features[:2]) + "的")
    
    # 添加游戏类型（只使用核心类型）
    if final_game_types:
        # 如果类型中有"地牢"和"Roguelike"，组合成"地牢探险Roguelike"
        if "地牢" in final_game_types and "Roguelike" in final_game_types:
            # 先添加特色（如果有），再添加类型
            if not any("探险" in part for part in intro_parts):
                # 如果没有"探险"，在类型前添加
                type_str = "地牢探险Roguelike"
            else:
                type_str = "Roguelike"
            intro_parts.append(type_str)
        else:
            # 组合类型（最多2个）
            type_str = "".join(final_game_types[:2])
            intro_parts.append(type_str)
    else:
        intro_parts.append("休闲")
    
    # 添加"手游"
    intro_parts.append("手游")
    
    intro = "".join(intro_parts)
    
    # 确保长度合理（不超过50字）
    if len(intro) > 50:
        # 如果太长，简化
        if final_game_types:
            intro = f"《{name}》是一款{final_game_types[0]}手游"
        else:
            intro = f"《{name}》是一款休闲手游"
    
    # 最后检查：如果结果中包含了"模拟经营"，强制替换
    if "模拟经营" in intro or ("模拟" in intro and "经营" in intro):
        # 如果有核心类型，用核心类型替换
        if final_game_types:
            core_type = final_game_types[0]
            if "地牢" in final_game_types:
                intro = f"《{name}》是一款地牢探险Roguelike手游"
            else:
                intro = f"《{name}》是一款{core_type}手游"
        else:
            intro = f"《{name}》是一款冒险手游"
    
    return intro


# ============================================================
# 输出数据结构
# ============================================================

@dataclass
class Output:
    app_id: str
    name: str
    source: str
    url: str
    tags: List[str]
    summary: str
    description: str
    icon_url: str
    icon_local: str
    screenshots: List[str]
    cover_images: List[str]  # 下载的封面图路径列表
    variants: Dict[str, str]


# ============================================================
# 主程序
# ============================================================

def main() -> None:
    ap = argparse.ArgumentParser(description="手游文案抓取工具（TapTap / Google Play）")
    ap.add_argument("--term", type=str, default="", help="搜索关键词（游戏名），留空则进入交互模式")
    ap.add_argument("--english", "--en", type=str, default="", help="游戏英文名（可选，用于提高搜索准确度）")
    ap.add_argument(
        "--source", 
        type=str, 
        default="taptap", 
        choices=["taptap", "gplay", "googleplay"],
        help="数据源：taptap（国内）/ gplay（海外）"
    )
    ap.add_argument("--lang", type=str, default="zh-CN", help="Google Play 语言（默认 zh-CN）")
    ap.add_argument("--outdir", type=str, default="output", help="输出目录")
    ap.add_argument("--no-icon", action="store_true", help="不下载 icon 和封面图")
    ap.add_argument("--ps-template", type=str, default="", help="PS 模板 PSD 文件路径（启用自动套模板）")
    ap.add_argument("--ps-exe", type=str, default="", help="Photoshop 可执行文件路径（如果不提供会自动查找）")
    ap.add_argument("--ps-icon-layer", type=str, default="icon", help="PS 模板中 icon 图层名称（默认: icon）")
    ap.add_argument("--ps-cover-layer", type=str, default="cover", help="PS 模板中封面图层名称（默认: cover）")
    ap.add_argument("--auto-ps", action="store_true", help="自动调用 PS 处理（需要指定 --ps-template）")
    args = ap.parse_args()
    
    source = args.source.lower()
    if source in ("gplay", "googleplay"):
        source = "gplay"
    
    # 如果没提供 term，进入交互模式（避免 Windows 命令行中文编码问题）
    term = args.term.strip()
    english_name = args.english.strip()
    
    if not term:
        print("=" * 50)
        print("手游文案抓取工具")
        print(f"当前数据源: {source}")
        print("=" * 50)
        print()
        try:
            term = input("请输入游戏名（中文）: ").strip()
        except (EOFError, KeyboardInterrupt):
            raise SystemExit("\n已取消")
        if not term:
            raise SystemExit("游戏名不能为空")
        # 询问是否输入英文名
        try:
            has_english = input("是否输入英文名以提高搜索准确度？(Y/N，默认N): ").strip().upper()
        except (EOFError, KeyboardInterrupt):
            has_english = "N"
        if has_english == "Y":
            try:
                english_name = input("请输入游戏英文名（可选，直接回车跳过）: ").strip()
            except (EOFError, KeyboardInterrupt):
                english_name = ""
    
    print(f"[INFO] 数据源: {source}")
    print(f"[INFO] 搜索: {term}")
    if english_name:
        print(f"[INFO] 英文名: {english_name}")
    
    # 搜索：优先使用英文名，如果没结果再用中文名，或组合搜索
    search_terms = []
    if english_name:
        # 优先用英文名搜索
        search_terms.append(english_name)
    # 如果有中文名，也加入搜索列表（作为备选）
    if term:
        search_terms.append(term)
    
    items = []
    tried_terms = []
    
    for search_term in search_terms:
        tried_terms.append(search_term)
        print(f"[INFO] 尝试搜索: {search_term}")
        
        if source == "taptap":
            items = taptap_search(search_term, limit=10)  # 增加结果数量
        else:
            items = gplay_search(search_term, lang=args.lang, limit=10)
        
        if items:
            print(f"[INFO] 使用 '{search_term}' 找到 {len(items)} 个结果")
            break
        else:
            print(f"[WARN] '{search_term}' 未找到结果")
    
    if not items:
        error_msg = f"TapTap 未搜索到：{', '.join(tried_terms)}"
        raise SystemExit(error_msg)
    
    # 检查结果是否与搜索词匹配
    def is_match(game_name: str, search_term: str, en_term: str = "") -> bool:
        """检查游戏名是否与搜索词匹配"""
        game_name_lower = game_name.lower().strip()
        search_lower = search_term.lower().strip()
        en_lower = en_term.lower().strip() if en_term else ""
        
        # 精确匹配
        if game_name_lower == search_lower or game_name_lower == en_lower:
            return True
        
        # 包含匹配（搜索词在游戏名中，但游戏名不能太长）
        if search_lower in game_name_lower:
            # 如果游戏名太长（超过搜索词2倍），可能是错误的匹配
            if len(game_name_lower) <= len(search_lower) * 2 + 5:
                return True
        
        # 英文名匹配
        if en_lower and en_lower in game_name_lower:
            # 英文名匹配时，游戏名长度限制更宽松
            if len(game_name_lower) <= len(en_lower) * 3 + 10:
                return True
        
        # 部分匹配：如果搜索词的关键部分在游戏名中（至少3个字符）
        if len(search_lower) >= 3:
            # 检查是否包含搜索词的主要部分（去掉常见后缀）
            search_key = search_lower.replace("的", "").replace("游戏", "").replace("手游", "").strip()
            if search_key and search_key in game_name_lower:
                if len(game_name_lower) <= len(search_key) * 2 + 5:
                    return True
        
        return False
    
    # 找到匹配的结果
    best = None
    matched_items = []
    
    for item in items:
        item_name = item.get("name", "")
        # 检查是否匹配
        if is_match(item_name, term, english_name):
            matched_items.append(item)
            if best is None:
                best = item
    
    # 如果没有匹配的结果，报错
    if best is None:
        print(f"[ERROR] 搜索结果中没有找到与 '{term}'" + (f" 或 '{english_name}'" if english_name else "") + " 匹配的游戏")
        print(f"[INFO] 搜索到的前5个结果：")
        for i, item in enumerate(items[:5], 1):
            print(f"  {i}. {item.get('name', '未知')}")
        raise SystemExit(f"未找到匹配的游戏：{term}" + (f" / {english_name}" if english_name else ""))
    
    # 如果有多个匹配结果，优先选择最匹配的
    if len(matched_items) > 1:
        term_lower = term.lower()
        en_lower = english_name.lower() if english_name else ""
        
        # 优先选择精确匹配的
        for item in matched_items:
            item_name_lower = item.get("name", "").lower()
            if item_name_lower == term_lower or (en_lower and item_name_lower == en_lower):
                best = item
                break
        
        # 如果没有精确匹配，选择最短的（通常更准确）
        if best == matched_items[0]:
            shortest = min(matched_items, key=lambda x: len(x.get("name", "")))
            best = shortest
    
    app_id = best["id"]
    matched_name = best.get("name", "")
    print(f"[INFO] 找到匹配游戏: {matched_name} (id={app_id})")
    
    # 从主要数据源获取详情（TapTap 或 Google Play）
    if source == "taptap":
        detail = taptap_detail(app_id)
    else:
        detail = gplay_detail(app_id, lang=args.lang)
    
    name = detail.get("name", str(app_id))
    summary = clean_text(detail.get("summary", ""))
    description = clean_text(detail.get("description", ""))
    tags = detail.get("tags", [])
    icon_url = detail.get("icon_url", "")
    screenshots = detail.get("screenshots", [])
    url = detail.get("url", "")
    
    print(f"[INFO] 游戏名: {name}")
    print(f"[INFO] 标签: {', '.join(tags[:5])}")
    
    # 尝试从另一个数据源获取补充信息（TapTap + Google Play 互补）
    gplay_detail_data = None
    if source == "taptap":
        # 如果主要数据源是 TapTap，尝试从 Google Play 获取补充信息
        print(f"[INFO] 尝试从 Google Play 获取补充信息...")
        if english_name:
            # 如果有英文名，用英文名搜索 Google Play
            gplay_search_term = english_name
        else:
            # 否则用中文名
            gplay_search_term = name
        
        try:
            gplay_items = gplay_search(gplay_search_term, lang="zh-CN", limit=3)
            if gplay_items:
                # 尝试找到匹配的游戏
                for gplay_item in gplay_items:
                    gplay_name = gplay_item.get("name", "").lower()
                    if name.lower() in gplay_name or gplay_name in name.lower() or (english_name and english_name.lower() in gplay_name):
                        pkg_id = gplay_item.get("id")
                        print(f"[INFO] 在 Google Play 找到匹配: {gplay_item.get('name')}")
                        gplay_detail_data = gplay_detail(pkg_id, lang="zh-CN")
                        break
        except Exception as e:
            print(f"[WARN] Google Play 访问失败（可能需要 VPN）: {e}")
            print(f"[INFO] 继续使用 TapTap 数据，不影响主流程")
    
    # 合并 Google Play 的数据（如果获取成功）
    if gplay_detail_data:
        print(f"[INFO] 成功从 Google Play 获取补充信息，正在合并...")
        gplay_desc = clean_text(gplay_detail_data.get("description", ""))
        gplay_summary = clean_text(gplay_detail_data.get("summary", ""))
        gplay_screenshots = gplay_detail_data.get("screenshots", [])
        gplay_tags = gplay_detail_data.get("tags", [])
        gplay_icon = gplay_detail_data.get("icon_url", "")
        
        # 合并描述（取更详细的）
        if gplay_desc and len(gplay_desc) > len(description):
            description = description + "\n" + gplay_desc
        elif gplay_desc:
            description = gplay_desc + "\n" + description
        
        # 合并 summary
        if not summary and gplay_summary:
            summary = gplay_summary
        elif gplay_summary and len(gplay_summary) > len(summary):
            summary = gplay_summary
        
        # 合并截图（去重，添加 Google Play 的截图）
        screenshot_urls = set(screenshots)  # 使用 set 去重
        for ss in gplay_screenshots:
            if ss not in screenshot_urls:
                screenshot_urls.add(ss)
        screenshots = list(screenshot_urls)
        print(f"[INFO] 合并后共有 {len(screenshots)} 张截图候选")
        
        # 合并标签
        for tag in gplay_tags:
            if tag not in tags:
                tags.append(tag)
        
        # 如果 TapTap 的 icon 为空或质量不好，使用 Google Play 的
        if not icon_url and gplay_icon:
            icon_url = gplay_icon
            print(f"[INFO] 使用 Google Play 的 icon")
    
    # 生成文案
    variants = make_variants(
        name=name,
        summary=summary,
        description=description,
        tags=tags,
    )
    
    # 生成游戏简介
    game_intro = generate_game_intro(name, description, tags, summary)
    
    # 准备输出目录（为每个游戏创建单独文件夹）
    outdir = Path(args.outdir)
    game_dir_name = safe_filename(name)
    game_dir = outdir / game_dir_name
    game_dir.mkdir(parents=True, exist_ok=True)
    
    # 下载 icon
    icon_local = ""
    if not args.no_icon and icon_url:
        # 确定扩展名
        ext = ".png"
        if ".jpg" in icon_url.lower() or ".jpeg" in icon_url.lower():
            ext = ".jpg"
        elif ".webp" in icon_url.lower():
            ext = ".webp"
        
        icon_path = game_dir / f"icon{ext}"
        
        print(f"[INFO] 下载 icon: {icon_url}")
        if download_image(icon_url, icon_path):
            icon_local = str(icon_path)
            print(f"[OK] icon 已保存: {icon_local}")
        else:
            print(f"[WARN] icon 下载失败")
    
    # 下载封面图（截图）
    cover_images = []
    if not args.no_icon and screenshots:
        # 不筛选分辨率，下载所有封面图
        print(f"[INFO] 找到 {len(screenshots)} 张候选封面图")
        
        # 下载所有候选封面图
        for idx, screenshot_url in enumerate(screenshots[:10], 1):  # 最多下载10张
            # 确定扩展名
            ext = ".jpg"
            if ".png" in screenshot_url.lower():
                ext = ".png"
            elif ".webp" in screenshot_url.lower():
                ext = ".webp"
            
            cover_path = game_dir / f"cover{idx}{ext}"
            print(f"[INFO] 下载封面图 {idx}: {screenshot_url}")
            if download_image(screenshot_url, cover_path):
                # 不检查分辨率，所有成功下载的图片都保留
                cover_images.append(str(cover_path))
                # 显示图片尺寸（如果可读）
                img_size = get_image_size(cover_path)
                if img_size:
                    width, height = img_size
                    print(f"[OK] 封面图 {idx} 已保存 ({width}x{height}): {cover_path}")
                else:
                    print(f"[OK] 封面图 {idx} 已保存: {cover_path}")
            else:
                print(f"[WARN] 封面图 {idx} 下载失败")
        
        # 让用户选择封面图
        if cover_images and not args.no_icon:
            print(f"\n[INFO] 已下载 {len(cover_images)} 张封面图候选：")
            for i, cover_path in enumerate(cover_images, 1):
                print(f"  {i}. {Path(cover_path).name}")
            print(f"  文件位置: {game_dir}")
            
            # 如果启用了 PS 自动处理，让用户选择封面图
            if args.ps_template or args.auto_ps:
                if args.ps_template:
                    selected_cover = None
                    try:
                        choice = input(f"\n请选择封面图 (1-{len(cover_images)})，直接回车跳过 PS 处理: ").strip()
                        if choice and choice.isdigit():
                            idx = int(choice) - 1
                            if 0 <= idx < len(cover_images):
                                selected_cover = Path(cover_images[idx])
                                print(f"[INFO] 已选择: {selected_cover.name}")
                            else:
                                print(f"[WARN] 无效的选择，跳过 PS 处理")
                        else:
                            print(f"[INFO] 跳过 PS 自动处理")
                    except (KeyboardInterrupt, EOFError):
                        print(f"\n[INFO] 跳过 PS 自动处理")
                        selected_cover = None
                    
                    # 如果选择了封面图，调用 PS 脚本
                    if selected_cover and icon_local:
                        ps_exe = Path(args.ps_exe) if args.ps_exe else None
                        _call_ps_auto_cover(
                            template_psd=Path(args.ps_template),
                            icon_path=Path(icon_local),
                            cover_path=selected_cover,
                            output_dir=game_dir,
                            icon_layer_name=args.ps_icon_layer,
                            cover_layer_name=args.ps_cover_layer,
                            ps_exe=ps_exe,
                        )
            else:
                print(f"  请查看文件夹，选择你最喜欢的封面图！")
    
    # 生成输出
    out = Output(
        app_id=str(app_id),
        name=name,
        source=source,
        url=url,
        tags=tags,
        summary=summary,
        description=description,
        icon_url=icon_url,
        icon_local=icon_local,
        screenshots=screenshots,
        cover_images=cover_images,
        variants=variants,
    )
    
    # 保存文件到游戏文件夹内
    stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    base = safe_filename(f"{name}_{app_id}_{source}_{stamp}")
    
    json_path = game_dir / f"{base}.json"
    md_path = game_dir / f"{base}.md"
    
    json_path.write_text(json.dumps(asdict(out), ensure_ascii=False, indent=2), encoding="utf-8")
    
    # 生成 Markdown（不显示游戏描述，只用它来优化简介和文案）
    md = []
    md.append(f"# {name}\n")
    md.append(f"- 来源：{source}")
    md.append(f"- 链接：{url}")
    if tags:
        md.append(f"- 标签：{'、'.join(tags)}")
    if icon_local:
        # 使用相对路径
        icon_rel = Path(icon_local).relative_to(game_dir) if Path(icon_local).is_relative_to(game_dir) else Path(icon_local).name
        md.append(f"- Icon：{icon_rel}")
    if cover_images:
        md.append(f"- 封面图：已下载 {len(cover_images)} 张候选图，请查看文件夹选择")
    md.append("")
    
    # 添加游戏简介（基于描述和标签自动生成）
    md.append("## 游戏简介\n")
    md.append(game_intro + "\n")
    md.append("")
    
    # 添加短视频口播文案（基于描述自动生成）
    md.append("## 短视频口播文案\n")
    for k, v in variants.items():
        md.append(v.strip() + "\n")
    
    md_path.write_text("\n".join(md).strip() + "\n", encoding="utf-8")
    
    print(f"\n[OK] {md_path}")
    print(f"[OK] {json_path}")
    if icon_local:
        print(f"[OK] {icon_local}")
    if cover_images:
        print(f"[OK] 封面图文件夹: {game_dir}")
        print(f"[INFO] 已下载 {len(cover_images)} 张封面图，请查看文件夹选择你最喜欢的！")


if __name__ == "__main__":
    # Windows 终端编码兼容
    import sys
    if sys.platform == "win32":
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    main()
