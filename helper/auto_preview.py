import asyncio
import time
import logging
from typing import Dict, Any, Optional
from pyrogram.types import Message, InlineKeyboardMarkup, InlineKeyboardButton
from helper.preview_generator import preview_generator
from helper.template_utils import get_template_description
import os

logger = logging.getLogger(__name__)

class AutoPreviewManager:
    """Automatically refresh template previews when changes are made"""
    
    def __init__(self):
        self.active_preview_messages = {}  # user_id: message_info
        self.preview_cache = {}  # user_id: last_preview_hash
    
    async def register_preview_message(self, user_id: int, message: Message, template: Dict[str, Any]):
        """Register a message that should auto-update with template changes"""
        try:
            # Calculate template hash for change detection
            template_hash = self._calculate_template_hash(template)
            
            self.active_preview_messages[user_id] = {
                'message': message,
                'chat_id': message.chat.id,
                'message_id': message.id,
                'timestamp': time.time(),
                'template_hash': template_hash
            }
            
            self.preview_cache[user_id] = template_hash
            logger.info(f"Registered preview message for user {user_id}")
            
        except Exception as e:
            logger.error(f"Error registering preview message: {e}")
    
    async def update_template_preview(self, user_id: int, new_template: Dict[str, Any], action_description: str = None):
        """Automatically update template preview when template changes"""
        try:
            # Calculate new template hash
            new_hash = self._calculate_template_hash(new_template)
            old_hash = self.preview_cache.get(user_id)
            
            # Only update if template actually changed
            if old_hash == new_hash:
                logger.debug(f"No template changes detected for user {user_id}")
                return
            
            if user_id not in self.active_preview_messages:
                logger.debug(f"No active preview message for user {user_id}")
                return
            
            message_info = self.active_preview_messages[user_id]
            
            # Check if message is still recent (within 1 hour)
            if time.time() - message_info['timestamp'] > 3600:
                logger.info(f"Preview message too old for user {user_id}, removing")
                del self.active_preview_messages[user_id]
                return
            
            # Generate new preview
            preview_path = await preview_generator.generate_preview(user_id, new_template)
            
            if preview_path and os.path.exists(preview_path):
                # Create updated caption
                template_description = await get_template_description(new_template)
                
                caption = f"""🎬 **Advanced Video Split Bot**

👋 **Live Template Preview** - Auto-Updated!

📋 **Your Current Template:**
{template_description}

{"✨ **" + action_description + "**" if action_description else ""}

🚀 **What I Can Do:**
• Split videos into custom parts (30s, 1m, 2m, etc.)
• Add unlimited logos and texts with individual settings
• Professional mobile format output (9:16)
• Real-time preview updates
• Persistent template storage

💡 **Quick Start:**
1. Upload any video file
2. Reply with `/s 1m` to split into 1-minute parts
3. Use buttons below to customize templates

**Bot by @YourChannel**"""
                
                # Create enhanced keyboard
                keyboard = self._create_enhanced_menu_keyboard(new_template)
                
                # Update the message with new preview
                # Get bot instance from the registered message
                bot = message_info['message']._client
                
                try:
                    # Delete old message and send new one (more reliable)
                    await bot.delete_messages(
                        chat_id=message_info['chat_id'],
                        message_ids=message_info['message_id']
                    )
                    
                    # Send new preview message
                    new_message = await bot.send_photo(
                        chat_id=message_info['chat_id'],
                        photo=preview_path,
                        caption=caption,
                        reply_markup=keyboard
                    )
                    
                    # Update registered message info
                    self.active_preview_messages[user_id]['message'] = new_message
                    self.active_preview_messages[user_id]['message_id'] = new_message.id
                    
                    logger.info(f"Auto-updated preview for user {user_id}: {action_description}")
                    
                except Exception as edit_error:
                    logger.warning(f"Failed to update message, sending fallback: {edit_error}")
                    
                    # Fallback: send new message without deleting old one
                    try:
                        new_message = await bot.send_photo(
                            chat_id=message_info['chat_id'],
                            photo=preview_path,
                            caption=caption,
                            reply_markup=keyboard
                        )
                        
                        # Update registered message
                        self.active_preview_messages[user_id]['message'] = new_message
                        self.active_preview_messages[user_id]['message_id'] = new_message.id
                    except Exception as fallback_error:
                        logger.error(f"Fallback also failed: {fallback_error}")
                        # Remove from active messages to prevent further attempts
                        del self.active_preview_messages[user_id]
                
                # Clean up preview file
                try:
                    os.remove(preview_path)
                except:
                    pass
                
                # Update cache
                self.preview_cache[user_id] = new_hash
                self.active_preview_messages[user_id]['template_hash'] = new_hash
                self.active_preview_messages[user_id]['timestamp'] = time.time()
            
        except Exception as e:
            logger.error(f"Error auto-updating preview: {e}")
    
    def _create_enhanced_menu_keyboard(self, template: Dict[str, Any]) -> InlineKeyboardMarkup:
        """Create enhanced menu keyboard with element counts"""
        # Count elements
        logo_count = sum(1 for k, v in template.items() 
                        if k.startswith('logo') and v.get('enabled'))
        text_count = sum(1 for k, v in template.items() 
                        if k.startswith('text') and v.get('enabled'))
        
        return InlineKeyboardMarkup([
            [
                InlineKeyboardButton(f"🏷️ Logos ({logo_count})", callback_data="manage_logos"),
                InlineKeyboardButton(f"📝 Texts ({text_count})", callback_data="manage_texts")
            ],
            [
                InlineKeyboardButton("🖼️ Images", callback_data="manage_images"),
                InlineKeyboardButton("⚙️ Settings", callback_data="template_settings_main")
            ],
            [
                InlineKeyboardButton("📊 My Stats", callback_data="my_stats"),
                InlineKeyboardButton("📚 Help & Guide", callback_data="help")
            ],
            [
                InlineKeyboardButton("🔄 Refresh Preview", callback_data="refresh_preview"),
                InlineKeyboardButton("📤 Upload Video", callback_data="upload_guide")
            ]
        ])
    
    def _calculate_template_hash(self, template: Dict[str, Any]) -> str:
        """Calculate hash of template for change detection"""
        try:
            # Create a simplified representation for hashing
            hash_data = {}
            for key, value in template.items():
                if isinstance(value, dict):
                    hash_data[key] = {
                        'enabled': value.get('enabled', False),
                        'path_exists': bool(value.get('path') and os.path.exists(value.get('path', ''))),
                        'content': value.get('content', ''),
                        'position': tuple(value.get('position', [0, 0])),
                        'size': tuple(value.get('size', [50, 50])),
                        'font_size': value.get('font_size', 24),
                        'color': value.get('color', 'white')
                    }
            
            return str(hash(str(sorted(hash_data.items()))))
            
        except Exception as e:
            logger.error(f"Error calculating template hash: {e}")
            return str(time.time())  # Fallback to timestamp
    
    async def cleanup_old_registrations(self):
        """Clean up old preview message registrations"""
        try:
            current_time = time.time()
            expired_users = []
            
            for user_id, info in self.active_preview_messages.items():
                if current_time - info['timestamp'] > 3600:  # 1 hour
                    expired_users.append(user_id)
            
            for user_id in expired_users:
                del self.active_preview_messages[user_id]
                if user_id in self.preview_cache:
                    del self.preview_cache[user_id]
            
            if expired_users:
                logger.info(f"Cleaned up {len(expired_users)} expired preview registrations")
                
        except Exception as e:
            logger.error(f"Error cleaning up registrations: {e}")
    
    def unregister_user(self, user_id: int):
        """Manually unregister a user's preview messages"""
        try:
            if user_id in self.active_preview_messages:
                del self.active_preview_messages[user_id]
            if user_id in self.preview_cache:
                del self.preview_cache[user_id]
            logger.info(f"Unregistered preview for user {user_id}")
        except Exception as e:
            logger.error(f"Error unregistering user: {e}")

# Global instance
auto_preview_manager = AutoPreviewManager()

# Cleanup task
async def periodic_cleanup():
    """Run periodic cleanup of old registrations"""
    while True:
        await asyncio.sleep(600)  # Every 10 minutes
        await auto_preview_manager.cleanup_old_registrations()