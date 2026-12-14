"""CLI: rebuild the profile index from data/profile.   python -m app.ingest"""

from app.rag.profile_store import ingest_profile

if __name__ == "__main__":
    print(f"Indexed {ingest_profile(reset=True)} evidence items from data/profile")
