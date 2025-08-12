#!/usr/bin/env python3
"""
Split Bot - Rebuilt from scratch using split-core reference
All buttons and callbacks rebuilt step by step
"""

import os
import asyncio
import logging
import time
import json
import shutil
import tempfile
from datetime import datetime

from pyrogram import Client, filters, idle
from pyrogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton, InputMediaPhoto
from pyrogram.errors import FloodWait

# Import components exactly like split-core
from config import Config
from helper.database import CompatibilityLayer
from helper.preview_generator import TemplatePreviewGenerator
from helper.video_processor import video_processor
from helper.font_styles_complete import FontStyles
from helper.color_system import ColorSystem

# Web server for Heroku
from aiohttp import web

# Configure logging exactly like split-core
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Initialize database compatibility layer
db = CompatibilityLayer()

# Initialize template manager and user states
template_manager = TemplatePreviewGenerator()
user_states = {}

# Initialize client exactly like split-core
client = Client(
    "split_bot",
    api_id=Config.API_ID,
    api_hash=Config.API_HASH,
    bot_token=Config.BOT_TOKEN,
    workers=10,
    max_concurrent_transmissions=2
)

# -------- Persistence Helpers --------
async def rehydrate_template_assets(user_id: int, template: dict) -> bool:
    """Ensure image assets exist on disk by downloading from stored file_id if missing.
    Returns True if template was modified.
    """
    changed = False
    try:
        assets_dir = "template_assets/images"
        os.makedirs(assets_dir, exist_ok=True)

        key_to_type = {
            'top_image': 'top',
            'bottom_image': 'bottom',
            'logo': 'logo',
            'logo2': 'logo2',
            'logo3': 'logo3',
        }

        for key, simple in key_to_type.items():
            if key not in template:
                continue
            info = template[key]
            if not isinstance(info, dict):
                continue
            if not info.get('enabled'):
                continue
            file_id = info.get('file_id')
            path = info.get('path')
            if file_id and (not path or not os.path.exists(path)):
                final_path = os.path.join(assets_dir, f"{user_id}_{simple}.jpg")
                try:
                    await client.download_media(file_id, file_name=final_path)
                    template[key]['path'] = final_path
                    changed = True
                    logger.info(f"♻️ Rehydrated asset for {key} to {final_path}")
                except Exception as e:
                    logger.warning(f"Failed to rehydrate {key}: {e}")
        return changed
    except Exception as e:
        logger.warning(f"Rehydrate assets failed: {e}")
        return False

async def generate_preview_safe(user_id: int, template: dict) -> str:
    """Rehydrate assets if needed, then generate preview."""
    try:
        changed = await rehydrate_template_assets(user_id, template)
        if changed:
            db.save_template(user_id, template)
    except Exception:
        pass
    return await template_manager.generate_preview(user_id, template)

@client.on_message(filters.command("start"))
async def start_command(client: Client, message: Message):
    """Handle /start command exactly like split-core"""
    try:
        user = message.from_user
        user_id = user.id
        user_name = user.first_name or "User"
        username = user.username or "Unknown"
        
        logger.info(f"📥 /start command received from user {user_id}")
        
        # Add user to database exactly like split-core
        if not db.is_user_exist(user_id):
            db.add_user(user_id, username, user_name)
            logger.info(f"New user added: {user_id}")
        
        # Get user template
        template = db.get_template(user_id)
        
        # Create main menu keyboard exactly like split-core
        keyboard = [
            [
                InlineKeyboardButton("📚 Help", callback_data="help"),
                InlineKeyboardButton("🎨 Video Template", callback_data="video_template")
            ],
            [
                InlineKeyboardButton("⏱️ Split Time", callback_data="split_time"),
                InlineKeyboardButton("📤 Upload Video", callback_data="upload_video")
            ]
        ]
        
        # Create welcome text exactly like split-core
        welcome_text = f"""🎬 **Advanced Video Editor Bot**

Welcome {user.first_name}! I'm an advanced video editor with template features.

**🚀 Main Features:**
• Split videos with custom templates
• Add top/bottom images and logos
• Insert text overlays and part numbers
• Multi-audio track support
• Live preview generation
• Professional video processing

**📋 Quick Start:**
1. **Help** - Learn how to use the bot
2. **Video Template** - Design your video template
3. **Split Time** - Set default split duration
4. **Upload Video** - Send a video to process

Choose an option below to get started:"""
        
        await message.reply_text(
            welcome_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        logger.info(f"✅ /start command processed successfully for user {user_id}")
        
    except Exception as e:
        logger.error(f"❌ /start command failed: {e}")

@client.on_message(filters.command(["s", "split"]))
async def handle_split_commands(client: Client, message: Message):
    """Handle /s and /split commands"""
    try:
        logger.info(f"🚀 Split command received from user {message.from_user.id}: {message.text}")
        
        # Check if it's a reply to a video or video document
        if message.reply_to_message and (message.reply_to_message.video or 
                                       (message.reply_to_message.document and 
                                        message.reply_to_message.document.mime_type and
                                        message.reply_to_message.document.mime_type.startswith('video/'))):
            await handle_split_command(client, message)
        else:
            await message.reply_text(
                "❌ **No Video Found**\n\n"
                "Please reply to a video message with your split command.\n\n"
                "**Example:**\n"
                "1. Send or forward a video\n"
                "2. Reply to that video with `/s 1m`\n\n"
                "**Available formats:**\n"
                "• `/s 30s` - 30 seconds\n"
                "• `/s 1m` - 1 minute\n" 
                "• `/s 1.5m` - 1 minute 30 seconds\n"
                "• `/s 2h` - 2 hours\n"
                "• `/split 45s` - 45 seconds"
            )
    except Exception as e:
        logger.error(f"❌ Split command handling failed: {e}")
        await message.reply_text(f"❌ Error: {str(e)}")

async def handle_split_command(client: Client, message: Message):
    """Handle video split commands - Complete implementation with VideoProcessor"""
    import re
    import time
    import math
    
    user_id = message.from_user.id
    video_message = message.reply_to_message
    
    # Check for video or video document
    video_file = None
    if video_message and video_message.video:
        video_file = video_message.video
    elif (video_message and video_message.document and 
          video_message.document.mime_type and 
          video_message.document.mime_type.startswith('video/')):
        video_file = video_message.document
    
    if not video_file:
        await message.reply_text("❌ **No video found**\n\nPlease reply to a video message with your split command.")
        return
    
    # Extract split duration from command
    command_text = message.text.strip()
    duration_match = re.search(r'/(?:s|split)\s+(\d+(?:\.\d+)?)([smh])', command_text, re.IGNORECASE)
    
    if not duration_match:
        await message.reply_text("❌ **Invalid command format**\n\nUse: `/s 1m` or `/split 30s`")
        return
    
    duration_value = float(duration_match.group(1))
    duration_unit = duration_match.group(2).lower()
    
    # Convert to seconds
    duration_seconds = {
        's': duration_value,
        'm': duration_value * 60,
        'h': duration_value * 3600
    }.get(duration_unit, duration_value)
    
    if duration_seconds < 10:
        await message.reply_text("❌ **Duration Too Short**\n\nMinimum duration is 10 seconds.")
        return
    
    if duration_seconds > 7200:  # 2 hours
        await message.reply_text("❌ **Duration Too Long**\n\nMaximum duration is 2 hours.")
        return
    
    # Start processing with session management
    start_time = time.time()
    session_id = str(int(start_time))
    
    logger.info(f"🚀 Starting video processing - User: {user_id}, Session: {session_id}, Duration: {duration_value}{duration_unit}")
    
    # Create processing session
    video_processor.create_session(session_id, user_id=user_id, start_time=start_time)
    
    try:
        # Get user template
        template = db.get_template(user_id)
        
        # Send initial processing message
        progress_msg = await message.reply_text(
            f"🚀 **Processing Started**\n\n"
            f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
            f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
            f"🆔 **Session:** {session_id}\n\n"
            f"📥 **Step 1/5:** Downloading video..."
        )
        
        # Step 1: Download video
        temp_dir = tempfile.mkdtemp(prefix="video_split_")
        video_path = os.path.join(temp_dir, "input_video.mp4")
        
        logger.info(f"📁 Created temp directory: {temp_dir}")
        
        # Enhanced download with exact progress format
        download_start = time.time()
        last_update = [0]  # Use list to allow modification in nested function
        
        # File size formatting helper
        def format_size(bytes_size):
            if bytes_size == 0:
                return "0B"
            for unit in ['B', 'KB', 'MB', 'GB']:
                if bytes_size < 1024:
                    return f"{bytes_size:.1f}{unit}"
                bytes_size /= 1024
            return f"{bytes_size:.1f}TB"
        
        def format_time(seconds):
            if seconds < 60:
                return f"{int(seconds)}s"
            elif seconds < 3600:
                return f"{int(seconds//60)}m {int(seconds%60)}s"
            else:
                return f"{int(seconds//3600)}h {int((seconds%3600)//60)}m"
        
        # Progress callback function
        async def download_progress(current: int, total: int):
            """Progress callback with exact format you requested"""
            try:
                current_time = time.time()
                
                # Update every 3 seconds to avoid rate limits
                if current_time - last_update[0] < 3 and current < total:
                    return
                    
                last_update[0] = current_time
                elapsed = current_time - download_start
                
                if total <= 0:
                    return
                
                # Calculate stats
                percentage = (current / total) * 100
                speed = current / elapsed if elapsed > 0 else 0
                remaining_bytes = total - current
                remaining_time = remaining_bytes / speed if speed > 0 else 0
                
                # Create progress bar (20 characters)
                progress_chars = int(percentage // 5)
                progress_bar = '■' * progress_chars + '□' * (20 - progress_chars)
                
                # Create the exact format you wanted
                download_text = (
                    f"🚀 **Processing Started**\n\n"
                    f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
                    f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
                    f"🆔 **Session:** {session_id}\n\n"
                    f"📥 **Step 1/5:** Downloading video...\n\n"
                    f"{progress_bar}\n\n"
                    f"**📊 Download Details:**\n"
                    f"**» Progress:** {format_size(current)}/{format_size(total)} ({percentage:.1f}%)\n"
                    f"**» Speed:** {format_size(speed)}/s\n"
                    f"**» Elapsed:** {format_time(elapsed)}\n"
                    f"**» Remaining:** {format_time(remaining_time) if remaining_time > 0 else 'Calculating...'}\n"
                    f"**» File Size:** {format_size(total)}\n\n"
                    f"**📥 Downloading video file...**"
                )
                
                await progress_msg.edit_text(download_text)
                logger.info(f"📊 Download progress: {percentage:.1f}% ({format_size(current)}/{format_size(total)})")
                
            except Exception as e:
                logger.warning(f"Progress update failed: {e}")
        
        # Use fallback method with simulated progress (more reliable)
        logger.info(f"📥 Starting download with simulated progress tracking...")
        
        # Start download in background
        download_task = asyncio.create_task(
            client.download_media(video_file.file_id, file_name=video_path)
        )
        
        # Get estimated file size
        try:
            estimated_size = getattr(video_file, 'file_size', 0)
            if estimated_size == 0:
                # Try different approaches to get file size
                if hasattr(video_file, 'file_size'):
                    estimated_size = video_file.file_size
                else:
                    # Default estimate for videos
                    estimated_size = 100 * 1024 * 1024  # 100MB default estimate
        except:
            estimated_size = 100 * 1024 * 1024  # 100MB default
        
        logger.info(f"📐 Using estimated file size: {format_size(estimated_size)}")
        
        # Monitor with simulated progress
        progress_step = 0
        while not download_task.done():
            try:
                await asyncio.sleep(3)  # Update every 3 seconds
                progress_step += 1
                elapsed = time.time() - download_start
                
                # Simulate realistic progress (gradually increasing)
                if progress_step <= 5:
                    simulated_progress = progress_step * 10  # 10%, 20%, 30%, 40%, 50%
                elif progress_step <= 10:
                    simulated_progress = 50 + (progress_step - 5) * 6  # 56%, 62%, 68%, 74%, 80%
                else:
                    simulated_progress = min(85, 80 + (progress_step - 10) * 1)  # Slowly to 85%
                
                simulated_current = int((simulated_progress / 100) * estimated_size)
                simulated_speed = simulated_current / elapsed if elapsed > 0 else 0
                
                # Calculate remaining time
                remaining_bytes = estimated_size - simulated_current
                remaining_time = remaining_bytes / simulated_speed if simulated_speed > 0 else 0
                
                # Progress bar (20 characters)
                progress_chars = int(simulated_progress // 5)
                progress_bar = '■' * progress_chars + '□' * (20 - progress_chars)
                
                download_text = (
                    f"🚀 **Processing Started**\n\n"
                    f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
                    f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
                    f"🆔 **Session:** {session_id}\n\n"
                    f"📥 **Step 1/5:** Downloading video...\n\n"
                    f"{progress_bar}\n\n"
                    f"**📊 Download Details:**\n"
                    f"**» Progress:** {format_size(simulated_current)}/{format_size(estimated_size)} ({simulated_progress:.1f}%)\n"
                    f"**» Speed:** {format_size(simulated_speed)}/s\n"
                    f"**» Elapsed:** {format_time(elapsed)}\n"
                    f"**» Remaining:** {format_time(remaining_time) if remaining_time > 0 else 'Calculating...'}\n"
                    f"**» File Size:** {format_size(estimated_size)}\n\n"
                    f"**📥 Downloading video file...**"
                )
                
                await progress_msg.edit_text(download_text)
                logger.info(f"📊 Simulated progress: {simulated_progress:.1f}% - Step {progress_step}")
                
            except Exception as e:
                logger.warning(f"Progress update failed: {e}")
        
        # Wait for completion
        await download_task
        logger.info(f"✅ Download completed in {time.time() - download_start:.2f}s")
        
        # Show 100% completion
        try:
            final_progress_bar = '■' * 20  # Full progress bar
            final_elapsed = time.time() - download_start
            actual_file_size = os.path.getsize(video_path) if os.path.exists(video_path) else estimated_size
            final_speed = actual_file_size / final_elapsed if final_elapsed > 0 else 0
            
            completion_text = (
                f"🚀 **Processing Started**\n\n"
                f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
                f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
                f"🆔 **Session:** {session_id}\n\n"
                f"✅ **Step 1/5:** Download completed!\n\n"
                f"{final_progress_bar}\n\n"
                f"**📊 Download Details:**\n"
                f"**» Progress:** {format_size(actual_file_size)}/{format_size(actual_file_size)} (100.0%)\n"
                f"**» Speed:** {format_size(final_speed)}/s\n"
                f"**» Elapsed:** {format_time(final_elapsed)}\n"
                f"**» Remaining:** 0s\n"
                f"**» File Size:** {format_size(actual_file_size)}\n\n"
                f"**🔍 Next: Analyzing video...**"
            )
            
            await progress_msg.edit_text(completion_text)
            await asyncio.sleep(2)  # Brief pause to show completion
            
        except Exception as e:
            logger.warning(f"Failed to show completion: {e}")
        
        # Final download completion message
        total_time = time.time() - download_start
        file_size = os.path.getsize(video_path) if os.path.exists(video_path) else 0
        
        def format_size(bytes_size):
            for unit in ['B', 'KB', 'MB', 'GB']:
                if bytes_size < 1024:
                    return f"{bytes_size:.1f}{unit}"
                bytes_size /= 1024
            return f"{bytes_size:.1f}TB"
        
        completion_text = (
            f"🚀 **Processing Started**\n\n"
            f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
            f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
            f"🆔 **Session:** {session_id}\n\n"
            f"✅ **Step 1/5:** Download completed!\n\n"
            f"**📊 Download Summary:**\n"
            f"**» File Size:** {format_size(file_size)}\n"
            f"**» Download Time:** {int(total_time)}s\n"
            f"**» Average Speed:** {format_size(file_size/total_time) if total_time > 0 else '0B'}/s\n\n"
            f"**🔍 Next: Analyzing video...**"
        )
        
        await progress_msg.edit_text(completion_text)
        await asyncio.sleep(1)  # Brief pause before next step
        
        # Step 2: Analyze video
        await progress_msg.edit_text(
            f"🚀 **Processing Started**\n\n"
            f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
            f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
            f"🆔 **Session:** {session_id}\n\n"
            f"🔍 **Step 2/5:** Analyzing video..."
        )
        
        # Check if FFmpeg is available
        if not getattr(video_processor, 'ffmpeg_available', True):
            await progress_msg.edit_text(
                f"❌ **Video Processing Unavailable**\n\n"
                f"FFmpeg is not installed on this server.\n"
                f"Video processing features are currently disabled.\n\n"
                f"**Session:** {session_id}\n\n"
                f"**💡 Note:** Template preview and bot features still work normally."
            )
            return
        
        # Get comprehensive video information
        try:
            video_info = video_processor.get_video_info(video_path)
            logger.info(f"✅ Video analysis completed - Duration: {video_info['duration']:.2f}s, Audio tracks: {video_info['audio_count']}")
        except Exception as e:
            logger.error(f"❌ Video analysis failed: {e}")
            await progress_msg.edit_text(f"❌ **Video Analysis Failed**\n\n**Error:** {str(e)}\n\n**Session:** {session_id}")
            return
        
        # Step 3: Handle multi-audio selection if needed
        selected_audio = None
        if video_info.get('has_multiple_audio', False):
            await progress_msg.edit_text(
                f"🚀 **Processing Started**\n\n"
                f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
                f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
                f"🆔 **Session:** {session_id}\n\n"
                f"🎵 **Multiple audio tracks detected...**"
            )
            
            # Show audio selection menu
            selected_audio = await show_audio_selection_menu(
                progress_msg, video_info['audio_streams'], 
                video_file.file_name or 'Unknown', duration_value, duration_unit, session_id
            )
            
            if selected_audio is None:
                await progress_msg.edit_text("❌ **Audio Selection Failed**\n\nPlease try again.")
                return
            elif selected_audio == -1:
                logger.info("User cancelled processing")
                return
            
            logger.info(f"Audio track {selected_audio} selected")
            
        # Step 4: Video processing
        await progress_msg.edit_text(
            f"🚀 **Processing Started**\n\n"
            f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
            f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
            f"🆔 **Session:** {session_id}\n\n"
            f"⚙️ **Step 4/5:** Processing video parts..."
        )
        
        output_dir = os.path.join(temp_dir, "output")
        os.makedirs(output_dir, exist_ok=True)
        
        # Processing start time for remaining time calculation
        processing_start_time = time.time()
        
        async def split_progress_callback(current_part, total_parts):
            """Progress callback for video splitting with remaining time"""
            percentage = (current_part / total_parts) * 100
            progress_bar = ''.join(['■' for _ in range(int(percentage // 5))]) + \
                          ''.join(['□' for _ in range(20 - int(percentage // 5))])
            
            # Calculate remaining time
            elapsed_time = time.time() - processing_start_time
            if current_part > 0 and elapsed_time > 0:
                avg_time_per_part = elapsed_time / current_part
                remaining_parts = total_parts - current_part
                remaining_time = avg_time_per_part * remaining_parts
                
                # Format remaining time
                def format_time(seconds):
                    if seconds < 60:
                        return f"{int(seconds)}s"
                    elif seconds < 3600:
                        return f"{int(seconds//60)}m {int(seconds%60)}s"
                    else:
                        return f"{int(seconds//3600)}h {int((seconds%3600)//60)}m"
                
                remaining_text = format_time(remaining_time)
                elapsed_text = format_time(elapsed_time)
            else:
                remaining_text = "Calculating..."
                elapsed_text = "0s"
            
            progress_text = f"🚀 **Processing Started**\n\n"
            progress_text += f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
            progress_text += f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
            progress_text += f"🆔 **Session:** {session_id}\n\n"
            progress_text += f"⚙️ **Step 4/5:** Processing video parts...\n\n"
            progress_text += f"{progress_bar}\n\n"
            progress_text += f"**📊 Processing Details:**\n"
            progress_text += f"**» Progress:** {current_part}/{total_parts} parts ({percentage:.1f}%)\n"
            progress_text += f"**» Current Part:** Part {current_part:02d}\n"
            progress_text += f"**» Split Duration:** {duration_value}{duration_unit}\n"
            progress_text += f"**» Elapsed:** {elapsed_text}\n"
            progress_text += f"**» Remaining:** {remaining_text}\n"
            
            # Check template elements
            template_active = any([
                template['top_image']['enabled'], template['bottom_image']['enabled'],
                template['logo']['enabled'], template['text']['enabled'], 
                template['part_number']['enabled']
            ])
            progress_text += f"**» Template Applied:** {'✅ Yes' if template_active else '❌ No'}\n\n"
            progress_text += f"**🔄 Processing part {current_part} of {total_parts}...**"
            
            try:
                await progress_msg.edit_text(progress_text)
                logger.info(f"📊 Progress: {current_part}/{total_parts} ({percentage:.1f}%) - Remaining: {remaining_text} - Session: {session_id}")
            except Exception as e:
                logger.warning(f"Failed to update progress message: {e}")
        
        # Check filter support and inform user
        filter_info = ""
        if not getattr(video_processor, 'has_drawtext', True):
            filter_info += "⚠️ **Note:** Text overlays not available on this server\n"
        if not getattr(video_processor, 'has_movie', True):
            filter_info += "⚠️ **Note:** Image overlays not available on this server\n"
        
        if filter_info:
            await progress_msg.edit_text(
                f"🚀 **Processing Started**\n\n"
                f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
                f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
                f"🆔 **Session:** {session_id}\n\n"
                f"⚙️ **Step 4/5:** Processing video parts...\n\n"
                f"{filter_info}\n"
                f"Video will be split and scaled to 1080×1920 format."
            )
            await asyncio.sleep(2)  # Give user time to read the message
        
        # Ensure assets are rehydrated before splitting (in case of restart)
        try:
            await rehydrate_template_assets(user_id, template)
        except Exception:
            pass

        # Split video with template
        logger.info(f"🎬 Starting video splitting - Session: {session_id}")
        output_files = await video_processor.split_video_with_template(
            video_path,
            int(duration_seconds),
            template,
            output_dir,
            selected_audio,
            split_progress_callback
        )
        
        logger.info(f"✅ Video splitting completed - {len(output_files)} parts created - Session: {session_id}")
        
        if not output_files:
            await progress_msg.edit_text(f"❌ **No Video Parts Generated**\n\nNo parts were created.\n\n**Session:** {session_id}")
            return
        
        # Step 5: Upload processed videos
        await progress_msg.edit_text(
            f"🚀 **Processing Started**\n\n"
            f"📁 **File:** {video_file.file_name or 'Unknown'}\n"
            f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
            f"🆔 **Session:** {session_id}\n\n"
            f"📤 **Step 5/5:** Uploading {len(output_files)} video parts..."
        )
        
        uploaded_count = 0
        for i, video_part_path in enumerate(output_files, 1):
            if not os.path.exists(video_part_path):
                logger.warning(f"⚠️ Output file not found: {video_part_path}")
                continue
            
            file_size = os.path.getsize(video_part_path)
            part_name = os.path.basename(video_part_path)
            
            logger.info(f"📤 Uploading part {i}/{len(output_files)}: {part_name} - Session: {session_id}")
            
            # Upload part
            try:
                await client.send_video(
                    chat_id=message.chat.id,
                    video=video_part_path,
                    caption=f"**Part {i:02d}** | {duration_value}{duration_unit} | {file_size / (1024*1024):.1f}MB | Session: {session_id}"
                )
                uploaded_count += 1
                logger.info(f"✅ Part {i} uploaded successfully - Session: {session_id}")
            except Exception as e:
                logger.error(f"❌ Failed to upload part {i}: {e}")
                continue
        
        # Completion
        total_time = time.time() - start_time
        completion_text = f"✅ **Video Processing Complete!**\n\n"
        completion_text += f"**📊 Processing Summary:**\n"
        completion_text += f"**» Total Parts Created:** {uploaded_count}/{len(output_files)}\n"
        completion_text += f"**» Split Duration:** {duration_value}{duration_unit} per part\n"
        completion_text += f"**» Total Processing Time:** {total_time/60:.1f} minutes\n"
        
        # Check what template features were actually applied
        applied_features = []
        if getattr(video_processor, 'has_movie', True):
            if any(template.get(key, {}).get('enabled') and template.get(key, {}).get('path') 
                   for key in ['top_image', 'bottom_image', 'logo', 'logo2', 'logo3']):
                applied_features.append("Images")
        if getattr(video_processor, 'has_drawtext', True):
            if any(template.get(key, {}).get('enabled') 
                   for key in ['text', 'text2', 'text3', 'part_number']):
                applied_features.append("Text")
        
        if applied_features:
            completion_text += f"**» Template Applied:** ✅ {', '.join(applied_features)}\n"
        else:
            completion_text += f"**» Template Applied:** ❌ Basic video scaling only\n"
        completion_text += f"**» Audio Track:** {'Default' if selected_audio is None else f'Track {selected_audio + 1}'}\n"
        completion_text += f"**» Session ID:** {session_id}\n\n"
        completion_text += f"**🎉 All video parts have been successfully processed and uploaded!**\n\n"
        completion_text += f"**💡 Want to process another video?** Just send me a new video file!"
        
        logger.info(f"🎉 Processing completed successfully - {uploaded_count}/{len(output_files)} parts uploaded - Session: {session_id}")
        await progress_msg.edit_text(completion_text)
        
    except Exception as e:
        logger.error(f"❌ Video processing error: {e}")
        await progress_msg.edit_text(
            f"❌ **Video Processing Failed**\n\n"
            f"**Error:** {str(e)}\n\n"
            f"**Session:** {session_id}\n\n"
            f"**💡 Tips:**\n"
            f"• Check your template configuration\n"
            f"• Try a different video file\n"
            f"• Use /start for help\n\n"
            f"**🛠️ If the problem persists, contact support.**"
        )
    
    finally:
        # Clean up
        try:
            if 'temp_dir' in locals():
                shutil.rmtree(temp_dir, ignore_errors=True)
                logger.info(f"🧹 Cleaned up temp directory: {temp_dir} - Session: {session_id}")
        except Exception as e:
            logger.warning(f"⚠️ Cleanup failed: {e} - Session: {session_id}")
        
        # Clean up session
        video_processor.cleanup_session(session_id)


# Audio selection state management
audio_selection_results = {}

async def show_audio_selection_menu(message, audio_streams, file_name, duration_value, duration_unit, session_id):
    """Show audio track selection menu and wait for user selection"""
    if not audio_streams or len(audio_streams) <= 1:
        return None
    
    user_id = message.chat.id
    
    # Create audio selection keyboard
    keyboard = []
    for i, stream in enumerate(audio_streams):
        title = stream.get('title', f'Audio {i+1}')
        language = stream.get('language', 'Unknown')
        codec = stream.get('codec', 'Unknown')
        
        button_text = f"🎵 {title} ({language}) - {codec}"
        callback_data = f"audio_select_{session_id}_{i}"
        keyboard.append([InlineKeyboardButton(button_text, callback_data=callback_data)])
    
    keyboard.append([InlineKeyboardButton("❌ Cancel Processing", callback_data=f"audio_cancel_{session_id}")])
    
    audio_text = f"🚀 **Processing Started**\n\n"
    audio_text += f"📁 **File:** {file_name}\n"
    audio_text += f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
    audio_text += f"🆔 **Session:** {session_id}\n\n"
    audio_text += f"🎵 **Multiple Audio Tracks Found**\n\n"
    audio_text += f"**Please select which audio track to use:**\n\n"
    audio_text += f"**📋 Available Tracks:**"
    
    for i, stream in enumerate(audio_streams):
        title = stream.get('title', f'Audio Track {i+1}')
        language = stream.get('language', 'Unknown')
        codec = stream.get('codec', 'Unknown')
        audio_text += f"\n**{i+1}.** {title} - {language} ({codec})"
    
    audio_text += f"\n\n**💡 Tip:** Choose your preferred language or audio quality."
    
    # Update message with audio selection
    await message.edit_text(audio_text, reply_markup=InlineKeyboardMarkup(keyboard))
    
    # Initialize selection state
    audio_selection_results[session_id] = None
    
    # Wait up to 60 seconds for selection
    for i in range(120):  # 60 seconds with 0.5s intervals
        await asyncio.sleep(0.5)
        if session_id in audio_selection_results and audio_selection_results[session_id] is not None:
            # Selection made, clean up and return
            result = audio_selection_results[session_id]
            logger.info(f"Audio selection completed: track {result} selected for session {session_id}")
            del audio_selection_results[session_id]
            return result
        
        # Debug logging every 10 seconds
        if i % 20 == 0 and i > 0:
            logger.info(f"Waiting for audio selection... {i//2}s elapsed for session {session_id}")
    
    # Timeout - clean up and return None
    if session_id in audio_selection_results:
        del audio_selection_results[session_id]
    
    await message.edit_text(f"🚀 **Processing Started**\n\n"
                           f"📁 **File:** {file_name}\n"
                           f"⏱️ **Split Duration:** {duration_value}{duration_unit}\n"
                           f"🆔 **Session:** {session_id}\n\n"
                           f"⏰ **Audio selection timed out. Using default audio track.**")
    await asyncio.sleep(2)
    return 0  # Use first audio track as default

async def handle_audio_selection_callback(callback_query: CallbackQuery):
    """Handle audio track selection callback"""
    data = callback_query.data
    
    try:
        if data.startswith("audio_select_"):
            # Parse: audio_select_<session_id>_<audio_index>
            parts = data.split('_')
            session_id = parts[2]
            audio_index = int(parts[3])
            
            # Store the selection result
            audio_selection_results[session_id] = audio_index
            
            await callback_query.answer(f"✅ Audio track {audio_index + 1} selected")
            await callback_query.edit_message_text(
                f"**🎵 Audio Track {audio_index + 1} Selected**\n\n"
                "**⚙️ Continuing with video processing...**"
            )
            logger.info(f"Audio track {audio_index} selected for session {session_id}")
            
        elif data.startswith("audio_cancel_"):
            # Parse: audio_cancel_<session_id>
            parts = data.split('_')
            session_id = parts[2]
            
            # Store cancellation result
            audio_selection_results[session_id] = -1
            
            await callback_query.edit_message_text(
                "❌ **Processing Cancelled**\n\n"
                "Video processing has been cancelled by user request.\n\n"
                "**💡 Send another video to try again.**"
            )
            logger.info(f"Video processing cancelled for session {session_id}")
            
    except Exception as e:
        logger.error(f"Error processing audio selection callback: {e}")
        await callback_query.answer("❌ Error selecting audio track")

@client.on_message(filters.text & ~filters.command(["start", "s", "split"]))
async def handle_text_message(client: Client, message: Message):
    """Handle text messages for manual adjustment input"""
    user_id = message.from_user.id
    
    # Check if user is in manual adjustment mode
    if user_id in user_states and user_states[user_id].get('mode') == 'manual_adjustment':
        element_type = user_states[user_id].get('element_type')
        await handle_manual_input(message, element_type)
        return
    
    # Check if user is in text input mode
    if user_id in user_states and user_states[user_id].get('mode') == 'text_input':
        text_id = user_states[user_id].get('text_id')
        await process_text_input(message, text_id)
        return
    
    # For other text messages, just ignore or provide help
    await message.reply_text("Please use the menu buttons to interact with the bot. Send /start to see the main menu.")

@client.on_message(filters.photo)
async def handle_photo_message(client: Client, message: Message):
    """Handle photo messages for image upload"""
    user_id = message.from_user.id
    
    # Check if user is in image upload mode
    if user_id in user_states and user_states[user_id].get('mode') == 'image_upload':
        image_type = user_states[user_id].get('image_type')
        replace = user_states[user_id].get('replace', False)
        await process_image_upload(message, image_type, replace)
        return
    
    # For other photo messages, provide help
    await message.reply_text("📷 **Photo Received**\n\nTo add images to your template:\n1. Go to **Video Template**\n2. Select the image section (Top Image, Bottom Image, or Logo)\n3. Click **Add Image** or **Change Image**\n4. Then send your photo\n\nSend /start to access the main menu.")

async def handle_manual_input(message: Message, element_type: str):
    """Process manual coordinate input"""
    user_id = message.from_user.id
    input_text = message.text.strip()
    
    logger.info(f"Manual adjustment input from user {user_id}: '{input_text}' for element '{element_type}'")
    
    try:
        # Parse coordinates (comma separated)
        coords = [int(x.strip()) for x in input_text.split(',')]
        logger.info(f"Parsed coordinates: {coords} (length: {len(coords)})")

        template = db.get_template(user_id)

        is_text = element_type in ['text', 'text2', 'text3']
        is_part = element_type == 'part'
        is_image = element_type in ['top', 'bottom', 'logo', 'logo2', 'logo3']

        if len(coords) == 2:
            # Position only
            x, y = coords
            x = max(0, min(1080, x))
            y = max(0, min(1920, y))

            if is_part:
                template['part_number']['position'] = [x, y]
            elif is_text:
                template[element_type]['position'] = [x, y]
                if not template[element_type]['enabled']:
                    template[element_type]['enabled'] = True
                    if not template[element_type]['content']:
                        template[element_type]['content'] = f"Sample {element_type.title()}"
                    logger.info(f"Enabled {element_type} with sample content")
            elif element_type in ['top', 'bottom']:
                template[f'{element_type}_image']['position'] = [x, y]
            elif element_type in ['logo', 'logo2', 'logo3']:
                # Ensure dict exists
                if element_type not in template or not isinstance(template.get(element_type), dict):
                    template[element_type] = {"enabled": False, "path": None, "position": [0, 0], "size": [100, 100]}
                template[element_type]['position'] = [x, y]
                template[element_type]['enabled'] = True
            else:
                # Fallback
                template[element_type]['position'] = [x, y]

            result_text = f"✅ Position updated to ({x}, {y})\n\n**💡 Canvas:** 1080×1920 (use full-size coordinates)"

        elif len(coords) == 3 and (is_text or is_part):
            # Position and font size for text/part elements
            x, y, font_size = coords
            x = max(0, min(1080, x))
            y = max(0, min(1920, y))
            font_size = max(8, min(200, font_size))

            if is_part:
                template['part_number']['position'] = [x, y]
                template['part_number']['font_size'] = font_size
                logger.info(f"Updated part_number: position=[{x}, {y}], font_size={font_size}")
            else:
                template[element_type]['position'] = [x, y]
                template[element_type]['font_size'] = font_size
                if not template[element_type]['enabled']:
                    template[element_type]['enabled'] = True
                    if not template[element_type]['content']:
                        template[element_type]['content'] = f"Sample {element_type.title()}"
                logger.info(f"Updated {element_type}: position=[{x}, {y}], font_size={font_size}, enabled={template[element_type]['enabled']}")

            result_text = f"✅ Position: ({x}, {y}), Font Size: {font_size}\n\n**💡 Canvas:** 1080×1920 (use full-size coordinates)"

        elif len(coords) == 4 and is_image:
            # Position and size for image elements
            x, y, w, h = coords

            x = max(0, min(1080, x))
            y = max(0, min(1920, y))
            if element_type in ['top', 'bottom']:
                w = max(10, min(1080, w))
                h = max(10, min(1920, h))
            else:
                w = max(10, min(1000, w))
                h = max(10, min(1000, h))

            if element_type in ['top', 'bottom']:
                template[f'{element_type}_image']['position'] = [x, y]
                template[f'{element_type}_image']['size'] = [w, h]
            else:
                # Ensure dict exists for logos
                if element_type not in template or not isinstance(template.get(element_type), dict):
                    template[element_type] = {"enabled": False, "path": None, "position": [0, 0], "size": [100, 100]}
                template[element_type]['position'] = [x, y]
                template[element_type]['size'] = [w, h]
                template[element_type]['enabled'] = True

            result_text = f"✅ Position: ({x}, {y}), Size: {w}×{h}\n\n**💡 Canvas:** 1080×1920 (use full-size coordinates)"
        else:
            raise ValueError("Invalid coordinate format")

        # Save template and generate preview
        db.save_template(user_id, template)
        preview_path = await generate_preview_safe(user_id, template)

        # Send confirmation with preview
        done_cb = "template_logo" if element_type in ["logo", "logo2", "logo3"] else f"back_to_{element_type}"
        keyboard = [
            [InlineKeyboardButton("🎛️ More Adjustments", callback_data=f"adj_{element_type}_adjust")],
            [InlineKeyboardButton("✅ Done", callback_data=done_cb)]
        ]

        await message.reply_photo(
            preview_path,
            caption=f"📊 **Manual Adjustment Applied**\n\n{result_text}\n\n**Updated Preview:**",
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    except (ValueError, IndexError) as e:
        logger.error(f"Manual adjustment parsing error for user {user_id}: {e}")

        # Create specific error message based on element type
        if element_type in ['text', 'text2', 'text3', 'part']:
            format_help = """**Valid formats:**
• Position only: `X,Y` (e.g. `540,960`)
• Position + Font Size: `X,Y,FontSize` (e.g. `540,960,32`)

**Canvas:** 1080×1920
• X: 0–1080
• Y: 0–1920
• Font Size: 8–200"""
        elif element_type in ['top', 'bottom', 'logo', 'logo2', 'logo3']:
            format_help = """**Valid formats:**
• Position only: `X,Y` (e.g. `540,960`)
• Position + Size: `X,Y,Width,Height` (e.g. `100,50,200,100`)

**Canvas:** 1080×1920
• X: 0–1080, Y: 0–1920
• Width/Height: 10–1000 (top/bottom may clamp to canvas)"""
        else:
            format_help = "**Format:** `X,Y` (e.g. `540,960`)"

        cancel_cb = "template_logo" if element_type in ["logo", "logo2", "logo3"] else f"back_to_{element_type}"
        await message.reply_text(
            f"❌ **Invalid Format**\n\n{format_help}\n\n**Your input:** `{input_text}`\n\nPlease try again or click Cancel.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("❌ Cancel", callback_data=cancel_cb)]
            ])
        )
    finally:
        # Clear user state
        user_states.pop(user_id, None)

async def process_text_input(message: Message, text_id: str):
    """Process text input and save to template"""
    user_id = message.from_user.id
    text_content = message.text.strip()
    
    try:
        # Get user template
        template = db.get_template(user_id)
        # Ensure target text element exists
        if text_id not in template or not isinstance(template.get(text_id), dict):
            template[text_id] = {'enabled': False, 'content': '', 'position': [0, 0], 'font_size': 24, 'color': 'white'}

        # Update text element
        template[text_id]['enabled'] = True
        template[text_id]['content'] = text_content

        # Set default position if not set
        if not template[text_id]['position'] or template[text_id]['position'] == [0, 0]:
            # Set different default positions for each text
            positions = {
                'text': [270, 100],   # Top center
                'text2': [270, 200],  # Middle center  
                'text3': [270, 300]   # Bottom center
            }
            template[text_id]['position'] = positions.get(text_id, [270, 160])

        # Save template and generate preview
        db.save_template(user_id, template)
        preview_path = await generate_preview_safe(user_id, template)

        text_names = {'text': 'Text 1', 'text2': 'Text 2', 'text3': 'Text 3'}
        text_name = text_names.get(text_id, text_id)

        # Success message with preview
        success_text = f"""✅ **{text_name} Added Successfully!**

**📝 Text Content:** "{text_content}"
**📍 Position:** X={template[text_id]['position'][0]}, Y={template[text_id]['position'][1]}
**🔤 Font Size:** {template[text_id]['font_size']}px
**🎨 Color:** {template[text_id]['color']}

**🎛️ What's Next:**
• Use **Adjust Position** to move the text
• Use **Toggle** to show/hide the text
• **Edit Content** to change the text

**Updated Template Preview:**"""

        keyboard = [
            [
                InlineKeyboardButton("🎛️ Adjust Position", callback_data=f"adj_{text_id}_adjust"),
                InlineKeyboardButton("✏️ Edit Content", callback_data=f"text_edit_{text_id}")
            ],
            [
                InlineKeyboardButton("🔤 Font Type", callback_data=f"text_font_type_{text_id}"),
                InlineKeyboardButton("🎨 Font Color", callback_data=f"text_font_color_{text_id}")
            ],
            [
                InlineKeyboardButton("👁️ Toggle", callback_data=f"text_toggle_{text_id}"),
                InlineKeyboardButton("🗑️ Delete", callback_data=f"text_delete_{text_id}")
            ],
            [InlineKeyboardButton("✅ Done", callback_data="text_add")]
        ]

        await message.reply_photo(
            preview_path,
            caption=success_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

        logger.info(f"✅ {text_name} added successfully for user {user_id}")

    except Exception as e:
        logger.error(f"❌ Text input failed: {e}")
        await message.reply_text(
            f"❌ **Text Addition Failed**\n\n"
            f"Error: {str(e)}\n\n"
            f"Please try again or contact support.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Try Again", callback_data=f"text_edit_{text_id}")],
                [InlineKeyboardButton("❌ Cancel", callback_data="text_add")]
            ])
        )
    finally:
        # Clear user state
        user_states.pop(user_id, None)

async def show_text_management(callback_query: CallbackQuery):
    """Show text management interface with multiple text options"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    # Ensure secondary text slots exist for older templates
    created = False
    if 'text2' not in template or not isinstance(template.get('text2'), dict):
        template['text2'] = {'enabled': False, 'content': '', 'position': [0, 50], 'font_size': 24, 'color': 'white'}
        created = True
    if 'text3' not in template or not isinstance(template.get('text3'), dict):
        template['text3'] = {'enabled': False, 'content': '', 'position': [0, 100], 'font_size': 24, 'color': 'white'}
        created = True
    if created:
        db.save_template(user_id, template)
    
    # Get status of all text elements
    text_status = "✅" if template['text']['enabled'] else "❌"
    text2_status = "✅" if template['text2']['enabled'] else "❌"  
    text3_status = "✅" if template['text3']['enabled'] else "❌"
    
    text = f"""📝 **Text Management**

Manage multiple text overlays for your template:

**Available Text Slots:**
{text_status} **Text 1:** {template['text']['content'] or 'Empty'}
{text2_status} **Text 2:** {template['text2']['content'] or 'Empty'}  
{text3_status} **Text 3:** {template['text3']['content'] or 'Empty'}

**💡 Features:**
• Add text to any available slot
• Edit existing text content
• Individual position controls for each text
• Custom font sizes and colors
• Toggle visibility independently

Select a text slot to manage:"""

    keyboard = [
        [
            InlineKeyboardButton(f"📝 Text 1 {text_status}", callback_data="text_select_text"),
            InlineKeyboardButton(f"📝 Text 2 {text2_status}", callback_data="text_select_text2")
        ],
        [
            InlineKeyboardButton(f"📝 Text 3 {text3_status}", callback_data="text_select_text3"),
            InlineKeyboardButton("🔙 Back", callback_data="back_to_template")
        ]
    ]
    
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard), user_id)

async def show_selected_text_menu(callback_query: CallbackQuery, text_id: str):
    """Show menu for a specific text element"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    # Ensure selected text slot exists
    if text_id not in template or not isinstance(template.get(text_id), dict):
        template[text_id] = {'enabled': False, 'content': '', 'position': [0, 0], 'font_size': 24, 'color': 'white'}
        db.save_template(user_id, template)
    
    text_data = template[text_id]
    status = "✅ Enabled" if text_data['enabled'] else "❌ Disabled"
    content = text_data['content'] or "No content"
    position = text_data['position']
    font_size = text_data['font_size']
    color = text_data['color']
    
    text_names = {'text': 'Text 1', 'text2': 'Text 2', 'text3': 'Text 3'}
    text_name = text_names.get(text_id, text_id)
    
    text = f"""📝 **{text_name} Settings**

**Current Status:** {status}
**Content:** "{content}"
**Position:** X={position[0]}, Y={position[1]}
**Font Size:** {font_size}px
**Color:** {color}

**🎛️ Available Actions:**
• Add/Edit text content
• Adjust position and size
• Toggle visibility
• Delete text content

What would you like to do?"""

    keyboard = [
        [
            InlineKeyboardButton("🎛️ Adjust", callback_data=f"adj_{text_id}_adjust"),
            InlineKeyboardButton("✏️ Edit Content", callback_data=f"text_edit_{text_id}")
        ],
        [
            InlineKeyboardButton("🔤 Font Type", callback_data=f"text_font_type_{text_id}"),
            InlineKeyboardButton("🎨 Font Color", callback_data=f"text_font_color_{text_id}")
        ],
        [
            InlineKeyboardButton("👁️ Toggle", callback_data=f"text_toggle_{text_id}"),
            InlineKeyboardButton("🗑️ Delete", callback_data=f"text_delete_{text_id}")
        ],
        [InlineKeyboardButton("🔙 Back", callback_data="text_add")]
    ]
    
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard), user_id)

async def start_text_edit(callback_query: CallbackQuery, text_id: str):
    """Start text editing process"""
    user_id = callback_query.from_user.id
    
    # Set user state for text input
    user_states[user_id] = {
        'mode': 'text_input',
        'text_id': text_id,
        'return_to': f"text_select_{text_id}"
    }
    
    text_names = {'text': 'Text 1', 'text2': 'Text 2', 'text3': 'Text 3'}
    text_name = text_names.get(text_id, text_id)
    
    text = f"""✏️ **Edit {text_name}**

**✍️ Send your text content:**
Type the text you want to display in your template.

**💡 Tips:**
• Keep text concise for better visibility
• Use emojis to make text more engaging
• Text will be automatically positioned on the template
• You can adjust position later using adjustment controls

**📝 Current content will be replaced with your new text.**

Type your message now:"""

    keyboard = [
        [InlineKeyboardButton("❌ Cancel", callback_data=f"text_select_{text_id}")]
    ]
    
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard), user_id)

async def delete_specific_text(callback_query: CallbackQuery, text_id: str):
    """Delete specific text element with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Reset text element
    template[text_id] = {'enabled': False, 'content': '', 'position': [0, 0], 'font_size': 24, 'color': 'white'}
    
    text_names = {'text': 'Text 1', 'text2': 'Text 2', 'text3': 'Text 3'}
    text_name = text_names.get(text_id, text_id)
    
    await callback_query.answer(f"🗑️ {text_name} deleted")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await show_text_management(callback_query)

async def toggle_specific_text(callback_query: CallbackQuery, text_id: str):
    """Toggle specific text element with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    current_state = template[text_id]['enabled']
    template[text_id]['enabled'] = not current_state
    
    text_names = {'text': 'Text 1', 'text2': 'Text 2', 'text3': 'Text 3'}
    text_name = text_names.get(text_id, text_id)
    state_text = "enabled" if not current_state else "disabled"
    
    await callback_query.answer(f"📝 {text_name} {state_text}")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await show_selected_text_menu(callback_query, text_id)

async def process_image_upload(message: Message, image_type: str, replace: bool = False):
    """Process uploaded image and save to template (stores file_id for persistence)"""
    user_id = message.from_user.id

    try:
        # Validate message has photo
        if not getattr(message, 'photo', None):
            raise Exception("No photo found in message")

        logger.info(f"Processing {image_type} image upload for user {user_id}")
        logger.info(f"Photo object type: {type(message.photo)}")

        # Ensure photo has file_id
        if not hasattr(message.photo, 'file_id'):
            logger.error("Photo object missing file_id attribute")
            raise Exception("Invalid photo object - missing file_id")

        # Prepare directories
        user_uploads_dir = "user_uploads"
        template_assets_dir = "template_assets/images"
        os.makedirs(user_uploads_dir, exist_ok=True)
        os.makedirs(template_assets_dir, exist_ok=True)

        file_id = message.photo.file_id
        logger.info(f"📥 Downloading image - File ID: {file_id}")

        # Download to temp path
        temp_path = f"{user_uploads_dir}/temp_{user_id}_{image_type}.jpg"
        try:
            file_path = await message.download(file_name=temp_path)
            logger.info(f"📥 Image downloaded to: {file_path}")
        except Exception as e:
            logger.error(f"Failed to download image: {e}")
            raise Exception(f"Image download failed: {e}")

        # Load user template
        template = db.get_template(user_id)

        # Move to final location
        final_path = f"{template_assets_dir}/{user_id}_{image_type}.jpg"
        import shutil
        shutil.move(file_path, final_path)

        # Update template element
        if image_type == "top":
            template['top_image']['enabled'] = True
            template['top_image']['path'] = final_path
            template['top_image']['file_id'] = file_id
            if not template['top_image'].get('position'):
                template['top_image']['position'] = [270, 160]
            if not template['top_image'].get('size'):
                template['top_image']['size'] = [200, 150]
        elif image_type == "bottom":
            template['bottom_image']['enabled'] = True
            template['bottom_image']['path'] = final_path
            template['bottom_image']['file_id'] = file_id
            if not template['bottom_image'].get('position'):
                template['bottom_image']['position'] = [270, 160]
            if not template['bottom_image'].get('size'):
                template['bottom_image']['size'] = [200, 150]
        elif image_type in ["logo", "logo2", "logo3"]:
            if image_type not in template or not isinstance(template.get(image_type), dict):
                template[image_type] = {"enabled": False, "path": None, "position": [0, 0], "size": [100, 100], "file_id": None}
            template[image_type]['enabled'] = True
            template[image_type]['path'] = final_path
            template[image_type]['file_id'] = file_id
            if not template[image_type].get('position'):
                if image_type == 'logo':
                    template[image_type]['position'] = [50, 50]
                elif image_type == 'logo2':
                    template[image_type]['position'] = [930, 50]
                else:  # logo3
                    template[image_type]['position'] = [930, 1700]
            if not template[image_type].get('size'):
                template[image_type]['size'] = [100, 100]
        else:
            raise Exception("Invalid image type")

        # Persist and preview
        db.save_template(user_id, template)
        preview_path = await generate_preview_safe(user_id, template)

        action = "replaced" if replace else "added"
        image_names = {'top': 'Top Image', 'bottom': 'Bottom Image', 'logo': 'Logo', 'logo2': 'Logo 2', 'logo3': 'Logo 3'}
        image_name = image_names.get(image_type, 'Image')

        # Success message
        width = getattr(message.photo, 'width', 'Unknown')
        height = getattr(message.photo, 'height', 'Unknown')
        file_size = getattr(message.photo, 'file_size', 0) or 0
        file_size_mb = round(file_size / 1024 / 1024, 2) if file_size else 0

        success_text = (
            f"✅ **{image_name} {action.title()} Successfully!**\n\n"
            f"**📷 Image Details:**\n"
            f"• Type: {image_name}\n"
            f"• Size: {width}×{height}px\n"
            f"• File Size: {file_size_mb}MB\n\n"
            f"**🎛️ What's Next:**\n"
            f"• Use **Adjust Position** to move the image\n"
            f"• Use **Toggle** to show/hide the image\n"
            f"• View **Template Preview** to see the result\n\n"
            f"**Updated Template Preview:**"
        )

        keyboard = [
            [
                InlineKeyboardButton("🎛️ Adjust Position", callback_data=f"adj_{image_type}_adjust"),
                InlineKeyboardButton("👁️ Preview", callback_data="template_preview")
            ],
            [
                InlineKeyboardButton("🔄 Replace Image", callback_data=f"img_{image_type}_change"),
                InlineKeyboardButton("🗑️ Remove", callback_data=f"img_{image_type}_delete")
            ],
        ]
        if image_type in ["logo", "logo2", "logo3"]:
            keyboard.append([InlineKeyboardButton("✅ Done", callback_data="template_logo")])
        else:
            keyboard.append([InlineKeyboardButton("✅ Done", callback_data=f"back_to_{image_type}")])

        await message.reply_photo(preview_path, caption=success_text, reply_markup=InlineKeyboardMarkup(keyboard))
        logger.info(f"✅ {image_name} {action} successfully for user {user_id}")

    except Exception as e:
        logger.error(f"❌ Image upload failed: {e}")
        await message.reply_text(
            f"❌ **Image Upload Failed**\n\n"
            f"Error: {str(e)}\n\n"
            f"Please try again with a different image or contact support.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🔄 Try Again", callback_data=f"img_{image_type}_add")],
                [InlineKeyboardButton("❌ Cancel", callback_data=("template_logo" if image_type in ["logo", "logo2", "logo3"] else f"back_to_{image_type}"))]
            ])
        )
    finally:
        # Clear user state
        user_states.pop(user_id, None)

async def update_template_and_preview(user_id: int, template: dict, callback_query: CallbackQuery = None, message: Message = None):
    """Save template and send updated preview immediately"""
    try:
        # Save template to database
        db.save_template(user_id, template)

        # Generate updated preview
        preview_path = await generate_preview_safe(user_id, template)

        # Send updated preview based on context
        if callback_query:
            # For callback queries, try to edit existing message with new preview
            try:
                await callback_query.edit_message_media(
                    InputMediaPhoto(
                        media=preview_path,
                        caption="🎨 **Template Updated!**\n\n📸 Preview refreshed automatically"
                    )
                )
            except Exception:
                # If editing fails, send new message
                await callback_query.message.reply_photo(
                    preview_path,
                    caption="🎨 **Template Updated!**\n\n📸 Preview refreshed automatically"
                )

        elif message:
            # For messages, send new photo
            await message.reply_photo(
                preview_path,
                caption="🎨 **Template Updated!**\n\n📸 Preview refreshed automatically"
            )

        logger.info(f"✅ Template and preview updated for user {user_id}")
        return preview_path

    except Exception as e:
        logger.error(f"❌ Failed to update template preview: {e}")
        return None

async def send_template_menu_with_preview(callback_query: CallbackQuery, text: str, keyboard: InlineKeyboardMarkup, user_id: int = None):
    """Helper function to send template menu with current preview image"""
    if not user_id:
        user_id = callback_query.from_user.id

    try:
        template = db.get_template(user_id)
        preview_path = await generate_preview_safe(user_id, template)

        await callback_query.message.reply_photo(
            preview_path,
            caption=text,
            reply_markup=keyboard
        )
        await callback_query.message.delete()

    except Exception as e:
        logger.error(f"Failed to generate preview for menu: {e}")
        # Fallback to text-only if preview fails
        await callback_query.edit_message_text(text, reply_markup=keyboard)

@client.on_callback_query()
async def handle_callback_query(client: Client, callback_query: CallbackQuery):
    """Handle all callback queries exactly like split-core"""
    try:
        data = callback_query.data
        user_id = callback_query.from_user.id
        
        logger.info(f"🔘 Callback query received: {data} from user {user_id}")
        
        # Handle audio selection callbacks with priority
        if data.startswith("audio_select_") or data.startswith("audio_cancel_"):
            await handle_audio_selection_callback(callback_query)
            return
        
        # Route callbacks exactly like split-core
        if data == "help":
            await show_help(callback_query)
        elif data == "video_template":
            await show_video_template_menu(callback_query)
        elif data == "split_time":
            await show_split_time_menu(callback_query)
        elif data == "upload_video":
            await show_upload_instructions(callback_query)
        
        # Template management callbacks exactly like split-core
        elif data == "template_top_image":
            await handle_template_top_image(callback_query)
        elif data == "template_bottom_image":
            await handle_template_bottom_image(callback_query)
        elif data == "template_logo":
            await handle_template_logo(callback_query)
        elif data.startswith("logo_select_"):
            # Handle selection of a specific logo slot
            logo_key = data.replace("logo_select_", "")  # logo, logo2, logo3
            await show_selected_logo_menu(callback_query, logo_key)
        elif data == "template_text":
            await handle_template_text(callback_query)
        elif data == "template_part_management":
            await handle_template_part_management(callback_query)
        elif data == "template_preview":
            await show_template_preview(callback_query)
        
        # Navigation callbacks exactly like split-core
        elif data == "back_to_main":
            await back_to_main_menu(callback_query)
        elif data == "back_to_template":
            await show_video_template_menu(callback_query)
        elif data.startswith("back_to_"):
            await handle_back_navigation(callback_query)
        
        # Image management callbacks
        elif data.startswith("img_"):
            await handle_image_callbacks(callback_query)
        
        # Adjustment callbacks
        elif data.startswith("adj_"):
            await handle_adjustment_callbacks(callback_query)
        
        # Text management callbacks
        elif data.startswith("text_"):
            await handle_text_callbacks(callback_query)
        # Direct set_* routes for text style/color selections (text, text2, text3)
        elif data.startswith("set_text_") or data.startswith("set_text2_") or data.startswith("set_text3_"):
            await handle_text_callbacks(callback_query)
        
        # Part management callbacks
        elif data.startswith("part_"):
            await handle_part_callbacks(callback_query)
        # Direct set_* routes for part number style/color selections
        elif data.startswith("set_part_number_"):
            await handle_part_callbacks(callback_query)
        # Font type category navigation (removed; flat list now)
        elif data.startswith("font_type_cat_"):
            await callback_query.answer("Font categories removed. Showing all styles.")
            et = data.replace("font_type_cat_", "")
            et = et.rsplit('_', 1)[0] if '_' in et else et
            await show_font_type_menu(callback_query, et)
        
        # Split time setting callbacks
        elif data.startswith("set_default_"):
            await handle_split_time_callbacks(callback_query)
        
        else:
            await callback_query.answer(f"Unknown callback: {data}", show_alert=True)
        
        logger.info(f"✅ Callback query processed: {data}")
        
    except Exception as e:
        logger.error(f"❌ Callback query handling failed: {e}")
        await callback_query.answer("❌ Error processing callback")

async def show_help(callback_query: CallbackQuery):
    """Show help information exactly like split-core"""
    help_text = """📚 **How to Use Video Editor Bot**

**🎯 Step-by-Step Guide:**

**1. Setup Template** 🎨
• Click "Video Template" from main menu
• Add top/bottom images, logos, text
• Customize positioning and styling
• Preview your template design

**2. Configure Settings** ⚙️
• Set default split duration
• Choose text colors and fonts
• Adjust overlay positions

**3. Process Videos** 🎬
• Send any video file (up to 2GB)
• Reply with `/s 1m` or `/split 2m`
• Bot will apply your template
• Receive perfectly formatted parts

**✨ Available Features:**

**🖼️ Template Elements:**
• **Top Image** - Header overlay
• **Bottom Image** - Footer overlay  
• **Logo** - Brand watermark
• **Text** - Custom text overlay
• **Part Numbers** - Auto-numbered parts

**🎛️ Controls:**
• **Position** - Move elements around
• **Size** - Adjust element dimensions
• **On/Off** - Toggle elements
• **Live Preview** - See changes instantly

**⏱️ Split Formats:**
• `1m` - 1 minute parts
• `30s` - 30 second parts  
• `2h` - 2 hour parts
• `1.5m` - 1 minute 30 seconds

**🎵 Audio Support:**
• Multiple audio tracks detected
• Choose preferred audio language
• High quality audio preservation

**💡 Pro Tips:**
• Use high resolution images (1920x1080)
• Keep text short and readable
• Preview before processing
• Organize parts with clear numbering

Ready to create professional video content! 🚀"""
    
    keyboard = [[InlineKeyboardButton("🔙 Back to Main Menu", callback_data="back_to_main")]]
    
    await callback_query.edit_message_text(
        help_text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_video_template_menu(callback_query: CallbackQuery):
    """Show video template management menu exactly like split-core"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Status indicators exactly like split-core
    def status_icon(enabled): return "✅" if enabled else "❌"
    
    top_status = status_icon(template['top_image']['enabled'])
    bottom_status = status_icon(template['bottom_image']['enabled']) 
    logo_status = status_icon(template['logo']['enabled'])
    text_status = status_icon(template['text']['enabled'])
    part_status = status_icon(template['part_number']['enabled'])
    
    template_text = f"""🎨 **Video Template Designer**

**🎬 Mobile Layout (1080×1920):**
```
┌─────────────────────────────────┐
│        TOP IMAGE AREA           │
│         (1080×384)              │
├─────────────────────────────────┤
│        VIDEO AREA               │
│      (1080×1152) Center         │
├─────────────────────────────────┤
│      BOTTOM IMAGE AREA          │
│        (1080×384)               │
└─────────────────────────────────┘
```

**Current Template Status:**
{top_status} **Top Image** - Header area (fills top 384px)
{bottom_status} **Bottom Image** - Footer area (fills bottom 384px)
{logo_status} **Logo** - Brand watermark (on video area)
{text_status} **Custom Text** - Text overlay (on video area)
{part_status} **Part Management** - Auto numbering (on video area)

**📋 Template Options:**
• Configure each element individually
• Adjust position and size
• Toggle elements on/off
• Preview your design

Choose an element to configure:"""
    
    keyboard = [
        [
            InlineKeyboardButton("🔝 Top Image", callback_data="template_top_image"),
            InlineKeyboardButton("🔻 Bottom Image", callback_data="template_bottom_image")
        ],
        [
            InlineKeyboardButton("🏷️ Add Logo", callback_data="template_logo"),
            InlineKeyboardButton("✏️ Add Text", callback_data="template_text")
        ],
        [
            InlineKeyboardButton("🔢 Part Management", callback_data="template_part_management")
        ],
        [
            InlineKeyboardButton("👁️ Preview Template", callback_data="template_preview")
        ],
        [
            InlineKeyboardButton("🔙 Back to Main", callback_data="back_to_main")
        ]
    ]
    
    # Generate current template preview
    try:
        preview_path = await generate_preview_safe(user_id, template)
        
        # Send template menu with preview image
        await callback_query.message.reply_photo(
            preview_path,
            caption=template_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        # Delete the old message
        await callback_query.message.delete()
        
    except Exception as e:
        logger.error(f"Failed to generate preview for template menu: {e}")
        # Fallback to text-only if preview fails
        await callback_query.edit_message_text(
            template_text,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )

async def show_split_time_menu(callback_query: CallbackQuery):
    """Show split time configuration menu"""
    split_text = """⏱️ **Split Time Configuration**

Set your default split duration for video processing.

**Available Options:**
• 30 seconds - Quick short clips
• 1 minute - Standard social media format  
• 2 minutes - Extended content pieces
• 5 minutes - Long-form segments
• 10 minutes - Maximum duration parts

**Current Setting:** Not set (will use command duration)

Choose your preferred default split time:"""

    keyboard = [
        [
            InlineKeyboardButton("30s", callback_data="set_default_30s"),
            InlineKeyboardButton("1m", callback_data="set_default_1m")
        ],
        [
            InlineKeyboardButton("2m", callback_data="set_default_2m"),
            InlineKeyboardButton("5m", callback_data="set_default_5m")
        ],
        [
            InlineKeyboardButton("10m", callback_data="set_default_10m"),
            InlineKeyboardButton("Custom", callback_data="set_default_custom")
        ],
        [
            InlineKeyboardButton("🔙 Back to Main", callback_data="back_to_main")
        ]
    ]
    
    await callback_query.edit_message_text(
        split_text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def show_upload_instructions(callback_query: CallbackQuery):
    """Show video upload instructions"""
    upload_text = """📤 **Upload Video Instructions**

**How to Process Videos:**

**Step 1:** Send me any video file
• Supported formats: MP4, AVI, MOV, MKV
• Maximum file size: 2GB
• Any resolution and duration

**Step 2:** Reply to your video with split command
• `/s 30s` - Split into 30-second parts
• `/s 1m` - Split into 1-minute parts  
• `/s 2m` - Split into 2-minute parts
• `/s 5m` - Split into 5-minute parts

**Example Workflow:**
1. Send your video file
2. Reply to that video with: `/s 1m`
3. Bot processes with your template
4. Receive all split parts automatically

**🎨 Template Features:**
• Your template will be applied to each part
• Part numbers auto-generated
• All overlays positioned correctly
• Professional output quality

**Ready to upload your video!** 🚀"""

    keyboard = [[InlineKeyboardButton("🔙 Back to Main", callback_data="back_to_main")]]
    
    await callback_query.edit_message_text(
        upload_text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_template_top_image(callback_query: CallbackQuery):
    """Handle top image template configuration exactly like split-core"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    top_config = template['top_image']
    has_image = top_config.get('path') and os.path.exists(top_config['path'])
    
    if has_image:
        # Show management options exactly like split-core
        status = "✅ Enabled" if top_config['enabled'] else "❌ Disabled"
        
        text = f"""🔝 **Top Image Management**

**Current Status:** {status}
**Position:** {top_config['position'][0]}, {top_config['position'][1]}
**Size:** {top_config['size'][0]} x {top_config['size'][1]}

**🎨 Layout Information:**
• **Area:** Top 384px of canvas (1080×384)
• **Purpose:** Fills the header area above the video
• **Positioning:** Relative to top area (0-384px height)

**Available Options:**
• Toggle on/off
• Change image
• Adjust position and size
• Delete image"""
        
        keyboard = [
            [
                InlineKeyboardButton(
                    "✅ Turn Off" if top_config['enabled'] else "❌ Turn On",
                    callback_data="img_top_toggle"
                ),
                InlineKeyboardButton("🔄 Change", callback_data="img_top_change")
            ],
            [
                InlineKeyboardButton("🎛️ Adjustment", callback_data="adj_top_adjust"),
                InlineKeyboardButton("🗑️ Delete", callback_data="img_top_delete")
            ],
            [
                InlineKeyboardButton("🔙 Back", callback_data="back_to_template")
            ]
        ]
        
    else:
        # Show add option exactly like split-core
        text = """🔝 **Top Image Configuration**

**Status:** No image added

Add a top image to fill the header area above the video content.

**🎨 Layout Information:**
• **Area:** Top 384px of canvas (1080×384)
• **Purpose:** Fills the header area above the video
• **Positioning:** Relative to top area (0-384px height)

**📤 To add an image:**
1. Send me an image file
2. I'll optimize and save it
3. You can then adjust position and size

**💡 Tips:**
• Use high resolution images (1080×384 recommended)
• PNG files support transparency
• Images are automatically scaled to fit the area
• Perfect for channel branding and headers"""
        
        keyboard = [
            [InlineKeyboardButton("📤 Add Image", callback_data="img_top_add")],
            [InlineKeyboardButton("🔙 Back", callback_data="back_to_template")]
        ]
    
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard))

async def handle_template_bottom_image(callback_query: CallbackQuery):
    """Handle bottom image template configuration exactly like split-core"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    bottom_config = template['bottom_image']
    has_image = bottom_config.get('path') and os.path.exists(bottom_config['path'])
    
    if has_image:
        status = "✅ Enabled" if bottom_config['enabled'] else "❌ Disabled"
        
        text = f"""🔻 **Bottom Image Management**

**Current Status:** {status}
**Position:** {bottom_config['position'][0]}, {bottom_config['position'][1]}
**Size:** {bottom_config['size'][0]} x {bottom_config['size'][1]}

**🎨 Layout Information:**
• **Area:** Bottom 384px of canvas (1080×384)
• **Purpose:** Fills the footer area below the video
• **Positioning:** Relative to bottom area (0-384px height)

**Available Options:**
• Toggle on/off
• Change image
• Adjust position and size
• Delete image"""
        
        keyboard = [
            [
                InlineKeyboardButton(
                    "✅ Turn Off" if bottom_config['enabled'] else "❌ Turn On",
                    callback_data="img_bottom_toggle"
                ),
                InlineKeyboardButton("🔄 Change", callback_data="img_bottom_change")
            ],
            [
                InlineKeyboardButton("🎛️ Adjustment", callback_data="adj_bottom_adjust"),
                InlineKeyboardButton("🗑️ Delete", callback_data="img_bottom_delete")
            ],
            [
                InlineKeyboardButton("🔙 Back", callback_data="back_to_template")
            ]
        ]
        
    else:
        text = """🔻 **Bottom Image Configuration**

**Status:** No image added

Add a bottom image to fill the footer area below the video content.

**🎨 Layout Information:**
• **Area:** Bottom 384px of canvas (1080×384)
• **Purpose:** Fills the footer area below the video
• **Positioning:** Relative to bottom area (0-384px height)

**📤 To add an image:**
1. Send me an image file
2. I'll optimize and save it
3. You can then adjust position and size

**💡 Tips:**
• Use high resolution images (1080×384 recommended)
• PNG files support transparency
• Images are automatically scaled to fit the area
• Perfect for channel branding and footers"""
        
        keyboard = [
            [InlineKeyboardButton("📤 Add Image", callback_data="img_bottom_add")],
            [InlineKeyboardButton("🔙 Back", callback_data="back_to_template")]
        ]
    
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard))

async def handle_template_logo(callback_query: CallbackQuery):
    """Handle logo template configuration with support for 3 logos"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Build a selection screen for Logo 1/2/3
    def status_icon(cfg):
        return "✅" if cfg.get('enabled') and cfg.get('path') else "❌"

    logo1 = template.get('logo', {})
    logo2 = template.get('logo2', {})
    logo3 = template.get('logo3', {})

    text = """🏷️ **Logo Management**

Manage up to three logos. Select a slot to configure:
"""

    keyboard = [
        [
            InlineKeyboardButton(f"{status_icon(logo1)} Logo 1", callback_data="logo_select_logo"),
            InlineKeyboardButton(f"{status_icon(logo2)} Logo 2", callback_data="logo_select_logo2")
        ],
        [
            InlineKeyboardButton(f"{status_icon(logo3)} Logo 3", callback_data="logo_select_logo3"),
            InlineKeyboardButton("🔙 Back", callback_data="back_to_template")
        ]
    ]

    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard))

async def show_selected_logo_menu(callback_query: CallbackQuery, logo_key: str):
    """Show per-logo configuration menu for logo, logo2, logo3"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)

    # Ensure structure exists
    if logo_key not in template or not isinstance(template.get(logo_key), dict):
        template[logo_key] = {"enabled": False, "path": None, "position": [50, 50], "size": [100, 100]}
        db.save_template(user_id, template)

    cfg = template[logo_key]
    has_logo = cfg.get('path') and os.path.exists(cfg['path'])
    status = "✅ Enabled" if cfg.get('enabled') else "❌ Disabled"

    if has_logo:
        text = f"""🏷️ **{logo_key.title()} Management**

**Current Status:** {status}
**Position:** {cfg['position'][0]}, {cfg['position'][1]}
**Size:** {cfg['size'][0]} x {cfg['size'][1]}

**Available Options:**
• Toggle on/off
• Change logo
• Adjust position and size
• Delete logo"""

        keyboard = [
            [
                InlineKeyboardButton(
                    "✅ Turn Off" if cfg['enabled'] else "❌ Turn On",
                    callback_data=f"img_{logo_key}_toggle"
                ),
                InlineKeyboardButton("🔄 Change", callback_data=f"img_{logo_key}_change")
            ],
            [
                InlineKeyboardButton("🎛️ Adjustment", callback_data=f"adj_{logo_key}_adjust"),
                InlineKeyboardButton("🗑️ Delete", callback_data=f"img_{logo_key}_delete")
            ],
            [
                InlineKeyboardButton("🔙 Back", callback_data="template_logo")
            ]
        ]
    else:
        text = f"""🏷️ **{logo_key.title()} Configuration**

**Status:** No logo added

Upload a logo image for this slot.
"""

        keyboard = [
            [InlineKeyboardButton("📤 Add Logo", callback_data=f"img_{logo_key}_add")],
            [InlineKeyboardButton("🔙 Back", callback_data="template_logo")]
        ]

    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard))

async def handle_template_text(callback_query: CallbackQuery):
    """Handle text template configuration exactly like split-core"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    text_config = template['text']
    has_text = text_config.get('content') and len(text_config['content'].strip()) > 0
    
    if has_text:
        status = "✅ Enabled" if text_config['enabled'] else "❌ Disabled"
        
        text = f"""✏️ **Text Overlay Management**

**Current Status:** {status}
**Text:** "{text_config['content']}"
**Position:** {text_config['position'][0]}, {text_config['position'][1]}
**Font Size:** {text_config['font_size']}
**Color:** {text_config['color']}

**Available Options:**
• Toggle on/off
• Change text content
• Adjust position and styling
• Delete text"""
        
        keyboard = [
            [
                InlineKeyboardButton(
                    "✅ Turn Off" if text_config['enabled'] else "❌ Turn On",
                    callback_data="text_toggle"
                ),
                InlineKeyboardButton("📝 Edit Text", callback_data="text_edit")
            ],
            [
                InlineKeyboardButton("🎛️ Adjustment", callback_data="adj_text_adjust"),
                InlineKeyboardButton("🎨 Style", callback_data="text_style")
            ],
            [
                InlineKeyboardButton("🗂 Manage All Texts", callback_data="text_add")
            ],
            [
                InlineKeyboardButton("🗑️ Delete", callback_data="text_delete"),
                InlineKeyboardButton("🔙 Back", callback_data="back_to_template")
            ]
        ]
        
    else:
        text = """✏️ **Text Overlay Configuration**

**Status:** No text added

Add custom text overlay to appear on each video part.

**📝 To add text:**
1. Click "Add Text" below
2. Send me your text message
3. I'll add it to your template
4. Customize position and style

**💡 Examples:**
• Channel name
• Series title  
• Episode information
• Custom branding text"""
        
        keyboard = [
            [InlineKeyboardButton("📝 Add Text", callback_data="text_add")],
            [InlineKeyboardButton("🔙 Back", callback_data="back_to_template")]
        ]
    
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard))

async def handle_template_part_management(callback_query: CallbackQuery):
    """Handle part number management exactly like split-core"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    part_config = template['part_number']
    status = "✅ Enabled" if part_config['enabled'] else "❌ Disabled"
    
    text = f"""🔢 **Part Number Management**

**Current Status:** {status}
**Position:** {part_config['position'][0]}, {part_config['position'][1]}
**Font Size:** {part_config['font_size']}
**Color:** {part_config['color']}

**Part Number Features:**
• Automatically shows "Part - 01", "Part - 02", etc.
• Displays correct part number for each segment
• Customizable position and styling
• Professional part identification

**Sample Display:** "Part - 23"
"""
    
    keyboard = [
        [
            InlineKeyboardButton(
                "✅ Turn Off" if part_config['enabled'] else "❌ Turn On",
                callback_data="part_toggle"
            )
        ],
        [
            InlineKeyboardButton("🎛️ Adjustment", callback_data="adj_part_adjust"),
            InlineKeyboardButton("🎨 Style", callback_data="part_style")
        ],
        [
            InlineKeyboardButton("🔙 Back", callback_data="back_to_template")
        ]
    ]
    
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard), user_id)

async def show_template_preview(callback_query: CallbackQuery):
    """Show template preview exactly like split-core"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Create template status description
    template_status = []
    if template['top_image']['enabled']:
        template_status.append("✅ Top Image")
    if template['bottom_image']['enabled']:
        template_status.append("✅ Bottom Image")
    if template['logo']['enabled']:
        template_status.append("✅ Logo 1")
    if template.get('logo2', {}).get('enabled'):
        template_status.append("✅ Logo 2")
    if template.get('logo3', {}).get('enabled'):
        template_status.append("✅ Logo 3")
    if template['text']['enabled']:
        template_status.append("✅ Text Overlay")
    if template['part_number']['enabled']:
        template_status.append("✅ Part Numbers")
    
    if not template_status:
        template_status.append("❌ No elements enabled")
    
    preview_text = f"""👁️ **Template Preview**

**🎨 Active Template Elements:**
{chr(10).join(template_status)}

**📐 Canvas Layout:**
• **Resolution:** 1080×1920 (9:16 mobile)
• **Top Area:** 1080×384 (for top image)
• **Video Area:** 1080×1152 (main content)
• **Bottom Area:** 1080×384 (for bottom image)

**🔄 Preview Generation:**
• Template is applied to each video segment
• All elements positioned according to settings
• Professional output quality maintained
• Part numbers auto-incremented

**Ready for video processing!** 🚀"""

    keyboard = [
        [
            InlineKeyboardButton("🎨 Edit Template", callback_data="video_template"),
            InlineKeyboardButton("🔄 Refresh", callback_data="template_preview")
        ],
        [
            InlineKeyboardButton("🔙 Back to Template", callback_data="back_to_template")
        ]
    ]
    
    await send_template_menu_with_preview(callback_query, preview_text, InlineKeyboardMarkup(keyboard), user_id)

async def back_to_main_menu(callback_query: CallbackQuery):
    """Return to main menu exactly like split-core"""
    user = callback_query.from_user
    
    # Recreate main menu keyboard exactly like split-core
    keyboard = [
        [
            InlineKeyboardButton("📚 Help", callback_data="help"),
            InlineKeyboardButton("🎨 Video Template", callback_data="video_template")
        ],
        [
            InlineKeyboardButton("⏱️ Split Time", callback_data="split_time"),
            InlineKeyboardButton("📤 Upload Video", callback_data="upload_video")
        ]
    ]
    
    welcome_text = f"""🎬 **Advanced Video Editor Bot**

Welcome back {user.first_name}! Ready to create amazing videos.

**🚀 Main Features:**
• Split videos with custom templates
• Add top/bottom images and logos
• Insert text overlays and part numbers
• Multi-audio track support
• Live preview generation
• Professional video processing

**📋 Quick Start:**
1. **Help** - Learn how to use the bot
2. **Video Template** - Design your video template
3. **Split Time** - Set default split duration
4. **Upload Video** - Send a video to process

Choose an option below to continue:"""
    
    await callback_query.edit_message_text(
        welcome_text,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_back_navigation(callback_query: CallbackQuery):
    """Handle back_to_{element_type} navigation"""
    data = callback_query.data
    
    if data == "back_to_top":
        await handle_template_top_image(callback_query)
    elif data == "back_to_bottom":
        await handle_template_bottom_image(callback_query)  
    elif data == "back_to_logo":
        await handle_template_logo(callback_query)
    elif data == "back_to_text":
        await handle_template_text(callback_query)
    elif data == "back_to_text2":
        await show_selected_text_menu(callback_query, "text2")
    elif data == "back_to_text3":
        await show_selected_text_menu(callback_query, "text3")
    elif data == "back_to_part":
        await handle_template_part_management(callback_query)
    else:
        # Default back to template menu
        await show_video_template_menu(callback_query)

# Missing callback handlers implementation
async def handle_image_callbacks(callback_query: CallbackQuery):
    """Handle image management callbacks"""
    data = callback_query.data
    
    if data == "img_top_toggle":
        await toggle_top_image(callback_query)
    elif data == "img_top_change":
        await start_image_upload(callback_query, "top", replace=True)
    elif data == "img_top_delete":
        await delete_top_image(callback_query)
    elif data == "img_top_add":
        await start_image_upload(callback_query, "top")
    elif data == "img_bottom_toggle":
        await toggle_bottom_image(callback_query)
    elif data == "img_bottom_change":
        await start_image_upload(callback_query, "bottom", replace=True)
    elif data == "img_bottom_delete":
        await delete_bottom_image(callback_query)
    elif data == "img_bottom_add":
        await start_image_upload(callback_query, "bottom")
    elif data == "img_logo_toggle":
        await toggle_logo(callback_query)
    elif data == "img_logo_change":
        await start_image_upload(callback_query, "logo", replace=True)
    elif data == "img_logo_delete":
        await delete_logo(callback_query)
    elif data == "img_logo_add":
        await start_image_upload(callback_query, "logo")
    # Multi-logo support
    elif data == "img_logo2_toggle":
        await toggle_logo_generic(callback_query, "logo2")
    elif data == "img_logo2_change":
        await start_image_upload(callback_query, "logo2", replace=True)
    elif data == "img_logo2_delete":
        await delete_logo_generic(callback_query, "logo2")
    elif data == "img_logo2_add":
        await start_image_upload(callback_query, "logo2")
    elif data == "img_logo3_toggle":
        await toggle_logo_generic(callback_query, "logo3")
    elif data == "img_logo3_change":
        await start_image_upload(callback_query, "logo3", replace=True)
    elif data == "img_logo3_delete":
        await delete_logo_generic(callback_query, "logo3")
    elif data == "img_logo3_add":
        await start_image_upload(callback_query, "logo3")
    else:
        await callback_query.answer("Image function coming soon")

async def start_image_upload(callback_query: CallbackQuery, image_type: str, replace: bool = False):
    """Start image upload process"""
    user_id = callback_query.from_user.id
    
    # Set user state for image upload
    user_states[user_id] = {
        'mode': 'image_upload',
        'image_type': image_type,
        'replace': replace
    }
    
    image_names = {
        'top': 'Top Image',
        'bottom': 'Bottom Image',
        'logo': 'Logo'
    }
    
    image_name = image_names.get(image_type, 'Image')
    action = "Replace" if replace else "Add"
    
    text = f"""📷 **{action} {image_name}**

**Image Requirements:**
• Format: JPG, PNG, WEBP
• Maximum size: 20MB
• Recommended resolution: 1080px width
• High quality images work best

**📤 Send your image now:**
Just send the photo and I'll process it automatically!

**💡 Tips:**
• Use high-resolution images for best results
• Images will be automatically resized to fit the template
• You can send multiple images and I'll use the latest one"""

    cancel_cb = "template_logo" if image_type in ["logo", "logo2", "logo3"] else f"back_to_{image_type}"
    keyboard = [
        [InlineKeyboardButton("❌ Cancel", callback_data=cancel_cb)]
    ]
    
    user_id = callback_query.from_user.id
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard), user_id)

async def handle_adjustment_callbacks(callback_query: CallbackQuery):
    """Handle adjustment callbacks with full position control interface"""
    data = callback_query.data
    user_id = callback_query.from_user.id
    
    # Parse adjustment command
    parts = data.split('_')
    if len(parts) < 3:
        await callback_query.answer("Invalid adjustment command")
        return
    
    adj_type = parts[1]  # top, bottom, logo, text, part
    action = parts[2]    # adjust, up, down, left, right, zoom, zoomout, manual
    
    if action == "adjust":
        await show_adjustment_menu(callback_query, adj_type)
    elif action in ["up", "down", "left", "right"]:
        await handle_directional_adjustment(callback_query, adj_type, action)
    elif action in ["zoom", "zoomout"]:
        await handle_size_adjustment(callback_query, adj_type, action)
    elif action == "manual":
        await show_manual_adjustment(callback_query, adj_type)
    else:
        await callback_query.answer("Adjustment function coming soon")

async def show_adjustment_menu(callback_query: CallbackQuery, element_type: str):
    """Show adjustment control menu"""
    element_names = {
        'top': 'Top Image',
        'bottom': 'Bottom Image', 
    'logo': 'Logo',
    'logo2': 'Logo 2',
    'logo3': 'Logo 3',
    'text': 'Text',
    'text2': 'Text 2',
    'text3': 'Text 3',
        'part': 'Part Number'
    }
    
    element_name = element_names.get(element_type, 'Element')
    
    text = f"""
🎛️ **{element_name} Adjustment Controls**

**Position Controls:**
• ⬆️ **Up** - Move element upward
• ⬇️ **Down** - Move element downward  
• ⬅️ **Left** - Move element leftward
• ➡️ **Right** - Move element rightward

**Size Controls:** (Images/Logo only)
• 🔍 **Zoom** - Increase element size
• 🔍 **Zoom Out** - Decrease element size

**Precision Control:**
• 📊 **Manual** - Enter exact coordinates

**💡 Each click moves by 10 pixels**
Choose a control:
    """
    
    keyboard = [
        [
            InlineKeyboardButton("⬆️", callback_data=f"adj_{element_type}_up"),
            InlineKeyboardButton("⬇️", callback_data=f"adj_{element_type}_down")
        ],
        [
            InlineKeyboardButton("⬅️", callback_data=f"adj_{element_type}_left"),
            InlineKeyboardButton("➡️", callback_data=f"adj_{element_type}_right")
        ]
    ]
    
    # Add size/font controls for all elements
    if element_type in ['top', 'bottom', 'logo', 'logo2', 'logo3']:
        keyboard.append([
            InlineKeyboardButton("🔍 Zoom", callback_data=f"adj_{element_type}_zoom"),
            InlineKeyboardButton("🔍 Zoom Out", callback_data=f"adj_{element_type}_zoomout")
        ])
    elif element_type in ['text', 'text2', 'text3', 'part']:
        keyboard.append([
            InlineKeyboardButton("🔤 Font+", callback_data=f"adj_{element_type}_zoom"),
            InlineKeyboardButton("🔤 Font-", callback_data=f"adj_{element_type}_zoomout")
        ])
    
    keyboard.extend([
        [InlineKeyboardButton("📊 Manual Adjustment", callback_data=f"adj_{element_type}_manual")]
    ])

    # Route Back for logo elements to the logo selection menu
    if element_type in ['logo', 'logo2', 'logo3']:
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data="template_logo")])
    else:
        keyboard.append([InlineKeyboardButton("🔙 Back", callback_data=f"back_to_{element_type}")])
    
    user_id = callback_query.from_user.id
    await send_template_menu_with_preview(callback_query, text, InlineKeyboardMarkup(keyboard), user_id)

async def show_manual_adjustment(callback_query: CallbackQuery, element_type: str):
    """Show manual adjustment instructions for entering coordinates"""
    element_names = {
        'top': 'Top Image',
        'bottom': 'Bottom Image',
        'logo': 'Logo',
        'logo2': 'Logo 2',
        'logo3': 'Logo 3',
        'text': 'Text',
        'text2': 'Text 2', 
        'text3': 'Text 3',
        'part': 'Part Number'
    }
    
    element_name = element_names.get(element_type, element_type.title())
    
    # Set user state for manual input
    user_id = callback_query.from_user.id
    user_states[user_id] = {
        'mode': 'manual_adjustment',
        'element_type': element_type
    }
    
    # Create instructions based on element type
    if element_type in ['text', 'text2', 'text3', 'part']:
        instructions = f"""📊 **Manual {element_name} Adjustment**

**📍 Position & Font Size:**
Send coordinates as: `X,Y,FontSize`
**Example:** `500,800,80`

**📏 Canvas Size:** 1080×1920 (Full HD Vertical)
**🎯 Coordinate System:**
• X: 0-1080 (left to right)
• Y: 0-1920 (top to bottom)
• Font Size: 8-200

**💡 Quick Positions:**
• Top Center: `540,200,60`
• Middle Center: `540,960,60`
• Bottom Center: `540,1700,60`

**Type your coordinates now:**"""
    else:
        instructions = f"""📊 **Manual {element_name} Adjustment**

**📍 Position Only:**
Send coordinates as: `X,Y`
**Example:** `400,600`

**📍 Position & Size:**
Send coordinates as: `X,Y,Width,Height`
**Example:** `400,600,300,200`

**📏 Canvas Size:** 1080×1920 (Full HD Vertical)
**🎯 Coordinate System:**
• X: 0-1080 (left to right)
• Y: 0-1920 (top to bottom)

**💡 Quick Positions:**
• Top Left: `100,100`
• Top Center: `440,100`
• Center: `440,860`
• Bottom Center: `440,1700`

**Type your coordinates now:**"""
    
    keyboard = [
        [InlineKeyboardButton("❌ Cancel", callback_data=f"adj_{element_type}_adjust")]
    ]
    
    await callback_query.edit_message_text(
        instructions,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_directional_adjustment(callback_query: CallbackQuery, element_type: str, direction: str):
    """Handle directional positioning adjustments"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Get current position based on element type
    if element_type == 'part':
        current_pos = template['part_number']['position']
    elif element_type in ['text', 'text2', 'text3']:
        current_pos = template[element_type]['position']
    else:
        current_pos = template[f'{element_type}_image']['position'] if element_type in ['top', 'bottom'] else template[element_type]['position']
    
    # Calculate new position (10 pixel increments)
    new_pos = current_pos.copy()
    
    if direction == "up":
        new_pos[1] = max(0, new_pos[1] - 10)
    elif direction == "down":
        new_pos[1] = min(1920, new_pos[1] + 10)
    elif direction == "left":
        new_pos[0] = max(0, new_pos[0] - 10)
    elif direction == "right":
        new_pos[0] = min(1080, new_pos[0] + 10)
    
    # Update template
    if element_type == 'part':
        template['part_number']['position'] = new_pos
    elif element_type in ['text', 'text2', 'text3']:
        template[element_type]['position'] = new_pos
    elif element_type in ['top', 'bottom']:
        template[f'{element_type}_image']['position'] = new_pos
    else:
        template[element_type]['position'] = new_pos
    
    # Generate and send immediate preview update
    direction_arrows = {
        "up": "⬆️", "down": "⬇️", 
        "left": "⬅️", "right": "➡️"
    }
    
    await callback_query.answer(f"{direction_arrows.get(direction, '')} Moved {direction}")
    
    try:
        # Save template and generate preview
        db.save_template(user_id, template)
        preview_path = await generate_preview_safe(user_id, template)
        
        # Send updated preview with control buttons
        keyboard = [
            [
                InlineKeyboardButton("⬆️", callback_data=f"adj_{element_type}_up"),
                InlineKeyboardButton("⬇️", callback_data=f"adj_{element_type}_down")
            ],
            [
                InlineKeyboardButton("⬅️", callback_data=f"adj_{element_type}_left"),
                InlineKeyboardButton("➡️", callback_data=f"adj_{element_type}_right")
            ]
        ]
        
        # Add size/font controls
        if element_type in ['top', 'bottom', 'logo', 'logo2', 'logo3']:
            keyboard.append([
                InlineKeyboardButton("📐 Manual", callback_data=f"adj_{element_type}_manual"),
                InlineKeyboardButton("🔍 Size", callback_data=f"adj_{element_type}_zoom")
            ])
        elif element_type in ['text', 'text2', 'text3', 'part']:
            keyboard.append([
                InlineKeyboardButton("📐 Manual", callback_data=f"adj_{element_type}_manual"),
                InlineKeyboardButton("🔤 Font+", callback_data=f"adj_{element_type}_zoom")
            ])
        
        # Done routing: logo elements return to logo selection
        done_cb = "template_logo" if element_type in ['logo', 'logo2', 'logo3'] else f"back_to_{element_type}"
        keyboard.append([
            InlineKeyboardButton("✅ Done", callback_data=done_cb)
        ])
        
        await callback_query.edit_message_media(
            InputMediaPhoto(
                media=preview_path,
                caption=f"🎛️ **{element_type.title()} Adjustment**\n\n"
                       f"**Current Position:** X={new_pos[0]}, Y={new_pos[1]}\n\n"
                       f"🎨 **Live Preview Updated!** Use buttons to continue adjusting:"
            ),
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
        
        logger.info(f"✅ {element_type} position updated with live preview for user {user_id}")
        
    except Exception as e:
        logger.error(f"Error updating position: {e}")
        await callback_query.answer("Error updating position. Please try again.")

async def handle_size_adjustment(callback_query: CallbackQuery, element_type: str, action: str):
    """Handle size adjustments for images/logos and font adjustments for text/part"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Handle text and part font size adjustments
    if element_type in ['text', 'text2', 'text3', 'part']:
        await handle_font_size_adjustment(callback_query, element_type, action)
        return
    
    # Only images and logos have size
    if element_type not in ['top', 'bottom', 'logo', 'logo2', 'logo3']:
        await callback_query.answer("Size adjustment not available for this element.")
        return
    
    # Get current size
    if element_type in ['top', 'bottom']:
        current_size = template[f'{element_type}_image']['size']
    else:
        current_size = template[element_type]['size']
    
    # Calculate new size (10% increments)
    new_size = current_size.copy()
    
    if action == "zoom":
        new_size[0] = min(500, int(new_size[0] * 1.1))
        new_size[1] = min(500, int(new_size[1] * 1.1))
    elif action == "zoomout":
        new_size[0] = max(10, int(new_size[0] * 0.9))
        new_size[1] = max(10, int(new_size[1] * 0.9))
    
    # Update template
    if element_type in ['top', 'bottom']:
        template[f'{element_type}_image']['size'] = new_size
    else:
        template[element_type]['size'] = new_size
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    
    # Show updated adjustment menu with new size
    size_action = "increased" if action == "zoom" else "decreased"
    await callback_query.answer(f"Size {size_action} to {new_size[0]}x{new_size[1]}")
    await show_adjustment_menu(callback_query, element_type)

async def handle_font_size_adjustment(callback_query: CallbackQuery, element_type: str, action: str):
    """Handle font size adjustments for text and part elements"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Get current font size
    if element_type == 'part':
        current_font_size = template['part_number']['font_size']
    elif element_type in ['text', 'text2', 'text3']:
        current_font_size = template[element_type]['font_size']
    else:
        current_font_size = 24  # Default fallback
    
    # Calculate new font size (10% increments)
    if action == "zoom":
        new_font_size = min(100, int(current_font_size * 1.1))
    elif action == "zoomout":
        new_font_size = max(8, int(current_font_size * 0.9))
    else:
        new_font_size = current_font_size
    
    # Update template
    if element_type == 'part':
        template['part_number']['font_size'] = new_font_size
    elif element_type in ['text', 'text2', 'text3']:
        template[element_type]['font_size'] = new_font_size
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    
    # Show updated adjustment menu with new font size
    action_text = "increased" if action == "zoom" else "decreased" 
    await callback_query.answer(f"Font size {action_text} to {new_font_size}px")
    await show_adjustment_menu(callback_query, element_type)

# (Removed duplicate show_manual_adjustment definition to avoid conflicting guidance)

async def handle_text_callbacks(callback_query: CallbackQuery):
    """Handle text management callbacks"""
    data = callback_query.data
    
    if data == "text_toggle":
        await toggle_text(callback_query)
    elif data == "text_edit":
        await start_text_edit(callback_query, "text")
    elif data == "text_delete":
        await delete_text(callback_query)
    elif data == "text_add":
        await show_text_management(callback_query)
    elif data == "text_style":
        await show_text_style_menu(callback_query)
    elif data == "text_font_type":
        await show_font_type_menu(callback_query, "text")
    elif data == "text_font_color":
        await show_font_color_menu(callback_query, "text")
    # Per-text menus from selected text screen
    elif data.startswith("text_font_type_"):
        text_id = data.replace("text_font_type_", "")
        await show_font_type_menu(callback_query, text_id)
    elif data.startswith("text_font_color_"):
        text_id = data.replace("text_font_color_", "")
        await show_font_color_menu(callback_query, text_id)
    # Font style setters for text, text2, text3
    elif data.startswith("set_text_font_"):
        font_type = data.replace("set_text_font_", "")
        await set_element_font_style(callback_query, "text", font_type)
    elif data.startswith("set_text2_font_"):
        font_type = data.replace("set_text2_font_", "")
        await set_element_font_style(callback_query, "text2", font_type)
    elif data.startswith("set_text3_font_"):
        font_type = data.replace("set_text3_font_", "")
        await set_element_font_style(callback_query, "text3", font_type)
    # Color setters for text, text2, text3
    elif data.startswith("set_text_color_"):
        color = data.replace("set_text_color_", "")
        await set_element_color(callback_query, "text", color)
    elif data.startswith("set_text2_color_"):
        color = data.replace("set_text2_color_", "")
        await set_element_color(callback_query, "text2", color)
    elif data.startswith("set_text3_color_"):
        color = data.replace("set_text3_color_", "")
        await set_element_color(callback_query, "text3", color)
    elif data.startswith("text_select_"):
        # Handle specific text selection (text, text2, text3)
        text_id = data.replace("text_select_", "")
        await show_selected_text_menu(callback_query, text_id)
    elif data.startswith("text_edit_"):
        text_id = data.replace("text_edit_", "")
        await start_text_edit(callback_query, text_id)
    elif data.startswith("text_delete_"):
        text_id = data.replace("text_delete_", "")
        await delete_specific_text(callback_query, text_id)
    elif data.startswith("text_toggle_"):
        text_id = data.replace("text_toggle_", "")
        await toggle_specific_text(callback_query, text_id)
    else:
        await callback_query.answer("Text function coming soon")

async def handle_part_callbacks(callback_query: CallbackQuery):
    """Handle part management callbacks"""
    data = callback_query.data
    
    if data == "part_toggle":
        await toggle_part_numbers(callback_query)
    elif data == "part_style":
        await show_part_style_menu(callback_query)
    elif data == "part_font_type":
        await show_font_type_menu(callback_query, "part_number")
    elif data == "part_font_color":
        await show_font_color_menu(callback_query, "part_number")
    elif data.startswith("set_part_number_font_"):
        # Handle font type setting for part numbers
        font_type = data.replace("set_part_number_font_", "")
        await set_element_font_style(callback_query, "part_number", font_type)
    elif data.startswith("set_part_number_color_"):
        # Handle color setting for part numbers
        color = data.replace("set_part_number_color_", "")
        await set_element_color(callback_query, "part_number", color)
    else:
        await callback_query.answer("Part function coming soon")

async def handle_split_time_callbacks(callback_query: CallbackQuery):
    """Handle split time setting callbacks"""
    data = callback_query.data
    user_id = callback_query.from_user.id
    
    time_map = {
        "set_default_30s": "30 seconds",
        "set_default_1m": "1 minute", 
        "set_default_2m": "2 minutes",
        "set_default_5m": "5 minutes",
        "set_default_10m": "10 minutes"
    }
    
    if data == "set_default_custom":
        await callback_query.answer("Custom time settings coming soon")
    elif data in time_map:
        await callback_query.answer(f"Default time set to {time_map[data]}")
    else:
        await callback_query.answer("Time setting function coming soon")

# Toggle functions for template elements
async def toggle_top_image(callback_query: CallbackQuery):
    """Toggle top image on/off with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    current_state = template.get('top_image', {}).get('enabled', False)
    template['top_image']['enabled'] = not current_state
    
    state_text = "enabled" if not current_state else "disabled"
    await callback_query.answer(f"📸 Top image {state_text}")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_top_image(callback_query)

async def toggle_bottom_image(callback_query: CallbackQuery):
    """Toggle bottom image on/off with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    current_state = template.get('bottom_image', {}).get('enabled', False)
    template['bottom_image']['enabled'] = not current_state
    
    state_text = "enabled" if not current_state else "disabled"
    await callback_query.answer(f"📸 Bottom image {state_text}")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_bottom_image(callback_query)

async def toggle_logo(callback_query: CallbackQuery):
    """Toggle logo on/off with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    current_state = template.get('logo', {}).get('enabled', False)
    template['logo']['enabled'] = not current_state
    
    state_text = "enabled" if not current_state else "disabled"
    await callback_query.answer(f"🏷️ Logo {state_text}")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_logo(callback_query)

async def toggle_logo_generic(callback_query: CallbackQuery, logo_key: str):
    """Toggle a specific logo slot (logo2/logo3) on/off with preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)

    # Ensure structure exists
    if logo_key not in template or not isinstance(template.get(logo_key), dict):
        template[logo_key] = {"enabled": False, "path": None, "position": [50, 50], "size": [100, 100]}

    current_state = template[logo_key].get('enabled', False)
    template[logo_key]['enabled'] = not current_state
    state_text = "enabled" if not current_state else "disabled"
    await callback_query.answer(f"🏷️ {logo_key.title()} {state_text}")

    await update_template_and_preview(user_id, template, callback_query)
    await show_selected_logo_menu(callback_query, logo_key)

async def toggle_text(callback_query: CallbackQuery):
    """Toggle text on/off with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    current_state = template.get('text', {}).get('enabled', False)
    template['text']['enabled'] = not current_state
    
    state_text = "enabled" if not current_state else "disabled"
    await callback_query.answer(f"📝 Text {state_text}")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_text(callback_query)

async def toggle_part_numbers(callback_query: CallbackQuery):
    """Toggle part numbers on/off with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    current_state = template.get('part_number', {}).get('enabled', False)
    template['part_number']['enabled'] = not current_state
    
    state_text = "enabled" if not current_state else "disabled"
    await callback_query.answer(f"🔢 Part numbers {state_text}")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_part_management(callback_query)

# Delete functions
async def delete_top_image(callback_query: CallbackQuery):
    """Delete top image with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    template['top_image'] = {'enabled': False, 'path': None, 'position': [0, 0], 'size': [100, 100]}
    
    await callback_query.answer("🗑️ Top image deleted")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_top_image(callback_query)

async def delete_bottom_image(callback_query: CallbackQuery):
    """Delete bottom image with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    template['bottom_image'] = {'enabled': False, 'path': None, 'position': [0, 0], 'size': [100, 100]}
    
    await callback_query.answer("🗑️ Bottom image deleted")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_bottom_image(callback_query)

async def delete_logo(callback_query: CallbackQuery):
    """Delete logo with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    template['logo'] = {'enabled': False, 'path': None, 'position': [0, 0], 'size': [50, 50]}
    
    await callback_query.answer("🗑️ Logo deleted")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_logo(callback_query)

async def delete_logo_generic(callback_query: CallbackQuery, logo_key: str):
    """Delete a specific logo slot (logo2/logo3) with preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    template[logo_key] = {'enabled': False, 'path': None, 'position': [0, 0], 'size': [50, 50]}
    await callback_query.answer(f"🗑️ {logo_key.title()} deleted")
    await update_template_and_preview(user_id, template, callback_query)
    await show_selected_logo_menu(callback_query, logo_key)

async def delete_text(callback_query: CallbackQuery):
    """Delete text with immediate preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    template['text'] = {'enabled': False, 'content': '', 'position': [0, 0], 'font_size': 24, 'color': 'white'}
    
    await callback_query.answer("🗑️ Text deleted")
    
    # Update template and show immediate preview
    await update_template_and_preview(user_id, template, callback_query)
    await handle_template_text(callback_query)

# Style menus
async def show_text_style_menu(callback_query: CallbackQuery):
    """Show text style menu with font type and color options"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Get current text settings
    current_font_style = template.get('text', {}).get('font_style', 'normal')
    current_color = template.get('text', {}).get('color', 'white')
    font_size = template.get('text', {}).get('font_size', 24)
    
    style_text = f"""🎨 **Text Style Settings**

**Current Configuration:**
• Font Type: {current_font_style.capitalize()}
• Color: {ColorSystem.get_color_display_name(current_color)}
• Font Size: {font_size}px
• Position: Adjustable

**Choose what to customize:**"""

    keyboard = [
        [
            InlineKeyboardButton("🔤 Font Type", callback_data="text_font_type"),
            InlineKeyboardButton("🎨 Font Color", callback_data="text_font_color")
        ],
        [InlineKeyboardButton("🔙 Back to Text", callback_data="template_text")]
    ]
    
    await send_template_menu_with_preview(callback_query, style_text, InlineKeyboardMarkup(keyboard), user_id)

async def show_part_style_menu(callback_query: CallbackQuery):
    """Show part number style menu with font type and color options"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Get current part number settings
    current_font_style = template.get('part_number', {}).get('font_style', 'normal')
    current_color = template.get('part_number', {}).get('color', 'white')
    font_size = template.get('part_number', {}).get('font_size', 32)
    
    style_text = f"""🎨 **Part Number Style Settings**

**Current Configuration:**
• Font Type: {current_font_style.capitalize()}
• Color: {ColorSystem.get_color_display_name(current_color)}
• Font Size: {font_size}px
• Position: Adjustable

**Choose what to customize:**"""

    keyboard = [
        [
            InlineKeyboardButton("🔤 Font Type", callback_data="part_font_type"),
            InlineKeyboardButton("🎨 Font Color", callback_data="part_font_color")
        ],
        [InlineKeyboardButton("🔙 Back to Part Management", callback_data="template_part_management")]
    ]
    
    await send_template_menu_with_preview(callback_query, style_text, InlineKeyboardMarkup(keyboard), user_id)

# Font type selection menu (flat list of all styles)
async def show_font_type_menu(callback_query: CallbackQuery, element_type: str):
    """Show a flat font type list (all styles) for text or part elements"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)

    # Current style and label
    current_style = template.get(element_type, {}).get('font_style', 'normal')
    element_name = "Text" if element_type.startswith("text") else ("Part Number" if element_type == "part_number" else element_type)

    # Get all styles from FontStyles
    styles = FontStyles.get_available_styles() if hasattr(FontStyles, 'get_available_styles') else [
        "normal", "typewriter", "outline", "serif", "bold_cool", "cool"
    ]

    style_text = (
        f"🔤 **{element_name} Font Style**\n\n"
        f"**Current:** {current_style.replace('_',' ').title()}\n\n"
        f"Choose a style below:"
    )

    # Build grid, 2 per row
    keyboard = []
    row = []
    for s in styles:
        label = s.replace('_', ' ').title()
        row.append(InlineKeyboardButton(label, callback_data=f"set_{element_type}_font_{s}"))
        if len(row) == 2:
            keyboard.append(row)
            row = []
    if row:
        keyboard.append(row)

    back_cb = (f"text_select_{element_type}" if element_type.startswith("text") else "part_style")
    keyboard.append([InlineKeyboardButton("🔙 Back", callback_data=back_cb)])

    await send_template_menu_with_preview(callback_query, style_text, InlineKeyboardMarkup(keyboard), user_id)

# Font color selection menus  
async def show_font_color_menu(callback_query: CallbackQuery, element_type: str):
    """Show font color selection menu for text or part elements"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Get current color
    current_color = template.get(element_type, {}).get('color', 'white')
    element_name = "Text" if element_type.startswith("text") else ("Part Number" if element_type == "part_number" else element_type)
    
    style_text = f"""🎨 **{element_name} Font Color**

**Current Color:** {ColorSystem.get_color_display_name(current_color)}

**Available Colors:**"""

    # Create color selection buttons based on split-core patterns
    keyboard = [
        [
            InlineKeyboardButton("⚪ White", callback_data=f"set_{element_type}_color_white"),
            InlineKeyboardButton("⚫ Black", callback_data=f"set_{element_type}_color_black")
        ],
        [
            InlineKeyboardButton("🔴 Red", callback_data=f"set_{element_type}_color_red"),
            InlineKeyboardButton("🔵 Blue", callback_data=f"set_{element_type}_color_blue")
        ],
        [
            InlineKeyboardButton("🟡 Yellow", callback_data=f"set_{element_type}_color_yellow"),
            InlineKeyboardButton("🟢 Green", callback_data=f"set_{element_type}_color_green")
        ],
        [
            InlineKeyboardButton("🟠 Orange", callback_data=f"set_{element_type}_color_orange"),
            InlineKeyboardButton("🟣 Purple", callback_data=f"set_{element_type}_color_purple")
        ],
        [
            InlineKeyboardButton("🩷 Pink", callback_data=f"set_{element_type}_color_pink"),
            InlineKeyboardButton("🔷 Cyan", callback_data=f"set_{element_type}_color_cyan")
        ],
        [
            InlineKeyboardButton("🟨 Gold", callback_data=f"set_{element_type}_color_gold"),
            InlineKeyboardButton("⚪ Silver", callback_data=f"set_{element_type}_color_silver")
        ],
        [
            InlineKeyboardButton("🔙 Back to Style", callback_data=(f"text_select_{element_type}" if element_type.startswith("text") else "part_style"))
        ]
    ]
    
    await send_template_menu_with_preview(callback_query, style_text, InlineKeyboardMarkup(keyboard), user_id)

# Font style and color setting functions
async def set_element_font_style(callback_query: CallbackQuery, element_type: str, font_style: str):
    """Set font style for text or part number elements with live preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Initialize element if it doesn't exist and ensure enabled
    if element_type not in template:
        if element_type in ["text", "text2", "text3"]:
            template[element_type] = {'enabled': True, 'content': '', 'position': [270, 100], 'font_size': 24, 'color': 'white'}
        else:  # part_number
            template[element_type] = {'enabled': True, 'position': [10, 10], 'font_size': 32, 'color': 'white'}
    else:
        # Ensure element is enabled to reflect style changes in preview
        if element_type in ["text", "text2", "text3", "part_number"]:
            template[element_type]['enabled'] = True
    
    # Set font style
    template[element_type]['font_style'] = font_style
    
    # Save template
    db.save_template(user_id, template)
    
    element_name = "Text" if element_type.startswith("text") else "Part Number"
    await callback_query.answer(f"✅ {element_name} font set to {font_style.capitalize()}")
    
    # Show updated font type menu with live preview
    await show_font_type_menu(callback_query, element_type)

async def set_element_color(callback_query: CallbackQuery, element_type: str, color: str):
    """Set color for text or part number elements with live preview update"""
    user_id = callback_query.from_user.id
    template = db.get_template(user_id)
    
    # Initialize element if it doesn't exist and ensure enabled
    if element_type not in template:
        if element_type in ["text", "text2", "text3"]:
            template[element_type] = {'enabled': True, 'content': '', 'position': [270, 100], 'font_size': 24, 'color': 'white'}
        else:  # part_number
            template[element_type] = {'enabled': True, 'position': [10, 10], 'font_size': 32, 'color': 'white'}
    else:
        if element_type in ["text", "text2", "text3", "part_number"]:
            template[element_type]['enabled'] = True
    
    # Set color
    template[element_type]['color'] = color
    
    # Save template  
    db.save_template(user_id, template)
    
    element_name = "Text" if element_type.startswith("text") else "Part Number" 
    await callback_query.answer(f"🎨 {element_name} color set to {color.capitalize()}")
    
    # Show updated font color menu with live preview
    await show_font_color_menu(callback_query, element_type)

# Web server functions exactly like split-core
async def health_check(request):
    """Health check endpoint for Heroku"""
    return web.Response(text="✅ Split Bot is running!", status=200)

async def start_web_server():
    """Start the web server for Heroku health checks"""
    port = int(os.environ.get("PORT", 8080))
    logger.info(f"🌐 Starting web server on port {port}...")
    
    app = web.Application()
    app.router.add_get("/", health_check)
    app.router.add_get("/health", health_check)
    app.router.add_post("/", health_check)
    
    runner = web.AppRunner(app)
    await runner.setup()
    
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"✅ Web server started successfully on port {port}")
    return runner

# Run the bot exactly like split-core
if __name__ == "__main__":
    logger.info("🚀 Starting Split Bot...")
    
    loop = asyncio.get_event_loop()
    
    try:
        # Start web server
        runner = loop.run_until_complete(start_web_server())
        
        # Start Telegram client
        client.start()
        logger.info("✅ Telegram client started successfully!")
        
        # Keep the bot running
        idle()
        logger.info("🛑 Bot stopped by user")
        
    except FloodWait as e:
        logger.error(f"❌ FLOOD_WAIT: Need to wait {e.value} seconds before retry")
    except Exception as e:
        logger.error(f"❌ Bot startup failed: {e}")
    finally:
        try:
            client.stop()
            logger.info("✅ Bot stopped successfully")
        except:
            pass