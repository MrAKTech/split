#!/usr/bin/env python3
"""
Template persistence manager - Simplified for SQLite database
"""

import logging
from helper.database import CompatibilityLayer

# Initialize database compatibility layer
db = CompatibilityLayer()

logger = logging.getLogger(__name__)

class TemplatePersistenceManager:
    """Simple template persistence manager for SQLite"""
    
    async def verify_all_user_templates(self) -> bool:
        """Verify all user templates - simplified SQLite version"""
        try:
            logger.info("Starting template verification...")
            
            # Get all users from SQLite
            users = db.get_all_users()
            verified_count = 0
            
            for user in users:
                user_id = user['_id']
                try:
                    # Try to load the template
                    template = db.get_template(user_id)
                    verified_count += 1
                except Exception as e:
                    logger.warning(f"Issue with user {user_id} template: {e}")
            
            logger.info(f"Template verification complete: {verified_count} users")
            return True
            
        except Exception as e:
            logger.error(f"Template verification failed: {e}")
            return False

# Global instance  
persistence_manager = TemplatePersistenceManager()

async def verify_template_persistence() -> bool:
    """Main template persistence verification function"""
    try:
        return await persistence_manager.verify_all_user_templates()
    except Exception as e:
        logger.error(f"Template persistence verification error: {e}")
        return False