import subprocess
import sys

packages = [
    "Flask==3.0.0",
    "Werkzeug==3.0.1",
    "SQLAlchemy",
    "python-dotenv==1.0.0",
    "requests==2.31.0",
    "beautifulsoup4==4.12.2",
    "html5lib==1.1"
]

print("Installing dependencies...")
subprocess.check_call([sys.executable, "-m", "pip", "install"] + packages)
print("OK: Dependencies installed!")
