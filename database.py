import os
from motor.motor_asyncio import AsyncIOMotorClient
from dotenv import load_dotenv

load_dotenv()

MONGO_URI = os.getenv("MONGO_URI")
DATABASE_NAME = os.getenv("DATABASE_NAME")

if not MONGO_URI or not DATABASE_NAME:
    raise ValueError("❌ MONGO_URI or DATABASE_NAME .env file mein set nahi hai!")

client = AsyncIOMotorClient(MONGO_URI)
database = client[DATABASE_NAME]
bookings_collection = database["seat_bookings"]