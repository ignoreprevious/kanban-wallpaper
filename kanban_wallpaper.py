#!/usr/bin/env python3
"""
Kanban Desktop Wallpaper Manager - Security Hardened Version
Copyright (C) 2025 Ignore Previous

Born from the ashes of my 35th failed attempt at using Trello properly.
If you're reading this, you're either contributing (thank you!) or
procrastinating by reading source code (I see you, kindred spirit).

The philosophy behind this piece of software is simple:
tasks you can't ignore are tasks that get done.

So, your beautiful wallpaper is held hostage until you do your work.
It's psychological warfare against your own procrastination.

This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation, either version 3 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program.  If not, see <https://www.gnu.org/licenses/>.

For commercial licensing options, contact: ignoreprevious@protonmail.ch
(Yes, you can pay me to help your employees procrastinate less)

Description:
A Windows 10 application that creates an interactive kanban board as your desktop wallpaper.
When you have no tasks, your reward image is fully visible.
As you add tasks, the kanban board covers the image, motivating you to complete tasks.
"""

import json
import os
import sys
import subprocess
import ctypes
import ctypes.wintypes
import threading
import time
import traceback
import re
import hashlib
import tempfile
import secrets
import unicodedata
import stat
from pathlib import Path, PurePath
from datetime import datetime
from io import BytesIO
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont
from PIL import Image, ImageDraw, ImageFont, UnidentifiedImageError, ImageFile
import pystray
from pystray import MenuItem as item

# Security: Prevent DLL hijacking on Windows
if os.name == 'nt':
    try:
        # Set DLL directories to system only
        ctypes.windll.kernel32.SetDefaultDllDirectories(0x00000800)
    except (AttributeError, OSError):
        pass

# Security constants
MAX_TASKS = 500
MAX_TASK_LENGTH = 100
MAX_IMAGE_SIZE = 10 * 1024 * 1024  # 10MB
MAX_IMAGE_PIXELS = 50_000_000  # 50 megapixels
MAX_IMAGE_MEMORY = 200_000_000  # 200MB estimated memory
MAX_JSON_SIZE = 5 * 1024 * 1024    # 5MB
MAX_BACKUPS = 50
ALLOWED_IMAGE_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.gif', '.bmp'}
SAFE_FILENAME_PATTERN = re.compile(r'^[a-zA-Z0-9_\-\.]{1,255}$')
ALLOWED_PIL_FORMATS = ("PNG", "JPEG", "BMP", "GIF")
MAX_JSON_NESTING_DEPTH = 200

# Pillow hardening
try:
    ImageFile.LOAD_TRUNCATED_IMAGES = False  # Do not allow truncated images
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS  # Cap decompression bombs
except Exception:
    pass

# Dangerous Unicode characters to filter
DANGEROUS_UNICODE = [
    '\u202A', '\u202B', '\u202C', '\u202D', '\u202E',  # BiDi overrides
    '\u2066', '\u2067', '\u2068', '\u2069',  # Isolates
    '\u200E', '\u200F',  # LTR/RTL marks
    '\u0000',  # Null
    '\uFEFF',  # Zero-width no-break space
]

# Constants
APP_NAME = "Kanban Wallpaper"
APP_VERSION = "1.0.0"
APP_AUTHOR = "Ignore Previous"
APP_WEBSITE = "https://github.com/IgnorePrevious"
APP_LICENSE = "GPL v3"
APP_CONTACT = "ignoreprevious@protonmail.ch"

# Validate and use secure paths
def get_secure_app_dir():
    """Get application directory with security validation"""
    if os.name == 'nt':
        appdata = os.getenv('APPDATA', '')
        userprofile = os.getenv('USERPROFILE', '')
        
        # Validate environment variables
        if not appdata or not userprofile:
            # Fallback to temp directory
            return os.path.join(tempfile.gettempdir(), 'KanbanWallpaper')
        
        # Ensure APPDATA is under user profile
        appdata_real = os.path.realpath(appdata)
        userprofile_real = os.path.realpath(userprofile)
        if os.name == 'nt':
            appdata_real = os.path.normcase(appdata_real)
            userprofile_real = os.path.normcase(userprofile_real)
        try:
            if os.path.commonpath([appdata_real, userprofile_real]) != userprofile_real:
                return os.path.join(tempfile.gettempdir(), 'KanbanWallpaper')
        except Exception:
            return os.path.join(tempfile.gettempdir(), 'KanbanWallpaper')
        
        # Validate path characters
        if not re.match(r'^[a-zA-Z0-9\s\-_\\/:\.]+$', appdata):
            return os.path.join(tempfile.gettempdir(), 'KanbanWallpaper')
        
        return os.path.join(appdata, 'KanbanWallpaper')
    else:
        # Unix-like systems
        home = os.path.expanduser('~')
        return os.path.join(home, '.kanban_wallpaper')

APP_DATA_DIR = get_secure_app_dir()
os.makedirs(APP_DATA_DIR, exist_ok=True)

DATA_FILE = os.path.join(APP_DATA_DIR, "kanban_data.json")
WALLPAPER_FILE = os.path.join(APP_DATA_DIR, "kanban_wallpaper.png")
BACKUP_DIR = os.path.join(APP_DATA_DIR, "backups")

DEFAULT_FONT = "Arial"
DEFAULT_FONT_SIZE = 10
CARD_HEIGHT = 60
CARD_PADDING = 10
CARD_MARGIN = 8
HEADER_HEIGHT = 40
MAX_TASK_CHARS = 50

# Color scheme with RGB values
COLORS = {
    "todo": (227, 242, 253),  # Light blue
    "in_progress": (255, 249, 196),  # Light yellow
    "parked": (230, 230, 230),  # Light gray
    "urgent_border": (255, 100, 100),  # Red
    "normal_border": (200, 200, 200),  # Gray
    "text": (33, 33, 33),  # Dark gray
    "header_bg": (255, 255, 255),  # White for transparency blend
    "divider": (180, 180, 180)  # Gray for dividers
}

# Thread lock for data access
data_lock = threading.RLock()

# One-time ACL warning flag
_ACL_WARNING_EMITTED = False

def _warn_reduced_acl():
    """Warn (once) if we couldn't set a Windows DACL and fell back to chmod."""
    global _ACL_WARNING_EMITTED
    if _ACL_WARNING_EMITTED:
        return
    _ACL_WARNING_EMITTED = True
    msg = ("Security notice: per-file ACL hardening is reduced because Windows ACLs couldn't be set. "
           "Files will inherit directory permissions. Consider installing pywin32 for stricter ACLs.")
    print(msg)
    try:
        messagebox.showwarning("Reduced ACL hardening", msg)
    except Exception:
        # Non-GUI or early startup environments
        pass

def generate_secure_id():
    """Generate cryptographically secure random ID"""
    return secrets.token_hex(16)

def is_symlink_attack(filepath):
    """Check for symlink/junction attacks and reject UNC paths on Windows."""
    try:
        path = Path(filepath)
        s = str(path)

        # Reject UNC paths on Windows to avoid NTLM leaks / hangs
        if os.name == 'nt' and s.startswith('\\\\'):
            return True
        
        # On Windows, treat any reparse point (junction) as dangerous
        if os.name == 'nt':
            try:
                GetFileAttributesW = ctypes.windll.kernel32.GetFileAttributesW
                GetFileAttributesW.argtypes = [ctypes.wintypes.LPCWSTR]
                GetFileAttributesW.restype = ctypes.wintypes.DWORD
                attrs = GetFileAttributesW(str(path))
                FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
                if attrs != 0xFFFFFFFF and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                    return True
            except Exception:
                return True

        # Direct symlink check
        try:
            if path.is_symlink():
                return True
        except Exception:
            return True  # conservative

        # Parent symlink check
        for parent in path.parents:
            try:
                if parent.is_symlink():
                    return True
            except Exception:
                return True

        # Parent reparse-point checks (Windows junctions)
        if os.name == 'nt':
            try:
                GetFileAttributesW = ctypes.windll.kernel32.GetFileAttributesW
                GetFileAttributesW.argtypes = [ctypes.wintypes.LPCWSTR]
                GetFileAttributesW.restype = ctypes.wintypes.DWORD
                FILE_ATTRIBUTE_REPARSE_POINT = 0x0400
                for parent in path.parents:
                    attrs = GetFileAttributesW(str(parent))
                    if attrs != 0xFFFFFFFF and (attrs & FILE_ATTRIBUTE_REPARSE_POINT):
                        return True
            except Exception:
                return True

        # Ensure resolution doesn't escape our app dir when path *appears* under it
        try:
            resolved = path.resolve()
            app_path = Path(APP_DATA_DIR).resolve()
            resolved_str = str(resolved)
            app_str = str(app_path)
            # Robust containment for the resolved target
            r = os.path.normcase(resolved_str) if os.name == 'nt' else resolved_str
            a = os.path.normcase(app_str)      if os.name == 'nt' else app_str
            try:
                inside_app = os.path.commonpath([r, a]) == a
            except Exception:
                inside_app = False

            # Only enforce this guard when the original path *appeared* under APP_DATA_DIR
            s_abs = os.path.abspath(s)
            a_abs = app_str
            if os.name == 'nt':
                s_abs = os.path.normcase(s_abs)
                a_abs = os.path.normcase(a_abs)
            try:
                appears_under_app = os.path.commonpath([s_abs, a_abs]) == a_abs
            except Exception:
                appears_under_app = False

            if appears_under_app and not inside_app:
                return True

        except Exception:
            return True

        return False
    except Exception:
        return True


def sanitize_unicode(text):
    """Remove dangerous Unicode characters and normalize"""
    if not text:
        return ""
    
    # Remove dangerous characters
    for char in DANGEROUS_UNICODE:
        text = text.replace(char, '')
    
    # Remove all control characters except newline, tab, carriage return
    text = ''.join(char for char in text 
                  if ord(char) >= 32 or char in '\n\r\t')
    
    # Normalize to prevent homograph attacks
    try:
        text = unicodedata.normalize('NFKC', text)
    except:
        pass
    
    return text

def sanitize_input(text, max_length=MAX_TASK_LENGTH):
    """Sanitize user input to prevent injection attacks"""
    if not text:
        return ""

    # First apply Unicode sanitization
    text = sanitize_unicode(text)

    # Remove any remaining control characters
    text = re.sub(r'[\x00-\x1f\x7f-\x9f]', '', text)

    # Limit length and strip whitespace
    text = text.strip()[:max_length]

    # Do NOT manually escape JSON here; json.dumps() will handle it safely.
    return text


def validate_clipboard_input(text):
    """Sanitize clipboard content"""
    if not text:
        return ""
    
    # Apply full sanitization
    text = sanitize_unicode(text)
    text = sanitize_input(text, MAX_TASK_LENGTH)
    
    return text

def validate_path(filepath, base_dir=None):
    """Validate file path to prevent traversal attacks"""
    try:
        # Keep the raw input for explicit traversal checks
        raw = filepath

        # Reject explicit traversal tokens on the raw path (before normalization)
        p = PurePath(raw)
        if any(part == '..' for part in p.parts) or (isinstance(raw, str) and raw.startswith('~')):
            return None

        # Block symlink/junction/UNC tricks early
        if is_symlink_attack(raw):
            return None

        # Now resolve to an absolute path
        filepath = os.path.abspath(raw)

        # If base_dir specified, ensure file is within it
        if base_dir:
            # Robust containment: resolve both, normalize case on Windows, then commonpath
            real_path = os.path.realpath(filepath)
            real_base = os.path.realpath(base_dir)
            if os.name == 'nt':
                real_path = os.path.normcase(real_path)
                real_base = os.path.normcase(real_base)
            try:
                if os.path.commonpath([real_path, real_base]) != real_base:
                    return None
            except Exception:
                return None

        # Check if path exists and is a file
        if not os.path.isfile(filepath):
            return None

        return filepath
    except (OSError, ValueError):
        return None

def validate_image_file(filepath):
    """Validate image file for security"""
    if not filepath:
        return False
    
    # Validate path
    filepath = validate_path(filepath)
    if not filepath:
        return False
    
    # Check extension
    ext = os.path.splitext(filepath)[1].lower()
    if ext not in ALLOWED_IMAGE_EXTENSIONS:
        return False
    
    # Check file size
    try:
        file_size = os.path.getsize(filepath)
        if file_size > MAX_IMAGE_SIZE or file_size <= 0:
            return False
    except OSError:
        return False
    
    # Try to open and verify it's a valid image with memory limits
    try:
        try:
            with Image.open(filepath, formats=ALLOWED_PIL_FORMATS) as img:
                img.verify()
        except TypeError:
            # Older Pillow without 'formats' kwarg
            with Image.open(filepath) as img:
                img.verify()

        # Re-open to check dimensions (verify() closes the file)
        try:
            with Image.open(filepath, formats=ALLOWED_PIL_FORMATS) as img:
                width, height = img.size
        except TypeError:
            with Image.open(filepath) as img:
                width, height = img.size

        # Check pixel count
        if width * height > MAX_IMAGE_PIXELS:
            return False

        # Estimate memory usage
        bytes_per_pixel = len(img.mode) if img.mode else 3
        estimated_memory = width * height * bytes_per_pixel
        if estimated_memory > MAX_IMAGE_MEMORY:
            return False

        return True
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        return False

def check_json_decompression_bomb(filepath):
    """Check if JSON file might be a decompression bomb"""
    try:
        with open(filepath, 'rb') as f:
            # Read file in chunks to detect patterns
            chunk_size = 8192
            total_size = 0
            bracket_count = 0
            brace_count = 0
            
            while True:
                chunk = f.read(chunk_size)
                if not chunk:
                    break
                    
                total_size += len(chunk)
                if total_size > MAX_JSON_SIZE:
                    return True
                
                # Count brackets and braces (high counts suggest deep nesting)
                bracket_count += chunk.count(b'[')
                brace_count += chunk.count(b'{')
                
                # Detect excessive repetition
                if bracket_count > 10000 or brace_count > 10000:
                    return True
                
                # Check for repeated patterns (compression bomb signature)
                if len(set(chunk)) < 10:  # Very low entropy
                    return True
                    
        return False
    except OSError:
        return True  # Fail secure

def estimate_json_nesting(text, limit=MAX_JSON_NESTING_DEPTH):
    """Return max nesting depth; raise if exceeds limit. Ignores braces inside strings."""
    depth = 0
    max_depth = 0
    in_str = False
    escape = False
    for ch in text:
        if in_str:
            if escape:
                escape = False
            elif ch == '\\':
                escape = True
            elif ch == '"':
                in_str = False
            continue
        else:
            if ch == '"':
                in_str = True
            elif ch in '[{':
                depth += 1
                if depth > max_depth:
                    max_depth = depth
                if depth > limit:
                    raise ValueError("JSON nesting too deep")
            elif ch in ']}':
                if depth > 0:
                    depth -= 1
    return max_depth

def secure_json_load(filepath, max_size=MAX_JSON_SIZE):
    """Securely load JSON with multiple validation layers"""
    try:
        # Check path security
        filepath = validate_path(filepath)
        if not filepath:
            return None
        
        # Check for decompression bombs
        if check_json_decompression_bomb(filepath):
            raise ValueError("Potential JSON decompression bomb detected")
        
        # Check file size
        if os.path.getsize(filepath) > max_size:
            raise ValueError("JSON file too large")
        
        # Load with size limit
        with open(filepath, 'r', encoding='utf-8') as f:
            # Read content with size limit
            content = f.read(max_size + 1)
            if len(content) > max_size:
                raise ValueError("JSON content too large")
            
            # Pre-scan for pathological nesting depth
            estimate_json_nesting(content, limit=MAX_JSON_NESTING_DEPTH)

            # Parse JSON
            data = json.loads(content)
        
        # Validate structure
        if not isinstance(data, dict):
            raise ValueError("Invalid JSON structure")
        
        return data
    except (json.JSONDecodeError, OSError, ValueError) as e:
        print(f"Secure JSON load error: {e}")
        return None

def atomic_file_write(filepath, content, binary=False):
    """Write file atomically with extra TOCTOU defenses."""
    try:
        # Final paths & parent dir
        final_path = os.path.abspath(filepath)
        parent_dir = os.path.dirname(final_path)
        base_name = os.path.basename(final_path)

        # Parent must not be a link/reparse point
        if is_symlink_attack(parent_dir) or is_symlink_attack(final_path):
            raise ValueError("Unsafe path (symlink/junction detected)")

        # Capture parent dir identity before we touch anything
        parent_before = os.stat(parent_dir, follow_symlinks=False)

        # Temp file lives in the SAME directory as the final, so replace is atomic
        tmp_name = f".{base_name}.tmp.{secrets.token_hex(8)}"
        temp_path = os.path.join(parent_dir, tmp_name)

        mode = 'wb' if binary else 'w'
        encoding = None if binary else 'utf-8'
        with open(temp_path, mode, encoding=encoding) as f:
            f.write(content)
            f.flush()
            os.fsync(f.fileno())

        # Lock down permissions (best-effort on Windows, strict on *nix)
        if os.name == 'nt':
            try:
                import win32security, win32con, pywintypes, win32api
                user, domain, _ = win32security.LookupAccountName("", win32api.GetUserName())
                sd = win32security.SECURITY_DESCRIPTOR()
                dacl = win32security.ACL()
                dacl.AddAccessAllowedAce(win32security.ACL_REVISION,
                                         win32con.FILE_GENERIC_READ | win32con.FILE_GENERIC_WRITE,
                                         user)
                sd.SetSecurityDescriptorDacl(1, dacl, 0)
                win32security.SetFileSecurity(temp_path,
                                              win32security.DACL_SECURITY_INFORMATION,
                                              sd)
            except Exception:
                os.chmod(temp_path, stat.S_IRUSR | stat.S_IWUSR)
                _warn_reduced_acl()
        else:
            os.chmod(temp_path, stat.S_IRUSR | stat.S_IWUSR)

        # Re-check: parent dir hasn’t changed and path still isn’t a link
        parent_after = os.stat(parent_dir, follow_symlinks=False)
        if (parent_before.st_ino != parent_after.st_ino) or (parent_before.st_dev != parent_after.st_dev):
            raise RuntimeError("Parent directory changed during write (possible TOCTOU)")

        if is_symlink_attack(parent_dir) or is_symlink_attack(final_path):
            raise ValueError("Path became unsafe before replace")

        # Final atomic swap
        os.replace(temp_path, final_path)

        # POSIX: fsync the directory entry so the rename itself is durable
        if os.name != 'nt':
            try:
                dfd = os.open(parent_dir, os.O_DIRECTORY)
                try:
                    os.fsync(dfd)
                finally:
                    os.close(dfd)
            except Exception:
                # Best-effort: if this fails we still have an atomic rename
                pass

        return True

    except Exception as e:
        try:
            if 'temp_path' in locals() and os.path.exists(temp_path):
                os.unlink(temp_path)
        except OSError:
            pass
        print(f"Atomic write error: {e}")
        return False

def get_secure_screen_dimensions():
    """Get screen dimensions with overflow protection"""
    try:
        user32 = ctypes.windll.user32
        
        # Get dimensions with bounds checking
        width = user32.GetSystemMetrics(0)
        height = user32.GetSystemMetrics(1)
        
        # Validate dimensions
        if width <= 0 or height <= 0:
            raise ValueError("Invalid screen dimensions")
        
        # Cap at reasonable maximum
        width = min(10000, max(1, width))
        height = min(10000, max(1, height))
        
        # Check for integer overflow
        if width * height > 100_000_000:  # 100 megapixels max
            raise ValueError("Screen dimensions too large")
        
        return width, height
    except Exception as e:
        print(f"Screen dimension error: {e}")
        # Return safe defaults
        return 1920, 1080

class KanbanData:
    """Manages kanban data persistence with enhanced security"""
    
    def __init__(self):
        self.data = self.load_data()
        self.data_hash = self.calculate_hash()
    
    def calculate_hash(self):
        """Calculate hash of current data for integrity checking"""
        with data_lock:
            data_str = json.dumps(self.data, sort_keys=True)
            return hashlib.sha256(data_str.encode()).hexdigest()
    
    def validate_data_structure(self, data):
        """Validate data structure for security"""
        if not isinstance(data, dict):
            return False
        
        required_keys = {"categories", "tasks", "settings"}
        if not all(key in data for key in required_keys):
            return False
        
        # Validate categories
        if not isinstance(data["categories"], list) or len(data["categories"]) > 10:
            return False
        
        for category in data["categories"]:
            if not isinstance(category, str) or len(category) > 50:
                return False
            if not sanitize_unicode(category) == category:
                return False
        
        # Validate tasks
        if not isinstance(data["tasks"], list) or len(data["tasks"]) > MAX_TASKS:
            return False
        
        for task in data["tasks"]:
            if not isinstance(task, dict):
                return False
            
            # Validate task fields
            if "title" in task:
                if not isinstance(task["title"], str) or len(task["title"]) > MAX_TASK_LENGTH:
                    return False
            
            if "id" in task:
                if not isinstance(task["id"], str) or len(task["id"]) != 32:
                    return False
            
            if "category" in task:
                if task["category"] not in data["categories"]:
                    return False
        
        # Validate settings
        if not isinstance(data["settings"], dict):
            return False
        
        # Validate specific settings
        settings = data["settings"]
        if "font_size" in settings:
            if not isinstance(settings["font_size"], int) or not 8 <= settings["font_size"] <= 20:
                return False
        
        if "header_transparency" in settings:
            if not isinstance(settings["header_transparency"], int) or not 0 <= settings["header_transparency"] <= 100:
                return False
        
        return True
    
    def load_data(self):
        """Load data from JSON file or create default"""
        with data_lock:
            if os.path.exists(DATA_FILE):
                try:
                    # Check for symlinks
                    if is_symlink_attack(DATA_FILE):
                        raise ValueError("Data file is a symlink")
                    
                    data = secure_json_load(DATA_FILE)
                    if data and self.validate_data_structure(data):
                        # Sanitize all text fields
                        for task in data.get("tasks", []):
                            task["title"] = sanitize_input(task.get("title", ""))
                            # Migrate old integer IDs to secure string IDs
                            if "id" in task and isinstance(task["id"], int):
                                task["id"] = generate_secure_id()
                        
                        # Sanitize categories
                        data["categories"] = [sanitize_unicode(cat) for cat in data.get("categories", [])]
                        
                        return data
                except Exception as e:
                    print(f"Error loading data: {e}")
            
            # Default data structure
            return {
                "categories": ["To Do", "In Progress", "Parked Projects"],
                "tasks": [],
                "settings": {
                    "reward_image": "",
                    "update_interval": "manual",
                    "desktop_icons_position": "left",
                    "header_transparency": 30,
                    "font_size": DEFAULT_FONT_SIZE
                }
            }
    
    def save_data(self):
        """Save data to JSON file with enhanced security"""
        with data_lock:
            try:
                # Validate before saving
                if not self.validate_data_structure(self.data):
                    print("Data validation failed, not saving")
                    return False
                
                # Update hash
                self.data_hash = self.calculate_hash()
                
                # Prepare JSON content
                content = json.dumps(self.data, indent=2, ensure_ascii=False)
                
                # Save with atomic write
                success = atomic_file_write(DATA_FILE, content, binary=False)
                
                if success:
                    print(f"Data saved: {len(self.data['tasks'])} tasks")
                return success
            except Exception as e:
                print(f"Error saving data: {e}")
                return False
    
    def add_task(self, title, category, urgent=False):
        """Add a new task with enhanced validation"""
        with data_lock:
            # Check task limit
            if len(self.data["tasks"]) >= MAX_TASKS:
                raise ValueError(f"Maximum number of tasks ({MAX_TASKS}) reached")
            
            # Sanitize input
            title = sanitize_input(title, MAX_TASK_CHARS)
            if not title:
                raise ValueError("Task title cannot be empty")
            
            # Validate category
            if category not in self.data["categories"]:
                raise ValueError("Invalid category")
            
            # Generate secure ID
            task_id = generate_secure_id()
            
            # Ensure ID is unique
            existing_ids = {task.get("id") for task in self.data["tasks"]}
            while task_id in existing_ids:
                task_id = generate_secure_id()
            
            task = {
                "id": task_id,
                "title": title,
                "category": category,
                "urgent": bool(urgent),
                "created": datetime.now().isoformat()
            }
            
            self.data["tasks"].append(task)
            self.save_data()
            return task
    
    def update_task(self, task_id, **kwargs):
        """Update an existing task with validation"""
        with data_lock:
            for task in self.data["tasks"]:
                if task.get("id") == task_id:
                    # Sanitize updates
                    if "title" in kwargs:
                        kwargs["title"] = sanitize_input(kwargs["title"], MAX_TASK_CHARS)
                        if not kwargs["title"]:
                            return False
                    
                    if "category" in kwargs:
                        if kwargs["category"] not in self.data["categories"]:
                            return False
                    
                    # Apply updates
                    task.update(kwargs)
                    self.save_data()
                    return True
            return False
    
    def delete_task(self, task_id):
        """Delete a task"""
        with data_lock:
            self.data["tasks"] = [t for t in self.data["tasks"] if t.get("id") != task_id]
            self.save_data()
    
    def get_tasks_by_category(self, category):
        """Get all tasks in a category"""
        with data_lock:
            return [t for t in self.data["tasks"] if t.get("category") == category]
    
    def get_task_coverage_percentage(self):
        """Calculate how much the kanban should cover the image based on task count"""
        with data_lock:
            active_tasks = len([t for t in self.data["tasks"] 
                              if t.get("category") in ["To Do", "In Progress"]])
            
            max_tasks_for_full_coverage = 20
            coverage = min(100, (active_tasks / max_tasks_for_full_coverage) * 100)
            return int(coverage)
    
    def export_tasks(self, filepath):
        """Export tasks to a JSON file securely"""
        with data_lock:
            # Sanitize output path
            if not SAFE_FILENAME_PATTERN.match(os.path.basename(filepath)):
                raise ValueError("Invalid filename")
            
            filepath = os.path.abspath(filepath)

            # Soft policy: allow user-chosen paths except obviously unsafe ones

            # Block UNC/network paths outright (NTLM leak / hang risk)
            if os.name == 'nt' and filepath.startswith('\\\\'):
                raise ValueError("Export to network/UNC paths is not allowed.")

            # Block symlinks/junctions / reparse-point trickery
            if is_symlink_attack(filepath):
                raise ValueError("Export path is unsafe (symlink/junction detected).")

            # Block common system directories
            if os.name == 'nt':
                forbidden_dirs = [
                    os.path.abspath(os.environ.get("WINDIR", r"C:\Windows")),
                    os.path.abspath(os.environ.get("ProgramFiles", r"C:\Program Files")),
                    os.path.abspath(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
                ]
            else:
                forbidden_dirs = ['/etc', '/bin', '/usr/bin', '/sbin', '/usr/sbin']

            for fdir in forbidden_dirs:
                try:
                    if os.path.commonpath([filepath, fdir]) == fdir:
                        raise ValueError(f"Export to system directory '{fdir}' is not allowed.")
                except Exception:
                    # Different drive or invalid mix; treat as not matching and continue
                    pass

            _checksum_payload = {
                "tasks": self.data["tasks"],
                "categories": self.data["categories"],
            }
            export_data = {
                "exported_date": datetime.now().isoformat(),
                "tasks": self.data["tasks"],
                "categories": self.data["categories"],
                "checksum": hashlib.sha256(json.dumps(_checksum_payload, sort_keys=True).encode()).hexdigest(),
                "version": APP_VERSION
            }
            
            try:
                content = json.dumps(export_data, indent=2, ensure_ascii=False)
                return atomic_file_write(filepath, content, binary=False)
            except Exception as e:
                print(f"Export error: {e}")
                return False
    
    def import_tasks(self, filepath, merge=False):
        """Import tasks from a JSON file with enhanced validation"""
        with data_lock:
            try:
                # Validate input file
                if is_symlink_attack(filepath):
                    raise ValueError("Import file is a symlink")
                
                filepath = validate_path(filepath)
                if not filepath:
                    raise ValueError("Invalid file path")
                
                # Check for decompression bomb
                if check_json_decompression_bomb(filepath):
                    raise ValueError("Potential decompression bomb detected")
                
                import_data = secure_json_load(filepath)
                if not import_data:
                    raise ValueError("Invalid or corrupt import file")
                    
                # Optional integrity check: verify checksum when provided
                expected = import_data.get("checksum")
                if expected:
                    payload = {
                        "tasks": import_data.get("tasks", []),
                        "categories": import_data.get("categories", [])
                    }
                    calc = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
                    if calc != expected:
                        raise ValueError("Checksum mismatch; file may be tampered")
                
                # Validate imported tasks
                tasks = import_data.get("tasks", [])
                if len(tasks) > MAX_TASKS:
                    raise ValueError(f"Too many tasks in import file (max {MAX_TASKS})")
                
                # Sanitize and validate each task
                sanitized_tasks = []
                for task in tasks:
                    if not isinstance(task, dict):
                        continue
                    
                    # Sanitize task fields
                    sanitized_task = {
                        "id": generate_secure_id(),  # Generate new IDs for security
                        "title": sanitize_input(task.get("title", ""), MAX_TASK_CHARS),
                        "category": task.get("category", self.data["categories"][0]),
                        "urgent": bool(task.get("urgent", False)),
                        "created": task.get("created", datetime.now().isoformat())
                    }
                    
                    # Validate category
                    if sanitized_task["category"] not in self.data["categories"]:
                        sanitized_task["category"] = self.data["categories"][0]
                    
                    if sanitized_task["title"]:  # Only add if title is not empty
                        sanitized_tasks.append(sanitized_task)
                
                if merge:
                    # Merge with existing tasks
                    existing_titles = {t["title"] for t in self.data["tasks"]}
                    new_count = 0
                    
                    for task in sanitized_tasks:
                        if task["title"] not in existing_titles:
                            if len(self.data["tasks"]) < MAX_TASKS:
                                self.data["tasks"].append(task)
                                new_count += 1
                    
                    print(f"Imported {new_count} new tasks")
                else:
                    # Replace all tasks
                    self.data["tasks"] = sanitized_tasks[:MAX_TASKS]
                
                self.save_data()
                return True
            except Exception as e:
                print(f"Import error: {e}")
                return False

class WallpaperGenerator:
    """Generates the kanban wallpaper image with enhanced security"""
    
    def __init__(self, data):
        self.data = data
        # Get screen dimensions safely
        self.screen_width, self.screen_height = get_secure_screen_dimensions()
    
    def limit_image_memory(self, image):
        """Prevent memory exhaustion from images"""
        width, height = image.size
        
        # Check pixel count
        if width * height > MAX_IMAGE_PIXELS:
            raise ValueError("Image resolution too high")
        
        # Estimate memory usage
        bytes_per_pixel = len(image.mode) if image.mode else 3
        estimated_memory = width * height * bytes_per_pixel
        
        if estimated_memory > MAX_IMAGE_MEMORY:
            raise ValueError("Image would use too much memory")
        
        return True
    
    def generate(self):
        """Generate the wallpaper image with enhanced security"""
        try:
            print(f"Generating wallpaper with {len(self.data.data['tasks'])} tasks")
            
            # Create base image with validated dimensions
            wallpaper = Image.new('RGBA', (self.screen_width, self.screen_height), (30, 30, 30, 255))
            
            # Load and validate reward image if exists
            reward_path = self.data.data["settings"].get("reward_image", "")
            if reward_path and validate_image_file(reward_path):
                try:
                    # Open with PIL's built-in security features
                    try:
                        with Image.open(reward_path, formats=ALLOWED_PIL_FORMATS) as reward_img:
                            # Check memory limits
                            self.limit_image_memory(reward_img)

                            # Resize safely
                            reward_img.thumbnail((self.screen_width * 2, self.screen_height * 2), Image.Resampling.LANCZOS)
                            reward_img = reward_img.resize((self.screen_width, self.screen_height), Image.Resampling.LANCZOS)
                            reward_img = reward_img.convert('RGBA')
                            wallpaper = reward_img.copy()
                    except TypeError:
                        with Image.open(reward_path) as reward_img:
                            self.limit_image_memory(reward_img)
                            reward_img.thumbnail((self.screen_width * 2, self.screen_height * 2), Image.Resampling.LANCZOS)
                            reward_img = reward_img.resize((self.screen_width, self.screen_height), Image.Resampling.LANCZOS)
                            reward_img = reward_img.convert('RGBA')
                            wallpaper = reward_img.copy()

                    print(f"Loaded reward image: {os.path.basename(reward_path)}")
                except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as e:
                    print(f"Error loading reward image: {e}")
            
            # Create kanban overlay
            overlay = Image.new('RGBA', (self.screen_width, self.screen_height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            
            # Calculate layout based on desktop icons position
            icons_pos = self.data.data["settings"].get("desktop_icons_position", "left")
            
            # Validate position value
            if icons_pos not in ["left", "right", "top", "bottom"]:
                icons_pos = "left"
            
            icons_size = int(self.screen_width * 0.2) if icons_pos in ["left", "right"] else int(self.screen_height * 0.2)
            
            # Define kanban area with bounds checking
            if icons_pos == "left":
                kanban_x = min(icons_size, self.screen_width - 100)
                kanban_y = 0
                kanban_width = max(100, self.screen_width - icons_size)
                kanban_height = self.screen_height
            elif icons_pos == "right":
                kanban_x = 0
                kanban_y = 0
                kanban_width = max(100, self.screen_width - icons_size)
                kanban_height = self.screen_height
            elif icons_pos == "top":
                kanban_x = 0
                kanban_y = min(icons_size, self.screen_height - 100)
                kanban_width = self.screen_width
                kanban_height = max(100, self.screen_height - icons_size)
            else:  # bottom
                kanban_x = 0
                kanban_y = 0
                kanban_width = self.screen_width
                kanban_height = max(100, self.screen_height - icons_size)
            
            # Calculate transparency based on task coverage
            coverage = self.data.get_task_coverage_percentage()
            kanban_opacity = int(255 * (coverage / 100 * 0.9))
            
            # Draw kanban background
            draw.rectangle([kanban_x, kanban_y, kanban_x + kanban_width, kanban_y + kanban_height],
                          fill=(40, 40, 40, kanban_opacity))
            
            # Draw categories
            categories = self.data.data["categories"]
            num_categories = min(len(categories), 10)  # Limit categories
            
            if num_categories > 0:
                category_width = kanban_width // num_categories
                
                # Load font safely
                font_size = max(8, min(20, self.data.data["settings"].get("font_size", DEFAULT_FONT_SIZE)))
                
                try:
                    # Try to use Windows system font from a trusted directory
                    win_fonts = os.path.join(os.environ.get("WINDIR", "C:\\Windows"), "Fonts")
                    font_path = os.path.join(win_fonts, "arial.ttf")
                    if os.path.isfile(font_path):
                        try:
                            title_font = ImageFont.truetype(font_path, font_size + 4)
                            task_font = ImageFont.truetype(font_path, font_size)
                        except Exception:
                            raise ValueError("Font load failed")
                    else:
                        raise ValueError("Font not found")

                except:
                    # Fallback to default font
                    try:
                        title_font = ImageFont.load_default()
                        task_font = ImageFont.load_default()
                    except:
                        # Ultimate fallback - no text
                        title_font = None
                        task_font = None
                
                header_transparency = max(0, min(100, self.data.data["settings"].get("header_transparency", 30)))
                header_opacity = int(255 * (1 - header_transparency / 100))
                
                for i, category in enumerate(categories[:num_categories]):
                    cat_x = kanban_x + i * category_width
                    
                    # Sanitize category name for display
                    category_display = sanitize_unicode(category)[:30]
                    
                    # Draw category header with transparency
                    header_rect = [cat_x, kanban_y, cat_x + category_width, kanban_y + HEADER_HEIGHT]
                    draw.rectangle(header_rect, fill=(*COLORS["header_bg"], header_opacity))
                    
                    # Draw category title if font available
                    if title_font:
                        try:
                            bbox = draw.textbbox((0, 0), category_display, font=title_font)
                            text_width = bbox[2] - bbox[0]
                            text_x = cat_x + (category_width - text_width) // 2
                            draw.text((text_x, kanban_y + 10), category_display, fill=COLORS["text"], font=title_font)
                        except Exception as e:
                            print(f"Title layout error: {e}")
                    
                    # Draw divider
                    if i > 0:
                        divider_opacity = int(255 * 0.5)
                        draw.line([(cat_x, kanban_y), (cat_x, kanban_y + kanban_height)],
                                 fill=(*COLORS["divider"], divider_opacity), width=1)
                    
                    # Draw tasks (limit to visible area)
                    tasks = self.data.get_tasks_by_category(category)
                    y_offset = kanban_y + HEADER_HEIGHT + CARD_MARGIN
                    
                    # Determine card color based on category
                    if category == "To Do":
                        card_color = COLORS["todo"]
                    elif category == "In Progress":
                        card_color = COLORS["in_progress"]
                    elif category == "Parked Projects":
                        card_color = COLORS["parked"]
                    else:
                        card_color = (240, 240, 240)
                    
                    # Limit number of visible cards
                    max_cards = min(20, (kanban_height - HEADER_HEIGHT - CARD_MARGIN * 2) // (CARD_HEIGHT + CARD_MARGIN))
                    
                    for j, task in enumerate(tasks[:max_cards]):
                        card_x = cat_x + CARD_PADDING
                        card_y = y_offset
                        card_width = category_width - CARD_PADDING * 2
                        
                        # Ensure card fits within bounds
                        if card_y + CARD_HEIGHT > kanban_y + kanban_height:
                            break
                        
                        # Draw card background
                        card_rect = [card_x, card_y, card_x + card_width, card_y + CARD_HEIGHT]
                        draw.rectangle(card_rect, fill=(*card_color, 255))
                        
                        # Draw card border (urgent or normal)
                        border_color = COLORS["urgent_border"] if task.get("urgent") else COLORS["normal_border"]
                        draw.rectangle(card_rect, outline=border_color, width=2)
                        
                        # Draw task text if font available
                        if task_font:
                            try:
                                # Sanitize and truncate task text
                                task_text = sanitize_unicode(task.get("title", ""))[:MAX_TASK_CHARS]
                                
                                # Word wrap if needed
                                lines = []
                                words = task_text.split()
                                current_line = ""
                                
                                for word in words[:20]:  # Limit words processed
                                    test_line = current_line + " " + word if current_line else word
                                    try:
                                        bbox = draw.textbbox((0, 0), test_line, font=task_font)
                                        if bbox[2] - bbox[0] <= card_width - 20:
                                            current_line = test_line
                                        else:
                                            if current_line:
                                                lines.append(current_line)
                                            current_line = word
                                    except:
                                        break
                                
                                if current_line:
                                    lines.append(current_line)
                                
                                # Draw text lines
                                text_y = card_y + 10
                                for line in lines[:2]:  # Max 2 lines
                                    draw.text((card_x + 10, text_y), line, fill=COLORS["text"], font=task_font)
                                    text_y += font_size + 4
                            except Exception as e:
                                print(f"Text layout error: {e}")
                        
                        y_offset += CARD_HEIGHT + CARD_MARGIN
            
            # Composite the overlay onto the wallpaper
            wallpaper = Image.alpha_composite(wallpaper, overlay)
            
            # Convert to RGB for better Windows compatibility
            wallpaper_rgb = Image.new('RGB', wallpaper.size, (0, 0, 0))
            wallpaper_rgb.paste(wallpaper, (0, 0), wallpaper)
            
            # Save with atomic write
            img_bytes = BytesIO()
            wallpaper_rgb.save(img_bytes, 'PNG', optimize=True)
            img_data = img_bytes.getvalue()
            
            # Check size before writing
            if len(img_data) > 50 * 1024 * 1024:  # 50MB max for generated wallpaper
                raise ValueError("Generated wallpaper too large")
            
            # Write to file atomically
            success = atomic_file_write(WALLPAPER_FILE, img_data, binary=True)
            
            if success:
                print(f"Wallpaper saved to: {os.path.basename(WALLPAPER_FILE)}")
                
                # Verify the file was created
                if not os.path.exists(WALLPAPER_FILE):
                    raise Exception("Wallpaper file was not created")
                
                return WALLPAPER_FILE
            else:
                raise Exception("Failed to write wallpaper file")
            
        except Exception as e:
            print(f"Error generating wallpaper: {e}")
            # Create a simple fallback wallpaper
            try:
                fallback = Image.new('RGB', (self.screen_width, self.screen_height), (30, 30, 30))
                img_bytes = BytesIO()
                fallback.save(img_bytes, 'PNG')
                img_data = img_bytes.getvalue()
                
                if atomic_file_write(WALLPAPER_FILE, img_data, binary=True):
                    return WALLPAPER_FILE
            except Exception as e:
                print(f"Fallback wallpaper error: {e}")
            return None
    
    @staticmethod
    def set_wallpaper(image_path):
        """Set the Windows wallpaper securely"""
        try:
            # Validate path
            if is_symlink_attack(image_path):
                return False
            
            image_path = validate_path(image_path)
            if not image_path:
                return False
            
            abs_path = os.path.abspath(image_path)
            
            # Ensure the file is actually an image
            if not validate_image_file(abs_path):
                return False
            
            # Set wallpaper using Windows API
            # The third parameter (3) means SPIF_UPDATEINIFILE | SPIF_SENDCHANGE
            result = ctypes.windll.user32.SystemParametersInfoW(20, 0, abs_path, 3)
            
            if not result:
                print(f"Failed to set wallpaper")
            else:
                print(f"Wallpaper set successfully")
            
            return bool(result)
        except Exception as e:
            print(f"Error setting wallpaper: {e}")
            return False

class TaskManagerGUI:
    """GUI for managing tasks with enhanced security"""
    
    def __init__(self, data, on_update_callback=None, root=None):
        self.data = data
        self.on_update_callback = on_update_callback
        
        # Create or use provided root
        if root:
            self.root = root
        else:
            self.root = tk.Tk()
            self.root.title(f"{APP_NAME} - Task Manager")
            self.root.geometry("800x600")
        
        # Prevent window from being resized to extreme sizes
        self.root.minsize(600, 400)
        self.root.maxsize(1600, 1200)
        
        # Bind clipboard sanitization
        self.root.bind('<<Paste>>', self.on_paste)
        
        self.setup_ui()
    
    def on_paste(self, event):
        """Sanitize clipboard input on paste"""
        try:
            widget = event.widget
            if isinstance(widget, tk.Entry) or isinstance(widget, tk.Text):
                # Get clipboard content
                clipboard_text = self.root.clipboard_get()
                # Sanitize it
                clean_text = validate_clipboard_input(clipboard_text)
                # Clear current selection
                try:
                    widget.delete('sel.first', 'sel.last')
                except tk.TclError:
                    pass
                # Insert sanitized text
                widget.insert('insert', clean_text)
                # Prevent default paste
                return 'break'
        except tk.TclError:
            pass
    
    def setup_ui(self):
        """Setup the GUI"""
        # Menu bar
        menubar = tk.Menu(self.root)
        self.root.config(menu=menubar)
        
        # File menu
        file_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="File", menu=file_menu)
        file_menu.add_command(label="Settings", command=self.settings_dialog)
        file_menu.add_separator()
        file_menu.add_command(label="Refresh Wallpaper", command=self.refresh_wallpaper)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self.root.quit)
        
        # Help menu
        help_menu = tk.Menu(menubar, tearoff=0)
        menubar.add_cascade(label="Help", menu=help_menu)
        help_menu.add_command(label="Keyboard Shortcuts", command=self.show_shortcuts)
        help_menu.add_command(label="About", command=self.show_about_dialog)
        
        # Main container
        main_frame = ttk.Frame(self.root, padding="10")
        main_frame.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
        
        # Top controls
        control_frame = ttk.Frame(main_frame)
        control_frame.grid(row=0, column=0, columnspan=5, pady=(0, 10), sticky=(tk.W, tk.E))
        
        ttk.Button(control_frame, text="Add Task", command=self.add_task_dialog).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_frame, text="Settings", command=self.settings_dialog).pack(side=tk.LEFT, padx=5)
        ttk.Button(control_frame, text="Refresh Wallpaper", command=self.refresh_wallpaper).pack(side=tk.LEFT, padx=5)
        
        # Help text
        help_text = "Tips: Double-click to edit | ← → to move | Delete to remove"
        ttk.Label(control_frame, text=help_text, font=('Arial', 8), foreground='gray').pack(side=tk.LEFT, padx=20)
        
        # Task coverage label
        coverage = self.data.get_task_coverage_percentage()
        self.coverage_label = ttk.Label(control_frame, text=f"Image Coverage: {coverage}%")
        self.coverage_label.pack(side=tk.RIGHT, padx=5)
        
        # Category columns with arrows between them
        categories = self.data.data["categories"]
        self.category_frames = {}
        self.category_listboxes = {}
        
        col_index = 0
        for i, category in enumerate(categories):
            # Category frame
            cat_frame = ttk.LabelFrame(main_frame, text=sanitize_unicode(category), padding="5")
            cat_frame.grid(row=1, column=col_index, sticky=(tk.W, tk.E, tk.N, tk.S), padx=5)
            self.category_frames[category] = cat_frame
            
            # Listbox for tasks
            listbox_width = 25 if len(categories) > 3 else 30
            listbox = tk.Listbox(cat_frame, height=20, width=listbox_width)
            listbox.grid(row=0, column=0, sticky=(tk.W, tk.E, tk.N, tk.S))
            self.category_listboxes[category] = listbox
            
            # Scrollbar
            scrollbar = ttk.Scrollbar(cat_frame, orient=tk.VERTICAL, command=listbox.yview)
            scrollbar.grid(row=0, column=1, sticky=(tk.N, tk.S))
            listbox.configure(yscrollcommand=scrollbar.set)
            
            # Context menu binding
            listbox.bind("<Button-3>", lambda e, cat=category: self.show_context_menu(e, cat))
            
            # Double-click to edit
            listbox.bind("<Double-Button-1>", lambda e, cat=category: self.edit_selected_task(cat))
            
            # Drag and drop bindings
            listbox.bind("<Button-1>", lambda e, cat=category: self.on_drag_start(e, cat))
            listbox.bind("<B1-Motion>", self.on_drag_motion)
            listbox.bind("<ButtonRelease-1>", self.on_drag_release)
            
            # Keyboard shortcuts for moving tasks
            if i > 0:  # Can move left
                listbox.bind("<Left>", lambda e, src=category, dst=categories[i-1]: self.move_task_between_categories(src, dst))
            if i < len(categories) - 1:  # Can move right
                listbox.bind("<Right>", lambda e, src=category, dst=categories[i+1]: self.move_task_between_categories(src, dst))
            
            # Delete key to remove task
            listbox.bind("<Delete>", lambda e, cat=category: self.delete_selected_task(cat))
            
            # Add arrow buttons between columns (not after the last one)
            if i < len(categories) - 1:
                col_index += 1
                arrow_frame = ttk.Frame(main_frame)
                arrow_frame.grid(row=1, column=col_index, sticky="ns", padx=2)
                
                # Container to center the buttons vertically
                button_container = ttk.Frame(arrow_frame)
                button_container.pack(expand=True)
                
                # Right arrow (move selected task from left column to right)
                arrow_right = ttk.Button(button_container, text="▶", width=3)
                arrow_right.configure(command=lambda src=category, dst=categories[i+1]: self.move_task_between_categories(src, dst))
                arrow_right.pack(pady=2)
                
                # Left arrow (move selected task from right column to left)
                arrow_left = ttk.Button(button_container, text="◀", width=3)
                arrow_left.configure(command=lambda src=categories[i+1], dst=category: self.move_task_between_categories(src, dst))
                arrow_left.pack(pady=2)
            
            col_index += 1
        
        # Configure grid weights for all columns
        for i in range(col_index):
            if i % 2 == 0:  # Category columns get weight
                main_frame.columnconfigure(i, weight=1)
            else:  # Arrow columns don't expand
                main_frame.columnconfigure(i, weight=0)
        main_frame.rowconfigure(1, weight=1)
        self.root.columnconfigure(0, weight=1)
        self.root.rowconfigure(0, weight=1)
        
        # Store drag data
        self.drag_data = {"item": None, "category": None}
        
        # Status bar (create before refresh_tasks)
        status_frame = ttk.Frame(main_frame)
        status_frame.grid(row=2, column=0, columnspan=5, pady=(10, 0), sticky=(tk.W, tk.E))
        
        # Task count
        total_tasks = len(self.data.data["tasks"])
        self.status_label = ttk.Label(status_frame, text=f"Total Tasks: {total_tasks}", font=('Arial', 9))
        self.status_label.pack(side=tk.LEFT)
        
        # Last saved
        self.saved_label = ttk.Label(status_frame, text="All changes saved", font=('Arial', 9), foreground='green')
        self.saved_label.pack(side=tk.RIGHT)
        
        # Now refresh tasks after all UI elements are created
        self.refresh_tasks()
        
        # Set focus to first listbox
        if categories and categories[0] in self.category_listboxes:
            self.category_listboxes[categories[0]].focus_set()
    
    def refresh_tasks(self):
        """Refresh task lists"""
        for category, listbox in self.category_listboxes.items():
            listbox.delete(0, tk.END)
            tasks = self.data.get_tasks_by_category(category)
            
            for task in tasks:
                prefix = "🔴 " if task.get("urgent") else ""
                # Double sanitize for display
                title = sanitize_unicode(sanitize_input(task.get('title', ''), MAX_TASK_CHARS))
                listbox.insert(tk.END, f"{prefix}{title}")
                listbox.insert(tk.END, "")  # Spacer
        
        # Update coverage
        coverage = self.data.get_task_coverage_percentage()
        if hasattr(self, 'coverage_label'):
            self.coverage_label.config(text=f"Image Coverage: {coverage}%")
        
        # Update status bar
        if hasattr(self, 'status_label'):
            total_tasks = len(self.data.data["tasks"])
            active_tasks = len([t for t in self.data.data["tasks"] 
                              if t.get("category") in ["To Do", "In Progress"]])
            parked_tasks = len([t for t in self.data.data["tasks"] 
                              if t.get("category") == "Parked Projects"])
            self.status_label.config(text=f"Total: {total_tasks}/{MAX_TASKS} | Active: {active_tasks} | Parked: {parked_tasks}")
    
    def add_task_dialog(self):
        """Show add task dialog with enhanced input validation"""
        # Check task limit
        if len(self.data.data["tasks"]) >= MAX_TASKS:
            messagebox.showerror("Task Limit", f"Maximum number of tasks ({MAX_TASKS}) reached.\nPlease delete some tasks first.")
            return
        
        dialog = tk.Toplevel(self.root)
        dialog.title("Add New Task")
        dialog.geometry("400x200")
        dialog.resizable(False, False)
        
        ttk.Label(dialog, text="Task Title:").grid(row=0, column=0, padx=10, pady=10, sticky=tk.W)
        title_entry = ttk.Entry(dialog, width=40)
        title_entry.grid(row=0, column=1, padx=10, pady=10)
        
        # Character counter
        char_label = ttk.Label(dialog, text=f"0/{MAX_TASK_CHARS}")
        char_label.grid(row=0, column=2, padx=5, pady=10)
        
        def update_char_count(*args):
            # Sanitize and count
            text = title_entry.get()
            clean_text = sanitize_unicode(text)
            count = len(clean_text)
            char_label.config(text=f"{count}/{MAX_TASK_CHARS}")
            
            if count > MAX_TASK_CHARS:
                char_label.config(foreground="red")
            else:
                char_label.config(foreground="black")
        
        title_entry.bind("<KeyRelease>", update_char_count)
        
        # Override paste for this entry
        def paste_handler(event):
            try:
                clipboard_text = dialog.clipboard_get()
                clean_text = validate_clipboard_input(clipboard_text)
                title_entry.delete(0, tk.END)
                title_entry.insert(0, clean_text)
                update_char_count()
                return 'break'
            except tk.TclError:
                pass
        
        title_entry.bind('<<Paste>>', paste_handler)
        
        ttk.Label(dialog, text="Category:").grid(row=1, column=0, padx=10, pady=10, sticky=tk.W)
        category_var = tk.StringVar(value=self.data.data["categories"][0])
        category_combo = ttk.Combobox(dialog, textvariable=category_var, 
                                     values=self.data.data["categories"], 
                                     state="readonly", width=37)
        category_combo.grid(row=1, column=1, padx=10, pady=10)
        
        urgent_var = tk.BooleanVar()
        ttk.Checkbutton(dialog, text="Urgent", variable=urgent_var).grid(row=2, column=1, padx=10, pady=10, sticky=tk.W)
        
        def save_task():
            try:
                title = sanitize_input(title_entry.get().strip(), MAX_TASK_CHARS)
                if title:
                    self.data.add_task(title, category_var.get(), urgent_var.get())
                    self.data.save_data()
                    self.refresh_tasks()
                    if self.on_update_callback:
                        self.on_update_callback()
                    dialog.destroy()
                else:
                    messagebox.showerror("Error", "Task title cannot be empty")
            except ValueError as e:
                messagebox.showerror("Error", str(e))
        
        ttk.Button(dialog, text="Add", command=save_task).grid(row=3, column=0, columnspan=2, pady=20)
        
        title_entry.focus()
        dialog.bind('<Return>', lambda e: save_task())
    
    def settings_dialog(self):
        """Show settings dialog with enhanced security"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Settings")
        dialog.geometry("550x500")
        dialog.resizable(False, False)
        
        # Center the dialog
        dialog.update_idletasks()
        width = 550
        height = 500
        x = (dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (dialog.winfo_screenheight() // 2) - (height // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        
        settings = self.data.data["settings"]
        
        # Create notebook for tabs
        notebook = ttk.Notebook(dialog)
        notebook.pack(fill=tk.BOTH, expand=True, padx=10, pady=10)
        
        # General Settings Tab
        general_frame = ttk.Frame(notebook)
        notebook.add(general_frame, text="General")
        
        # Reward image
        ttk.Label(general_frame, text="Reward Image:").grid(row=0, column=0, padx=10, pady=10, sticky=tk.W)
        image_text = os.path.basename(settings["reward_image"]) if settings["reward_image"] else "None selected"
        image_label = ttk.Label(general_frame, text=image_text)
        image_label.grid(row=0, column=1, padx=10, pady=10, sticky=tk.W)
        
        def select_image():
            filename = filedialog.askopenfilename(
                title="Select Reward Image",
                filetypes=[("Image files", "*.jpg *.jpeg *.png *.gif *.bmp")]
            )
            if filename and validate_image_file(filename):
                settings["reward_image"] = filename
                self.data.save_data()
                image_label.config(text=os.path.basename(filename))
            elif filename:
                messagebox.showerror("Invalid Image", 
                                   f"Invalid image file.\nMust be JPG/PNG/GIF/BMP, under {MAX_IMAGE_SIZE//1024//1024}MB,\nand less than {MAX_IMAGE_PIXELS//1000000} megapixels")
        
        ttk.Button(general_frame, text="Browse", command=select_image).grid(row=0, column=2, padx=10, pady=10)
        
        # Update interval
        ttk.Label(general_frame, text="Update Interval:").grid(row=1, column=0, padx=10, pady=10, sticky=tk.W)
        interval_var = tk.StringVar(value=settings["update_interval"])
        interval_combo = ttk.Combobox(general_frame, textvariable=interval_var, 
                                     values=["manual", "30 minutes", "1 hour", "2 hours"], 
                                     state="readonly")
        interval_combo.grid(row=1, column=1, padx=10, pady=10)
        
        # Desktop icons position
        ttk.Label(general_frame, text="Desktop Icons Area:").grid(row=2, column=0, padx=10, pady=10, sticky=tk.W)
        icons_var = tk.StringVar(value=settings["desktop_icons_position"])
        icons_combo = ttk.Combobox(general_frame, textvariable=icons_var, 
                                   values=["left", "right", "top", "bottom"], 
                                   state="readonly")
        icons_combo.grid(row=2, column=1, padx=10, pady=10)
        
        # Header transparency
        ttk.Label(general_frame, text="Header Transparency (%):").grid(row=3, column=0, padx=10, pady=10, sticky=tk.W)
        transparency_var = tk.IntVar(value=settings["header_transparency"])
        transparency_scale = ttk.Scale(general_frame, from_=0, to=100, variable=transparency_var, orient=tk.HORIZONTAL)
        transparency_scale.grid(row=3, column=1, padx=10, pady=10, sticky=(tk.W, tk.E))
        transparency_label = ttk.Label(general_frame, text=f"{transparency_var.get()}%")
        transparency_label.grid(row=3, column=2, padx=10, pady=10)
        transparency_scale.config(command=lambda v: transparency_label.config(text=f"{int(float(v))}%"))
        
        # Font size
        ttk.Label(general_frame, text="Font Size:").grid(row=4, column=0, padx=10, pady=10, sticky=tk.W)
        font_var = tk.IntVar(value=settings["font_size"])
        font_spin = ttk.Spinbox(general_frame, from_=8, to=20, textvariable=font_var, width=10)
        font_spin.grid(row=4, column=1, padx=10, pady=10, sticky=tk.W)
        
        # Data Management Tab
        data_frame = ttk.Frame(notebook)
        notebook.add(data_frame, text="Data Management")
        
        # Export/Import section
        ttk.Label(data_frame, text="Backup & Restore", font=('Arial', 12, 'bold')).grid(row=0, column=0, columnspan=3, padx=10, pady=(10, 20))
        
        # Export button
        def export_tasks():
            filename = filedialog.asksaveasfilename(
                title="Export Tasks",
                defaultextension=".json",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
            if filename:
                try:
                    # Validate filename
                    if not SAFE_FILENAME_PATTERN.match(os.path.basename(filename)):
                        messagebox.showerror("Error", "Invalid filename. Use only letters, numbers, dash, underscore, and dot.")
                        return
                    
                    if self.data.export_tasks(filename):
                        messagebox.showinfo("Success", f"Tasks exported to {os.path.basename(filename)}")
                    else:
                        messagebox.showerror("Error", "Failed to export tasks")
                except Exception as e:
                    messagebox.showerror("Error", str(e))
        
        ttk.Button(data_frame, text="Export Tasks", command=export_tasks, width=20).grid(row=1, column=0, padx=10, pady=5)
        ttk.Label(data_frame, text="Save your tasks to a file").grid(row=1, column=1, padx=10, pady=5, sticky=tk.W)
        
        # Import button
        def import_tasks():
            filename = filedialog.askopenfilename(
                title="Import Tasks",
                filetypes=[("JSON files", "*.json"), ("All files", "*.*")]
            )
            if filename:
                # Ask whether to merge or replace
                result = messagebox.askyesnocancel(
                    "Import Options",
                    "Do you want to merge with existing tasks?\n\n"
                    "Yes = Merge (keep existing + add new)\n"
                    "No = Replace (delete existing, import new)\n"
                    "Cancel = Cancel import"
                )
                
                if result is not None:  # Not cancelled
                    try:
                        if self.data.import_tasks(filename, merge=result):
                            self.refresh_tasks()
                            if self.on_update_callback:
                                self.on_update_callback()
                            messagebox.showinfo("Success", f"Tasks imported from {os.path.basename(filename)}")
                        else:
                            messagebox.showerror("Error", "Failed to import tasks. File may be corrupt, too large, or invalid.")
                    except Exception as e:
                        messagebox.showerror("Error", str(e))
        
        ttk.Button(data_frame, text="Import Tasks", command=import_tasks, width=20).grid(row=2, column=0, padx=10, pady=5)
        ttk.Label(data_frame, text="Load tasks from a file").grid(row=2, column=1, padx=10, pady=5, sticky=tk.W)
        
        # Quick backup button
        def quick_backup():
            try:
                # Create backup directory securely
                os.makedirs(BACKUP_DIR, exist_ok=True)
                
                # Clean old backups first
                try:
                    backups = sorted([f for f in os.listdir(BACKUP_DIR) 
                                    if f.startswith("kanban_backup_") and f.endswith(".json")])
                    if len(backups) >= MAX_BACKUPS:
                        # Remove oldest backups
                        for old_backup in backups[:len(backups) - MAX_BACKUPS + 1]:
                            try:
                                os.remove(os.path.join(BACKUP_DIR, old_backup))
                            except:
                                pass
                except:
                    pass
                
                # Generate secure backup filename
                timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
                random_suffix = secrets.token_hex(4)
                backup_filename = f"kanban_backup_{timestamp}_{random_suffix}.json"
                backup_path = os.path.join(BACKUP_DIR, backup_filename)
                
                if self.data.export_tasks(backup_path):
                    messagebox.showinfo("Backup Created", f"Backup saved to:\nbackups/{backup_filename}")
                else:
                    messagebox.showerror("Backup Failed", "Failed to create backup")
            except Exception as e:
                messagebox.showerror("Backup Error", str(e))
        
        ttk.Button(data_frame, text="Quick Backup", command=quick_backup, width=20).grid(row=3, column=0, padx=10, pady=5)
        ttk.Label(data_frame, text="Create timestamped backup").grid(row=3, column=1, padx=10, pady=5, sticky=tk.W)
        
        # Clear all tasks button
        def clear_all_tasks():
            if messagebox.askyesno("Clear All Tasks", 
                                  "Are you sure you want to delete ALL tasks?\n\n"
                                  "This action cannot be undone!"):
                if messagebox.askyesno("Final Confirmation", 
                                      "This will permanently delete all tasks.\n\n"
                                      "Do you want to create a backup first?"):
                    quick_backup()
                
                with data_lock:
                    self.data.data["tasks"] = []
                    self.data.save_data()
                
                self.refresh_tasks()
                if self.on_update_callback:
                    self.on_update_callback()
                messagebox.showinfo("Success", "All tasks cleared")
        
        ttk.Button(data_frame, text="Clear All Tasks", command=clear_all_tasks, width=20).grid(row=4, column=0, padx=10, pady=(20, 5))
        ttk.Label(data_frame, text="Delete all tasks (use with caution!)").grid(row=4, column=1, padx=10, pady=(20, 5), sticky=tk.W)
        
        # Statistics
        ttk.Label(data_frame, text="Statistics", font=('Arial', 12, 'bold')).grid(row=5, column=0, columnspan=3, padx=10, pady=(30, 10))
        
        total_tasks = len(self.data.data["tasks"])
        active_tasks = len([t for t in self.data.data["tasks"] if t.get("category") in ["To Do", "In Progress"]])
        parked_tasks = len([t for t in self.data.data["tasks"] if t.get("category") == "Parked Projects"])
        
        stats_text = f"Total Tasks: {total_tasks}/{MAX_TASKS}\nActive Tasks: {active_tasks}\nParked Tasks: {parked_tasks}"
        ttk.Label(data_frame, text=stats_text, font=('Arial', 10)).grid(row=6, column=0, columnspan=2, padx=10, pady=5)
        
        # Save and Cancel buttons
        button_frame = ttk.Frame(dialog)
        button_frame.pack(side=tk.BOTTOM, pady=10)
        
        def save_settings():
            # Validate settings before saving
            settings["update_interval"] = interval_var.get()
            settings["desktop_icons_position"] = icons_var.get()
            settings["header_transparency"] = max(0, min(100, transparency_var.get()))
            settings["font_size"] = max(8, min(20, font_var.get()))
            
            self.data.save_data()
            
            # Immediately update wallpaper to show changes
            if self.on_update_callback:
                self.on_update_callback()
            
            messagebox.showinfo("Success", "Settings saved and wallpaper updated!")
            dialog.destroy()
        
        ttk.Button(button_frame, text="Save Settings", command=save_settings).pack(side=tk.LEFT, padx=5)
        ttk.Button(button_frame, text="Cancel", command=dialog.destroy).pack(side=tk.LEFT, padx=5)
    
    def show_shortcuts(self):
        """Show keyboard shortcuts dialog"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Keyboard Shortcuts")
        dialog.geometry("400x300")
        dialog.resizable(False, False)
        
        # Center the window
        dialog.update_idletasks()
        width = dialog.winfo_width()
        height = dialog.winfo_height()
        x = (dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (dialog.winfo_screenheight() // 2) - (height // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        
        frame = ttk.Frame(dialog, padding="20")
        frame.pack(fill=tk.BOTH, expand=True)
        
        ttk.Label(frame, text="Keyboard Shortcuts", font=('Arial', 14, 'bold')).pack(pady=(0, 20))
        
        shortcuts = [
            ("← / →", "Move task between columns"),
            ("Delete", "Delete selected task"),
            ("Double-click", "Edit task"),
            ("Right-click", "Context menu"),
            ("Drag & Drop", "Move tasks between columns")
        ]
        
        for key, description in shortcuts:
            shortcut_frame = ttk.Frame(frame)
            shortcut_frame.pack(fill=tk.X, pady=5)
            ttk.Label(shortcut_frame, text=key, font=('Courier', 10, 'bold'), width=15).pack(side=tk.LEFT)
            ttk.Label(shortcut_frame, text=description).pack(side=tk.LEFT, padx=10)
        
        ttk.Button(frame, text="Close", command=dialog.destroy).pack(pady=(20, 0))
    
    def show_about_dialog(self):
        """Show about dialog from menu"""
        dialog = tk.Toplevel(self.root)
        dialog.title(f"About {APP_NAME}")
        dialog.geometry("400x400")
        dialog.resizable(False, False)
        
        # Center the window
        dialog.update_idletasks()
        width = dialog.winfo_width()
        height = dialog.winfo_height()
        x = (dialog.winfo_screenwidth() // 2) - (width // 2)
        y = (dialog.winfo_screenheight() // 2) - (height // 2)
        dialog.geometry(f"{width}x{height}+{x}+{y}")
        
        # About content
        frame = ttk.Frame(dialog, padding="20")
        frame.pack(fill=tk.BOTH, expand=True)
        
        # App name and version
        title_font = ('Arial', 16, 'bold')
        ttk.Label(frame, text=APP_NAME, font=title_font).pack(pady=(0, 5))
        ttk.Label(frame, text=f"Version {APP_VERSION}").pack(pady=(0, 20))
        
        # Description
        description = (
            "A productivity tool that transforms your desktop wallpaper "
            "into an interactive Kanban board.\n\n"
            "Complete tasks to reveal your reward image!"
        )
        desc_label = ttk.Label(frame, text=description, wraplength=350, justify=tk.CENTER)
        desc_label.pack(pady=(0, 20))
        
        # Info sections
        info_frame = ttk.Frame(frame)
        info_frame.pack(pady=10)
        
        # Developer
        ttk.Label(info_frame, text="Developer:", font=('Arial', 10, 'bold')).grid(row=0, column=0, sticky=tk.W, padx=(0, 10))
        ttk.Label(info_frame, text=APP_AUTHOR).grid(row=0, column=1, sticky=tk.W)
        
        # Website
        ttk.Label(info_frame, text="GitHub:", font=('Arial', 10, 'bold')).grid(row=1, column=0, sticky=tk.W, padx=(0, 10), pady=5)
        github_label = ttk.Label(info_frame, text="github.com/IgnorePrevious", foreground="blue", cursor="hand2")
        github_label.grid(row=1, column=1, sticky=tk.W, pady=5)
        
        # License
        ttk.Label(info_frame, text="License:", font=('Arial', 10, 'bold')).grid(row=2, column=0, sticky=tk.W, padx=(0, 10))
        ttk.Label(info_frame, text=APP_LICENSE).grid(row=2, column=1, sticky=tk.W)
        
        # Commercial licensing note
        commercial_text = (
            "For commercial licensing options,\n"
            f"contact: {APP_CONTACT}"
        )
        ttk.Label(frame, text=commercial_text, font=('Arial', 9), justify=tk.CENTER).pack(pady=(15, 10))
        
        # Copyright
        ttk.Label(frame, text=f"© 2025 {APP_AUTHOR}", 
                 font=('Arial', 9)).pack(pady=(10, 10))
        
        # Close button
        ttk.Button(frame, text="Close", command=dialog.destroy).pack(pady=(10, 0))
    
    def move_task_between_categories(self, source_category, dest_category):
        """Move selected task from source category to destination category"""
        source_listbox = self.category_listboxes[source_category]
        selection = source_listbox.curselection()
        
        if selection:
            index = selection[0]
            if index % 2 == 0:  # Skip spacers
                tasks = self.data.get_tasks_by_category(source_category)
                task_index = index // 2
                
                if task_index < len(tasks):
                    task = tasks[task_index]
                    self.data.update_task(task.get("id"), category=dest_category)
                    self.data.save_data()
                    self.refresh_tasks()
                    if self.on_update_callback:
                        self.on_update_callback()
    
    def refresh_wallpaper(self):
        """Manually refresh the wallpaper"""
        # Save data first to ensure all changes are persisted
        self.data.save_data()
        
        if self.on_update_callback:
            result = self.on_update_callback()
            if result:
                messagebox.showinfo("Success", "Wallpaper updated!")
            else:
                messagebox.showerror("Error", "Failed to update wallpaper. Check if image file exists and is valid.")
    
    def show_context_menu(self, event, category):
        """Show context menu for task"""
        listbox = self.category_listboxes[category]
        index = listbox.nearest(event.y)
        
        if index >= 0 and index % 2 == 0:  # Skip spacers
            listbox.selection_clear(0, tk.END)
            listbox.selection_set(index)
            
            tasks = self.data.get_tasks_by_category(category)
            task_index = index // 2
            
            if task_index < len(tasks):
                task = tasks[task_index]
                
                menu = tk.Menu(self.root, tearoff=0)
                menu.add_command(label="Edit", command=lambda: self.edit_task(task))
                menu.add_command(label="Delete", command=lambda: self.delete_task(task))
                menu.add_separator()
                menu.add_command(label="Toggle Urgent", command=lambda: self.toggle_urgent(task))
                
                menu.post(event.x_root, event.y_root)
    
    def edit_selected_task(self, category):
        """Edit the selected task in a category (double-click)"""
        listbox = self.category_listboxes[category]
        selection = listbox.curselection()
        
        if selection:
            index = selection[0]
            if index % 2 == 0:  # Skip spacers
                tasks = self.data.get_tasks_by_category(category)
                task_index = index // 2
                
                if task_index < len(tasks):
                    task = tasks[task_index]
                    self.edit_task(task)
    
    def edit_task(self, task):
        """Edit task dialog with enhanced security"""
        dialog = tk.Toplevel(self.root)
        dialog.title("Edit Task")
        dialog.geometry("400x200")
        dialog.resizable(False, False)
        
        ttk.Label(dialog, text="Task Title:").grid(row=0, column=0, padx=10, pady=10, sticky=tk.W)
        title_entry = ttk.Entry(dialog, width=40)
        title_entry.insert(0, task.get("title", ""))
        title_entry.grid(row=0, column=1, padx=10, pady=10)
        
        # Override paste for this entry
        def paste_handler(event):
            try:
                clipboard_text = dialog.clipboard_get()
                clean_text = validate_clipboard_input(clipboard_text)
                title_entry.delete(0, tk.END)
                title_entry.insert(0, clean_text)
                return 'break'
            except tk.TclError:
                pass
        
        title_entry.bind('<<Paste>>', paste_handler)
        
        ttk.Label(dialog, text="Category:").grid(row=1, column=0, padx=10, pady=10, sticky=tk.W)
        category_var = tk.StringVar(value=task.get("category"))
        category_combo = ttk.Combobox(dialog, textvariable=category_var, 
                                     values=self.data.data["categories"], 
                                     state="readonly", width=37)
        category_combo.grid(row=1, column=1, padx=10, pady=10)
        
        def save_changes():
            new_title = sanitize_input(title_entry.get().strip(), MAX_TASK_CHARS)
            if new_title:
                self.data.update_task(task.get("id"), title=new_title, category=category_var.get())
                self.data.save_data()
                self.refresh_tasks()
                if self.on_update_callback:
                    self.on_update_callback()
                dialog.destroy()
            else:
                messagebox.showerror("Error", "Task title cannot be empty")
        
        ttk.Button(dialog, text="Save", command=save_changes).grid(row=2, column=0, columnspan=2, pady=20)
    
    def delete_task(self, task):
        """Delete a task"""
        title_display = sanitize_unicode(task.get('title', '')[:50])
        if messagebox.askyesno("Delete Task", f"Delete '{title_display}'?"):
            self.data.delete_task(task.get("id"))
            self.data.save_data()
            self.refresh_tasks()
            if self.on_update_callback:
                self.on_update_callback()
    
    def delete_selected_task(self, category):
        """Delete the selected task in a category (keyboard shortcut)"""
        listbox = self.category_listboxes[category]
        selection = listbox.curselection()
        
        if selection:
            index = selection[0]
            if index % 2 == 0:  # Skip spacers
                tasks = self.data.get_tasks_by_category(category)
                task_index = index // 2
                
                if task_index < len(tasks):
                    task = tasks[task_index]
                    title_display = sanitize_unicode(task.get('title', '')[:50])
                    if messagebox.askyesno("Delete Task", f"Delete '{title_display}'?"):
                        self.data.delete_task(task.get("id"))
                        self.data.save_data()
                        self.refresh_tasks()
                        if self.on_update_callback:
                            self.on_update_callback()
    
    def toggle_urgent(self, task):
        """Toggle task urgent status"""
        self.data.update_task(task.get("id"), urgent=not task.get("urgent", False))
        self.data.save_data()
        self.refresh_tasks()
        if self.on_update_callback:
            self.on_update_callback()
    
    def on_drag_start(self, event, category):
        """Start dragging a task"""
        listbox = self.category_listboxes[category]
        index = listbox.nearest(event.y)
        
        if index >= 0 and index % 2 == 0:  # Skip spacers
            tasks = self.data.get_tasks_by_category(category)
            task_index = index // 2
            
            if task_index < len(tasks):
                self.drag_data["item"] = tasks[task_index]
                self.drag_data["category"] = category
    
    def on_drag_motion(self, event):
        """Handle drag motion"""
        pass  # Visual feedback could be added here
    
    def on_drag_release(self, event):
        """Complete the drag operation"""
        if self.drag_data["item"]:
            # Find which category we're over
            x_root = self.root.winfo_pointerx()
            y_root = self.root.winfo_pointery()
            
            for category, frame in self.category_frames.items():
                x1 = frame.winfo_rootx()
                y1 = frame.winfo_rooty()
                x2 = x1 + frame.winfo_width()
                y2 = y1 + frame.winfo_height()
                
                if x1 <= x_root <= x2 and y1 <= y_root <= y2:
                    if category != self.drag_data["category"]:
                        # Move task to new category
                        self.data.update_task(self.drag_data["item"].get("id"), category=category)
                        self.data.save_data()
                        self.refresh_tasks()
                        if self.on_update_callback:
                            self.on_update_callback()
                    break
            
            self.drag_data = {"item": None, "category": None}


class KanbanWallpaperApp:
    """Main application with system tray - enhanced security"""
    
    def __init__(self):
        self.data = KanbanData()
        self.generator = WallpaperGenerator(self.data)
        self.gui = None
        self.gui_open = threading.Event()
        self.icon = None
        self.update_thread = None
        self.running = True
        
        # Generate initial wallpaper with current data
        print("Initializing Kanban Wallpaper...")
        self.update_wallpaper()
        
        # Start update thread if not manual
        if self.data.data["settings"]["update_interval"] != "manual":
            self.start_update_thread()
    
    def update_wallpaper(self):
        """Generate and set new wallpaper with thread safety"""
        try:
            with data_lock:
                # Always use fresh data
                self.data = KanbanData()
                self.generator = WallpaperGenerator(self.data)
                
                # Generate new wallpaper
                wallpaper_path = self.generator.generate()
                
                if wallpaper_path:
                    # Set it as Windows wallpaper
                    success = self.generator.set_wallpaper(wallpaper_path)
                    
                    if success:
                        print(f"Wallpaper updated successfully")
                    else:
                        print(f"Failed to set wallpaper")
                    
                    return success
                return False
        except Exception as e:
            print(f"Error updating wallpaper: {e}")
            return False
    
    def start_update_thread(self):
        """Start the auto-update thread"""
        def update_loop():
            while self.running:
                try:
                    interval = self.data.data["settings"]["update_interval"]
                    
                    if interval == "30 minutes":
                        sleep_time = 30 * 60
                    elif interval == "1 hour":
                        sleep_time = 60 * 60
                    elif interval == "2 hours":
                        sleep_time = 120 * 60
                    else:
                        sleep_time = None
                    
                    if sleep_time:
                        # Sleep in small increments to check if still running
                        for _ in range(int(sleep_time)):
                            if not self.running:
                                break
                            time.sleep(1)
                        
                        if self.running:
                            self.update_wallpaper()
                    else:
                        break
                except Exception as e:
                    print(f"Update loop error: {e}")
                    break
        
        self.update_thread = threading.Thread(target=update_loop, daemon=True)
        self.update_thread.start()
    
    def show_gui(self, icon=None, item=None):
        """Show the task manager GUI with thread safety"""
        # Prevent multiple GUI windows
        if self.gui_open.is_set():
            return
        
        self.gui_open.set()
        
        # Use threading to avoid blocking system tray
        def run_gui():
            try:
                # Always reload data to get the latest state
                self.data = KanbanData()
                
                # Create update callback that saves and updates wallpaper
                def update_callback():
                    # Reload data to ensure we have the latest
                    self.data = KanbanData()
                    # Regenerate with new data
                    self.generator = WallpaperGenerator(self.data)
                    return self.update_wallpaper()
                
                # Create GUI with shared data instance
                gui = TaskManagerGUI(self.data, update_callback)
                
                # Handle window close
                def on_close():
                    self.gui_open.clear()
                    # Reload data one more time in case of unsaved changes
                    self.data = KanbanData()
                    gui.root.quit()
                    gui.root.destroy()
                
                gui.root.protocol("WM_DELETE_WINDOW", on_close)
                
                # Center window
                gui.root.update_idletasks()
                width = 800
                height = 600
                x = (gui.root.winfo_screenwidth() // 2) - (width // 2)
                y = (gui.root.winfo_screenheight() // 2) - (height // 2)
                gui.root.geometry(f"{width}x{height}+{x}+{y}")
                
                # Make window visible and on top
                gui.root.deiconify()
                gui.root.lift()
                gui.root.attributes('-topmost', True)
                gui.root.after(100, lambda: gui.root.attributes('-topmost', False))
                gui.root.focus_force()
                
                # Start the GUI event loop
                gui.root.mainloop()
                
            except Exception as e:
                error_msg = f"Error opening GUI: {e}\n{traceback.format_exc()}"
                print(error_msg)
                
                # Try to show error to user
                try:
                    messagebox.showerror("Error", f"Failed to open Task Manager:\n{str(e)}")
                except tk.TclError:
                    pass
            finally:
                self.gui_open.clear()
        
        # Launch GUI thread
        gui_thread = threading.Thread(target=run_gui)
        gui_thread.daemon = True
        gui_thread.start()
    
    def refresh_now(self, icon=None, item=None):
        """Manually refresh wallpaper"""
        # Reload data first to get any changes made in GUI
        self.data = KanbanData()
        self.generator = WallpaperGenerator(self.data)
        
        if self.update_wallpaper():
            if icon:
                icon.notify("Wallpaper Updated", "Kanban wallpaper has been refreshed")
    
    def quit_app(self, icon=None, item=None):
        """Quit the application cleanly"""
        self.running = False
        if self.icon:
            self.icon.stop()
    
    def run_system_tray(self):
        """Run the app in the system tray"""
        # Create tray icon
        icon_size = (64, 64)
        icon_image = Image.new('RGB', icon_size, color=(0, 122, 204))
        draw = ImageDraw.Draw(icon_image)
        
        # Draw a simple kanban board icon
        draw.rectangle([5, 5, 20, 58], fill=(227, 242, 253))  # To Do
        draw.rectangle([24, 5, 39, 58], fill=(255, 249, 196))  # In Progress
        draw.rectangle([43, 5, 58, 58], fill=(230, 230, 230))  # Parked
        
        # Create menu
        menu = pystray.Menu(
            item('Task Manager', self.show_gui, default=True),
            item('Refresh Wallpaper', self.refresh_now),
            pystray.Menu.SEPARATOR,
            item('About', lambda: self.show_about()),
            item('Quit', self.quit_app)
        )
        
        # Create icon
        self.icon = pystray.Icon(
            APP_NAME,
            icon_image,
            APP_NAME,
            menu
        )
        
        # Run
        self.icon.run()
    
    def show_about(self):
        """Show about dialog from system tray"""
        if not self.gui_open:
            self.show_gui()


def main():
    """Main entry point with security initialization"""
    try:
        # Create app instance
        app = KanbanWallpaperApp()
        
        # Check if we should run in GUI mode or system tray mode
        if len(sys.argv) > 1 and sys.argv[1] == "--gui":
            # Run directly in GUI mode
            app.show_gui()
        else:
            # Run in system tray
            print(f"{APP_NAME} running in system tray...")
            app.run_system_tray()
    
    except Exception as e:
        print(f"Fatal error: {e}")
        traceback.print_exc()
        try:
            messagebox.showerror("Fatal Error", f"Application failed to start:\n{str(e)}")
        except tk.TclError:
            pass
        sys.exit(1)


if __name__ == "__main__":
    main()