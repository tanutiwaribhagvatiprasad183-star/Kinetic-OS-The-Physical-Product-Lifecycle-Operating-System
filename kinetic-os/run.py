"""
Kinetic OS – One-Command Full-Stack Launcher
Starts the Flask REST API + SQLite backend + Frontend PWA UI on http://localhost:8080
"""

from backend.app import app

if __name__ == "__main__":
    print("============================================================")
    print("  KINETIC OS – Physical Product Lifecycle Operating System")
    print("  Full-Stack Server running at: http://localhost:8080")
    print("============================================================")
    app.run(host="127.0.0.1", port=8080, debug=False)
