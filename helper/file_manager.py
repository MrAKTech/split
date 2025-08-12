#!/usr/bin/env python3
"""
Persistent file storage manager for template assets
Manages user uploaded images, logos, and other assets with persistence across restarts
"""

import os
import shutil
import logging
from typing import Optional, Dict, Any
from datetime import datetime

logger = logging.getLogger(__name__)

class FileManager:
    """Manage persistent storage of template assets"""
    
    def __init__(self):
        self.base_dir = "template_assets"
        self.user_dir_pattern = "user_{}"
        self.ensure_directories()
    
    def ensure_directories(self):
        """Ensure base directories exist"""
        try:
            if not os.path.exists(self.base_dir):
                os.makedirs(self.base_dir)
                logger.info(f"Created template assets directory: {self.base_dir}")
            
            # Create subdirectories
            subdirs = ['images', 'logos', 'previews']
            for subdir in subdirs:
                path = os.path.join(self.base_dir, subdir)
                if not os.path.exists(path):
                    os.makedirs(path)
                    logger.info(f"Created subdirectory: {path}")
                    
        except Exception as e:
            logger.error(f"Failed to create directories: {e}")
    
    def get_user_directory(self, user_id: int, create: bool = True) -> str:
        """Get user-specific directory path"""
        user_dir = os.path.join(self.base_dir, self.user_dir_pattern.format(user_id))
        
        if create and not os.path.exists(user_dir):
            try:
                os.makedirs(user_dir)
                logger.info(f"Created user directory: {user_dir}")
            except Exception as e:
                logger.error(f"Failed to create user directory {user_dir}: {e}")
        
        return user_dir
    
    def save_uploaded_file(self, user_id: int, downloaded_path: str, 
                          file_type: str, element_name: str) -> Optional[str]:
        """Save uploaded file to persistent storage"""
        try:
            user_dir = self.get_user_directory(user_id)
            
            # Generate filename with timestamp
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_ext = os.path.splitext(downloaded_path)[1]
            filename = f"{file_type}_{element_name}_{timestamp}{file_ext}"
            
            # Full path for persistent storage
            persistent_path = os.path.join(user_dir, filename)
            
            # Copy file to persistent location
            shutil.copy2(downloaded_path, persistent_path)
            
            # Clean up temporary download
            try:
                os.remove(downloaded_path)
            except:
                pass
            
            logger.info(f"Saved {file_type} {element_name} for user {user_id}: {persistent_path}")
            return persistent_path
            
        except Exception as e:
            logger.error(f"Failed to save file for user {user_id}: {e}")
            return None
    
    def save_top_image(self, user_id: int, downloaded_path: str) -> Optional[str]:
        """Save top image to persistent storage"""
        return self.save_uploaded_file(user_id, downloaded_path, "image", "top")
    
    def save_bottom_image(self, user_id: int, downloaded_path: str) -> Optional[str]:
        """Save bottom image to persistent storage"""
        return self.save_uploaded_file(user_id, downloaded_path, "image", "bottom")
    
    def save_logo(self, user_id: int, downloaded_path: str, logo_key: str) -> Optional[str]:
        """Save logo to persistent storage"""
        logo_number = logo_key.replace('logo', '') or '1'
        return self.save_uploaded_file(user_id, downloaded_path, "logo", logo_number)
    
    def delete_file(self, file_path: str) -> bool:
        """Delete a file from storage"""
        try:
            if file_path and os.path.exists(file_path):
                os.remove(file_path)
                logger.info(f"Deleted file: {file_path}")
                return True
            return False
        except Exception as e:
            logger.error(f"Failed to delete file {file_path}: {e}")
            return False
    
    def file_exists(self, file_path: str) -> bool:
        """Check if file exists"""
        return file_path and os.path.exists(file_path) and os.path.isfile(file_path)
    
    def get_file_size(self, file_path: str) -> int:
        """Get file size in bytes"""
        try:
            if self.file_exists(file_path):
                return os.path.getsize(file_path)
            return 0
        except Exception as e:
            logger.error(f"Failed to get file size for {file_path}: {e}")
            return 0
    
    def cleanup_user_files(self, user_id: int, max_age_days: int = 30):
        """Clean up old user files"""
        try:
            user_dir = self.get_user_directory(user_id, create=False)
            if not os.path.exists(user_dir):
                return
            
            current_time = datetime.now()
            max_age_seconds = max_age_days * 24 * 3600
            
            cleaned_count = 0
            for filename in os.listdir(user_dir):
                file_path = os.path.join(user_dir, filename)
                if os.path.isfile(file_path):
                    file_age = current_time.timestamp() - os.path.getmtime(file_path)
                    
                    if file_age > max_age_seconds:
                        self.delete_file(file_path)
                        cleaned_count += 1
            
            if cleaned_count > 0:
                logger.info(f"Cleaned up {cleaned_count} old files for user {user_id}")
                
        except Exception as e:
            logger.error(f"File cleanup failed for user {user_id}: {e}")
    
    def get_user_files_info(self, user_id: int) -> Dict[str, Any]:
        """Get information about user's files"""
        try:
            user_dir = self.get_user_directory(user_id, create=False)
            
            if not os.path.exists(user_dir):
                return {'total_files': 0, 'total_size': 0, 'files': []}
            
            files_info = []
            total_size = 0
            
            for filename in os.listdir(user_dir):
                file_path = os.path.join(user_dir, filename)
                if os.path.isfile(file_path):
                    file_size = self.get_file_size(file_path)
                    total_size += file_size
                    
                    files_info.append({
                        'name': filename,
                        'path': file_path,
                        'size': file_size,
                        'modified': datetime.fromtimestamp(os.path.getmtime(file_path))
                    })
            
            return {
                'total_files': len(files_info),
                'total_size': total_size,
                'files': files_info
            }
            
        except Exception as e:
            logger.error(f"Failed to get file info for user {user_id}: {e}")
            return {'total_files': 0, 'total_size': 0, 'files': []}
    
    def migrate_template_paths(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """Migrate template to use persistent file paths"""
        try:
            # Check and fix file paths in template
            path_elements = ['top_image', 'bottom_image', 'logo', 'logo2', 'logo3']
            
            for element in path_elements:
                if element in template and template[element].get('path'):
                    file_path = template[element]['path']
                    
                    # If path is not in our persistent storage, it might be temporary
                    if not file_path.startswith(self.base_dir) and os.path.exists(file_path):
                        logger.warning(f"Found non-persistent path for {element}: {file_path}")
                        # Could migrate file here if needed
                    
                    # Verify file still exists
                    if not self.file_exists(file_path):
                        logger.warning(f"File not found for {element}: {file_path}")
                        template[element]['enabled'] = False
                        template[element]['path'] = None
            
            return template
            
        except Exception as e:
            logger.error(f"Template path migration failed: {e}")
            return template

# Global file manager instance
file_manager = FileManager()