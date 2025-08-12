import os
import json
import logging
import shutil
from datetime import datetime
from typing import Dict, Any, List
from helper.database import CompatibilityLayer

# Initialize database compatibility layer
db = CompatibilityLayer()

logger = logging.getLogger(__name__)

class TemplateManager:
    """Manages user video templates"""
    
    def __init__(self):
        self.default_template = {
            'top_image': {'enabled': False, 'path': None, 'position': [0, 0], 'size': [100, 100]},
            'bottom_image': {'enabled': False, 'path': None, 'position': [0, 0], 'size': [100, 100]},
            'logo': {'enabled': False, 'path': None, 'position': [0, 0], 'size': [50, 50]},
            'text': {'enabled': False, 'content': '', 'position': [0, 0], 'font_size': 24, 'color': 'white'},
            'part_number': {'enabled': True, 'position': [10, 10], 'font_size': 32, 'color': 'white'},
            'version': '3.0',
            'persistent_data': True
        }
        
        # Ensure user uploads directory exists for persistent file storage
        os.makedirs("user_uploads", exist_ok=True)
        os.makedirs("persistent_templates", exist_ok=True)
    
    async def get_user_template(self, user_id: int) -> Dict[str, Any]:
        """Get user template, create default if doesn't exist - PERSISTENT ACROSS RESTARTS"""
        try:
            template = db.get_template(user_id)
            
            # Validate template integrity
            template = await self._validate_template_integrity(user_id, template)
            
            # Clean up missing files but preserve template structure
            template = self._cleanup_missing_files(template)
            
            logger.info(f"✅ Loaded persistent template for user {user_id} with {len(template)} elements")
            return template
        except Exception as e:
            logger.error(f"Error getting template for user {user_id}: {e}")
            # Return default but save it immediately for persistence
            default = self.default_template.copy()
            db.save_template(user_id, default)  # Use sync version for error fallback
            return default
    
    async def save_user_template(self, user_id: int, template: Dict[str, Any]) -> bool:
        """Save user template to database - PERSISTENT STORAGE"""
        try:
            # Add persistence metadata
            template['updated_at'] = datetime.utcnow()
            template['persistent_data'] = True
            template['user_id'] = user_id
            
            # Save to database
            db.save_template(user_id, template)
            
            # Create backup file for extra persistence
            await self._create_template_backup(user_id, template)
            
            logger.info(f"✅ Template saved persistently for user {user_id}")
            return True
        except Exception as e:
            logger.error(f"Error saving template for user {user_id}: {e}")
            return False
    
    async def update_template_element(self, user_id: int, element_key: str, element_data: Dict[str, Any]) -> bool:
        """Update specific template element"""
        try:
            template = await self.get_user_template(user_id)
            template[element_key] = element_data
            return await self.save_user_template(user_id, template)
        except Exception as e:
            logger.error(f"Error updating template element {element_key} for user {user_id}: {e}")
            return False
    
    async def toggle_element(self, user_id: int, element_key: str) -> bool:
        """Toggle template element on/off"""
        try:
            template = await self.get_user_template(user_id)
            if element_key in template:
                template[element_key]['enabled'] = not template[element_key].get('enabled', False)
                return await self.save_user_template(user_id, template)
            return False
        except Exception as e:
            logger.error(f"Error toggling template element {element_key} for user {user_id}: {e}")
            return False
    
    async def add_logo(self, user_id: int, logo_path: str, position: List[int] = None, size: List[int] = None) -> str:
        """Add new logo to template"""
        try:
            template = await self.get_user_template(user_id)
            
            # Find next available logo slot
            logo_count = 1
            while f"logo{logo_count}" in template:
                logo_count += 1
            
            logo_key = f"logo{logo_count}" if logo_count > 1 else "logo"
            
            template[logo_key] = {
                'enabled': True,
                'path': logo_path,
                'position': position or [logo_count * 60, logo_count * 10],
                'size': size or [50, 50]
            }
            
            if await self.save_user_template(user_id, template):
                return logo_key
            return ""
            
        except Exception as e:
            logger.error(f"Error adding logo for user {user_id}: {e}")
            return ""
    
    async def add_text(self, user_id: int, text_content: str, position: List[int] = None, font_size: int = 24, color: str = 'white') -> str:
        """Add new text to template"""
        try:
            template = await self.get_user_template(user_id)
            
            # Find next available text slot
            text_count = 1
            while f"text{text_count}" in template:
                text_count += 1
            
            text_key = f"text{text_count}" if text_count > 1 else "text"
            
            template[text_key] = {
                'enabled': True,
                'content': text_content,
                'position': position or [0, text_count * 50],
                'font_size': font_size,
                'color': color
            }
            
            if await self.save_user_template(user_id, template):
                return text_key
            return ""
            
        except Exception as e:
            logger.error(f"Error adding text for user {user_id}: {e}")
            return ""
    
    async def remove_element(self, user_id: int, element_key: str) -> bool:
        """Remove template element"""
        try:
            template = await self.get_user_template(user_id)
            
            if element_key in template:
                # Don't remove core elements, just disable them
                if element_key in ['top_image', 'bottom_image', 'part_number']:
                    template[element_key]['enabled'] = False
                else:
                    # Remove dynamic elements
                    del template[element_key]
                
                return await self.save_user_template(user_id, template)
            return False
            
        except Exception as e:
            logger.error(f"Error removing element {element_key} for user {user_id}: {e}")
            return False
    
    async def get_user_logos(self, user_id: int) -> List[Dict[str, Any]]:
        """Get all logos for a user"""
        try:
            template = await self.get_user_template(user_id)
            logos = []
            
            for key, value in template.items():
                if key.startswith('logo') and value.get('enabled', False) and value.get('path'):
                    if os.path.exists(value['path']):
                        logos.append({
                            'key': key,
                            'path': value['path'],
                            'position': value.get('position', [0, 0]),
                            'size': value.get('size', [50, 50])
                        })
            
            return logos
            
        except Exception as e:
            logger.error(f"Error getting logos for user {user_id}: {e}")
            return []
    
    async def get_user_texts(self, user_id: int) -> List[Dict[str, Any]]:
        """Get all texts for a user"""
        try:
            template = await self.get_user_template(user_id)
            texts = []
            
            for key, value in template.items():
                if key.startswith('text') and value.get('enabled', False) and value.get('content'):
                    texts.append({
                        'key': key,
                        'content': value['content'],
                        'position': value.get('position', [0, 0]),
                        'font_size': value.get('font_size', 24),
                        'color': value.get('color', 'white')
                    })
            
            return texts
            
        except Exception as e:
            logger.error(f"Error getting texts for user {user_id}: {e}")
            return []
    
    def _cleanup_missing_files(self, template: Dict[str, Any]) -> Dict[str, Any]:
        """Clean up template by disabling elements with missing files - PRESERVE STRUCTURE"""
        keys_to_update = []
        for key, value in template.items():
            if isinstance(value, dict) and value.get('enabled') and value.get('path'):
                if not os.path.exists(value['path']):
                    logger.warning(f"⚠️ File missing for {key}: {value['path']} - disabling but keeping structure")
                    keys_to_update.append(key)
        
        # Disable missing files instead of removing them - PRESERVE ALL SETTINGS
        for key in keys_to_update:
            template[key]['enabled'] = False
            # Keep all other settings (position, size, etc.) for easy re-enabling
            
        return template
    
    async def _validate_template_integrity(self, user_id: int, template: Dict[str, Any]) -> Dict[str, Any]:
        """Validate template integrity and ensure all required fields exist"""
        try:
            # Ensure template has all required base fields
            required_fields = ['top_image', 'bottom_image', 'logo', 'text', 'part_number']
            
            for field in required_fields:
                if field not in template:
                    logger.info(f"🔧 Adding missing field {field} for user {user_id}")
                    template[field] = self.default_template[field].copy()
            
            # Validate each element structure
            for key, value in template.items():
                if isinstance(value, dict) and key.startswith(('logo', 'text', 'top_image', 'bottom_image', 'part_number')):
                    # Ensure required properties exist
                    if 'enabled' not in value:
                        value['enabled'] = False
                    if 'position' not in value:
                        value['position'] = [0, 0]
                    
                    # Element-specific validation
                    if key.startswith('logo') or key in ['top_image', 'bottom_image']:
                        if 'size' not in value:
                            value['size'] = [50, 50] if key.startswith('logo') else [100, 100]
                    elif key.startswith('text') or key == 'part_number':
                        if 'font_size' not in value:
                            value['font_size'] = 24
                        if 'color' not in value:
                            value['color'] = 'white'
                        if key.startswith('text') and 'content' not in value:
                            value['content'] = ''
            
            # Add metadata if missing
            if 'version' not in template:
                template['version'] = '3.0'
            if 'persistent_data' not in template:
                template['persistent_data'] = True
                
            logger.info(f"✅ Template integrity validated for user {user_id}")
            return template
            
        except Exception as e:
            logger.error(f"❌ Template validation failed for user {user_id}: {e}")
            return template
    
    async def _create_template_backup(self, user_id: int, template: Dict[str, Any]):
        """Create backup file for extra persistence"""
        try:
            backup_dir = f"persistent_templates/{user_id}"
            os.makedirs(backup_dir, exist_ok=True)
            
            # Create serializable backup (handle datetime objects)
            backup_template = {}
            for key, value in template.items():
                if isinstance(value, datetime):
                    backup_template[key] = value.isoformat()
                else:
                    backup_template[key] = value
            
            backup_file = f"{backup_dir}/template_backup.json"
            with open(backup_file, 'w') as f:
                json.dump(backup_template, f, indent=2, default=str)
            
            logger.info(f"✅ Template backup created for user {user_id}")
            
        except Exception as e:
            logger.warning(f"⚠️ Could not create template backup for user {user_id}: {e}")
    
    async def _restore_from_backup(self, user_id: int) -> Dict[str, Any]:
        """Restore template from backup if database fails"""
        try:
            backup_file = f"persistent_templates/{user_id}/template_backup.json"
            if os.path.exists(backup_file):
                with open(backup_file, 'r') as f:
                    template = json.load(f)
                logger.info(f"✅ Template restored from backup for user {user_id}")
                return template
        except Exception as e:
            logger.error(f"❌ Backup restoration failed for user {user_id}: {e}")
        
        return self.default_template.copy()