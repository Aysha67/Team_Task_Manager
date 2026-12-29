import asyncio
from sqlalchemy import text
from database import engine

async def check_users():
    async with engine.connect() as conn:
        result = await conn.execute(text("SELECT id, username, email, role FROM users"))
        print("Database mein maujood users:", result.fetchall())

asyncio.run(check_users())
