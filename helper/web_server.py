from aiohttp import web
from config import Config
import logging
import os

logger = logging.getLogger(__name__)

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
    app.router.add_post("/", health_check)  # Handle webhook requests
    
    runner = web.AppRunner(app)
    await runner.setup()
    
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    logger.info(f"✅ Web server started successfully on port {port}")
    return runner

async def web_server():
    """Legacy compatibility function"""
    return await start_web_server()