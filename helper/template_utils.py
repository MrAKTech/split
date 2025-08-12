import os
import logging

logger = logging.getLogger(__name__)

async def get_template_description(template: dict) -> str:
    """Generate description of current template"""
    try:
        active_elements = []
        
        # Check top/bottom images
        if template.get('top_image', {}).get('enabled'):
            active_elements.append("✅ Top Image")
        else:
            active_elements.append("❌ Top Image")
            
        if template.get('bottom_image', {}).get('enabled'):
            active_elements.append("✅ Bottom Image") 
        else:
            active_elements.append("❌ Bottom Image")
        
        # Count logos
        logo_count = sum(1 for k, v in template.items() 
                        if k.startswith('logo') and v.get('enabled') and v.get('path') and os.path.exists(v['path']))
        if logo_count > 0:
            active_elements.append(f"✅ {logo_count} Logo(s)")
        else:
            active_elements.append("❌ No Logos")
        
        # Count texts
        text_count = sum(1 for k, v in template.items() 
                        if k.startswith('text') and v.get('enabled') and v.get('content'))
        if text_count > 0:
            active_elements.append(f"✅ {text_count} Text(s)")
        else:
            active_elements.append("❌ No Texts")
        
        # Part numbers
        if template.get('part_number', {}).get('enabled'):
            active_elements.append("✅ Part Numbers")
        else:
            active_elements.append("❌ Part Numbers")
        
        # Format description
        if len(active_elements) <= 3:
            description = " • ".join(active_elements)
        else:
            description = "\n".join([f"• {element}" for element in active_elements])
        
        return description
        
    except Exception as e:
        logger.error(f"Error generating template description: {e}")
        return "• Default template (no customizations)"