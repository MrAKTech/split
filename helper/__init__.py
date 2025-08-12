"""
Helper modules initialization
"""
import os

# Ensure required directories exist
os.makedirs("user_uploads", exist_ok=True)
os.makedirs("template_previews", exist_ok=True)
os.makedirs("data", exist_ok=True)