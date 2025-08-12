#!/usr/bin/env python3
"""
Start plugin - Simple implementation without conflicts
"""

from pyrogram import Client, filters
from pyrogram.types import Message
import logging

logger = logging.getLogger(__name__)

# This plugin is kept minimal to avoid conflicts with main bot.py
# All actual /start functionality is handled in bot.py