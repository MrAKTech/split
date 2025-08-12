"""
Color selection system for text elements
Based on split-core reference implementation
"""

class ColorSystem:
    """Color management utilities for text styling"""
    
    # Color mapping with emoji indicators
    COLOR_OPTIONS = {
        'white': {'rgb': (255, 255, 255), 'hex': '#FFFFFF', 'emoji': '⚪'},
        'black': {'rgb': (0, 0, 0), 'hex': '#000000', 'emoji': '⚫'},
        'red': {'rgb': (255, 0, 0), 'hex': '#FF0000', 'emoji': '🔴'},
        'blue': {'rgb': (0, 0, 255), 'hex': '#0000FF', 'emoji': '🔵'},
        'yellow': {'rgb': (255, 255, 0), 'hex': '#FFFF00', 'emoji': '🟡'},
        'green': {'rgb': (0, 255, 0), 'hex': '#00FF00', 'emoji': '🟢'},
        'orange': {'rgb': (255, 165, 0), 'hex': '#FFA500', 'emoji': '🟠'},
        'purple': {'rgb': (128, 0, 128), 'hex': '#800080', 'emoji': '🟣'},
        'pink': {'rgb': (255, 192, 203), 'hex': '#FFC0CB', 'emoji': '🩷'},
        'cyan': {'rgb': (0, 255, 255), 'hex': '#00FFFF', 'emoji': '🔷'},
        'gold': {'rgb': (255, 215, 0), 'hex': '#FFD700', 'emoji': '🟨'},
        'silver': {'rgb': (192, 192, 192), 'hex': '#C0C0C0', 'emoji': '⚪'}
    }
    
    @staticmethod
    def get_color_rgb(color_name: str) -> tuple:
        """Get RGB tuple for color name"""
        if color_name in ColorSystem.COLOR_OPTIONS:
            return ColorSystem.COLOR_OPTIONS[color_name]['rgb']
        elif color_name.startswith('#'):
            # Convert hex to RGB
            color = color_name[1:]
            if len(color) == 6:
                try:
                    return tuple(int(color[i:i+2], 16) for i in (0, 2, 4))
                except ValueError:
                    return (255, 255, 255)  # Default to white
        return (255, 255, 255)  # Default to white
    
    @staticmethod
    def get_color_hex(color_name: str) -> str:
        """Get hex color code for color name"""
        if color_name in ColorSystem.COLOR_OPTIONS:
            return ColorSystem.COLOR_OPTIONS[color_name]['hex']
        elif color_name.startswith('#'):
            return color_name
        return '#FFFFFF'  # Default to white
    
    @staticmethod
    def get_outline_color(color_name: str) -> str:
        """Get contrasting outline color for better text visibility"""
        # For light colors, use black outline
        light_colors = ['white', 'yellow', 'cyan', 'gold', 'silver', 'pink']
        if color_name in light_colors:
            return 'black'
        else:
            return 'white'
    
    @staticmethod
    def get_available_colors() -> list:
        """Get list of available color names"""
        return list(ColorSystem.COLOR_OPTIONS.keys())
    
    @staticmethod
    def get_color_emoji(color_name: str) -> str:
        """Get emoji for color"""
        if color_name in ColorSystem.COLOR_OPTIONS:
            return ColorSystem.COLOR_OPTIONS[color_name]['emoji']
        return '🎨'
    
    @staticmethod
    def get_color_display_name(color_name: str) -> str:
        """Get display name for color with emoji"""
        emoji = ColorSystem.get_color_emoji(color_name)
        return f"{emoji} {color_name.capitalize()}"