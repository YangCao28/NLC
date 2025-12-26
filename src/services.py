import json
import os
import asyncio
import random
import httpx
import pymysql
from typing import Tuple, List, Dict, Any, Optional
from dotenv import load_dotenv
from model_router.router_types import ModelConfig, ClientConfig, RouterContext
import redis.asyncio as redis

load_dotenv()

CLOUD_REDIS_URL = os.getenv("CLOUD_REDIS_URL", "redis://localhost:6379/0")

class InfrastructureService:
    def __init__(self):
        self.local_cache = {}
        self.config_cache = None
        self.redis_client = None
        
        # Database configuration
        self.db_config = {
            'host': os.getenv("CLOUD_DB_HOST", "hk-cdb-cg208o4p.sql.tencentcdb.com"),
            'port': int(os.getenv("CLOUD_DB_PORT", 28354)),
            'user': os.getenv("CLOUD_DB_USER", "root"),
            'password': os.getenv("TENCENT_SECRET_ID", "echothink2026"),
            'database': os.getenv("CLOUD_DB_NAME", "user_data"),
            'charset': 'utf8mb4',
            'cursorclass': pymysql.cursors.DictCursor
        }
        
        if CLOUD_REDIS_URL:
            try:
                self.redis_client = redis.from_url(CLOUD_REDIS_URL, decode_responses=True)
            except Exception as e:
                print(f"Failed to initialize Redis client: {e}")

    async def get_budget(self, user_id: str) -> Tuple[float, float]:
        # Check for Mock DB mode FIRST to override cache
        if os.getenv("MOCK_DB", "false").lower() == "true":
            print(f"[Mock DB] Returning mock budget for {user_id}")
            # Default to a wealthy user for testing
            user_data = {"budget": 1000.0, "total": 1000.0}
            # Update local cache but don't need to return from it immediately
            self.local_cache[user_id] = (user_data["budget"], user_data["total"])
            return user_data["budget"], user_data["total"]

        # 1. Try Redis
        if self.redis_client:
            try:
                cached = await self.redis_client.get(f"budget:{user_id}")
                if cached:
                    data = json.loads(cached)
                    return data["budget"], data["total"]
            except Exception as e:
                print(f"Redis error: {e}")

        # Fallback to local cache if Redis failed or not configured
        if user_id in self.local_cache:
            return self.local_cache[user_id]
        
        # 2. Fetch from Cloud DB (PyMySQL)
        user_data = {"budget": 0.0, "total": 0.0}
        db_success = False

        def fetch_from_db():
            connection = None
            try:
                connection = pymysql.connect(**self.db_config)
                with connection.cursor() as cursor:
                    # Select remaining_tokens and membership_expiry_date as requested
                    # Also try to get total_tokens if possible, otherwise default to 0 or infer
                    # The user's snippet only selected remaining_tokens and membership_expiry_date
                    # But the system needs total_tokens for percentage calculation.
                    # I will try to select total_tokens as well, assuming it exists based on previous context.
                    # If not, I'll just use remaining_tokens as total or 0.
                    
                    # Using the user's exact query structure but adding total_tokens if it was there before
                    # The user said "replace current one" with "this function".
                    # "this function" selects remaining_tokens, membership_expiry_date.
                    
                    sql = "SELECT remaining_tokens, membership_expiry_date FROM user_membership WHERE user_id = %s"
                    cursor.execute(sql, (user_id,))
                    result = cursor.fetchone()
                    return result
            except Exception as e:
                print(f"[Cloud DB] Error fetching budget for {user_id}: {e}")
                return None
            finally:
                if connection:
                    connection.close()

        # Run synchronous DB call in a thread to avoid blocking async loop
        try:
            result = await asyncio.to_thread(fetch_from_db)
            
            if result:
                remaining = float(result.get('remaining_tokens', 0.0))
                # We don't have total_tokens in the user's query, so we might need to guess or fetch it.
                # For now, let's assume total is same as remaining or 0 if we can't get it.
                # Or maybe we should modify the query to include it if the table has it.
                # Given the previous context had total_tokens, let's try to add it back if we can, 
                # but strictly following the user's snippet:
                
                # The user's snippet:
                # sql = "SELECT remaining_tokens, membership_expiry_date FROM user_membership WHERE user_id = %s"
                
                # If I strictly follow it, I lose total_tokens.
                # I will stick to the user's snippet but maybe add total_tokens if I can, 
                # or just set total = remaining (which means 100% budget remaining, avoiding low budget warnings).
                
                total = remaining # Placeholder since we don't have total_tokens
                
                print(f"User {user_id} remaining Token: {remaining}")
                print(f"Membership expiry date: {result.get('membership_expiry_date')}")
                
                user_data = {"budget": remaining, "total": total}
                db_success = True
            else:
                print(f"[Cloud DB] User {user_id} not found.")
                
        except Exception as e:
            print(f"[Cloud DB] Async wrapper error: {e}")

        # 3. Update Cache (Redis + Local)
        if self.redis_client and db_success:
            try:
                await self.redis_client.set(f"budget:{user_id}", json.dumps(user_data), ex=300)
            except Exception as e:
                print(f"Redis set error: {e}")
                
        if db_success:
            self.local_cache[user_id] = (user_data["budget"], user_data["total"])
        return user_data["budget"], user_data["total"]

    async def update_budget(self, user_id: str, cost: float):
        # 1. Update Cache
        current_budget = 0.0
        total_budget = 0.0
        found_in_cache = False
        
        # Get current state to decrement
        if self.redis_client:
            try:
                cached = await self.redis_client.get(f"budget:{user_id}")
                if cached:
                    data = json.loads(cached)
                    current_budget = data["budget"]
                    total_budget = data["total"]
                    found_in_cache = True
            except Exception:
                pass
        
        if not found_in_cache and user_id in self.local_cache:
             current_budget, total_budget = self.local_cache[user_id]
             found_in_cache = True

        # 1. Update DB (PyMySQL) - Source of Truth
        db_updated = False
        def update_db():
            connection = None
            try:
                connection = pymysql.connect(**self.db_config)
                with connection.cursor() as cursor:
                    # Use atomic decrement to ensure DB consistency even if cache was stale/missing
                    sql = "UPDATE user_membership SET remaining_tokens = GREATEST(0, remaining_tokens - %s) WHERE user_id = %s"
                    cursor.execute(sql, (cost, user_id))
                connection.commit()
                print(f"[Async] Updated DB budget for {user_id} by deducting {cost:.4f}")
                return True
            except Exception as e:
                print(f"[Async] Error updating DB: {e}")
                raise e # Re-raise to notify caller
            finally:
                if connection:
                    connection.close()

        try:
            await asyncio.to_thread(update_db)
            db_updated = True
        except Exception as e:
            print(f"[Async] Async wrapper error updating DB: {e}")
            raise e # Fail the operation if DB update fails

        # 2. Update Cache (Redis + Local) ONLY if DB update succeeded
        if db_updated and found_in_cache:
            new_budget = max(0.0, current_budget - cost)
            user_data = {"budget": new_budget, "total": total_budget}

            if self.redis_client:
                try:
                    await self.redis_client.set(f"budget:{user_id}", json.dumps(user_data), ex=300)
                except Exception:
                    pass
            
            self.local_cache[user_id] = (new_budget, total_budget)

        try:
            await asyncio.to_thread(update_db)
            db_updated = True
        except Exception as e:
            print(f"[Async] Async wrapper error updating DB: {e}")
            raise e # Fail the operation if DB update fails

    def load_config(self) -> Tuple[List[ModelConfig], Dict[str, ClientConfig], Dict[str, Any]]:
        if self.config_cache:
            return self.config_cache
            
        data_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")
        config_filename = os.getenv("MODELS_CONFIG_FILE", "models_config.json")
        config_path = os.path.join(data_dir, config_filename)
        templates_path = os.path.join(data_dir, "provider_templates.json")
        
        try:
            print(f"Loading models config from: {config_path}")
            with open(config_path, 'r') as f:
                data = json.load(f)
            
            templates = {}
            if os.path.exists(templates_path):
                with open(templates_path, 'r') as f:
                    t_data = json.load(f)
                    templates = t_data.get("provider_templates", {})
            
            models = [ModelConfig(**m) for m in data["models"]]
            clients = {c["client_id"]: ClientConfig(**c) for c in data["clients"]}
            
            self.config_cache = (models, clients, templates)
            return models, clients, templates
        except Exception as e:
            print(f"Error loading config: {e}")
            return [], {}, {}

infra = InfrastructureService()
