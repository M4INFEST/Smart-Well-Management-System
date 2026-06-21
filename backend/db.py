import os
from supabase import create_client, Client
from dotenv import load_dotenv

# Ensure environment variables are loaded
load_dotenv()

url: str = os.environ.get("SUPABASE_URL")
key: str = os.environ.get("SUPABASE_KEY")

if not url or not key:
    print("Warning: Missing SUPABASE_URL or SUPABASE_KEY in .env file.")

supabase: Client = None
if url and key:
    supabase = create_client(url, key)
