#!/usr/bin/env python3
"""
Font Loader Utility
Provides a single place to load a TTF font with wide Unicode coverage.
Prefers a bundled assets/fonts directory and environment overrides before
falling back to common system fonts. This helps avoid tofu "mini boxes" when
rendering styled Unicode text.
"""

import os
import logging
from typing import List, Optional
from PIL import ImageFont

logger = logging.getLogger(__name__)

# Track last successfully loaded font path for diagnostics
_LAST_FONT_PATH: Optional[str] = None


def _walk_for_fonts(root: str, name_patterns: List[str]) -> List[str]:
    """Recursively search for fonts in a directory matching any of the given substrings."""
    found: List[str] = []
    try:
        for dirpath, _dirnames, filenames in os.walk(root):
            for fn in filenames:
                if fn.lower().endswith((".ttf", ".otf")):
                    full = os.path.join(dirpath, fn)
                    base = fn.lower()
                    if any(pat.lower() in base for pat in name_patterns):
                        found.append(full)
    except Exception as e:
        logger.debug(f"Font walk failed in {root}: {e}")
    return found


def _candidate_font_paths() -> List[str]:
    """Return a prioritized list of font file paths to try."""
    paths: List[str] = []

    # 1) Environment override - single path or comma-separated paths
    env_single = os.environ.get("DEFAULT_FONT_PATH")
    if env_single:
        paths.append(env_single)

    env_many = os.environ.get("FONT_PATHS")
    if env_many:
        for p in env_many.split(","):
            p = p.strip()
            if p:
                paths.append(p)

    # 2) Repo-bundled fonts (recommended): assets/fonts/*
    repo_fonts_dir = os.path.join(os.getcwd(), "assets", "fonts")
    if os.path.isdir(repo_fonts_dir):
        # Try preferred fonts first if present
        preferred = [
            "unifont.ttf",
            "NotoSansSymbols2-Regular.ttf",
            "NotoSans-Regular.ttf",
            "DejaVuSans.ttf",
            "DejaVuSans-Bold.ttf",
            "ArialUnicodeMS.ttf",
        ]
        for name in preferred:
            paths.append(os.path.join(repo_fonts_dir, name))

        # Include any other .ttf in the folder as a last resort
        try:
            for fname in os.listdir(repo_fonts_dir):
                if fname.lower().endswith(".ttf"):
                    full = os.path.join(repo_fonts_dir, fname)
                    if full not in paths:
                        paths.append(full)
        except Exception as e:
            logger.debug(f"Font directory scan failed: {e}")

    # 3) Known preferred system locations first (Linux/macOS/Windows)
    preferred_system = [
        # Linux preferred
        "/usr/share/fonts/truetype/unifont/unifont.ttf",
        "/usr/share/fonts/truetype/unifont/unifont_upper.ttf",
        "/usr/share/fonts/truetype/noto/NotoSansSymbols2-Regular.ttf",
        "/usr/share/fonts/opentype/noto/NotoSansSymbols2-Regular.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    ]
    paths.extend(preferred_system)

    # 4) Scan generic font roots for preferred families (comes before generic fallbacks)
    # Allow override of preferred patterns, else default to Unicode-friendly list
    preferred_patterns_env = os.environ.get("PREFERRED_FONT_PATTERNS")
    preferred_patterns = [p.strip() for p in preferred_patterns_env.split(',')] if preferred_patterns_env else [
        "unifont", "notosanssymbols2", "notosans", "dejavusans", "arialuni", "segoeui", "emoji"
    ]

    linux_font_roots = [
        "/usr/share/fonts", "/usr/local/share/fonts", os.path.expanduser("~/.fonts"), os.path.expanduser("~/.local/share/fonts")
    ]
    for root in linux_font_roots:
        if os.path.isdir(root):
            paths.extend(_walk_for_fonts(root, preferred_patterns))

    # 5) Generic system fallbacks (lower priority)
    generic_fallbacks = [
        # Linux
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        # Windows
        "C:/Windows/Fonts/arialuni.ttf",  # Arial Unicode MS
        "C:/Windows/Fonts/seguiemj.ttf",  # Segoe UI Emoji
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        # macOS
        "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
        "/System/Library/Fonts/Supplemental/DejaVuSans.ttf",
        "/System/Library/Fonts/Arial.ttf",
    ]
    paths.extend(generic_fallbacks)

    # Unique while preserving order
    seen = set()
    unique_paths = []
    for p in paths:
        if p and p not in seen:
            seen.add(p)
            unique_paths.append(p)
    return unique_paths


def get_font(size: int = 24, *, prefer_bold: bool = False):
    """Load a TTF font with wide Unicode coverage.

    Order of precedence:
      - DEFAULT_FONT_PATH or FONT_PATHS env vars
      - assets/fonts directory bundled with the app
      - common system fonts

    Falls back to PIL's default font if none are found.
    """
    candidates = _candidate_font_paths()

    # If bold preferred, try bold variants earlier
    if prefer_bold:
        bold_priorities = ["-Bold", "Bold", "bold"]
        candidates = sorted(
            candidates,
            key=lambda p: (0 if any(b in os.path.basename(p) for b in bold_priorities) else 1),
        )

    global _LAST_FONT_PATH
    for path in candidates:
        try:
            if os.path.exists(path):
                font = ImageFont.truetype(path, size)
                _LAST_FONT_PATH = path
                logger.info(f"Font selected: {path} size={size}")
                return font
        except Exception as e:
            logger.debug(f"Failed to load font {path}: {e}")

    # Final fallback to PIL default
    try:
        logger.warning("No compatible TTF/OTF found; using PIL default font")
        return ImageFont.load_default()
    except Exception:
        return ImageFont.load_default()


def get_last_font_path() -> Optional[str]:
    """Return the path of the last loaded font, if any."""
    return _LAST_FONT_PATH
