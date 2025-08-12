import re, os, time
id_pattern = re.compile(r'^.\d+$') 

class Config(object):
    # Pyrogram client config
    API_ID    = int(os.environ.get("API_ID", "24114337"))
    API_HASH  = os.environ.get("API_HASH", "134f81681171e101b2415630b9b2d61d")
    BOT_TOKEN = os.environ.get("BOT_TOKEN", "7835884681:AAEYyPpycxWU-siA2t6q9wVWfkW4Ru1S0s0") 

    # Database config
    # Preferred envs:
    #  - DATABASE_URL: full Mongo connection URI (e.g. mongodb+srv://...)
    #  - DATABASE_NAME: Mongo database name (e.g. split)
    # Back-compat:
    #  - DB_NAME used as SQLite file path when no Mongo URL provided
    DATABASE_URL  = os.environ.get("DATABASE_URL", "mongodb+srv://sarunachalamtech:Aruna1155@split.4mljdss.mongodb.net/?retryWrites=true&w=majority&appName=split")
    DATABASE_NAME = os.environ.get("DATABASE_NAME", "split")
    # SQLite file path (used when no Mongo URL is configured)
    DB_NAME = os.environ.get("DB_NAME", "split_bot.db")
    # Unified URL used by database layer to auto-select backend
    DB_URL  = DATABASE_URL if DATABASE_URL else os.environ.get("DB_URL", "split_bot.db")
    # Optional explicit Mongo URI (back-compat)
    MONGODB_URI = os.environ.get("MONGODB_URI", "")
 
    # Bot config
    BOT_UPTIME  = time.time()
    # START_PIC is fallback image - Primary image is user's template preview
    START_PIC   = os.environ.get("START_PIC", "https://telegra.ph/file/d5540109c52bf5b9b5ad1.jpg")
    OWNER_ID    = int(os.environ.get("OWNER_ID", "7649230487"))  # Replace with your Telegram user ID
    ADMIN       = [int(admin) if id_pattern.search(admin) else admin for admin in os.environ.get('ADMIN', '7649230487').split()]
    FORCE_SUB   = os.environ.get("FORCE_SUB", "-1002846441372") 
    LOG_CHANNEL = int(os.environ.get("LOG_CHANNEL", "-1002846441372"))
    
    # Heroku PORT configuration
    PORT = int(os.environ.get("PORT", "8080"))
    
    # Video processing limits
    MAX_DOWNLOAD_SIZE = 2 * 1024 * 1024 * 1024  # 2GB
    MAX_SPLIT_DURATION = 7200  # 2 hours in seconds
    MIN_SPLIT_DURATION = 10    # 10 seconds minimum
    
    # Web response configuration     
    WEBHOOK = bool(os.environ.get("WEBHOOK", "True"))


class Txt(object):
    # Text configuration
        
    START_TXT = """🎬 **Advanced Video Split Bot**

Hello {} 👋

🚀 **What I Can Do:**
• Split videos into custom parts (30s, 1m, 2m, etc.)
• Add custom templates (logos, texts, watermarks)
• Professional mobile format output (9:16)
• Persistent template storage
• Multiple audio track support

💡 **Quick Start:**
1. Upload any video file
2. Reply with `/s 1m` to split into 1-minute parts
3. Use buttons below to customize templates

**Bot by @YourChannel**"""
    
    HELP_TXT = """📚 **Help & Commands**

🎬 **Video Splitting:**
• `/s 30s` - Split into 30-second parts
• `/s 1m` - Split into 1-minute parts  
• `/s 2m` - Split into 2-minute parts
• `/s 5m` - Split into 5-minute parts

📝 **Template Management:**
• Use buttons to manage templates
• Add logos, texts, watermarks
• Templates save permanently

📊 **Limits:**
• Max file size: 2GB
• Max split duration: 2 hours
• Min split duration: 10 seconds

Need more help? Contact @YourChannel"""
    
    ABOUT_TXT = """🤖 **About Split Bot**

📝 Language: Python 3
📚 Library: Pyrogram 2.0
🚀 Server: Cloud Hosted
🔧 Version: 2.0.0

✨ **Features:**
• Modular architecture
• Clean code structure
• Persistent database
• Professional output
• Mobile optimized

👨‍💻 **Developer:** @YourChannel
📢 **Support:** @YourChannel"""

    PROGRESS_BAR = """
📁 **Size:** {1} | {2}
⏳️ **Done:** {0}%
🚀 **Speed:** {3}/s
⏰️ **ETA:** {4}"""