#!/usr/bin/env python3
"""
Advanced Video Processor - Complete implementation based on split-core analysis
Handles video splitting, template overlay application, multi-audio track selection, and real-time progress tracking
"""

import os
import json
import asyncio
import logging
import tempfile
import subprocess
import time
import shutil
from typing import Dict, List, Any, Optional, Callable, Tuple
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
from helper.font_styles_complete import FontStyles
from helper.color_system import ColorSystem
from helper.font_loader import get_font as load_shared_font

logger = logging.getLogger(__name__)

class VideoProcessor:
    """Advanced video processor with sophisticated audio handling and template application"""
    
    def __init__(self):
        """Initialize video processor with FFmpeg configuration"""
        self.ffmpeg_path = "ffmpeg"
        self.ffprobe_path = "ffprobe"
        
        # Canvas layout - 1080x1920 vertical video format
        self.canvas_width = 1080
        self.canvas_height = 1920
        self.top_height = 640    # Top area for top image
        self.video_height = 640  # Middle area for video content
        self.bottom_height = 640 # Bottom area for bottom image
        
        # Session tracking for concurrent processing
        self.active_sessions = {}
        
        # Initialize FFmpeg availability flag
        self.ffmpeg_available = True
        
        # Verify FFmpeg installation
        self._verify_ffmpeg()
    
    def _verify_ffmpeg(self):
        """Verify FFmpeg and FFprobe are available - trust buildpack installation"""
        try:
            subprocess.run([self.ffmpeg_path, "-version"], 
                         capture_output=True, check=True)
            subprocess.run([self.ffprobe_path, "-version"], 
                         capture_output=True, check=True)
            logger.info("✅ FFmpeg and FFprobe verified successfully")
            
            # Assume full filter support with buildpack installation
            self.has_drawtext = True
            self.has_movie = True
            logger.info("✅ Filter support: assuming full support from buildpack")
                
        except (subprocess.CalledProcessError, FileNotFoundError) as e:
            logger.error(f"❌ FFmpeg/FFprobe not found: {e}")
            logger.warning("⚠️ Video processing will be disabled")
            self.ffmpeg_available = False
            self.has_drawtext = False
            self.has_movie = False
    
    def generate_text_image(self, text: str, font_size: int, color: str, temp_dir: str, filename_prefix: str, font_style: str = 'normal') -> str:
        """Generate text as PNG image with transparent background and font styling"""
        try:
            from PIL import Image, ImageDraw, ImageFont
            
            # Apply font style transformation
            styled_text = FontStyles.apply_style(text, font_style)
            
            # Convert color using ColorSystem
            rgb_color = ColorSystem.get_color_rgb(color)
            
            # Load font via shared loader (wide Unicode coverage)
            try:
                font = load_shared_font(font_size)
            except Exception:
                font = ImageFont.load_default()
            
            # Get text dimensions using a temporary draw context for robustness
            tmp_img = Image.new('RGBA', (10, 10), (0, 0, 0, 0))
            tmp_draw = ImageDraw.Draw(tmp_img)
            bbox = tmp_draw.textbbox((0, 0), styled_text, font=font)
            text_width = bbox[2] - bbox[0]
            text_height = bbox[3] - bbox[1]
            
            # Add padding
            padding = 10
            img_width = text_width + (padding * 2)
            img_height = text_height + (padding * 2)
            
            # Create image with transparent background
            img = Image.new('RGBA', (img_width, img_height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(img)
            
            # Draw text with outline for better visibility
            x, y = padding, padding
            
            # Get outline color using ColorSystem
            outline_rgb = ColorSystem.get_color_rgb(ColorSystem.get_outline_color(color))
            outline_color = outline_rgb + (255,)  # Add alpha
            
            # Draw text outline
            for dx in [-1, 0, 1]:
                for dy in [-1, 0, 1]:
                    if dx != 0 or dy != 0:
                        draw.text((x + dx, y + dy), styled_text, font=font, fill=outline_color)
            
            # Draw main text
            draw.text((x, y), styled_text, font=font, fill=(*rgb_color, 255))
            
            # Save image
            output_path = os.path.join(temp_dir, f"{filename_prefix}_text.png")
            img.save(output_path, 'PNG')
            
            return output_path
            
        except Exception as e:
            logger.error(f"Text image generation failed: {e}")
            return None
    
    def get_video_info(self, video_path: str) -> Dict[str, Any]:
        """
        Get comprehensive video information using FFprobe
        Returns detailed stream information including multiple audio tracks
        """
        try:
            logger.info(f"🔍 Analyzing video: {video_path}")
            
            # FFprobe command for detailed stream information
            cmd = [
                self.ffprobe_path,
                "-v", "quiet",
                "-print_format", "json", 
                "-show_format",
                "-show_streams",
                video_path
            ]
            
            result = subprocess.run(cmd, capture_output=True, text=True, check=True)
            probe_data = json.loads(result.stdout)
            
            # Extract video stream information
            video_streams = [s for s in probe_data['streams'] if s['codec_type'] == 'video']
            audio_streams = [s for s in probe_data['streams'] if s['codec_type'] == 'audio']
            
            if not video_streams:
                raise ValueError("No video stream found in file")
            
            video_stream = video_streams[0]
            
            # Get video properties
            duration = float(probe_data['format'].get('duration', 0))
            width = int(video_stream.get('width', 0))
            height = int(video_stream.get('height', 0))
            fps = eval(video_stream.get('r_frame_rate', '25/1'))  # Convert fraction to float
            bitrate = int(probe_data['format'].get('bit_rate', 0))
            
            # Process audio streams with detailed metadata
            processed_audio_streams = []
            for i, audio in enumerate(audio_streams):
                stream_info = {
                    'index': i,
                    'stream_index': audio.get('index', i),
                    'codec': audio.get('codec_name', 'Unknown'),
                    'language': audio.get('tags', {}).get('language', 'Unknown'),
                    'title': audio.get('tags', {}).get('title', f'Audio Track {i+1}'),
                    'channels': audio.get('channels', 2),
                    'sample_rate': audio.get('sample_rate', '48000'),
                    'bitrate': audio.get('bit_rate', 'Unknown')
                }
                processed_audio_streams.append(stream_info)
            
            video_info = {
                'duration': duration,
                'width': width,
                'height': height,
                'fps': fps,
                'bitrate': bitrate,
                'has_multiple_audio': len(audio_streams) > 1,
                'audio_count': len(audio_streams),
                'audio_streams': processed_audio_streams,
                'format': probe_data['format'].get('format_name', 'Unknown'),
                'size': int(probe_data['format'].get('size', 0))
            }
            
            logger.info(f"✅ Video analysis complete:")
            logger.info(f"   Duration: {duration:.2f}s, Size: {width}x{height}")
            logger.info(f"   Audio tracks: {len(audio_streams)}")
            logger.info(f"   Format: {video_info['format']}")
            
            return video_info
            
        except subprocess.CalledProcessError as e:
            logger.error(f"❌ FFprobe failed: {e.stderr}")
            raise RuntimeError(f"Video analysis failed: {e.stderr}")
        except json.JSONDecodeError as e:
            logger.error(f"❌ FFprobe output parsing failed: {e}")
            raise RuntimeError("Invalid video file or FFprobe output")
        except Exception as e:
            logger.error(f"❌ Video analysis error: {e}")
            raise
    
    def create_template_overlay(self, template: Dict[str, Any], temp_dir: str, part_number: int = 1) -> Tuple[List[str], List[str], Dict[str, int]]:
        """
        Create FFmpeg inputs and filters for template overlay - split-core style
        Returns (inputs, overlay_images, input_mapping) for FFmpeg processing
        """
        inputs = []
        overlay_images = []
        input_mapping = {}  # Track which input index corresponds to which element
        input_index = 1  # Start after main video input (index 0)
        
        logger.info(f"🎨 Building template inputs for part {part_number}")
        
        # Add image overlays first (in specific order)
        for image_type in ['top_image', 'bottom_image', 'logo', 'logo2', 'logo3']:
            image_data = template.get(image_type, {})
            if image_data.get('enabled') and image_data.get('path'):
                image_path = image_data['path']
                if os.path.exists(image_path):
                    inputs.extend(['-i', image_path])
                    input_mapping[image_type] = input_index
                    input_index += 1
                    logger.info(f"✅ Added {image_type} input at index {input_mapping[image_type]}: {image_path}")
        
        # Generate text overlays as images (split-core approach)
        for text_type in ['text', 'text2', 'text3']:
            text_data = template.get(text_type, {})
            if text_data.get('enabled') and text_data.get('content'):
                content = text_data['content']
                font_size = text_data.get('font_size', 24)
                color = text_data.get('color', 'white')
                font_style = text_data.get('font_style', 'normal')
                
                text_img_path = self.generate_text_image(
                    content, font_size, color, temp_dir, f"{text_type}_{part_number}", font_style
                )
                if text_img_path and os.path.exists(text_img_path):
                    overlay_images.append(text_img_path)
                    inputs.extend(['-i', text_img_path])
                    input_mapping[text_type] = input_index
                    input_index += 1
                    logger.info(f"✅ Generated {text_type} image at index {input_mapping[text_type]}: {text_img_path}")
        
        # Add part number as image
        if template.get('part_number', {}).get('enabled'):
            part_data = template['part_number']
            font_size = part_data.get('font_size', 32)
            color = part_data.get('color', 'white')
            font_style = part_data.get('font_style', 'normal')
            part_text = f"Part {part_number:02d}"
            
            part_img_path = self.generate_text_image(
                part_text, font_size, color, temp_dir, f"part_{part_number}", font_style
            )
            if part_img_path and os.path.exists(part_img_path):
                overlay_images.append(part_img_path)
                inputs.extend(['-i', part_img_path])
                input_mapping['part_number'] = input_index
                input_index += 1
                logger.info(f"✅ Generated part number image at index {input_mapping['part_number']}: {part_img_path}")
        
        return inputs, overlay_images, input_mapping
    
    async def split_video_with_template(
        self, 
        input_path: str, 
        segment_duration: int, 
        template: Dict[str, Any], 
        output_dir: str, 
        selected_audio_track: Optional[int] = None,
        progress_callback: Optional[Callable[[int, int], None]] = None
    ) -> List[str]:
        """
        Split video into segments with template overlay - split-core style
        """
        try:
            logger.info(f"🎬 Starting video splitting: {input_path}")
            logger.info(f"   Segment duration: {segment_duration}s")
            logger.info(f"   Output directory: {output_dir}")
            logger.info(f"   Selected audio track: {selected_audio_track}")
            
            # Get video information
            video_info = self.get_video_info(input_path)
            total_duration = video_info['duration']
            
            if total_duration <= segment_duration:
                # Single part processing
                logger.info("📝 Single part video detected")
                output_file = os.path.join(output_dir, "part_001.mp4")
                await self._apply_template_to_segment(
                    input_path, output_file, 0, total_duration, 
                    1, 1, template, selected_audio_track, output_dir
                )
                if progress_callback:
                    await progress_callback(1, 1)
                logger.info(f"✅ Single part created: {output_file}")
                return [output_file]
            
            # Calculate segments
            num_segments = int(total_duration / segment_duration) + (1 if total_duration % segment_duration > 0 else 0)
            output_files = []
            logger.info(f"📊 Video will be split into {num_segments} parts")
            
            # Process segments
            for i in range(num_segments):
                start_time = i * segment_duration
                actual_duration = min(segment_duration, total_duration - start_time)
                
                # Skip segments that are too short (less than 1 second)
                if actual_duration <= 1.0:
                    logger.warning(f"⚠️ Skipping part {i+1} - duration too short: {actual_duration:.2f}s")
                    continue
                
                output_file = os.path.join(output_dir, f"part_{i+1:03d}.mp4")
                logger.info(f"🎬 Processing part {i+1}/{num_segments}")
                
                try:
                    await self._apply_template_to_segment(
                        input_path, output_file, start_time, actual_duration,
                        i + 1, num_segments, template, selected_audio_track, output_dir
                    )
                    output_files.append(output_file)
                    logger.info(f"✅ Part {i+1} completed: {output_file}")
                    
                    if progress_callback:
                        await progress_callback(i + 1, num_segments)
                        
                except Exception as e:
                    logger.error(f"❌ Error processing part {i+1}: {e}")
                    continue
            
            logger.info(f"🎉 Video splitting completed: {len(output_files)}/{num_segments} parts successful")
            return output_files
            
        except Exception as e:
            logger.error(f"❌ Video splitting failed: {e}")
            raise
    
    async def _apply_template_to_segment(
        self, 
        input_path: str, 
        output_path: str, 
        start_time: float, 
        duration: float,
        part_number: int, 
        total_parts: int, 
        template: Dict[str, Any],
        audio_track: Optional[int] = None,
        temp_dir: str = None
    ):
        """Apply template to a single video segment - split-core style"""
        logger.info(f"🎨 Applying template to part {part_number}/{total_parts}")
        
        if temp_dir is None:
            temp_dir = os.path.dirname(output_path)
        
        try:
            # Get video dimensions
            video_info = self.get_video_info(input_path)
            video_width = video_info['width']
            video_height = video_info['height']
            
            # Canvas dimensions (9:16 aspect ratio for mobile/vertical videos)
            canvas_width = 1080
            canvas_height = 1920
            
            # Calculate equal areas (33.33% each)
            area_height = canvas_height // 3
            top_area_height = area_height
            video_area_height = area_height
            bottom_area_height = area_height
            
            # Create template inputs and overlays
            template_inputs, overlay_images, input_mapping = self.create_template_overlay(template, temp_dir, part_number)
            
            # Build FFmpeg command
            cmd = [self.ffmpeg_path, '-y', '-v', 'error']
            
            # Main video input
            cmd.extend(['-i', input_path])
            
            # Add template inputs
            cmd.extend(template_inputs)
            
            # Build filter chain
            filters = []
            current_video_label = "0:v"
            overlay_counter = 0
            
            # Trim and scale video to fill middle area
            video_scale = max(canvas_width / video_width, video_area_height / video_height)
            scaled_video_width = int(video_width * video_scale)
            scaled_video_height = int(video_height * video_scale)
            
            video_filter = (
                f"[{current_video_label}]trim=start={start_time}:duration={duration},"
                f"setpts=PTS-STARTPTS,scale={scaled_video_width}:{scaled_video_height},"
                f"setsar=1,crop={canvas_width}:{video_area_height}[video]"
            )
            filters.append(video_filter)
            
            # Create canvas with video positioned in center
            canvas_filter = f"[video]pad={canvas_width}:{canvas_height}:0:{top_area_height}:black[canvas]"
            filters.append(canvas_filter)
            current_video_label = "canvas"
            
            # Add background images first (top and bottom)
            for image_type in ['top_image', 'bottom_image']:
                if image_type in input_mapping:
                    image_data = template.get(image_type, {})
                    input_idx = input_mapping[image_type]
                    overlay_counter += 1
                    
                    logger.info(f"🖼️ Adding background {image_type} overlay from input {input_idx}")
                    
                    if image_type == 'top_image':
                        # Scale to fill top area
                        scale_filter = f"[{input_idx}:v]scale={canvas_width}:{top_area_height}[scaled_{overlay_counter}]"
                        overlay_filter = f"[{current_video_label}][scaled_{overlay_counter}]overlay=0:0[overlay_{overlay_counter}]"
                        
                    elif image_type == 'bottom_image':
                        # Scale to fill bottom area
                        bottom_y = top_area_height + video_area_height
                        scale_filter = f"[{input_idx}:v]scale={canvas_width}:{bottom_area_height}[scaled_{overlay_counter}]"
                        overlay_filter = f"[{current_video_label}][scaled_{overlay_counter}]overlay=0:{bottom_y}[overlay_{overlay_counter}]"
                    
                    filters.extend([scale_filter, overlay_filter])
                    current_video_label = f"overlay_{overlay_counter}"
            
            # Add logos on top of background images
            for image_type in ['logo', 'logo2', 'logo3']:
                if image_type in input_mapping:
                    image_data = template.get(image_type, {})
                    input_idx = input_mapping[image_type]
                    overlay_counter += 1
                    
                    logger.info(f"🏷️ Adding {image_type} overlay from input {input_idx}")
                    
                    # Position logos with user-specified coordinates
                    pos = image_data.get('position', [100, 100])
                    size = image_data.get('size', [100, 100])
                    
                    scale_filter = f"[{input_idx}:v]scale={size[0]}:{size[1]}[scaled_{overlay_counter}]"
                    overlay_filter = f"[{current_video_label}][scaled_{overlay_counter}]overlay={pos[0]}:{pos[1]}[overlay_{overlay_counter}]"
                    
                    filters.extend([scale_filter, overlay_filter])
                    current_video_label = f"overlay_{overlay_counter}"
            
            # Add text overlays on top of everything (from generated images)
            for text_type in ['text', 'text2', 'text3']:
                if text_type in input_mapping:
                    text_data = template.get(text_type, {})
                    input_idx = input_mapping[text_type]
                    pos = text_data.get('position', [100, 100])
                    overlay_counter += 1
                    
                    logger.info(f"📝 Adding {text_type} overlay from input {input_idx} - ON TOP")
                    overlay_filter = f"[{current_video_label}][{input_idx}:v]overlay={pos[0]}:{pos[1]}[overlay_{overlay_counter}]"
                    filters.append(overlay_filter)
                    current_video_label = f"overlay_{overlay_counter}"
            
            # Add part number overlay on top of everything
            if 'part_number' in input_mapping:
                input_idx = input_mapping['part_number']
                pos = template['part_number'].get('position', [50, 50])
                overlay_counter += 1
                
                logger.info(f"🔢 Adding part number overlay from input {input_idx} - ON TOP")
                overlay_filter = f"[{current_video_label}][{input_idx}:v]overlay={pos[0]}:{pos[1]}[overlay_{overlay_counter}]"
                filters.append(overlay_filter)
                current_video_label = f"overlay_{overlay_counter}"
            
            # Audio processing with padding for short segments
            if audio_track is not None and audio_track >= 0:
                audio_filter = f"[0:a:{audio_track}]atrim=start={start_time}:duration={duration},asetpts=PTS-STARTPTS,apad=whole_dur={duration}[audio]"
            else:
                audio_filter = f"[0:a]atrim=start={start_time}:duration={duration},asetpts=PTS-STARTPTS,apad=whole_dur={duration}[audio]"
            filters.append(audio_filter)
            
            # Add filter complex
            filter_complex = "; ".join(filters)
            cmd.extend(['-filter_complex', filter_complex])
            
            # Map outputs
            cmd.extend(['-map', f'[{current_video_label}]', '-map', '[audio]'])
            
            # Codec settings - optimized like split-core with audio safety
            cmd.extend([
                '-c:v', 'libx264',
                '-c:a', 'aac',
                '-preset', 'ultrafast',
                '-crf', '28',
                '-threads', '1',
                '-avoid_negative_ts', 'make_zero',
                '-shortest',  # End when shortest stream ends
                '-fflags', '+genpts',  # Generate timestamps
                output_path
            ])
            
            logger.info(f"🚀 Executing FFmpeg for part {part_number}")
            logger.info(f"📋 Filter complex: {filter_complex}")
            logger.info(f"🎯 Final video label: {current_video_label}")
            logger.info(f"🔢 Total overlays applied: {overlay_counter}")
            
            # Execute FFmpeg
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                error_msg = stderr.decode() if stderr else "Unknown FFmpeg error"
                logger.error(f"❌ FFmpeg failed for part {part_number}: {error_msg}")
                
                # If audio encoder fails, try without audio as fallback
                if "Could not open encoder" in error_msg and "aac" in error_msg:
                    logger.warning(f"⚠️ Attempting fallback without audio for part {part_number}")
                    
                    # Rebuild command without audio
                    fallback_cmd = [self.ffmpeg_path, '-y', '-v', 'error']
                    fallback_cmd.extend(['-i', input_path])
                    fallback_cmd.extend(template_inputs)
                    
                    # Remove audio filter from filters
                    video_only_filters = [f for f in filters if not f.startswith('[0:a') and 'atrim' not in f and 'apad' not in f]
                    fallback_filter_complex = "; ".join(video_only_filters)
                    fallback_cmd.extend(['-filter_complex', fallback_filter_complex])
                    
                    # Map only video
                    fallback_cmd.extend(['-map', f'[{current_video_label}]'])
                    fallback_cmd.extend([
                        '-c:v', 'libx264',
                        '-preset', 'ultrafast',
                        '-crf', '28',
                        '-threads', '1',
                        '-an',  # No audio
                        output_path
                    ])
                    
                    # Try fallback
                    fallback_process = await asyncio.create_subprocess_exec(
                        *fallback_cmd,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE
                    )
                    
                    fallback_stdout, fallback_stderr = await fallback_process.communicate()
                    
                    if fallback_process.returncode == 0 and os.path.exists(output_path):
                        logger.info(f"✅ Part {part_number} completed (video only - no audio)")
                        return
                    else:
                        fallback_error = fallback_stderr.decode() if fallback_stderr else "Unknown fallback error"
                        logger.error(f"❌ Fallback also failed: {fallback_error}")
                
                raise Exception(f"Video processing failed: {error_msg}")
            
            if not os.path.exists(output_path):
                raise Exception(f"Output file not created: {output_path}")
            
            logger.info(f"✅ Part {part_number} template applied successfully")
            
        except Exception as e:
            logger.error(f"❌ Template application failed for part {part_number}: {e}")
            raise
        finally:
            # Clean up temporary overlay images
            for img_path in overlay_images:
                try:
                    if os.path.exists(img_path):
                        os.remove(img_path)
                except Exception as e:
                    logger.warning(f"⚠️ Failed to clean up {img_path}: {e}")
    
    def cleanup_session(self, session_id: str):
        """Clean up session data and temporary files"""
        try:
            if session_id in self.active_sessions:
                session_data = self.active_sessions[session_id]
                temp_dir = session_data.get('temp_dir')
                
                if temp_dir and os.path.exists(temp_dir):
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    logger.info(f"🧹 Cleaned up session {session_id} temp directory: {temp_dir}")
                
                del self.active_sessions[session_id]
                logger.info(f"🧹 Session {session_id} cleanup completed")
                
        except Exception as e:
            logger.warning(f"⚠️ Session cleanup failed for {session_id}: {e}")
    
    def get_session_info(self, session_id: str) -> Dict[str, Any]:
        """Get session information"""
        return self.active_sessions.get(session_id, {})
    
    def create_session(self, session_id: str, **kwargs) -> str:
        """Create new processing session"""
        self.active_sessions[session_id] = {
            'created_at': time.time(),
            'status': 'created',
            **kwargs
        }
        logger.info(f"📝 Created session {session_id}")
        return session_id

# Global video processor instance
video_processor = VideoProcessor()