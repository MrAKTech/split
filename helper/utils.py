import math
import time
from datetime import datetime

def humanbytes(size):
    """Convert bytes to human readable format"""
    if not size:
        return "0 B"
    power = 2**10
    n = 0
    Dic_powerN = {0: ' ', 1: 'K', 2: 'M', 3: 'G', 4: 'T'}
    while size > power:
        size /= power
        n += 1
    return str(round(size, 2)) + " " + Dic_powerN[n] + 'B'

def TimeFormatter(milliseconds: int) -> str:
    """Format time from milliseconds to readable format"""
    seconds, milliseconds = divmod(int(milliseconds), 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    days, hours = divmod(hours, 24)
    tmp = ((str(days) + "d, ") if days else "") + \
        ((str(hours) + "h, ") if hours else "") + \
        ((str(minutes) + "m, ") if minutes else "") + \
        ((str(seconds) + "s, ") if seconds else "") + \
        ((str(milliseconds) + "ms, ") if milliseconds else "")
    return tmp[:-2]

async def progress_for_pyrogram(current, total, ud_type, message, start):
    """Progress callback for pyrogram uploads/downloads"""
    now = time.time()
    diff = now - start
    if round(diff % 5.00) == 0 or current == total:
        percentage = current * 100 / total
        speed = current / diff if diff > 0 else 0
        elapsed_time = round(diff) * 1000
        time_to_completion = round((total - current) / speed) * 1000 if speed > 0 else 0
        estimated_total_time = elapsed_time + time_to_completion

        elapsed_time = TimeFormatter(milliseconds=elapsed_time)
        estimated_total_time = TimeFormatter(milliseconds=estimated_total_time)

        progress = "{0}{1}".format(
            ''.join(["■" for i in range(math.floor(percentage / 5))]),
            ''.join(["□" for i in range(20 - math.floor(percentage / 5))])
        )
        
        from config import Txt
        tmp = progress + Txt.PROGRESS_BAR.format(
            round(percentage, 2),
            humanbytes(current),
            humanbytes(total),
            humanbytes(speed),
            estimated_total_time if estimated_total_time != '' else "0 s"
        )
        try:
            await message.edit_text(f"{ud_type}\n\n{tmp}")
        except:
            pass

def get_readable_time(seconds):
    """Convert seconds to readable time format"""
    result = ""
    (days, remainder) = divmod(seconds, 86400)
    days = int(days)
    if days != 0:
        result += f"{days}d "
    (hours, remainder) = divmod(remainder, 3600)
    hours = int(hours)
    if hours != 0:
        result += f"{hours}h "
    (minutes, seconds) = divmod(remainder, 60)
    minutes = int(minutes)
    seconds = int(seconds)
    if minutes != 0:
        result += f"{minutes}m "
    if seconds != 0:
        result += f"{seconds}s"
    return result

def parse_duration(duration_str):
    """Parse duration string like '1m', '30s', '2h' to seconds"""
    import re
    match = re.match(r'^(\d+(?:\.\d+)?)([smh])$', duration_str.lower())
    if not match:
        return None
    
    value = float(match.group(1))
    unit = match.group(2)
    
    multipliers = {
        's': 1,
        'm': 60,
        'h': 3600
    }
    
    return int(value * multipliers[unit])

def validate_split_duration(duration_seconds):
    """Validate split duration against limits"""
    from config import Config
    if duration_seconds < Config.MIN_SPLIT_DURATION:
        return False, f"Minimum duration is {Config.MIN_SPLIT_DURATION} seconds"
    if duration_seconds > Config.MAX_SPLIT_DURATION:
        return False, f"Maximum duration is {Config.MAX_SPLIT_DURATION} seconds"
    return True, "Valid duration"