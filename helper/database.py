#!/usr/bin/env python3
"""
Database Manager with SQLite and MongoDB backends
Auto-selects backend based on DATABASE_URL/MONGODB_URI
"""

import sqlite3
import json
import logging
import os
from typing import Dict, Any, List, Tuple
from datetime import datetime
from config import Config

# Lazy import pymongo only if Mongo URI is configured
MONGO_URI = os.environ.get("MONGODB_URI") or (Config.DB_URL if isinstance(Config.DB_URL, str) and Config.DB_URL.startswith("mongodb") else None)
try:
    if MONGO_URI:
        from pymongo import MongoClient
        from pymongo.collection import Collection
except Exception:
    MongoClient = None  # type: ignore

logger = logging.getLogger(__name__)

class TemplateSchemaMixin:
    """Shared schema helpers for both backends"""
    
    def _default_template(self) -> Dict[str, Any]:
        """Return the canonical default template schema."""
        return {
            'top_image':    {'enabled': False, 'path': None, 'file_id': None, 'position': [0, 0], 'size': [100, 100]},
            'bottom_image': {'enabled': False, 'path': None, 'file_id': None, 'position': [0, 0], 'size': [100, 100]},
            'logo':  {'enabled': False, 'path': None, 'file_id': None, 'position': [0, 0],   'size': [50, 50]},
            'logo2': {'enabled': False, 'path': None, 'file_id': None, 'position': [100, 0], 'size': [50, 50]},
            'logo3': {'enabled': False, 'path': None, 'file_id': None, 'position': [200, 0], 'size': [50, 50]},
            'text':  {'enabled': False, 'content': '', 'position': [0, 0],   'font_size': 24, 'color': 'white', 'font_style': 'normal'},
            'text2': {'enabled': False, 'content': '', 'position': [0, 50],  'font_size': 24, 'color': 'white', 'font_style': 'normal'},
            'text3': {'enabled': False, 'content': '', 'position': [0, 100], 'font_size': 24, 'color': 'white', 'font_style': 'normal'},
            'part_number': {'enabled': True, 'position': [10, 10], 'font_size': 32, 'color': 'white', 'font_style': 'normal'}
        }

    def _merge_template_schema(self, tpl: Dict[str, Any]) -> Tuple[Dict[str, Any], bool]:
        """Merge missing keys/fields from default schema into an existing template.
        Returns (template, updated_flag).
        """
        defaults = self._default_template()
        updated = False

        # Ensure top-level keys exist
        for key, def_val in defaults.items():
            if key not in tpl or not isinstance(tpl.get(key), dict):
                tpl[key] = def_val.copy()
                updated = True
            else:
                # Ensure required sub-keys exist for each element
                for sub_k, sub_v in def_val.items():
                    if sub_k not in tpl[key]:
                        tpl[key][sub_k] = sub_v
                        updated = True

        # Backward compatibility: some old templates may use 'part' instead of 'part_number'
        if 'part' in tpl and 'part_number' not in tpl:
            tpl['part_number'] = tpl.pop('part')
            for sub_k, sub_v in defaults['part_number'].items():
                tpl['part_number'].setdefault(sub_k, sub_v)
            updated = True

        # Guarantee boolean enabled flags and file_id fields
        keys_all = ['top_image', 'bottom_image', 'logo', 'logo2', 'logo3', 'text', 'text2', 'text3', 'part_number']
        for k in keys_all:
            if 'enabled' not in tpl[k]:
                tpl[k]['enabled'] = defaults[k]['enabled']
                updated = True
            if k in ['top_image', 'bottom_image', 'logo', 'logo2', 'logo3'] and 'file_id' not in tpl[k]:
                tpl[k]['file_id'] = None
                updated = True

        # Ensure positions are within canvas bounds (basic clamp)
        def clamp_pos(pos):
            try:
                x, y = int(pos[0]), int(pos[1])
                return [max(0, min(1080, x)), max(0, min(1920, y))]
            except Exception:
                return [0, 0]

        for k in ['text', 'text2', 'text3', 'part_number']:
            tpl[k]['position'] = clamp_pos(tpl[k].get('position', defaults[k]['position']))

        return tpl, updated

class Database(TemplateSchemaMixin):
    """SQLite database manager with sync support for Heroku"""
    
    def __init__(self, db_path: str = None):
        self.db_path = db_path or Config.DB_URL or "split_bot.db"
        self.init_database()

    # -------------------------
    # Template schema utilities are inherited from TemplateSchemaMixin
    # -------------------------
    
    def init_database(self):
        """Initialize SQLite database and tables"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                
                # Create users table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS users (
                        user_id INTEGER PRIMARY KEY,
                        username TEXT,
                        first_name TEXT,
                        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                # Create templates table
                cursor.execute('''
                    CREATE TABLE IF NOT EXISTS templates (
                        user_id INTEGER PRIMARY KEY,
                        template_data TEXT,
                        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    )
                ''')
                
                conn.commit()
            logger.info("✅ SQLite database initialized successfully")
        except Exception as e:
            logger.error(f"❌ SQLite initialization failed: {e}")
            raise
    
    async def test_connection(self):
        """Test SQLite connection"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1")
                cursor.fetchone()
            logger.info("✅ SQLite connection test successful")
            return True
        except Exception as e:
            logger.error(f"❌ SQLite connection test failed: {e}")
            return False
    
    async def add_user(self, user_id: int, username: str, first_name: str):
        """Add or update user in SQLite"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO users (user_id, username, first_name)
                    VALUES (?, ?, ?)
                ''', (user_id, username, first_name))
                conn.commit()
            logger.info(f"User {user_id} added/updated in SQLite")
        except Exception as e:
            logger.error(f"Error adding user {user_id}: {e}")
            raise
    
    async def is_user_exist(self, user_id: int) -> bool:
        """Check if user exists in SQLite"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,))
                return cursor.fetchone() is not None
        except Exception as e:
            logger.error(f"Error checking user existence {user_id}: {e}")
            return False
    
    def is_user_exist_sync(self, user_id: int) -> bool:
        """Synchronous version for backward compatibility"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT 1 FROM users WHERE user_id = ?", (user_id,))
                return cursor.fetchone() is not None
        except Exception as e:
            logger.error(f"Sync user check failed: {e}")
            return False
    
    async def get_template(self, user_id: int) -> Dict[str, Any]:
        """Get user template from SQLite"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT template_data FROM templates WHERE user_id = ?", (user_id,))
                result = cursor.fetchone()
                
                if result and result[0]:
                    tpl = json.loads(result[0])
                    # Merge missing keys/fields for backward compatibility
                    tpl, updated = self._merge_template_schema(tpl)
                    if updated:
                        # Persist the merged schema
                        await self.save_template(user_id, tpl)
                    return tpl
                else:
                    # Return default template with support for 3 logos and 3 texts
                    default_template = self._default_template()
                    await self.save_template(user_id, default_template)
                    return default_template
        except Exception as e:
            logger.error(f"Error getting template for user {user_id}: {e}")
            # Return default template on error
            return self._default_template()
    
    def get_template_sync(self, user_id: int) -> Dict[str, Any]:
        """Synchronous version for backward compatibility"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT template_data FROM templates WHERE user_id = ?", (user_id,))
                result = cursor.fetchone()
                
                if result and result[0]:
                    tpl = json.loads(result[0])
                    tpl, updated = self._merge_template_schema(tpl)
                    if updated:
                        self.save_template_sync(user_id, tpl)
                    return tpl
        except Exception as e:
            logger.error(f"Error in sync template get: {e}")
        
        # Return default template
        default_template = self._default_template()
        # Save default template to database
        self.save_template_sync(user_id, default_template)
        return default_template
    
    async def save_template(self, user_id: int, template_data: Dict[str, Any]):
        """Save user template to SQLite"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO templates (user_id, template_data, updated_at)
                    VALUES (?, ?, ?)
                ''', (user_id, json.dumps(template_data), datetime.utcnow().isoformat()))
                conn.commit()
            logger.info(f"Template saved for user {user_id}")
        except Exception as e:
            logger.error(f"Error saving template for user {user_id}: {e}")
            raise
    
    def save_template_sync(self, user_id: int, template_data: Dict[str, Any]):
        """Synchronous version for backward compatibility"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO templates (user_id, template_data, updated_at)
                    VALUES (?, ?, ?)
                ''', (user_id, json.dumps(template_data), datetime.utcnow().isoformat()))
                conn.commit()
            logger.info(f"Template saved (sync) for user {user_id}")
        except Exception as e:
            logger.error(f"Error in sync template save: {e}")

    def get_all_templates_sync(self) -> List[Dict[str, Any]]:
        """Return all existing templates from SQLite as a list of dicts with user_id and template_data."""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT user_id, template_data FROM templates")
                rows = cursor.fetchall()
                results: List[Dict[str, Any]] = []
                for user_id, tpl_json in rows:
                    try:
                        tpl = json.loads(tpl_json) if tpl_json else {}
                    except Exception:
                        tpl = {}
                    results.append({"user_id": user_id, "template_data": tpl})
                return results
        except Exception as e:
            logger.error(f"Error reading all templates: {e}")
            return []
    
    async def get_user(self, user_id: int) -> Dict[str, Any]:
        """Get single user data from SQLite"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT user_id, username, first_name, created_at FROM users WHERE user_id = ?", (user_id,))
                result = cursor.fetchone()
                
                if result:
                    return {
                        '_id': result[0],
                        'user_id': result[0],
                        'username': result[1],
                        'first_name': result[2],
                        'created_at': result[3]
                    }
                return None
        except Exception as e:
            logger.error(f"Error getting user {user_id}: {e}")
            return None
    
    async def get_all_users(self) -> List[Dict[str, Any]]:
        """Get all users from SQLite"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT user_id, username, first_name, created_at FROM users")
                results = cursor.fetchall()
                
                users = []
                for result in results:
                    users.append({
                        '_id': result[0],
                        'user_id': result[0],
                        'username': result[1],
                        'first_name': result[2],
                        'created_at': result[3]
                    })
                return users
        except Exception as e:
            logger.error(f"Error getting all users: {e}")
            return []
    
    def get_all_users_sync(self) -> List[Dict[str, Any]]:
        """Synchronous version for backward compatibility"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT user_id, username, first_name, created_at FROM users")
                results = cursor.fetchall()
                
                users = []
                for result in results:
                    users.append({
                        '_id': result[0],
                        'user_id': result[0],
                        'username': result[1],
                        'first_name': result[2],
                        'created_at': result[3]
                    })
                return users
        except Exception as e:
            logger.error(f"Error in sync get all users: {e}")
            return []
    
    async def total_users_count(self) -> int:
        """Get total user count from SQLite"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT COUNT(*) FROM users")
                result = cursor.fetchone()
                return result[0] if result else 0
        except Exception as e:
            logger.error(f"Error getting user count: {e}")
            return 0
    
    # Synchronous compatibility methods for existing code
    def add_user_sync(self, user_id: int, username: str, first_name: str):
        """Synchronous version"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute('''
                    INSERT OR REPLACE INTO users (user_id, username, first_name)
                    VALUES (?, ?, ?)
                ''', (user_id, username, first_name))
                conn.commit()
            logger.info(f"User {user_id} added/updated (sync)")
        except Exception as e:
            logger.error(f"Error in sync user add: {e}")
    
    def close_connection(self):
        """Close SQLite connection (not needed for SQLite)"""
        logger.info("SQLite connection handled per operation")

# Create database instance with compatibility layer
class MongoDatabase(TemplateSchemaMixin):
    """MongoDB database manager with sync API matching SQLite Database"""

    def __init__(self, mongo_uri: str = None, db_name: str = None):
        if not MongoClient:
            raise RuntimeError("pymongo not installed; cannot use MongoDB backend")
        self.mongo_uri = mongo_uri or os.environ.get("MONGODB_URI") or Config.DB_URL
        # Prefer DATABASE_NAME from Config/env, fallback to MONGO_DB_NAME, then default
        self.db_name = (
            db_name
            or os.environ.get("DATABASE_NAME")
            or getattr(Config, 'DATABASE_NAME', None)
            or os.environ.get("MONGO_DB_NAME", "split")
        )
        self.client = MongoClient(self.mongo_uri)
        self.db = self.client[self.db_name]
        self.users = self.db.get_collection("users")
        self.templates = self.db.get_collection("templates")
        # Attempt one-time migration if empty
        try:
            self._maybe_migrate_from_sqlite()
        except Exception as e:
            logger.warning(f"Mongo migration skipped: {e}")

    async def test_connection(self):
        try:
            self.client.admin.command('ping')
            logger.info("✅ MongoDB connection test successful")
            return True
        except Exception as e:
            logger.error(f"❌ MongoDB connection test failed: {e}")
            return False

    # --- Users ---
    def is_user_exist_sync(self, user_id: int) -> bool:
        try:
            return self.users.find_one({"user_id": user_id}, {"_id": 1}) is not None
        except Exception as e:
            logger.error(f"Mongo is_user_exist failed: {e}")
            return False

    def add_user_sync(self, user_id: int, username: str, first_name: str):
        try:
            self.users.update_one(
                {"user_id": user_id},
                {"$set": {"user_id": user_id, "username": username, "first_name": first_name, "updated_at": datetime.utcnow()},
                 "$setOnInsert": {"created_at": datetime.utcnow()}},
                upsert=True
            )
        except Exception as e:
            logger.error(f"Mongo add_user failed: {e}")

    async def add_user(self, user_id: int, username: str, first_name: str):
        return self.add_user_sync(user_id, username, first_name)

    async def is_user_exist(self, user_id: int) -> bool:
        return self.is_user_exist_sync(user_id)

    def get_all_users_sync(self) -> List[Dict[str, Any]]:
        try:
            return list(self.users.find({}, {"_id": 0}))
        except Exception as e:
            logger.error(f"Mongo get_all_users failed: {e}")
            return []

    async def get_all_users(self) -> List[Dict[str, Any]]:
        return self.get_all_users_sync()

    async def total_users_count(self) -> int:
        try:
            return self.users.estimated_document_count()
        except Exception:
            return 0

    def get_user(self, user_id: int) -> Dict[str, Any]:
        try:
            doc = self.users.find_one({"user_id": user_id}, {"_id": 0})
            return doc
        except Exception as e:
            logger.error(f"Mongo get_user failed: {e}")
            return None

    # --- Templates ---
    async def get_template(self, user_id: int) -> Dict[str, Any]:
        return self.get_template_sync(user_id)

    def get_template_sync(self, user_id: int) -> Dict[str, Any]:
        try:
            doc = self.templates.find_one({"user_id": user_id}, {"_id": 0})
            if doc and isinstance(doc.get("template_data"), dict):
                tpl = doc["template_data"]
                tpl, updated = self._merge_template_schema(tpl)
                if updated:
                    self.save_template_sync(user_id, tpl)
                return tpl
        except Exception as e:
            logger.error(f"Mongo get_template failed: {e}")

        default_template = self._default_template()
        self.save_template_sync(user_id, default_template)
        return default_template

    async def save_template(self, user_id: int, template_data: Dict[str, Any]):
        return self.save_template_sync(user_id, template_data)

    def save_template_sync(self, user_id: int, template_data: Dict[str, Any]):
        try:
            self.templates.update_one(
                {"user_id": user_id},
                {"$set": {"user_id": user_id, "template_data": template_data, "updated_at": datetime.utcnow()},
                 "$setOnInsert": {"created_at": datetime.utcnow()}},
                upsert=True
            )
            logger.info(f"Template saved (Mongo) for user {user_id}")
        except Exception as e:
            logger.error(f"Mongo save_template failed: {e}")

    def close_connection(self):
        try:
            self.client.close()
        except Exception:
            pass

    def _maybe_migrate_from_sqlite(self):
        """If Mongo templates collection is empty and a SQLite DB exists, migrate users and templates."""
        try:
            if self.templates.estimated_document_count() > 0:
                return
        except Exception:
            return

        # Determine SQLite file path
        sqlite_path_candidates = [
            os.environ.get("SQLITE_PATH"),
            getattr(Config, 'DB_NAME', None) if isinstance(getattr(Config, 'DB_NAME', None), str) else None,
            "split_bot.db"
        ]
        sqlite_path = next((p for p in sqlite_path_candidates if p and os.path.exists(p)), None)
        if not sqlite_path:
            # If DB_NAME isn't a path but DB_URL is a path
            db_url = getattr(Config, 'DB_URL', None)
            if db_url and isinstance(db_url, str) and db_url.endswith('.db') and os.path.exists(db_url):
                sqlite_path = db_url
        if not sqlite_path:
            return

        logger.info(f"🔄 Migrating data from SQLite at {sqlite_path} to MongoDB...")
        try:
            sqlite_db = Database(db_path=sqlite_path)
            users = sqlite_db.get_all_users_sync()
            templates = sqlite_db.get_all_templates_sync()

            # Migrate users
            for u in users:
                try:
                    self.users.update_one(
                        {"user_id": u.get('user_id')},
                        {"$set": {**u, "updated_at": datetime.utcnow()},
                         "$setOnInsert": {"created_at": datetime.utcnow()}},
                        upsert=True
                    )
                except Exception:
                    continue

            # Migrate templates
            for t in templates:
                uid = t.get('user_id')
                tpl = t.get('template_data') or {}
                tpl, _ = self._merge_template_schema(tpl)
                try:
                    self.templates.update_one(
                        {"user_id": uid},
                        {"$set": {"user_id": uid, "template_data": tpl, "updated_at": datetime.utcnow()},
                         "$setOnInsert": {"created_at": datetime.utcnow()}},
                        upsert=True
                    )
                except Exception:
                    continue

            logger.info(f"✅ Migration completed: {len(users)} users, {len(templates)} templates")
        except Exception as e:
            logger.warning(f"SQLite→Mongo migration failed: {e}")


class CompatibilityLayer:
    """Compatibility layer for existing synchronous code"""
    
    def __init__(self):
        # Prefer explicit MongoDB URI, else fallback to SQLite
        use_mongo = False
        mongo_uri = os.environ.get("MONGODB_URI") or (Config.DB_URL if isinstance(Config.DB_URL, str) and str(Config.DB_URL).startswith("mongodb") else None)
        if mongo_uri and MongoClient is not None:
            use_mongo = True

        if use_mongo:
            self._db = MongoDatabase(mongo_uri)
            logger.info("🗄️ Using MongoDB backend for persistence")
        else:
            self._db = Database()
            logger.info("🗄️ Using SQLite backend for persistence")
    
    def is_user_exist(self, user_id: int) -> bool:
        return self._db.is_user_exist_sync(user_id)
    
    def add_user(self, user_id: int, username: str, first_name: str):
        self._db.add_user_sync(user_id, username, first_name)
    
    def get_template(self, user_id: int) -> Dict[str, Any]:
        return self._db.get_template_sync(user_id)
    
    def save_template(self, user_id: int, template_data: Dict[str, Any]):
        self._db.save_template_sync(user_id, template_data)
    
    def get_all_users(self) -> List[Dict[str, Any]]:
        return self._db.get_all_users_sync()
    
    def get_user(self, user_id: int) -> Dict[str, Any]:
        # If using SQLite backend, fallback to SQLite query; for Mongo, use wrapper
        if isinstance(self._db, MongoDatabase):
            return self._db.get_user(user_id)
        try:
            with sqlite3.connect(self._db.db_path) as conn:
                cursor = conn.cursor()
                cursor.execute("SELECT user_id, username, first_name, created_at FROM users WHERE user_id = ?", (user_id,))
                result = cursor.fetchone()
                if result:
                    return {
                        '_id': result[0],
                        'user_id': result[0],
                        'username': result[1],
                        'first_name': result[2],
                        'created_at': result[3]
                    }
                return None
        except Exception as e:
            logger.error(f"Error getting user {user_id}: {e}")
            return None

# Optional global database instance (not used directly by bot)
db = Database()