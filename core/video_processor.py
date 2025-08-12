import os
import asyncio
import tempfile
import subprocess
import json
import logging
import gc
from typing import List, Dict, Any, Optional, Callable
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger(__name__)

class VideoProcessor:
    """Core video processing functionality"""
    
    def __init__(self):
        self.ffmpeg_path = "ffmpeg"
        self.ffprobe_path = "ffprobe"
        self.temp_overlay_dir = tempfile.mkdtemp()
        # Performance optimizations
        self._video_info_cache = {}  # Cache video info to avoid redundant calls
        self._font_cache = None  # Cache loaded font to avoid repeated I/O
        self.max_concurrent_parts = 3  # Optimal for speed vs memory balance
    
    def create_text_overlay(self, text: str, canvas_width: int, canvas_height: int,
                          position: List[int], font_size: int, color: str) -> str:
        """Create a text overlay image using PIL - optimized for memory and performance"""
        try:
            # PERFORMANCE: Cache font loading to avoid repeated I/O
            font_key = f"font_{font_size}"
            if font_key not in getattr(self, '_font_cache_dict', {}):
                if not hasattr(self, '_font_cache_dict'):
                    self._font_cache_dict = {}
                try:
                    self._font_cache_dict[font_key] = ImageFont.truetype("arial.ttf", font_size)
                except:
                    try:
                        self._font_cache_dict[font_key] = ImageFont.load_default()
                    except:
                        self._font_cache_dict[font_key] = None
            
            font = self._font_cache_dict[font_key]
            
            # Get text dimensions to create minimal overlay
            if font:
                bbox = font.getbbox(text)
                text_width = bbox[2] - bbox[0] + 20  # Add padding
                text_height = bbox[3] - bbox[1] + 20  # Add padding
            else:
                text_width = len(text) * (font_size // 2) + 20
                text_height = font_size + 20
            
            # Create smaller overlay image instead of full canvas size
            overlay_width = min(text_width, canvas_width)
            overlay_height = min(text_height, canvas_height)
            overlay = Image.new('RGBA', (overlay_width, overlay_height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(overlay)
            
            # Convert color name to RGB
            color_map = {
                'white': (255, 255, 255, 255),
                'black': (0, 0, 0, 255),
                'red': (255, 0, 0, 255),
                'blue': (0, 0, 255, 255),
                'green': (0, 255, 0, 255),
                'yellow': (255, 255, 0, 255)
            }
            rgba_color = color_map.get(color.lower(), (255, 255, 255, 255))
            
            # Draw text at top-left of small overlay (it will be positioned by FFmpeg)
            if font:
                draw.text((10, 10), text, fill=rgba_color, font=font)
            else:
                draw.text((10, 10), text, fill=rgba_color)
            
            # Save to temporary file
            overlay_path = os.path.join(self.temp_overlay_dir, f"text_overlay_{hash(text)}_{position[0]}_{position[1]}.png")
            overlay.save(overlay_path, "PNG")
            
            logger.info(f"Created text overlay: {text} at {position}")
            return overlay_path
            
        except Exception as e:
            logger.error(f"Failed to create text overlay: {e}")
            return None
    
    def cleanup_temp_overlays(self):
        """Clean up temporary overlay files"""
        try:
            if os.path.exists(self.temp_overlay_dir):
                import shutil
                shutil.rmtree(self.temp_overlay_dir)
                self.temp_overlay_dir = tempfile.mkdtemp()
                logger.info("Cleaned up temporary overlay files")
        except Exception as e:
            logger.error(f"Failed to cleanup temp overlays: {e}")
    
    async def get_video_info(self, video_path: str) -> Dict[str, Any]:
        """Get detailed video information using ffprobe - ASYNC + CACHED"""
        # PERFORMANCE: Cache video info to avoid redundant calls
        if video_path in self._video_info_cache:
            logger.debug(f"Using cached video info for {video_path}")
            return self._video_info_cache[video_path]
        
        try:
            cmd = [
                self.ffprobe_path, '-v', 'quiet', '-print_format', 'json',
                '-show_format', '-show_streams', video_path
            ]
            
            # PERFORMANCE FIX: Use async subprocess instead of blocking sync call
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                raise Exception(f"ffprobe failed: {stderr.decode()}")
            
            info = json.loads(stdout.decode())
            
            # Extract video stream info
            video_stream = None
            audio_streams = []
            
            for stream in info['streams']:
                if stream['codec_type'] == 'video' and not video_stream:
                    video_stream = stream
                elif stream['codec_type'] == 'audio':
                    audio_streams.append({
                        'index': stream['index'],
                        'codec': stream.get('codec_name', 'unknown'),
                        'title': stream.get('tags', {}).get('title', f'Audio {len(audio_streams) + 1}'),
                        'language': stream.get('tags', {}).get('language', 'unknown')
                    })
            
            if not video_stream:
                raise Exception("No video stream found")
            
            video_info_result = {
                'duration': float(info['format']['duration']),
                'size': int(info['format']['size']),
                'bitrate': int(info['format'].get('bit_rate', 0)),
                'width': int(video_stream['width']),
                'height': int(video_stream['height']),
                'fps': eval(video_stream['r_frame_rate']),
                'video_codec': video_stream['codec_name'],
                'audio_streams': audio_streams,
                'has_multiple_audio': len(audio_streams) > 1
            }
            
            # PERFORMANCE: Cache the result to avoid redundant calls
            self._video_info_cache[video_path] = video_info_result
            return video_info_result
            
        except Exception as e:
            logger.error(f"Error getting video info: {e}")
            raise
    
    async def split_video_with_template(
        self, 
        video_path: str, 
        duration_seconds: int, 
        template: Dict[str, Any], 
        output_dir: str,
        audio_track: Optional[int] = None,
        progress_callback: Optional[Callable] = None
    ) -> List[str]:
        """Split video with template overlay - PERFORMANCE OPTIMIZED"""
        try:
            video_info = await self.get_video_info(video_path)
            total_duration = video_info['duration']
            total_parts = int(total_duration // duration_seconds) + (1 if total_duration % duration_seconds > 0 else 0)
            
            logger.info(f"🎬 Processing {total_parts} parts with {self.max_concurrent_parts} max concurrent")
            
            output_files = []
            
            # PERFORMANCE: Use semaphore to limit concurrent processing (avoid memory overload)
            semaphore = asyncio.Semaphore(self.max_concurrent_parts)
            
            async def process_single_part(part_num):
                async with semaphore:
                    if progress_callback:
                        await progress_callback(part_num + 1, total_parts)
                    
                    start_time = part_num * duration_seconds
                    output_path = os.path.join(output_dir, f"part_{part_num + 1:02d}.mp4")
                    
                    await self._process_video_part(
                        video_path, output_path, start_time, duration_seconds,
                        template, part_num + 1, audio_track, video_info  # Pass cached video_info
                    )
                    
                    if os.path.exists(output_path):
                        return output_path
                    return None
            
            # PERFORMANCE: Process parts concurrently (parallel where possible)
            tasks = [process_single_part(part_num) for part_num in range(total_parts)]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            
            # Collect successful results and handle exceptions
            for i, result in enumerate(results):
                if isinstance(result, Exception):
                    logger.error(f"Part {i+1} failed: {result}")
                elif result:
                    output_files.append(result)
            
            # Sort output files by part number to maintain order
            output_files.sort()
            return output_files
            
        except Exception as e:
            logger.error(f"Error splitting video: {e}")
            raise
    
    async def _process_video_part(
        self, 
        input_path: str, 
        output_path: str, 
        start_time: float, 
        duration: int,
        template: Dict[str, Any], 
        part_number: int,
        audio_track: Optional[int] = None,
        cached_video_info: Optional[Dict[str, Any]] = None  # PERFORMANCE: Accept cached video info
    ):
        """Process individual video part with canvas-based layout matching split-core"""
        try:
            logger.info(f"🎨 Starting template application - Part {part_number}, Start: {start_time:.2f}s, Duration: {duration}s")
            
            # Canvas dimensions (9:16 aspect ratio for mobile/vertical videos)
            canvas_width = 1080
            canvas_height = 1920  # 9:16 ratio for mobile/vertical layout
            
            # Calculate EQUAL areas (33.33% each)
            area_height = canvas_height // 3  # Each area gets exactly 1/3 of canvas height
            top_area_height = area_height      # Top 33.33% for header
            video_area_height = area_height    # Middle 33.33% for video
            bottom_area_height = area_height   # Bottom 33.33% for footer
            
            logger.info(f"🎨 Canvas layout - Width: {canvas_width}, Height: {canvas_height}, Areas: {area_height}px each")
            
            # Build FFmpeg command with inputs
            cmd = [self.ffmpeg_path, '-y', '-i', input_path]
            input_count = 1
            
            # Start with video trimming and scaling to fill middle area (crop instead of letterbox)
            video_filters = [
                f"[0:v]trim=start={start_time}:duration={duration},setpts=PTS-STARTPTS[trimmed]"
            ]
            current_video_label = "trimmed"
            
            # PERFORMANCE: Use cached video info to avoid redundant ffprobe call
            if cached_video_info:
                video_info = cached_video_info
            else:
                video_info = await self.get_video_info(input_path)
            video_width = video_info['width']
            video_height = video_info['height']
            
            # Calculate video scale to FILL the middle area (crop instead of letterbox)
            video_scale = max(canvas_width / video_width, video_area_height / video_height)
            scaled_video_width = int(video_width * video_scale)
            scaled_video_height = int(video_height * video_scale)
            
            # Scale and crop video to exact dimensions, then position in middle third
            video_x = 0
            video_y = top_area_height  # Position at start of middle area
            
            video_filters.append(
                f"[{current_video_label}]scale={scaled_video_width}:{scaled_video_height},"
                f"crop={canvas_width}:{video_area_height}[scaled_video]"
            )
            current_video_label = "scaled_video"
            
            # Create canvas with video positioned in center
            video_filters.append(f"[{current_video_label}]pad={canvas_width}:{canvas_height}:{video_x}:{video_y}:black[canvas]")
            current_video_label = "canvas"
            
            # Process overlays
            overlay_filters = []
            
            # Top image overlay - fill the top area (first third)
            if template.get('top_image', {}).get('enabled') and template['top_image'].get('path'):
                if os.path.exists(template['top_image']['path']):
                    logger.info(f"🖼️ Adding top image overlay")
                    cmd.extend(['-i', template['top_image']['path']])
                    
                    # Scale top image to fill the entire top area
                    scale_filter = f"[{input_count}:v]scale={canvas_width}:{top_area_height}[scaled_{input_count}]"
                    overlay_filter = f"[{current_video_label}][scaled_{input_count}]overlay=0:0[overlay_{input_count}]"
                    
                    overlay_filters.extend([scale_filter, overlay_filter])
                    current_video_label = f"overlay_{input_count}"
                    input_count += 1
            
            # Bottom image overlay - fill the bottom area (last third)
            if template.get('bottom_image', {}).get('enabled') and template['bottom_image'].get('path'):
                if os.path.exists(template['bottom_image']['path']):
                    logger.info(f"🖼️ Adding bottom image overlay")
                    cmd.extend(['-i', template['bottom_image']['path']])
                    
                    # Scale bottom image to fill the entire bottom area
                    bottom_y_position = top_area_height + video_area_height  # Start of bottom area
                    scale_filter = f"[{input_count}:v]scale={canvas_width}:{bottom_area_height}[scaled_{input_count}]"
                    overlay_filter = f"[{current_video_label}][scaled_{input_count}]overlay=0:{bottom_y_position}[overlay_{input_count}]"
                    
                    overlay_filters.extend([scale_filter, overlay_filter])
                    current_video_label = f"overlay_{input_count}"
                    input_count += 1
            
            # PERFORMANCE: Pre-filter active logos to skip missing files
            active_logos = [(k, v) for k, v in template.items() 
                           if k.startswith('logo') and v.get('enabled') and v.get('path') and os.path.exists(v['path'])]
            
            # Logo overlays (can be positioned anywhere on canvas)
            for key, logo_data in active_logos:
                logger.info(f"🏷️ Adding {key} overlay")
                cmd.extend(['-i', logo_data['path']])
                pos_x, pos_y = logo_data.get('position', [0, 0])
                size_w, size_h = logo_data.get('size', [50, 50])
                
                # Logo position is absolute on canvas
                scale_filter = f"[{input_count}:v]scale={size_w}:{size_h}[scaled_{input_count}]"
                overlay_filter = f"[{current_video_label}][scaled_{input_count}]overlay={pos_x}:{pos_y}[overlay_{input_count}]"
                
                overlay_filters.extend([scale_filter, overlay_filter])
                current_video_label = f"overlay_{input_count}"
                input_count += 1
            
            # PERFORMANCE: Pre-filter active text elements to skip empty processing
            active_texts = [(k, v) for k, v in template.items() 
                           if k.startswith('text') and v.get('enabled') and v.get('content', '').strip()]
            
            # Text overlays using PIL-generated images (positioned anywhere on canvas)
            for key, text_data in active_texts:
                pos_x, pos_y = text_data.get('position', [0, 0])
                font_size = text_data.get('font_size', 24)
                color = text_data.get('color', 'white')
                content = text_data['content']
                
                # Create text overlay image
                text_overlay_path = self.create_text_overlay(content, canvas_width, canvas_height, 
                                                           [pos_x, pos_y], font_size, color)
                if text_overlay_path:
                    logger.info(f"🔤 Adding {key} text overlay")
                    cmd.extend(['-i', text_overlay_path])
                    
                    # Add text overlay at specified position
                    overlay_filter = f"[{current_video_label}][{input_count}:v]overlay={pos_x}:{pos_y}[overlay_{input_count}]"
                    overlay_filters.append(overlay_filter)
                    current_video_label = f"overlay_{input_count}"
                    input_count += 1
            
            # Add part number if enabled
            if template.get('part_number', {}).get('enabled'):
                pos_x, pos_y = template['part_number'].get('position', [10, 10])
                font_size = template['part_number'].get('font_size', 32)
                color = template['part_number'].get('color', 'white')
                part_text = f'Part {part_number:02d}'
                
                # Create part number overlay image
                part_overlay_path = self.create_text_overlay(part_text, canvas_width, canvas_height,
                                                           [pos_x, pos_y], font_size, color)
                if part_overlay_path:
                    logger.info(f"🔢 Adding part number overlay")
                    cmd.extend(['-i', part_overlay_path])
                    
                    # Add part number overlay at specified position
                    overlay_filter = f"[{current_video_label}][{input_count}:v]overlay={pos_x}:{pos_y}[overlay_{input_count}]"
                    overlay_filters.append(overlay_filter)
                    current_video_label = f"overlay_{input_count}"
                    input_count += 1
            
            # Combine all filters
            all_filters = video_filters + overlay_filters
            final_output = f'[{current_video_label}]'
            
            # Audio handling - ensure audio doesn't exceed video duration
            # PERFORMANCE: Use already cached video_info instead of redundant call
            actual_video_duration = min(duration, video_info['duration'] - start_time)
            
            if audio_track is not None and audio_track >= 0:
                audio_filter = f"[0:a:{audio_track}]atrim=start={start_time}:end={start_time + actual_video_duration},asetpts=PTS-STARTPTS[audio]"
            else:
                audio_filter = f"[0:a]atrim=start={start_time}:end={start_time + actual_video_duration},asetpts=PTS-STARTPTS[audio]"
            
            all_filters.append(audio_filter)
            
            # Build complete filter complex
            filter_complex = ';'.join(all_filters)
            cmd.extend(['-filter_complex', filter_complex])
            cmd.extend(['-map', final_output, '-map', '[audio]'])
            
            # PERFORMANCE OPTIMIZED: Ultra-fast settings for speed
            cmd.extend([
                '-c:v', 'libx264',
                '-crf', '28',  # Higher CRF for faster encoding (slight quality trade-off)
                '-preset', 'ultrafast',  # FASTEST preset available
                '-tune', 'fastdecode',  # Optimize for faster decoding
                '-c:a', 'aac',
                '-b:a', '64k',  # Lower bitrate for faster processing
                '-movflags', '+faststart',
                '-threads', '0',  # Use all available CPU cores
                '-r', '25',  # Match original video FPS
                '-shortest',  # Stop encoding when shortest input ends
                '-avoid_negative_ts', 'make_zero',
                '-fflags', '+genpts+fastseek',  # Enable fast seeking
                '-max_muxing_queue_size', '1024',  # Prevent buffer issues
                output_path
            ])
            
            logger.info(f"🎬 Executing FFmpeg command for part {part_number}")
            
            # Execute command
            process = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE
            )
            
            stdout, stderr = await process.communicate()
            
            if process.returncode != 0:
                error_msg = stderr.decode() if stderr else "Unknown error"
                logger.error(f"FFmpeg error: {error_msg}")
                raise Exception(f"Video processing failed: {error_msg}")
            
            logger.info(f"✅ Part {part_number} processed successfully")
            
            # Clean up temporary overlay files for this part
            self.cleanup_temp_overlays()
            
            # Force garbage collection to free memory
            gc.collect()
                
        except Exception as e:
            logger.error(f"Error processing video part: {e}")
            # Clean up on error too
            self.cleanup_temp_overlays()
            gc.collect()  # Free memory on error
            raise