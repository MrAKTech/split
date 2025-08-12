#!/usr/bin/env python3
"""
Template preview image generation system - Split-fail style
Creates visual preview images of user templates exactly like split-fail project
"""

import os
import logging
from PIL import Image, ImageDraw, ImageFont
from typing import Dict, Any, Tuple, Optional
import asyncio
from helper.font_styles_complete import FontStyles
from helper.color_system import ColorSystem
from helper.font_loader import get_font as load_shared_font, get_last_font_path

logger = logging.getLogger(__name__)

class TemplatePreviewGenerator:
    """Generate preview images for video templates - Split-fail style"""
    
    def __init__(self):
        self.preview_dir = "template_previews"
        self.preview_width = 540   # 9:16 aspect ratio width (1080/2 for preview)
        self.preview_height = 960  # 9:16 aspect ratio height (1920/2 for preview)
        self.background_color = (30, 30, 30)  # Dark background like split-fail
        
        # Canvas layout matching split-fail (scaled down for preview)
        self.area_height = self.preview_height // 3  # Each area gets 1/3
        self.top_area_height = self.area_height      # Top 33.33%
        self.video_area_height = self.area_height    # Middle 33.33%
        self.bottom_area_height = self.area_height   # Bottom 33.33%
        
        self.ensure_preview_directory()
    
    def ensure_preview_directory(self):
        """Ensure preview directory exists"""
        try:
            if not os.path.exists(self.preview_dir):
                os.makedirs(self.preview_dir)
                logger.info(f"Created preview directory: {self.preview_dir}")
        except Exception as e:
            logger.error(f"Failed to create preview directory: {e}")
    
    def get_preview_path(self, user_id: int) -> str:
        """Get preview image path for user"""
        return os.path.join(self.preview_dir, f"template_preview_{user_id}.png")
    
    def load_default_font(self, size: int = 24):
        """Load a font with wide Unicode coverage to avoid tofu boxes"""
        try:
            font = load_shared_font(size)
            fpath = get_last_font_path()
            if fpath:
                logger.info(f"Successfully loaded font: {fpath} with size {size}")
            return font
        except Exception as e:
            logger.warning(f"Font loading failed, using default: {e}")
            return ImageFont.load_default()
    
    def draw_template_element(self, draw: ImageDraw.Draw, element_type: str, 
                            element_data: Dict[str, Any], preview_size: Tuple[int, int]):
        """Draw a single template element on the preview"""
        
        if not element_data.get('enabled', False):
            return
        
        preview_width, preview_height = preview_size
        
        try:
            if element_type in ['top_image', 'bottom_image']:
                self.draw_image_placeholder(draw, element_type, element_data, preview_size)
            elif element_type in ['logo', 'logo2', 'logo3']:
                self.draw_logo_placeholder(draw, element_type, element_data, preview_size)
            elif element_type in ['text', 'text2', 'text3']:
                self.draw_text_element(draw, element_type, element_data, preview_size)
            elif element_type == 'part_number':
                self.draw_part_number(draw, element_data, preview_size)
                
        except Exception as e:
            logger.warning(f"Failed to draw {element_type}: {e}")
    
    def draw_image_placeholder(self, draw: ImageDraw.Draw, element_type: str,
                             element_data: Dict[str, Any], preview_size: Tuple[int, int]):
        """Draw actual user image or placeholder matching canvas layout"""
        preview_width, preview_height = preview_size
        
        # Check if user has actual image
        image_path = element_data.get('path')
        has_image = element_data.get('enabled', False) and image_path and os.path.exists(image_path)
        
        if element_type == 'top_image':
            # Top image fills entire top area (first third)
            x, y = 0, 0
            w, h = preview_width, self.top_area_height
            area_name = "TOP IMAGE"
        elif element_type == 'bottom_image':
            # Bottom image fills entire bottom area (last third)
            x, y = 0, self.top_area_height + self.video_area_height
            w, h = preview_width, self.bottom_area_height
            area_name = "BOTTOM IMAGE"
        else:
            return
        
        if has_image:
            # Load and display actual user image
            self.draw_actual_image(element_type, image_path, x, y, w, h)
        else:
            # Draw placeholder area
            color = (100, 150, 255) if element_type == 'top_image' else (255, 150, 100)
            draw.rectangle([x, y, x + w, y + h], fill=(60, 60, 60), outline=color, width=2)
            
            # Draw label
            font = self.load_default_font(14)
            label = f"NO {area_name} SET"
            text_w, text_h = draw.textbbox((0, 0), label, font=font)[2:4]
            text_x = x + (w - text_w) // 2
            text_y = y + (h - text_h) // 2
            draw.text((text_x, text_y), label, fill=(150, 150, 150), font=font)
    
    def draw_actual_image(self, element_type: str, image_path: str, x: int, y: int, w: int, h: int):
        """Draw actual user image in the preview"""
        try:
            # Get the current image being worked on
            if hasattr(self, '_current_preview_img'):
                with Image.open(image_path) as user_image:
                    # Convert to RGBA for transparency support
                    if user_image.mode != 'RGBA':
                        user_image = user_image.convert('RGBA')
                    
                    # Resize image to fill the area exactly like split-fail
                    resized_image = user_image.resize((w, h), Image.Resampling.LANCZOS)
                    
                    # Paste the image onto the preview
                    self._current_preview_img.paste(resized_image, (x, y), 
                                                   resized_image if resized_image.mode == 'RGBA' else None)
                    
                    logger.info(f"✅ Added actual {element_type}: {w}x{h} at ({x}, {y})")
        except Exception as e:
            logger.error(f"❌ Error loading {element_type} image {image_path}: {e}")
            # Fall back to placeholder if image loading fails
            draw = ImageDraw.Draw(self._current_preview_img)
            color = (255, 0, 0)  # Red for error
            draw.rectangle([x, y, x + w, y + h], fill=(60, 30, 30), outline=color, width=2)
            
            font = self.load_default_font(12)
            label = f"{element_type.upper()} ERROR"
            text_w, text_h = draw.textbbox((0, 0), label, font=font)[2:4]
            text_x = x + (w - text_w) // 2
            text_y = y + (h - text_h) // 2
            draw.text((text_x, text_y), label, fill=color, font=font)
    
    def draw_logo_placeholder(self, draw: ImageDraw.Draw, element_type: str,
                            element_data: Dict[str, Any], preview_size: Tuple[int, int]):
        """Draw actual logo image or placeholder"""
        preview_width, preview_height = preview_size
        
        # Check if user has actual logo image
        image_path = element_data.get('path')
        has_image = element_data.get('enabled', False) and image_path and os.path.exists(image_path)
        
        # Get position and size - scale from canvas coordinates (1080x1920) to preview (540x960)
        pos = element_data.get('position', [0, 0])
        size = element_data.get('size', [50, 50])
        
        # Scale coordinates for preview (half the canvas size)
        x = int((pos[0] / 1080) * preview_width)
        y = int((pos[1] / 1920) * preview_height)
        w = int((size[0] / 1080) * preview_width)
        h = int((size[1] / 1920) * preview_height)
        
        if has_image and hasattr(self, '_current_preview_img'):
            # Load and display actual user logo
            try:
                with Image.open(image_path) as logo_image:
                    # Convert to RGBA for transparency support
                    if logo_image.mode != 'RGBA':
                        logo_image = logo_image.convert('RGBA')
                    
                    # Resize logo to specified size
                    resized_logo = logo_image.resize((w, h), Image.Resampling.LANCZOS)
                    
                    # Paste the logo onto the preview
                    self._current_preview_img.paste(resized_logo, (x, y), 
                                                   resized_logo if resized_logo.mode == 'RGBA' else None)
                    
                    logger.info(f"✅ Added actual {element_type}: {w}x{h} at ({x}, {y})")
            except Exception as e:
                logger.error(f"❌ Error loading {element_type} image {image_path}: {e}")
                # Fall back to placeholder
                self.draw_logo_placeholder_shape(draw, element_type, x, y, w, h, error=True)
        else:
            # Draw placeholder shape
            self.draw_logo_placeholder_shape(draw, element_type, x, y, w, h)
    
    def draw_logo_placeholder_shape(self, draw: ImageDraw.Draw, element_type: str, 
                                   x: int, y: int, w: int, h: int, error: bool = False):
        """Draw placeholder shape for logo"""
        if error:
            color = (255, 0, 0)  # Red for error
            fill_color = (60, 30, 30)
        else:
            colors = {'logo': (255, 255, 100), 'logo2': (100, 255, 255), 'logo3': (255, 100, 255)}
            color = colors.get(element_type, (255, 255, 255))
            fill_color = (40, 40, 40)
        
        center_x = x + w // 2
        center_y = y + h // 2
        radius = min(w, h) // 2
        
        # Draw circle background
        draw.ellipse([center_x - radius, center_y - radius, 
                     center_x + radius, center_y + radius], 
                    fill=fill_color, outline=color, width=2)
        
        # Draw label
        font = self.load_default_font(10)
        if error:
            label = "ERROR"
        else:
            labels = {'logo': 'LOGO1', 'logo2': 'LOGO2', 'logo3': 'LOGO3'}
            label = labels.get(element_type, 'LOGO')
        
        text_w, text_h = draw.textbbox((0, 0), label, font=font)[2:4]
        draw.text((center_x - text_w // 2, center_y - text_h // 2), 
                 label, fill=color, font=font)
    
    def draw_text_element(self, draw: ImageDraw.Draw, element_type: str,
                         element_data: Dict[str, Any], preview_size: Tuple[int, int]):
        """Draw text element with canvas coordinates and font styling"""
        preview_width, preview_height = preview_size
        
        # Get text properties
        content = element_data.get('content', 'Sample Text')
        pos = element_data.get('position', [0, 0])
        font_size = element_data.get('font_size', 24)
        color_str = element_data.get('color', 'white')
        font_style = element_data.get('font_style', 'normal')
        enabled = element_data.get('enabled', False)
        
        logger.info(f"Text element {element_type}: content='{content}', enabled={enabled}, font_size={font_size}, pos={pos}, style={font_style}")
        
        # Check if there's actually content to display
        if not content or content.strip() == '':
            logger.warning(f"Text element {element_type} has no content to display!")
            content = f"Sample Text {element_type.upper()}"  # Fallback for preview
        
        # Apply font style transformation
        styled_content = FontStyles.apply_style(content, font_style)
        
        # Scale position for preview (canvas is 1080x1920, preview is 540x960)
        x = int((pos[0] / 1080) * preview_width)
        y = int((pos[1] / 1920) * preview_height)
        
        # Use actual font size in preview - no scaling
        # User wants to see the exact font size they specified
        scaled_font_size = max(8, min(200, font_size))  # Use actual font size with reasonable limits
        logger.info(f"Text element {element_type}: original font_size={font_size}, scaled={scaled_font_size}, final_content='{styled_content}'")
        logger.info(f"Position after scaling: x={x}, y={y} (from canvas pos={pos})")
        
        # Convert color string to RGB using ColorSystem
        color = ColorSystem.get_color_rgb(color_str)
        
        # Load font
        font = self.load_default_font(scaled_font_size)
        logger.info(f"Font loaded for size {scaled_font_size}: {type(font)}")
        
        # Draw text with outline for better visibility (like split-fail)
        text_w, text_h = draw.textbbox((0, 0), styled_content, font=font)[2:4]
        
        # Get contrasting outline color using ColorSystem
        outline_color = ColorSystem.get_color_rgb(ColorSystem.get_outline_color(color_str))
        for dx, dy in [(-1,-1), (-1,1), (1,-1), (1,1)]:
            draw.text((x+dx, y+dy), styled_content, font=font, fill=outline_color)
        
        # Draw main text
        draw.text((x, y), styled_content, fill=color, font=font)
    
    def draw_part_number(self, draw: ImageDraw.Draw, element_data: Dict[str, Any], 
                        preview_size: Tuple[int, int]):
        """Draw part number placeholder with canvas coordinates and font styling"""
        preview_width, preview_height = preview_size
        
        pos = element_data.get('position', [10, 10])
        font_size = element_data.get('font_size', 32)
        color_str = element_data.get('color', 'white')
        font_style = element_data.get('font_style', 'normal')
        
        # Scale for preview (canvas is 1080x1920, preview is 540x960)
        x = int((pos[0] / 1080) * preview_width)
        y = int((pos[1] / 1920) * preview_height)
        
        # Use actual font size in preview - no scaling
        # User wants to see the exact font size they specified
        scaled_font_size = max(8, min(200, font_size))  # Use actual font size with reasonable limits
        logger.info(f"Part number: original font_size={font_size}, scaled={scaled_font_size}, style={font_style}")
        
        # Convert color string to RGB using ColorSystem
        color = ColorSystem.get_color_rgb(color_str)
        font = self.load_default_font(scaled_font_size)
        
        # Sample part number text with font styling
        part_text = "Part 1 of 5"
        styled_part_text = FontStyles.apply_style(part_text, font_style)
        
        # Get contrasting outline color using ColorSystem
        outline_color = ColorSystem.get_color_rgb(ColorSystem.get_outline_color(color_str))
        for dx, dy in [(-1,-1), (-1,1), (1,-1), (1,1)]:
            draw.text((x+dx, y+dy), styled_part_text, font=font, fill=outline_color)
        
        draw.text((x, y), styled_part_text, fill=color, font=font)
    
    def parse_color(self, color_str: str) -> Tuple[int, int, int]:
        """Parse color string to RGB tuple"""
        try:
            if color_str.startswith('#'):
                # Hex color
                hex_color = color_str.lstrip('#')
                if len(hex_color) == 6:
                    return tuple(int(hex_color[i:i+2], 16) for i in (0, 2, 4))
            elif color_str.lower() in ['white', 'w']:
                return (255, 255, 255)
            elif color_str.lower() in ['black', 'b']:
                return (0, 0, 0)
            elif color_str.lower() in ['red', 'r']:
                return (255, 0, 0)
            elif color_str.lower() in ['green', 'g']:
                return (0, 255, 0)
            elif color_str.lower() in ['blue', 'bl']:
                return (0, 0, 255)
            else:
                return (255, 255, 255)  # Default to white
        except:
            return (255, 255, 255)  # Fallback to white
    
    async def generate_preview(self, user_id: int, template: Dict[str, Any]) -> Optional[str]:
        """Generate template preview image matching split-fail canvas layout"""
        try:
            # Create new image with dark background
            img = Image.new('RGB', (self.preview_width, self.preview_height), 
                           self.background_color)
            draw = ImageDraw.Draw(img)
            
            # Store reference for image drawing functions
            self._current_preview_img = img
            
            # Draw title
            title_font = self.load_default_font(24)
            title = f"Template Preview - User {user_id}"
            title_w, title_h = draw.textbbox((0, 0), title, font=title_font)[2:4]
            title_x = (self.preview_width - title_w) // 2
            draw.text((title_x, 20), title, fill=(255, 255, 255), font=title_font)
            
            # First draw the video area (middle third)
            video_area_y = self.top_area_height
            draw.rectangle([0, video_area_y, self.preview_width, video_area_y + self.video_area_height], 
                          fill=(60, 60, 60), outline=(120, 120, 120), width=2)
            
            # Add video area label
            video_font = self.load_default_font(18)
            video_label = "VIDEO CONTENT AREA"
            video_text_w, video_text_h = draw.textbbox((0, 0), video_label, font=video_font)[2:4]
            video_text_x = (self.preview_width - video_text_w) // 2
            video_text_y = video_area_y + (self.video_area_height - video_text_h) // 2
            draw.text((video_text_x, video_text_y), video_label, fill=(200, 200, 200), font=video_font)
            
            # Draw template elements
            element_order = ['top_image', 'bottom_image', 'logo', 'logo2', 'logo3',
                           'text', 'text2', 'text3', 'part_number']
            
            for element_type in element_order:
                if element_type in template:
                    self.draw_template_element(
                        draw, element_type, template[element_type],
                        (self.preview_width, self.preview_height)
                    )
            
            # Draw preview frame
            draw.rectangle([0, 0, self.preview_width - 1, self.preview_height - 1], 
                          outline=(100, 100, 100), width=2)
            
            # Add preview info at bottom
            info_font = self.load_default_font(12)
            info_text = "Preview - Actual video will use your uploaded images and settings"
            info_w, info_h = draw.textbbox((0, 0), info_text, font=info_font)[2:4]
            info_x = (self.preview_width - info_w) // 2
            draw.text((info_x, self.preview_height - 30), info_text, 
                     fill=(150, 150, 150), font=info_font)
            
            # Save preview image
            preview_path = self.get_preview_path(user_id)
            img.save(preview_path, 'PNG', quality=85)
            
            # Clear reference
            if hasattr(self, '_current_preview_img'):
                delattr(self, '_current_preview_img')
            
            logger.info(f"Generated template preview for user {user_id}: {preview_path}")
            return preview_path
            
        except Exception as e:
            logger.error(f"Failed to generate template preview for user {user_id}: {e}")
            return None
    
    def cleanup_old_previews(self, max_age_hours: int = 24):
        """Clean up old preview files"""
        try:
            import time
            current_time = time.time()
            max_age_seconds = max_age_hours * 3600
            
            if not os.path.exists(self.preview_dir):
                return
            
            cleaned_count = 0
            for filename in os.listdir(self.preview_dir):
                if filename.startswith('template_preview_') and filename.endswith('.png'):
                    file_path = os.path.join(self.preview_dir, filename)
                    file_age = current_time - os.path.getmtime(file_path)
                    
                    if file_age > max_age_seconds:
                        os.remove(file_path)
                        cleaned_count += 1
            
            if cleaned_count > 0:
                logger.info(f"Cleaned up {cleaned_count} old preview files")
                
        except Exception as e:
            logger.error(f"Preview cleanup failed: {e}")