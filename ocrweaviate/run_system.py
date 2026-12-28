#!/usr/bin/env python3
"""
PDF Policy Query System
Startup and health-check script
"""

import os
import subprocess
import sys
import time
import requests


def print_banner():
    """Print system banner."""
    print("🏛️" + "=" * 60)
    print("    PDF POLICY QUERY SYSTEM")
    print("    Weaviate + Gemini + FastAPI")
    print("=" * 60)


def check_dependencies():
    """Check if required Python dependencies for backend.py are available."""
    print("\n🔍 Checking dependencies...")
    try:
        import dotenv  # noqa: F401
        import fastapi  # noqa: F401
        import google.generativeai  # noqa: F401
        import pypdf  # noqa: F401
        import uvicorn  # noqa: F401
        import weaviate  # noqa: F401
        print("✅ Core dependencies available")
        return True
    except ImportError as exc:
        print(f"❌ Missing dependency: {exc}")
        print("💡 Run: pip install -r requirements.txt")
        return False


def check_env_file():
    """Check if .env file exists and has GOOGLE_API_KEY configured."""
    print("\n🔍 Checking environment configuration...")

    if not os.path.exists(".env"):
        print("❌ .env file not found")
        with open(".env", "w", encoding="utf-8") as f:
            f.write("GOOGLE_API_KEY=your_google_api_key_here\n")
        print("📝 Created .env template")
        print("💡 Please add your Google API key to the .env file")
        return False

    with open(".env", "r", encoding="utf-8") as f:
        env_content = f.read()
        if "your_google_api_key_here" in env_content or "GOOGLE_API_KEY=" not in env_content:
            print("❌ Google API key not configured")
            print("💡 Please add your real Google API key to the .env file")
            return False

    print("✅ Environment configuration looks good")
    return True


def check_weaviate():
    """Check if Weaviate is running."""
    print("\n🔍 Checking Weaviate database...")
    try:
        response = requests.get("http://localhost:8080/v1/.well-known/ready", timeout=5)
        if response.status_code == 200:
            print("✅ Weaviate is running")
            return True
        print(f"❌ Weaviate returned status {response.status_code}")
        return False
    except requests.exceptions.RequestException:
        print("❌ Weaviate is not running")
        return False


def start_weaviate():
    """Start Weaviate using Docker Compose (v2 or v1)."""
    print("\n🚀 Starting Weaviate...")

    if not os.path.exists("docker-compose.yml"):
        print("❌ docker-compose.yml not found")
        return False

    commands = [["docker", "compose", "up", "-d"], ["docker-compose", "up", "-d"]]
    started = False
    for cmd in commands:
        try:
            subprocess.run(cmd, check=True, capture_output=True)
            started = True
            break
        except (subprocess.CalledProcessError, FileNotFoundError):
            continue

    if not started:
        print("❌ Failed to start Weaviate. Ensure Docker and Docker Compose are installed and running.")
        return False

    print("✅ Weaviate started with Docker Compose")
    print("⏳ Waiting for Weaviate to be ready...")
    for i in range(30):
        if check_weaviate():
            return True
        time.sleep(1)
        print(f"   Waiting... ({i + 1}/30)")

    print("❌ Weaviate failed to start in time")
    return False


def start_backend():
    """Start the FastAPI backend."""
    print("\n🚀 Starting backend server...")
    try:
        process = subprocess.Popen([sys.executable, "backend.py"])
        print("⏳ Waiting for backend to start...")
        for i in range(15):
            try:
                response = requests.get("http://localhost:8000/", timeout=2)
                if response.status_code == 200:
                    print("✅ Backend is ready")
                    return process
            except requests.exceptions.RequestException:
                pass
            time.sleep(1)
            print(f"   Waiting... ({i + 1}/15)")

        print("❌ Backend failed to start in time")
        process.terminate()
        return None
    except Exception as exc:
        print(f"❌ Failed to start backend: {exc}")
        return None


def test_system():
    """Test the system with a health check."""
    print("\n🧪 Testing system...")
    try:
        health_response = requests.get("http://localhost:8000/", timeout=5)
        health_data = health_response.json()
        print(f"   System Status: {health_data.get('status', 'unknown')}")
        print(f"   Weaviate: {health_data.get('weaviate', 'unknown')}")
        print(f"   Gemini: {health_data.get('gemini', 'unknown')}")
        return health_data.get("status") == "running"
    except Exception as exc:
        print(f"❌ System test failed: {exc}")
        return False


def show_usage_instructions():
    """Show usage instructions."""
    print("\n📋 SYSTEM READY!")
    print("=" * 40)
    print("🌐 Backend API: http://localhost:8000")
    print("📖 API Docs: http://localhost:8000/docs")
    print("\n🚀 To start the frontend:")
    print("   cd frontend")
    print("   npm install  # (if not done already)")
    print("   npm start")
    print("   Open http://localhost:3000")
    print("\n🛑 Press Ctrl+C to stop the backend")
    print("=" * 40)


def main():
    """Main startup entrypoint."""
    print_banner()

    if not check_dependencies():
        return False

    if not check_env_file():
        return False

    if not check_weaviate():
        if not start_weaviate():
            print("\n💡 Manual Weaviate start: docker compose up -d")
            return False

    backend_process = start_backend()
    if not backend_process:
        return False

    if not test_system():
        backend_process.terminate()
        return False

    show_usage_instructions()

    try:
        backend_process.wait()
    except KeyboardInterrupt:
        print("\n\n🛑 Shutting down...")
        backend_process.terminate()
        print("✅ Backend stopped")

    return True


if __name__ == "__main__":
    sys.exit(0 if main() else 1)
